"""Plans catalogue (public), the school's subscription ("Mon abonnement"), SaaS invoices and the daily job."""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db, get_platform_db
import models_educsn as models
from deps import cron_authorized, require_roles, ROLE_DIRECTOR, ROLE_SUPERADMIN, STAFF_ROLES
from services import subscriptions as subs
from services.payments import OPERATOR_REF_HELP, normalize_operator_ref, operator_ref_used
from services.plans import catalogue

router = APIRouter(tags=["Abonnements"])

SUPPORTED_METHODS = {"Wave", "Orange Money"}


class CheckoutRequest(BaseModel):
    plan: str = Field(max_length=20)
    months: int = Field(ge=1, le=12)
    method: str = Field(max_length=30)
    phone_number: str = Field(min_length=6, max_length=20)
    # Transaction ID of the Wave / Orange Money SMS received after sending the money
    operator_ref: str = Field(min_length=6, max_length=60)


class InvoiceDecision(BaseModel):
    approved: bool


@router.get("/api/plans")
def get_plans():
    """Public catalogue: the landing page, the registration and every screen read prices from here."""
    return catalogue()


@router.get("/api/subscription")
def get_subscription(db: Session = Depends(get_db), user: models.User = Depends(require_roles(*STAFF_ROLES))):
    return subs.info(db, user.school, with_invoices=user.role == ROLE_DIRECTOR)


@router.post("/api/subscription/checkout")
def checkout(payload: CheckoutRequest, db: Session = Depends(get_db),
             user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    method = payload.method.strip()
    if method not in SUPPORTED_METHODS:
        raise HTTPException(status_code=400, detail="Moyen de paiement non supporté.")
    school = user.school
    pending = db.query(models.SubscriptionInvoice).filter(models.SubscriptionInvoice.school_id == school.id,
                                                          models.SubscriptionInvoice.status == subs.INV_PENDING).count()
    if pending >= 3:
        raise HTTPException(status_code=409, detail="Trois paiements sont déjà en attente de vérification. "
                                                    "Patientez ou contactez EducSN.")
    operator_ref = normalize_operator_ref(payload.operator_ref)
    if not operator_ref:
        raise HTTPException(status_code=422, detail=OPERATOR_REF_HELP)
    if operator_ref_used(db, method, operator_ref):
        raise HTTPException(status_code=409, detail="Cet ID de transaction a déjà été utilisé pour un autre paiement.")
    try:
        result = subs.create_invoice(db, school, user, payload.plan.lower(), payload.months, method,
                                     payload.phone_number.strip().replace(" ", ""), operator_ref)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    db.commit()
    return result


# --------------------------------------------------------------------------- #
# Super-admin
# --------------------------------------------------------------------------- #
@router.get("/api/saas/invoices")
def list_invoices(status: Optional[str] = Query(default=None, max_length=20), db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(ROLE_SUPERADMIN))):
    q = db.query(models.SubscriptionInvoice)
    if status:
        q = q.filter(models.SubscriptionInvoice.status == status)
    return [subs.invoice_out(i) for i in q.order_by(models.SubscriptionInvoice.id.desc()).limit(200)]


@router.post("/api/saas/invoices/{invoice_id}/confirm")
def decide_invoice(invoice_id: int, payload: InvoiceDecision, db: Session = Depends(get_db),
                   user: models.User = Depends(require_roles(ROLE_SUPERADMIN))):
    inv = db.get(models.SubscriptionInvoice, invoice_id)
    if not inv:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")
    if inv.status != subs.INV_PENDING:
        raise HTTPException(status_code=409, detail="Ce paiement a déjà été traité.")
    subs.confirm_invoice(db, inv, user, payload.approved)
    db.commit()
    return subs.invoice_out(inv)


@router.get("/api/cron/subscriptions")
def subscriptions_cron(authorization: Optional[str] = Header(None), db: Session = Depends(get_platform_db)):
    """Vercel Cron (Authorization: Bearer CRON_SECRET): statuses, reminders, expirations."""
    if not cron_authorized(authorization):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return subs.run_daily(db)
