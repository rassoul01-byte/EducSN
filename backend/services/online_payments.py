"""
Online tuition payments through a gateway (PayDunya...).

  start_online_payment()  creates the provider checkout for a pending transaction;
  sync_with_provider()    re-reads the status from the provider and applies it:
                            completed + same amount -> confirmed (receipt issued)
                            failed / cancelled      -> rejected
                            amount mismatch         -> stays pending, flagged for review
It is idempotent: a transaction that is no longer pending is left untouched, so a
notification received twice (or a webhook racing with the return page) is harmless.
"""
import datetime
from typing import Optional

from sqlalchemy.orm import Session

from config import settings
import models_educsn as models
from services import audit
from services.gateway import GatewayError, gateway_by_name, get_gateway
from services.notifications import add_notification
from services.payments import (
    OPERATOR_REF_HELP, TX_PENDING, TX_REJECTED, confirm_transaction, fcfa, new_reference,
    normalize_operator_ref, operator_ref_used,
)


def start_online_payment(db: Session, gateway, tx: models.Payment, student: models.Student) -> str:
    school = student.school
    checkout = gateway.create_checkout(
        amount=round(tx.amount),
        description=f"Scolarité {student.first_name} {student.last_name} ({school.name}) - {tx.reference}",
        store_name=school.name,
        reference=tx.reference,
        return_url=f"{settings.public_app_url}/?payment_ref={tx.reference}#/scolarite",
        cancel_url=f"{settings.public_app_url}/?payment_ref={tx.reference}&cancelled=1#/scolarite",
        callback_url=f"{settings.public_api_url}/api/v1/payments/webhooks/{gateway.name}",
        custom_data={"student_id": student.id, "school_id": school.id},
    )
    tx.provider = gateway.name
    tx.provider_token = checkout.token
    tx.checkout_url = checkout.url
    return checkout.url


def sync_with_provider(db: Session, tx: models.Payment, actor: Optional[models.User] = None) -> str:
    """Applies the provider's status to a pending transaction. Caller commits.
    The row is locked first: a provider notification and the parent's return to the site arriving
    together confirm the payment, issue its receipt and notify the parent only once."""
    db.refresh(tx, with_for_update=True)
    if tx.status != TX_PENDING or not tx.provider or not tx.provider_token:
        return tx.status
    gateway = gateway_by_name(tx.provider)
    if gateway is None:
        return tx.status
    status = gateway.fetch_status(tx.provider_token)  # GatewayError propagates to the caller

    student = tx.student
    if status.status == "completed":
        if status.amount is None or round(status.amount) != round(tx.amount):
            if not (tx.note or "").startswith("A VÉRIFIER"):
                tx.note = f"A VÉRIFIER : montant opérateur {status.amount} différent de {tx.amount}"
                audit.log(db, "payment.amount_mismatch", actor, school_id=tx.school_id, target_type="payment",
                          target_id=tx.reference, details={"expected": tx.amount, "provider_amount": status.amount})
            return tx.status
        confirm_transaction(db, tx, None)
        audit.log(db, "payment.gateway_confirm", actor, school_id=tx.school_id, target_type="payment",
                  target_id=tx.reference, details={"provider": tx.provider, "amount": tx.amount, "receipt": tx.receipt_number})
        if student and student.parent and student.parent.phone:
            add_notification(db, student.parent.phone,
                             f"REÇU EDUCSN {tx.receipt_number}: paiement de {fcfa(tx.amount)} pour la scolarité de "
                             f"{student.first_name} confirmé.", kind="payment",
                             school_id=student.school_id, student_id=student.id)
    elif status.status == "failed":
        tx.status = TX_REJECTED
        tx.note = f"Paiement {status.raw_status or 'échoué'} chez l'opérateur"
        audit.log(db, "payment.gateway_failed", actor, school_id=tx.school_id, target_type="payment",
                  target_id=tx.reference, details={"provider": tx.provider, "status": status.raw_status})
    return tx.status


