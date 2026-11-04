import urllib.parse
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from deps import require_roles, get_accessible_student, ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER
import models_educsn as models

router = APIRouter(prefix="/api/v1/whatsapp", tags=["WhatsApp School Notifications"])

STAFF = (ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER)
PARENT_PORTAL_URL = "https://educsn.sn/parent"


class WhatsAppNotificationRequest(BaseModel):
    student_id: int
    notification_type: str = "absence"  # 'absence', 'payment_reminder', 'bulletin', 'custom'
    message: Optional[str] = Field(default=None, max_length=1000)


class WhatsAppNotificationResponse(BaseModel):
    success: bool
    recipient_phone: str
    whatsapp_url: str
    formatted_message: str
    status: str = "LINK_READY"  # a wa.me link is generated; delivery is not tracked
    message_info: str


def format_senegal_phone(phone: str) -> str:
    """Formats Senegalese phone number to international 221XXXXXXXXX format."""
    clean = phone.replace(" ", "").replace("+", "").replace("-", "")
    if not clean.startswith("221") and len(clean) == 9:
        clean = "221" + clean
    return clean


def _student_context(student: models.Student):
    if not student.parent or not student.parent.phone:
        raise HTTPException(status_code=404, detail="Numéro WhatsApp du parent non trouvé.")
    return (
        format_senegal_phone(student.parent.phone),
        f"{student.first_name} {student.last_name}",
        student.school_class.name if student.school_class else "sa classe",
        student.school.name if student.school else "Établissement EducSN",
    )


@router.post("/send-notification", response_model=WhatsAppNotificationResponse)
def send_whatsapp_notification(
    payload: WhatsAppNotificationRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF)),
):
    """
    Builds a WhatsApp message (wa.me link) for the parent of a student of the
    caller's school. The recipient number always comes from the database.
    """
    student = get_accessible_student(db, payload.student_id, user)
    clean_phone, student_name, class_name, school_name = _student_context(student)
    header = f"🏫 *{school_name.upper()}*\n----------------------------------------\n👋 Bonjour,\n\n"

    if payload.notification_type == "absence":
        text = header + (
            f"⚠️ *NOTIFICATION D'ABSENCE*\n"
            f"Nous vous informons que votre enfant *{student_name}* (Classe : {class_name}) a été marqué(e) *ABSENT(E)* aujourd'hui.\n\n"
            f"Merci de contacter la direction de l'école ou de justifier l'absence depuis votre Espace Parent.\n\n"
            f"📲 Accéder au Portail Parent : {PARENT_PORTAL_URL}"
        )
    elif payload.notification_type == "payment_reminder":
        text = header + (
            f"💳 *RAPPEL DE SCOLARITÉ*\n"
            f"Ceci est un rappel concernant les frais de scolarité de *{student_name}* (Classe : {class_name}).\n\n"
            f"Vous pouvez régler par *Wave* ou *Orange Money* depuis votre Espace Parent.\n\n"
            f"🔗 Règlement en ligne : {PARENT_PORTAL_URL}"
        )
    elif payload.notification_type == "bulletin":
        text = header + (
            f"📜 *BULLETIN DE NOTES DISPONIBLE*\n"
            f"Le bulletin trimestriel de *{student_name}* (Classe : {class_name}) est disponible sur le portail.\n\n"
            f"📲 Télécharger le Bulletin : {PARENT_PORTAL_URL}"
        )
    else:
        custom_msg = payload.message or "Information importante de la direction de l'école."
        text = header + (
            f"💬 *MESSAGE DE L'ÉCOLE*\n"
            f"Élève : *{student_name}* ({class_name})\n\n"
            f"{custom_msg}\n\n"
            f"-- Direction {school_name}"
        )

    whatsapp_url = f"https://wa.me/{clean_phone}?text={urllib.parse.quote(text)}"
    return WhatsAppNotificationResponse(
        success=True,
        recipient_phone=f"+{clean_phone}",
        whatsapp_url=whatsapp_url,
        formatted_message=text,
        message_info=f"Lien WhatsApp prêt pour le +{clean_phone} (l'envoi se fait depuis WhatsApp).",
    )


@router.get("/link/{student_id}")
def get_whatsapp_student_link(
    student_id: int,
    notification_type: str = "absence",
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF)),
):
    """Returns a direct 1-click WhatsApp web link for a student's parent."""
    student = get_accessible_student(db, student_id, user)
    clean_phone, student_name, class_name, school_name = _student_context(student)
    text = (
        f"🏫 *{school_name.upper()}*\n\n"
        f"👋 Bonjour {student.parent.name},\n"
        f"Suivi scolaire de votre enfant *{student_name}* ({class_name}).\n"
        f"📲 Consultez le portail parent : {PARENT_PORTAL_URL}"
    )
    return {
        "student_id": student.id,
        "parent_name": student.parent.name,
        "parent_phone": student.parent.phone,
        "whatsapp_url": f"https://wa.me/{clean_phone}?text={urllib.parse.quote(text)}",
    }
