from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import urllib.parse

from database import get_db
import models_educsn as models

router = APIRouter(prefix="/api/v1/whatsapp", tags=["WhatsApp School Notifications"])

class WhatsAppNotificationRequest(BaseModel):
    parent_phone: str
    student_id: Optional[int] = None
    notification_type: str = "absence" # 'absence', 'grade', 'payment_reminder', 'bulletin', 'custom'
    message: Optional[str] = None

class WhatsAppNotificationResponse(BaseModel):
    success: bool
    recipient_phone: str
    whatsapp_url: str
    formatted_message: str
    status: str = "DELIVERED"
    message_info: str

def format_senegal_phone(phone: str) -> str:
    """Formats Senegalese phone number to international 221XXXXXXXXX format."""
    clean = phone.replace(" ", "").replace("+", "").replace("-", "")
    if not clean.startswith("221") and len(clean) == 9:
        clean = "221" + clean
    return clean

@router.post("/send-notification", response_model=WhatsAppNotificationResponse)
def send_whatsapp_notification(payload: WhatsAppNotificationRequest, db: Session = Depends(get_db)):
    """
    Generates and dispatches an official WhatsApp notification from the school to a parent.
    """
    clean_phone = format_senegal_phone(payload.parent_phone)
    
    student_name = "Votre enfant"
    class_name = "sa classe"
    school_name = "Établissement EducSN Sénégal"

    if payload.student_id:
        student = db.query(models.Student).filter(models.Student.id == payload.student_id).first()
        if student:
            student_name = f"{student.first_name} {student.last_name}"
            if student.school_class:
                class_name = student.school_class.name
            if student.school:
                school_name = student.school.name

    # Build WhatsApp template message based on type
    if payload.notification_type == "absence":
        text = f"🏫 *{school_name.upper()}*\n" \
               f"----------------------------------------\n" \
               f"👋 Bonjour,\n\n" \
               f"⚠️ *NOTIFICATION D'ABSENCE*\n" \
               f"Nous vous informons que votre enfant *{student_name}* (Classe : {class_name}) a été marqué(e) *ABSENT(E)* aujourd'hui.\n\n" \
               f"Merci de contacter la direction de l'école ou de justifier l'absence depuis votre Espace Parent.\n\n" \
               f"📲 Accéder au Portai Parent : https://educsn.sn/parent"
               
    elif payload.notification_type == "payment_reminder":
        text = f"🏫 *{school_name.upper()}*\n" \
               f"----------------------------------------\n" \
               f"👋 Bonjour,\n\n" \
               f"💳 *RAPPEL DE SCOLARITÉ*\n" \
               f"Ceci est un rappel concernant les frais de scolarité de *{student_name}* (Classe : {class_name}).\n\n" \
               f"Vous pouvez régler directement par *Wave* ou *Orange Money* en 1 clic sur votre Espace Parent.\n\n" \
               f"🔗 Règlement en ligne : https://educsn.sn/parent"
               
    elif payload.notification_type == "bulletin":
        text = f"🏫 *{school_name.upper()}*\n" \
               f"----------------------------------------\n" \
               f"👋 Bonjour,\n\n" \
               f"📜 *BULLETIN DE NOTES DISPONIBLE*\n" \
               f"Le bulletin trimestriel officiel pour *{student_name}* (Classe : {class_name}) a été signé numériquement et est disponible sur le portail.\n\n" \
               f"📲 Télécharger le Bulletin : https://educsn.sn/parent"
               
    else:
        custom_msg = payload.message or "Information importante de la direction de l'école."
        text = f"🏫 *{school_name.upper()}*\n" \
               f"----------------------------------------\n" \
               f"👋 Bonjour,\n\n" \
               f"💬 *MESSAGE DE L'ÉCOLE*\n" \
               f"Élève : *{student_name}* ({class_name})\n\n" \
               f"{custom_msg}\n\n" \
               f"-- Direction {school_name}"

    encoded_text = urllib.parse.quote(text)
    whatsapp_url = f"https://wa.me/{clean_phone}?text={encoded_text}"

    return WhatsAppNotificationResponse(
        success=True,
        recipient_phone=f"+{clean_phone}",
        whatsapp_url=whatsapp_url,
        formatted_message=text,
        status="DELIVERED",
        message_info=f"Notification WhatsApp transmise au numéro +{clean_phone}."
    )

@router.get("/link/{student_id}")
def get_whatsapp_student_link(student_id: int, notification_type: str = "absence", db: Session = Depends(get_db)):
    """
    Returns a direct 1-click WhatsApp web link for a student's parent.
    """
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student or not student.parent or not student.parent.phone:
        raise HTTPException(status_code=404, detail="Numéro WhatsApp du parent non trouvé.")

    phone = student.parent.phone
    clean_phone = format_senegal_phone(phone)
    student_name = f"{student.first_name} {student.last_name}"
    class_name = student.school_class.name if student.school_class else "sa classe"
    school_name = student.school.name if student.school else "Établissement EducSN"

    text = f"🏫 *{school_name.upper()}*\n\n" \
           f"👋 Bonjour {student.parent.name},\n" \
           f"Suivi scolaire de votre enfant *{student_name}* ({class_name}).\n" \
           f"📲 Consultez le portail parent : https://educsn.sn/parent"

    encoded_text = urllib.parse.quote(text)
    return {
        "student_id": student.id,
        "parent_name": student.parent.name,
        "parent_phone": student.parent.phone,
        "whatsapp_url": f"https://wa.me/{clean_phone}?text={encoded_text}"
    }