def reconcile(db: Session, school_id: Optional[str] = None, actor: Optional[models.User] = None) -> dict:
    """Checks every pending online payment (of a school, or of all schools) with its provider."""
    q = db.query(models.Payment).filter(models.Payment.status == TX_PENDING, models.Payment.provider.isnot(None))
    if school_id:
        q = q.filter(models.Payment.school_id == school_id)
    result = {"checked": 0, "confirmed": 0, "rejected": 0, "still_pending": 0, "errors": 0}
    for tx in q.all():
        result["checked"] += 1
        try:
            status = sync_with_provider(db, tx, actor)
        except GatewayError:
            result["errors"] += 1
            continue
        key = {"Confirmé": "confirmed", "Rejeté": "rejected"}.get(status, "still_pending")
        result[key] += 1
    return result


class PaymentDeclarationError(ValueError):
    """The parent's declaration cannot be recorded (status: HTTP code for the route)."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def create_tuition_request(db: Session, student: models.Student, amount: float, method: str,
                           user: models.User, payer_phone: Optional[str] = None,
                           operator_ref: Optional[str] = None) -> dict:
    """
    Records a tuition payment request (always 'En attente'). Caller commits.

    * A gateway is configured: opens the provider checkout the parent is redirected to.
      Idempotent: the same amount already awaiting confirmation for this student (double
      click, parent coming back) returns that request instead of creating a second one.
    * No gateway: the parent has already sent the money to the school's Wave / Orange Money
      number and gives the transaction ID of the operator's SMS. The school compares it with
      its own SMS before confirming. An ID pays only once.
    """
    gateway = get_gateway()  # GatewayError if the configured provider is incomplete
    if gateway is None:
        ref = normalize_operator_ref(operator_ref)
        if not ref:
            raise PaymentDeclarationError(OPERATOR_REF_HELP)
        existing = db.query(models.Payment).filter(
            models.Payment.student_id == student.id, models.Payment.method == method,
            models.Payment.operator_ref == ref, models.Payment.status != TX_REJECTED,
        ).first()
        if existing:
            return _request_result(existing, student)  # the same declaration sent twice
        if operator_ref_used(db, method, ref):
            raise PaymentDeclarationError("Cet ID de transaction a déjà été utilisé pour un autre paiement.", 409)
        operator_ref = ref
    else:
        operator_ref = None
        existing = db.query(models.Payment).filter(
            models.Payment.student_id == student.id, models.Payment.status == TX_PENDING,
            models.Payment.amount == round(amount), models.Payment.provider == gateway.name,
        ).order_by(models.Payment.id.desc()).first()
        if existing:
            existing.method = method
            return _request_result(existing, student)

    tx = models.Payment(
        school_id=student.school_id, student_id=student.id, amount=round(amount),
        date=datetime.date.today().isoformat(), status=TX_PENDING, method=method,
        reference=new_reference(method), recorded_by=user.id,
        payer_phone=(payer_phone or "").replace(" ", "") or None, operator_ref=operator_ref,
    )
    db.add(tx)
    if gateway is not None:
        db.flush()
        start_online_payment(db, gateway, tx, student)
    audit.log(db, "payment.request", user, target_type="student", target_id=student.id,
              details={"amount": tx.amount, "method": method, "reference": tx.reference, "provider": tx.provider,
                       "operator_ref": operator_ref})
    return _request_result(tx, student)


def _request_result(tx: models.Payment, student: models.Student) -> dict:
    if tx.checkout_url:
        message = f"Vous allez être redirigé vers la page de paiement sécurisée pour régler {fcfa(tx.amount)}."
    else:
        school = student.school
        number = school.payment_wave_phone if tx.method == "Wave" else school.payment_om_phone
        to = f" sur le {number}" if number else ""
        message = (f"Paiement de {fcfa(tx.amount)} par {tx.method} déclaré (ID {tx.operator_ref or tx.reference}). "
                   f"L'établissement le compare au SMS reçu{to} et vous envoie votre reçu dès la vérification.")
    return {"reference": tx.reference, "checkout_url": tx.checkout_url, "message": message, "transaction": tx}
