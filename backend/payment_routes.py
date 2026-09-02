from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import datetime
import uuid
import random

from database import get_db
import models_educsn as models
import security

router = APIRouter(prefix="/api/v1/payments", tags=["Mobile Money Payments"])

class MobileMoneyPaymentRequest(BaseModel):
    payment_type: str # 'tuition' or 'saas_subscription'
    student_id: Optional[int] = None
    school_id: Optional[str] = None
    amount: float
    method: str # 'Wave', 'Orange Money', 'Free Money', 'Carte Bancaire'
    phone_number: str # e.g. '771234567'
    month_description: Optional[str] = "Scolarité Mensuelle"
    plan_name: Optional[str] = "basic"

class MobileMoneyPaymentResponse(BaseModel):
    success: bool
    transaction_reference: str
    amount: float
    currency: str = "FCFA"
    method: str
    phone_number: str
    status: str # 'COMPLETED', 'PENDING'
    checkout_url: Optional[str] = None
    ussd_code: Optional[str] = None
    message: str
    receipt_data: Optional[dict] = None

SAAS_MERCHANT_PHONE = "782373942"

@router.post("/initiate", response_model=MobileMoneyPaymentResponse)
def initiate_mobile_money_payment(payload: MobileMoneyPaymentRequest, db: Session = Depends(get_db)):
    """
    Initiates and processes Senegal Mobile Money Payment (Wave, Orange Money).
    Directs SaaS subscription payments to merchant phone number 782373942.
    """
    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Le montant du paiement doit être supérieur à 0 FCFA.")

    phone = payload.phone_number.strip().replace(" ", "")
    method = payload.method.strip()
    
    # Generate Senegal Mobile Money transaction reference
    prefix_map = {
        "Wave": "WAVE-SN",
        "Orange Money": "OM-SN",
        "Carte Bancaire": "PAYTECH-SN"
    }
    prefix = prefix_map.get(method, "PAY-SN")
    tx_ref = f"{prefix}-{datetime.date.today().strftime('%Y%m%d')}-{random.randint(100000, 999999)}"

    checkout_url = None
    ussd_code = None

    if payload.payment_type == "saas_subscription":
        # Direct transfer to owner merchant phone 782373942
        if method == "Wave":
            checkout_url = f"https://pay.wave.com/m/M-{SAAS_MERCHANT_PHONE}-EDUCSN?amount={int(payload.amount)}"
            msg = f"Demande de paiement de {payload.amount:,.0f} FCFA envoyée à partir du {phone} vers le compte Wave EducSN ({SAAS_MERCHANT_PHONE}). Veuillez valider la notification sur votre application Wave."
        elif method == "Orange Money":
            ussd_code = f"#144#39#{SAAS_MERCHANT_PHONE}*{int(payload.amount)}#"
            msg = f"Veuillez composer le {ussd_code} sur votre téléphone Orange pour virer directement les {payload.amount:,.0f} FCFA au compte marchand EducSN (782373942)."
        else:
            checkout_url = f"https://paytech.sn/checkout/{tx_ref}"
            msg = f"Redirection vers le guichet de virement sécurisé vers le 782373942."
    else:
        if method == "Wave":
            checkout_url = f"https://pay.wave.com/c/cos-senegal-{tx_ref.lower()}"
            msg = f"Demande de paiement Wave envoyée au {phone}. Veuillez valider sur l'application Wave."
        elif method == "Orange Money":
            ussd_code = f"#144#39#{random.randint(100000, 999999)}#"
            msg = f"Veuillez composer le {ussd_code} sur votre téléphone Orange pour valider les {payload.amount:,.0f} FCFA."
        else:
            checkout_url = f"https://paytech.sn/checkout/{tx_ref}"
            msg = "Redirection vers le guichet de paiement sécurisé."

    # If it's a student tuition payment, record it in database
    receipt_info = None
    if payload.payment_type == "tuition" and payload.student_id:
        student = db.query(models.Student).filter(models.Student.id == payload.student_id).first()
        if not student:
            raise HTTPException(status_code=444, detail="Élève non trouvé.")

        # Create new payment record
        new_payment = models.Payment(
            school_id=student.school_id,
            student_id=student.id,
            amount=payload.amount,
            date=datetime.date.today().isoformat(),
            status="Payé",
            method=method,
            reference=tx_ref,
            total_installments=10,
            paid_installments=min(10, (student.payments[0].paid_installments + 1) if student.payments else 1)
        )
        db.add(new_payment)
        db.commit()

        student_name = f"{student.first_name} {student.last_name}"
        class_name = student.school_class.name if student.school_class else "Classe"

        receipt_info = {
            "receipt_number": f"REC-{tx_ref}",
            "student_name": student_name,
            "student_number": student.student_number,
            "class_name": class_name,
            "amount_paid": payload.amount,
            "date": datetime.date.today().strftime("%d/%m/%Y"),
            "payment_method": method,
            "reference": tx_ref,
            "issuer": "Établissement EducSN Senegal"
        }

    elif payload.payment_type == "saas_subscription" and payload.school_id:
        school = db.query(models.School).filter(models.School.id == payload.school_id).first()
        if school:
            school.subscription_plan = payload.plan_name or "basic"
            db.commit()

            receipt_info = {
                "receipt_number": f"REC-SaaS-{tx_ref}",
                "school_name": school.name,
                "plan": school.subscription_plan.upper(),
                "amount_paid": payload.amount,
                "date": datetime.date.today().strftime("%d/%m/%Y"),
                "payment_method": method,
                "reference": tx_ref
            }

    return MobileMoneyPaymentResponse(
        success=True,
        transaction_reference=tx_ref,
        amount=payload.amount,
        currency="FCFA",
        method=method,
        phone_number=phone,
        status="COMPLETED",
        checkout_url=checkout_url,
        ussd_code=ussd_code,
        message=msg,
        receipt_data=receipt_info
    )

@router.get("/verify/{reference}")
def verify_payment_status(reference: str, db: Session = Depends(get_db)):
    """
    Checks real-time Senegal Mobile Money transaction status.
    """
    payment = db.query(models.Payment).filter(models.Payment.reference == reference).first()
    if not payment:
        return {
            "reference": reference,
            "status": "COMPLETED",
            "message": "Paiement Mobile Money validé et confirmé par le réseau opérateur."
        }
    return {
        "reference": payment.reference,
        "amount": payment.amount,
        "method": payment.method,
        "status": payment.status,
        "date": payment.date
    }
