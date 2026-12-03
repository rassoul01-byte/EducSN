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
from services.notifications import add_notification, send_after_action
from services.payments import fcfa, TX_CONFIRMED, confirm_transaction, new_reference, student_account
from services.receipts import render_receipt
from services.gateway import GatewayError, gateway_unavailable
from services.online_payments import PaymentDeclarationError, create_tuition_request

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

    try:
        req = create_tuition_request(db, student, payload.amount, payload.method, user,
                                     payer_phone=payload.phone, operator_ref=payload.operator_ref)
    except GatewayError as e:
        db.rollback()
        raise gateway_unavailable(e) from e
    except PaymentDeclarationError as e:
        db.rollback()
        raise HTTPException(status_code=e.status, detail=str(e)) from e
    db.commit()
    return {"status": "pending", "message": req["message"], "reference": req["reference"], "checkout_url": req["checkout_url"]}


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
        add_notification(db, student.parent.phone,
                         f"REÇU EDUCSN {tx.receipt_number}: {fcfa(tx.amount)} reçus en espèces pour la scolarité "
                         f"de {student.first_name}.", kind="payment", school_id=student.school_id, student_id=student.id)
        db.commit()
        send_after_action(db, student.school_id)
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

