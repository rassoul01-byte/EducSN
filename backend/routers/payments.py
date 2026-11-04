"""Tuition payments handled by the school (Mobile Money request, instalments, cash)."""
import datetime


from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, get_accessible_student, ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_PARENT
from schemas.school import PaymentRequest, ConfigureInstallmentsRequest, CashPaymentRequest
from services import audit
from services.notifications import add_notification
from services.payments import get_dossier, apply_installment, new_reference

router = APIRouter(tags=["Scolarité"])


@router.post("/api/payments/{student_id}/pay")
def pay_fees(
    student_id: int,
    payload: PaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT, ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    """
    Records a Mobile Money payment REQUEST. Nothing is marked as paid here: the
    transaction stays 'En attente' until the school (or, later, a signed operator
    webhook) confirms it via POST /api/v1/payments/{reference}/confirm.
    """
    student = get_accessible_student(db, student_id, user)
    if payload.method not in ("Wave", "Orange Money"):
        raise HTTPException(status_code=400, detail="Moyen de paiement non supporté.")

    ref = new_reference(payload.method)
    db.add(models.Payment(
        school_id=student.school_id,
        student_id=student.id,
        amount=payload.amount,
        date=datetime.date.today().isoformat(),
        status="En attente",
        method=payload.method,
        reference=ref,
    ))
    audit.log(db, "payment.request", user, target_type="student", target_id=student.id,
              details={"amount": payload.amount, "method": payload.method, "reference": ref})
    db.commit()

    return {
        "status": "pending",
        "message": f"Demande de paiement de {payload.amount:,.0f} FCFA via {payload.method} enregistrée. "
                   f"Elle sera validée par l'établissement après réception des fonds.",
        "reference": ref,
    }


@router.post("/api/payments/{student_id}/configure-installments")
def configure_installments(
    student_id: int,
    payload: ConfigureInstallmentsRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    student = get_accessible_student(db, student_id, user)
    dossier = get_dossier(db, student, create=True)
    dossier.total_installments = payload.total_installments
    dossier.paid_installments = 0
    dossier.status = "Impayé"
    dossier.date = None
    dossier.reference = None
    dossier.method = None
    audit.log(db, "payment.configure_installments", user, target_type="student", target_id=student.id,
              details={"total_installments": payload.total_installments})
    db.commit()
    return {"status": "success", "message": f"Scolarité configurée en {payload.total_installments} tranches."}


@router.post("/api/payments/cash")
def pay_cash(
    payload: CashPaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_ACCOUNTANT, ROLE_DIRECTOR)),
):
    """Cash received in person at the school counter: recorded immediately by staff."""
    student = get_accessible_student(db, payload.student_id, user)
    dossier = get_dossier(db, student, create=True)
    ref = new_reference("Cash")
    apply_installment(dossier, "Cash", ref)
    audit.log(db, "payment.cash", user, target_type="student", target_id=student.id,
              details={"amount": payload.amount, "reference": ref})
    db.commit()

    if student.parent and student.parent.phone:
        add_notification(student.parent.phone,
                         f"REÇU CASH EDUCSN: Paiement de {payload.amount:,.0f} FCFA pour la scolarité de "
                         f"{student.first_name} enregistré au secrétariat. Réf: {ref}.")
    return {"status": "success", "message": f"Paiement Cash de {payload.amount:,.0f} FCFA enregistré avec succès.", "reference": ref}
