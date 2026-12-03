"""
Online payment gateway endpoints: provider notifications (webhooks), status sync
on return, reconciliation (on demand and via Vercel Cron), development simulator.
"""
import html
import json
import logging
import urllib.parse

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from typing import Optional

from config import settings
from database import get_db, get_platform_db
import models_educsn as models
from deps import cron_authorized, require_roles, can_access_student, school_id_of, ROLE_DIRECTOR, ROLE_ACCOUNTANT, ALL_SCHOOL_ROLES
from services.gateway import GatewayError, PayDunyaGateway, SimulatorGateway
from services.notifications import send_after_action
from services.online_payments import reconcile, sync_with_provider
from services.payments import fcfa

router = APIRouter(tags=["Paiement en ligne"])
logger = logging.getLogger("educsn.payments")


def _parse_notification(body: bytes, content_type: str) -> dict:
    """PayDunya posts application/x-www-form-urlencoded with PHP-style keys: data[invoice][token]..."""
    if "json" in (content_type or ""):
        try:
            payload = json.loads(body or b"{}")
            return payload.get("data", payload) if isinstance(payload, dict) else {}
        except ValueError:
            return {}
    flat = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode("utf-8", "replace")).items()}
    return {
        "hash": flat.get("data[hash]"),
        "token": flat.get("data[invoice][token]") or flat.get("data[token]"),
        "status": flat.get("data[status]"),
    }


@router.post("/api/v1/payments/webhooks/paydunya")
async def paydunya_webhook(request: Request, db: Session = Depends(get_platform_db)):
    """
    PayDunya instant payment notification. The body is only used to find the
    transaction: its status and amount are re-read from the PayDunya API.
    Always answers 200 once handled, so that PayDunya does not retry forever.
    """
    if settings.payment_provider.lower() != "paydunya":
        raise HTTPException(status_code=404, detail="Not found")
    data = _parse_notification(await request.body(), request.headers.get("content-type", ""))
    token = data.get("token") or ((data.get("invoice") or {}).get("token") if isinstance(data.get("invoice"), dict) else None)
    if not PayDunyaGateway.verify_ipn_hash(data.get("hash") or ""):
        raise HTTPException(status_code=403, detail="Signature invalide.")
    tx = db.query(models.Payment).filter(models.Payment.provider == "paydunya",
                                         models.Payment.provider_token == token).first() if token else None
    if tx is None:
        return {"status": "ignored"}
    try:
        status = sync_with_provider(db, tx)
    except GatewayError:
        raise HTTPException(status_code=503, detail="Vérification impossible, réessayez.") from None
    db.commit()
    send_after_action(db, tx.school_id)
    return {"status": "ok", "transaction_status": status}


@router.post("/api/v1/payments/{reference}/sync")
def sync_payment(
    reference: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    """Called when the parent comes back from the payment page: asks the provider for the real status."""
    tx = db.query(models.Payment).filter(models.Payment.reference == reference).first()
    if not tx or not tx.student or not can_access_student(user, tx.student):
        raise HTTPException(status_code=404, detail="Transaction introuvable.")
    try:
        status = sync_with_provider(db, tx, user)
    except GatewayError as e:
        logger.warning("Vérification du paiement %s impossible : %s", reference, e)
        raise HTTPException(status_code=502, detail="L'opérateur de paiement ne répond pas pour le moment. "
                                                    "Réessayez dans quelques minutes.") from e
    db.commit()
    send_after_action(db, tx.school_id)
    return {"reference": tx.reference, "status": status, "amount": tx.amount, "receipt_number": tx.receipt_number,
            "payment_id": tx.id}


@router.post("/api/v1/payments/reconcile")
def reconcile_school(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    """Checks all the school's pending online payments with the provider."""
    result = reconcile(db, school_id_of(user), user)
    db.commit()
    return result


@router.get("/api/cron/reconcile")
def reconcile_cron(authorization: Optional[str] = Header(None), db: Session = Depends(get_platform_db)):
    """Vercel Cron (Authorization: Bearer CRON_SECRET): safety net for missed notifications."""
    if not cron_authorized(authorization):
        raise HTTPException(status_code=401, detail="Unauthorized")
    result = reconcile(db)
    db.commit()
    return result


# --------------------------------------------------------------------------- #
# Development simulator (PAYMENT_PROVIDER=simulator, refused in production)
# --------------------------------------------------------------------------- #
def _simulator_checkout(token: str) -> dict:
    if settings.payment_provider.lower() != "simulator" or not settings.dev_tools_allowed:
        raise HTTPException(status_code=404, detail="Not found")
    checkout = SimulatorGateway._checkouts.get(token)
    if not checkout:
        raise HTTPException(status_code=404, detail="Paiement inconnu.")
    return checkout


@router.get("/api/v1/payments/simulator/{token}", response_class=HTMLResponse)
def simulator_page(token: str):
    c = _simulator_checkout(token)
    safe_token = html.escape(token)
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Paiement simulé</title></head><body>
<h1>Paiement simulé (développement)</h1>
<p>{html.escape(c['description'])}</p><p><strong>{fcfa(c['amount'])}</strong></p>
<form method="post" action="/api/v1/payments/simulator/{safe_token}/pay"><button>Payer</button></form>
<form method="post" action="/api/v1/payments/simulator/{safe_token}/cancel"><button>Annuler</button></form>
</body></html>"""


@router.post("/api/v1/payments/simulator/{token}/{action}")
def simulator_action(token: str, action: str, db: Session = Depends(get_platform_db)):
    c = _simulator_checkout(token)
    if action not in ("pay", "cancel"):
        raise HTTPException(status_code=404, detail="Not found")
    SimulatorGateway.set_status(token, "completed" if action == "pay" else "failed")
    # Like a real provider: notify the server, then send the customer back to the school site
    tx = db.query(models.Payment).filter(models.Payment.provider == "simulator", models.Payment.provider_token == token).first()
    if tx:
        sync_with_provider(db, tx)
        db.commit()
    return RedirectResponse(c["return_url"] if action == "pay" else c["cancel_url"], status_code=303)
