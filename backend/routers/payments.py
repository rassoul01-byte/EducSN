"""Tuition payments handled by the school: Mobile Money requests, cash, student account, receipts."""
import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import (
    require_roles, get_accessible_student, can_access_student,
    ROLE_ACCOUNTANT, ROLE_DIRECTOR, ROLE_PARENT, ALL_SCHOOL_ROLES,
)
from schemas.school import PaymentRequest, CashPaymentRequest
from services import audit
from services.notifications import add_notification
from services.payments import fcfa, TX_CONFIRMED, TX_PENDING, confirm_transaction, new_reference, student_account
from services.receipts import render_receipt

router = APIRouter(tags=["Scolarité"])


@router.post("/api/payments/{student_id}/pay")
def pay_fees(
    student_id: int,
    payload: PaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT, ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    """
    Records a Mobile Money payment REQUEST. Nothing is counted as paid here: the
    transaction stays 'En attente' until the school (or, later, a signed operator
    webhook) confirms it via POST /api/v1/payments/{reference}/confirm.
    """
    student = get_accessible_student(db, student_id, user)
    if payload.method not in ("Wave", "Orange Money"):
        raise HTTPException(status_code=400, detail="Moyen de paiement non supporté.")

    ref = new_reference(payload.method)
    db.add(models.Payment(
        school_id=student.school_id, student_id=student.id, amount=round(payload.amount),
        date=datetime.date.today().isoformat(), status=TX_PENDING, method=payload.method,
        reference=ref, recorded_by=user.id,
    ))
    audit.log(db, "payment.request", user, target_type="student", target_id=student.id,
              details={"amount": payload.amount, "method": payload.method, "reference": ref})
    db.commit()
    return {
        "status": "pending",
        "message": f"Demande de paiement de {fcfa(payload.amount)} via {payload.method} enregistrée. "
                   f"Elle sera validée par l'établissement après réception des fonds.",
        "reference": ref,
    }


@router.post("/api/payments/cash")
def pay_cash(
    payload: CashPaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_ACCOUNTANT, ROLE_DIRECTOR)),
):
    """Cash received at the school counter: the real amount is recorded and a receipt is issued."""
    student = get_accessible_student(db, payload.student_id, user)
    tx = models.Payment(
        school_id=student.school_id, student_id=student.id, amount=round(payload.amount),
        date=datetime.date.today().isoformat(), method="Cash", reference=new_reference("Cash"),
        note=payload.note, recorded_by=user.id,
    )
    db.add(tx)
    confirm_transaction(db, tx, user)
    audit.log(db, "payment.cash", user, target_type="student", target_id=student.id,
              details={"amount": tx.amount, "reference": tx.reference, "receipt": tx.receipt_number})
    db.commit()

    if student.parent and student.parent.phone:
        add_notification(student.parent.phone,
                         f"REÇU EDUCSN {tx.receipt_number}: {fcfa(tx.amount)} reçus en espèces pour la scolarité "
                         f"de {student.first_name}.")
    return {
        "status": "success",
        "message": f"Paiement en espèces de {fcfa(tx.amount)} enregistré. Reçu {tx.receipt_number}.",
        "reference": tx.reference,
        "receipt_number": tx.receipt_number,
        "payment_id": tx.id,
    }


@router.get("/api/students/{student_id}/account")
def get_student_account(
    student_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    """Schedule (échéancier), payments, balance and arrears of a student."""
    student = get_accessible_student(db, student_id, user)
    return student_account(db, student)


@router.get("/api/payments/{payment_id}/receipt.pdf")
def get_receipt_pdf(
    payment_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    tx = db.get(models.Payment, payment_id)
    student = db.get(models.Student, tx.student_id) if tx else None
    if not tx or not student or tx.status != TX_CONFIRMED or not can_access_student(user, student):
        raise HTTPException(status_code=404, detail="Reçu introuvable.")
    recorder = db.get(models.User, tx.recorded_by) if tx.recorded_by else None
    pdf = render_receipt(student, tx, student_account(db, student), recorder)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="recu_{tx.receipt_number}.pdf"'})

