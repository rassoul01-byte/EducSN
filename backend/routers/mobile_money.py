"""
Mobile Money payments (Wave / Orange Money).

IMPORTANT: no real operator API is integrated yet. Therefore NOTHING is ever marked
as paid automatically: every request is stored as 'En attente' and must be
confirmed by school staff (tuition) or by the super-admin (SaaS subscription) after
checking the merchant account. Replace the manual confirmation by a signed
operator webhook when the Wave / Orange Money integration is done.
"""
import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from deps import (
    require_roles, get_current_user, get_accessible_student, school_id_of,
    ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_PARENT, ROLE_SUPERADMIN,
)
import models_educsn as models
from services import audit
from services.notifications import add_notification, SAAS_ADMIN_PHONE
from services.payments import (
    get_dossier, apply_installment, new_reference, TX_PENDING, TX_CONFIRMED, TX_REJECTED,
)

router = APIRouter(prefix="/api/v1/payments", tags=["Mobile Money Payments"])

SAAS_MERCHANT_PHONE = SAAS_ADMIN_PHONE
SUPPORTED_METHODS = {"Wave", "Orange Money"}
SAAS_PLANS = {"basic", "premium", "entreprise"}


class MobileMoneyPaymentRequest(BaseModel):
    payment_type: str  # 'tuition' or 'saas_subscription'
    student_id: Optional[int] = None
    amount: float = Field(gt=0, le=10_000_000)
    method: str = Field(max_length=30)
    phone_number: str = Field(min_length=6, max_length=20)
    month_description: Optional[str] = Field(default="Scolarité Mensuelle", max_length=100)
    plan_name: Optional[str] = "basic"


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

    if payload.payment_type == "tuition":
        if not payload.student_id:
            raise HTTPException(status_code=400, detail="student_id requis.")
        student = get_accessible_student(db, payload.student_id, user)
        db.add(models.Payment(
            school_id=student.school_id,
            student_id=student.id,
            amount=payload.amount,
            date=datetime.date.today().isoformat(),
            status=TX_PENDING,
            method=method,
            reference=ref,
        ))
        audit.log(db, "payment.request", user, target_type="student", target_id=student.id,
                  details={"amount": payload.amount, "method": method, "reference": ref})
        db.commit()
        msg = (f"Demande de paiement de {payload.amount:,.0f} FCFA via {method} enregistrée (Réf: {ref}). "
               f"Elle sera validée par l'établissement après réception des fonds.")

    elif payload.payment_type == "saas_subscription":
        if user.role != ROLE_DIRECTOR:
            raise HTTPException(status_code=403, detail="Seul le directeur peut régler l'abonnement.")
        plan = (payload.plan_name or "basic").lower()
        if plan not in SAAS_PLANS:
            raise HTTPException(status_code=400, detail="Forfait inconnu.")
        school = user.school
        school.last_payment_ref = ref
        if school.subscription_status != "Active":
            school.subscription_status = "Pending_Payment"
        audit.log(db, "subscription.payment_request", user, target_type="school", target_id=school.id,
                  details={"amount": payload.amount, "method": method, "plan": plan, "reference": ref})
        db.commit()

        if method == "Wave":
            checkout_url = f"https://pay.wave.com/m/M-{SAAS_MERCHANT_PHONE}-EDUCSN?amount={int(payload.amount)}"
        else:
            ussd_code = f"#144#39#{SAAS_MERCHANT_PHONE}*{int(payload.amount)}#"
        add_notification(SAAS_ADMIN_PHONE,
                         f"💳 PAIEMENT SAAS À VÉRIFIER : {payload.amount:,.0f} FCFA via {method} depuis le {phone} "
                         f"pour {school.name} (forfait {plan.upper()}, Réf: {ref}). Activez l'école après vérification.")
        msg = (f"Réglez {payload.amount:,.0f} FCFA au compte marchand EducSN ({SAAS_MERCHANT_PHONE}). "
               f"Votre abonnement sera activé dès vérification du paiement (Réf: {ref}).")
    else:
        raise HTTPException(status_code=400, detail="Type de paiement inconnu.")

    return MobileMoneyPaymentResponse(
        success=True,
        transaction_reference=ref,
        amount=payload.amount,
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
        dossier = get_dossier(db, student, create=True)
        apply_installment(dossier, tx.method, tx.reference)
        tx.status = TX_CONFIRMED
        note = (f"REÇU EDUCSN: Paiement de {tx.amount:,.0f} FCFA pour la scolarité de {student.first_name} "
                f"confirmé ({tx.method}). Réf: {tx.reference}.")
    else:
        tx.status = TX_REJECTED
        note = (f"EDUCSN: Le paiement {tx.reference} de {tx.amount:,.0f} FCFA n'a pas été reçu par l'établissement. "
                f"Merci de contacter le secrétariat.")
    audit.log(db, "payment.confirm" if payload.approved else "payment.reject", user,
              target_type="payment", target_id=tx.reference,
              details={"amount": tx.amount, "method": tx.method, "student_id": tx.student_id})
    db.commit()

    if student and student.parent and student.parent.phone:
        add_notification(student.parent.phone, note)
    return {"status": "success", "transaction_status": tx.status}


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
    if not payment or (payment.student and user.role == ROLE_PARENT
                       and not (payment.student.parent and payment.student.parent.user_id == user.id)):
        raise HTTPException(status_code=404, detail="Transaction introuvable.")
    return {
        "reference": payment.reference,
        "amount": payment.amount,
        "method": payment.method,
        "status": payment.status,
        "date": payment.date,
    }
