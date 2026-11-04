"""
Simulated SMS inbox (in memory).

Limits: content is lost on restart and not shared between several workers.
Replace with a real SMS provider + a DB table before production.
"""
import datetime
import secrets

from sqlalchemy.orm import Session

from config import settings
import models_educsn as models

# Merchant / super-admin phone number (configurable instead of hard-coded).
SAAS_ADMIN_PHONE = settings.saas_admin_phone

MAX_PER_PHONE = 200

# Key: phone number, value: list of notifications (most recent first)
notifications_db: dict = {}


def add_notification(phone: str, text: str) -> None:
    if not phone:
        return
    inbox = notifications_db.setdefault(phone, [])
    inbox.insert(0, {
        "id": secrets.randbelow(10**9),
        "text": text,
        "date": datetime.datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "read": False,
    })
    del inbox[MAX_PER_PHONE:]


def phone_allowed_for(db: Session, user: models.User, phone: str) -> bool:
    """Who may read/clear the simulated SMS inbox of a phone number."""
    if user.role == "superadmin":
        return phone == SAAS_ADMIN_PHONE
    if user.phone and phone == user.phone:
        return True
    q = db.query(models.Parent).filter(models.Parent.phone == phone, models.Parent.school_id == user.school_id)
    if user.role == "parent":
        return q.filter(models.Parent.user_id == user.id).first() is not None
    if user.role in ("director", "accountant"):
        return q.first() is not None
    return False
