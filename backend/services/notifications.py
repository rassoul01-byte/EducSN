"""
Notifications: in-app inbox + SMS outbox, stored in the database (table notifications).

add_notification() records the message (caller commits). Whether it is also sent by
SMS depends on:
  * an SMS provider being configured (SMS_PROVIDER),
  * the school having enabled SMS (they cost Orange credit),
  * the kind of message (important ones only, see SMS_KINDS),
  * the parent's consent (sms_opt_out).
send_queued() delivers queued SMS (right after an action for a small batch, the rest
via the "Envoyer les SMS en attente" button or the scheduled job), with retries.
"""
import datetime
from typing import Optional

from sqlalchemy.orm import Session

from config import settings
import models_educsn as models
from services.accounts import normalize_phone
from services.sms import SmsError, get_sms_provider

# Merchant / super-admin phone number (configurable instead of hard-coded).
SAAS_ADMIN_PHONE = settings.saas_admin_phone

SMS_KINDS = {"absence", "payment", "bulletin", "alert"}  # grades/info stay in the in-app inbox
MAX_SMS_ATTEMPTS = 3
INBOX_LIMIT = 200


def _key(phone: str) -> str:
    return normalize_phone(phone) or (phone or "").strip()


def _sms_status(db: Session, phone: str, kind: str, school_id: Optional[str]) -> str:
    if kind not in SMS_KINDS or not school_id or settings.sms_provider.lower() == "none":
        return "none"
    school = db.get(models.School, school_id)
    if not school or not school.sms_enabled:
        return "none"
    parent = db.query(models.Parent).filter(models.Parent.school_id == school_id, models.Parent.phone == phone).first()
    if parent and parent.sms_opt_out:
        return "opted_out"
    return "queued"


def add_notification(db: Session, phone: str, text: str, *, kind: str = "info",
                     school_id: Optional[str] = None, student_id: Optional[int] = None) -> Optional[models.Notification]:
    """Records a message for a phone number (inbox + possibly SMS). The caller commits."""
    if not phone:
        return None
    phone = _key(phone)
    n = models.Notification(phone=phone, text=text, kind=kind, school_id=school_id, student_id=student_id,
                            sms_status=_sms_status(db, phone, kind, school_id))
    db.add(n)
    return n


def _tenant(school_id: Optional[str]):
    """Messages of ONE tenant: a school's own, or the platform's (school_id NULL) for the super-admin.
    The same phone number can receive messages from several schools: none may read another's."""
    return models.Notification.school_id == school_id if school_id else models.Notification.school_id.is_(None)


def inbox(db: Session, phone: str, school_id: Optional[str]) -> list:
    rows = db.query(models.Notification).filter(models.Notification.phone == _key(phone), _tenant(school_id),
                                                models.Notification.cleared_at.is_(None)) \
        .order_by(models.Notification.id.desc()).limit(INBOX_LIMIT).all()
    return [{
        "id": n.id,
        "text": n.text,
        "date": n.created_at.strftime("%d/%m/%Y à %H:%M"),
        "read": n.read_at is not None,
        "kind": n.kind,
        "sms_status": n.sms_status,
    } for n in rows]


def clear_inbox(db: Session, phone: str, school_id: Optional[str]) -> None:
    db.query(models.Notification).filter(models.Notification.phone == _key(phone), _tenant(school_id),
                                         models.Notification.cleared_at.is_(None)) \
        .update({"cleared_at": models.utcnow_naive()}, synchronize_session=False)


def send_queued(db: Session, school_id: Optional[str] = None, limit: Optional[int] = None) -> dict:
    """Sends queued SMS (oldest first). Commits after each message so that none is sent twice."""
    result = {"sent": 0, "failed": 0, "remaining": 0}
    try:
        provider = get_sms_provider()
    except SmsError:
        provider = None
    q = db.query(models.Notification).filter(models.Notification.sms_status == "queued")
    if school_id:
        q = q.filter(models.Notification.school_id == school_id)
    if provider is None:
        result["remaining"] = q.count()
        return result
    for n in q.order_by(models.Notification.id.asc()).limit(limit or settings.sms_batch_size).all():
        n.sms_attempts = (n.sms_attempts or 0) + 1
        try:
            n.sms_provider_id = provider.send(n.phone, n.text)[:255]
            n.sms_status = "sent"
            n.sms_sent_at = models.utcnow_naive()
            n.sms_error = None
            result["sent"] += 1
        except SmsError as e:
            n.sms_error = str(e)[:255]
            if n.sms_attempts >= MAX_SMS_ATTEMPTS:
                n.sms_status = "failed"
            result["failed"] += 1
        db.commit()
    result["remaining"] = q.count()
    return result


def send_after_action(db: Session, school_id: Optional[str]) -> None:
    """Best effort right after an action: a provider problem must never break the action itself."""
    if not school_id or settings.sms_provider.lower() == "none":
        return
    try:
        send_queued(db, school_id)
    except Exception:  # noqa: BLE001 - the SMS stays queued and will be retried
        db.rollback()


def sms_stats(db: Session, school_id: str, since_days: int = 30) -> dict:
    since = models.utcnow_naive() - datetime.timedelta(days=since_days)
    rows = db.query(models.Notification.sms_status).filter(models.Notification.school_id == school_id,
                                                           models.Notification.created_at >= since).all()
    stats = {"queued": 0, "sent": 0, "failed": 0, "opted_out": 0, "none": 0}
    for (status,) in rows:
        stats[status] = stats.get(status, 0) + 1
    return stats


def phone_allowed_for(db: Session, user: models.User, phone: str) -> bool:
    """Who may read/clear the inbox of a phone number."""
    phone = _key(phone)
    if user.role == "superadmin":
        return phone == _key(SAAS_ADMIN_PHONE)
    if user.phone and phone == _key(user.phone):
        return True
    q = db.query(models.Parent).filter(models.Parent.phone == phone, models.Parent.school_id == user.school_id)
    if user.role == "parent":
        return q.filter(models.Parent.user_id == user.id).first() is not None
    if user.role in ("director", "accountant"):
        return q.first() is not None
    return False
