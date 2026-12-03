"""
Mobile Money payments (Wave / Orange Money).

The money goes straight to a Wave / Orange Money number (the school's for tuition, EducSN's
for subscriptions): no operator API. The payer gives the transaction ID of the operator's SMS;
NOTHING is marked as paid automatically. Every request stays 'En attente' until the school
staff (tuition) or the EducSN console (subscription) compares it with the SMS they received.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from deps import (
    require_roles, get_current_user, get_accessible_student, can_access_student, school_id_of,
    ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_PARENT, ROLE_SUPERADMIN,
)
import models_educsn as models
from services import audit
from services.notifications import add_notification, send_after_action
from services.payments import (
    OPERATOR_REF_HELP, TX_PENDING, TX_REJECTED, confirm_transaction, fcfa, new_reference,
    normalize_operator_ref, operator_ref_used,
)
from services.gateway import GatewayError, gateway_unavailable
from services.online_payments import PaymentDeclarationError, create_tuition_request
from services import subscriptions

router = APIRouter(prefix="/api/v1/payments", tags=["Mobile Money Payments"])

SUPPORTED_METHODS = {"Wave", "Orange Money"}


class MobileMoneyPaymentRequest(BaseModel):
    payment_type: str  # 'tuition' or 'saas_subscription'
    student_id: Optional[int] = None
    amount: float = Field(gt=0, le=10_000_000)
    method: str = Field(max_length=30)
    phone_number: str = Field(min_length=6, max_length=20)
    month_description: Optional[str] = Field(default="Scolarité Mensuelle", max_length=100)
    plan_name: Optional[str] = "basic"
    operator_ref: Optional[str] = Field(default=None, max_length=60)  # transaction ID of the operator's SMS


class MobileMoneyPaymentResponse(BaseModel):
    success: bool
    transaction_reference: str
    amount: float
    currency: str = "FCFA"
    method: str
    phone_number: str
    status: str  # always 'PENDING' until confirmed
    checkout_url: Optional[str] = None
    ussd_code: Optional[str] = None
    message: str
    receipt_data: Optional[dict] = None


class ConfirmPaymentRequest(BaseModel):
    approved: bool


@router.post("/initiate", response_model=MobileMoneyPaymentResponse)
def initiate_mobile_money_payment(
    payload: MobileMoneyPaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT, ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    method = payload.method.strip()
    if method not in SUPPORTED_METHODS:
        raise HTTPException(status_code=400, detail="Moyen de paiement non supporté.")
    phone = payload.phone_number.strip().replace(" ", "")
    ref = new_reference(method)
    checkout_url = None
    ussd_code = None
    amount = payload.amount

    if payload.payment_type == "tuition":
        if not payload.student_id:
            raise HTTPException(status_code=400, detail="student_id requis.")
        student = get_accessible_student(db, payload.student_id, user)
        try:
            req = create_tuition_request(db, student, payload.amount, method, user,
                                         payer_phone=phone, operator_ref=payload.operator_ref)
        except GatewayError as e:
            db.rollback()
            raise gateway_unavailable(e) from e
        except PaymentDeclarationError as e:
            db.rollback()
            raise HTTPException(status_code=e.status, detail=str(e)) from e
        db.commit()
        ref, msg, checkout_url = req["reference"], req["message"], req["checkout_url"]

    elif payload.payment_type == "saas_subscription":
        if user.role != ROLE_DIRECTOR:
            raise HTTPException(status_code=403, detail="Seul le directeur peut régler l'abonnement.")
        # Legacy entry point: one month, amount taken from the catalogue (the client amount is ignored).
        operator_ref = normalize_operator_ref(payload.operator_ref)
        if not operator_ref:
            raise HTTPException(status_code=422, detail=OPERATOR_REF_HELP)
        if operator_ref_used(db, method, operator_ref):
            raise HTTPException(status_code=409, detail="Cet ID de transaction a déjà été utilisé pour un autre paiement.")
        try:
            res = subscriptions.create_invoice(db, user.school, user, (payload.plan_name or "basic").lower(), 1,
                                               method, phone, operator_ref)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        db.commit()
        ref, msg = res["invoice"]["reference"], res["message"]
        checkout_url, ussd_code, amount = res["checkout_url"], res["ussd_code"], res["invoice"]["amount"]
    else:
        raise HTTPException(status_code=400, detail="Type de paiement inconnu.")

    return MobileMoneyPaymentResponse(
        success=True,
        transaction_reference=ref,
        amount=amount,
        method=method,
        phone_number=phone,
        status="PENDING",
        checkout_url=checkout_url,
        ussd_code=ussd_code,
        message=msg,
    )


@router.get("/pending")
def list_pending_payments(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    rows = db.query(models.Payment).filter(
        models.Payment.school_id == school_id_of(user), models.Payment.status == TX_PENDING
    ).order_by(models.Payment.id.desc()).all()
    return [
        {
            "reference": p.reference,
            "student_id": p.student_id,
            "student_name": f"{p.student.first_name} {p.student.last_name}" if p.student else "",
            "amount": p.amount,
            "method": p.method,
            "date": p.date,
            "payer_phone": p.payer_phone,
            "operator_ref": p.operator_ref,
        }
        for p in rows
    ]


@router.post("/{reference}/confirm")
def confirm_payment(
    reference: str,
    payload: ConfirmPaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    """Staff confirms (after checking the merchant account) or rejects a pending request."""
    tx = db.query(models.Payment).filter(
        models.Payment.reference == reference, models.Payment.school_id == school_id_of(user)
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction introuvable.")
    if tx.status != TX_PENDING:
        raise HTTPException(status_code=409, detail=f"Transaction déjà traitée ({tx.status}).")

    student = tx.student
    if payload.approved:
        confirm_transaction(db, tx, user)
        note = (f"REÇU EDUCSN {tx.receipt_number}: paiement de {fcfa(tx.amount)} pour la scolarité de "
                f"{student.first_name} confirmé ({tx.method}).")
    else:
        tx.status = TX_REJECTED
        note = (f"EDUCSN: Le paiement {tx.reference} de {fcfa(tx.amount)} n'a pas été reçu par l'établissement. "
                f"Merci de contacter le secrétariat.")
    audit.log(db, "payment.confirm" if payload.approved else "payment.reject", user,
              target_type="payment", target_id=tx.reference,
              details={"amount": tx.amount, "method": tx.method, "student_id": tx.student_id})
    db.commit()

    if student and student.parent and student.parent.phone:
        add_notification(db, student.parent.phone, note, kind="payment",
                         school_id=student.school_id, student_id=student.id)
        db.commit()
        send_after_action(db, student.school_id)
    return {"status": "success", "transaction_status": tx.status, "receipt_number": tx.receipt_number}


@router.get("/verify/{reference}")
def verify_payment_status(
    reference: str,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    if user.role == ROLE_SUPERADMIN:
        raise HTTPException(status_code=404, detail="Transaction introuvable.")
    payment = db.query(models.Payment).filter(
        models.Payment.reference == reference, models.Payment.school_id == school_id_of(user)
    ).first()
    # Director and accountant see the school's payments; anyone else only those of a student they may see
    if not payment or (user.role not in (ROLE_DIRECTOR, ROLE_ACCOUNTANT)
                       and not (payment.student and can_access_student(user, payment.student))):
        raise HTTPException(status_code=404, detail="Transaction introuvable.")
    return {
        "reference": payment.reference,
        "amount": payment.amount,
        "method": payment.method,
        "status": payment.status,
        "date": payment.date,
    }
