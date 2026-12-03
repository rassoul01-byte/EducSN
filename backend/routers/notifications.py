"""Notification inboxes, SMS settings and follow-up, parent SMS consent, scheduled sending."""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from config import settings
from database import get_db, get_platform_db
import models_educsn as models
from deps import cron_authorized, get_current_user, require_roles, school_id_of, ROLE_SUPERADMIN, ROLE_DIRECTOR, ROLE_PARENT
from services import audit
from services.notifications import (
    SAAS_ADMIN_PHONE, SMS_KINDS, clear_inbox, inbox, phone_allowed_for, send_queued, sms_stats,
)

router = APIRouter(tags=["Notifications"])


class InboxRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=30)  # in the body: URLs end up in the hosting provider's logs


class SmsSettings(BaseModel):
    sms_enabled: bool


class SmsPreference(BaseModel):
    sms_opt_out: bool


# --------------------------------------------------------------------------- #
# Inboxes
# --------------------------------------------------------------------------- #
def _tenant_of(user: models.User):
    """Whose messages the caller may see: their school's, or the platform's for the super-admin."""
    return None if user.role == ROLE_SUPERADMIN else school_id_of(user)


@router.get("/api/notifications/me")
def get_my_notifications(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if user.role == ROLE_SUPERADMIN:
        return inbox(db, SAAS_ADMIN_PHONE, None)
    return inbox(db, user.phone, user.school_id) if user.phone else []


@router.post("/api/notifications/inbox")
def get_notifications(payload: InboxRequest, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not phone_allowed_for(db, user, payload.phone):
        raise HTTPException(status_code=403, detail="Accès refusé à cette boîte de notifications.")
    return inbox(db, payload.phone, _tenant_of(user))


@router.post("/api/notifications/clear")
def clear_notifications(payload: InboxRequest, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not phone_allowed_for(db, user, payload.phone):
        raise HTTPException(status_code=403, detail="Accès refusé à cette boîte de notifications.")
    clear_inbox(db, payload.phone, _tenant_of(user))
    db.commit()
    return {"status": "success", "message": "Notifications vidées"}


# --------------------------------------------------------------------------- #
# SMS: director settings and follow-up
# --------------------------------------------------------------------------- #
@router.get("/api/sms/overview")
def sms_overview(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    school_id = school_id_of(user)
    recent = db.query(models.Notification).filter(models.Notification.school_id == school_id,
                                                  models.Notification.sms_status != "none") \
        .order_by(models.Notification.id.desc()).limit(50).all()
    return {
        "provider": settings.sms_provider.lower(),
        "provider_configured": settings.sms_provider.lower() != "none",
        "sms_enabled": bool(user.school.sms_enabled),
        "sms_kinds": sorted(SMS_KINDS),
        "stats_30_days": sms_stats(db, school_id),
        "recent": [{
            "id": n.id, "date": n.created_at.strftime("%d/%m/%Y %H:%M"), "phone": n.phone, "kind": n.kind,
            "text": n.text, "status": n.sms_status, "attempts": n.sms_attempts, "error": n.sms_error,
        } for n in recent],
    }


@router.post("/api/sms/settings")
def update_sms_settings(payload: SmsSettings, db: Session = Depends(get_db),
                        user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    user.school.sms_enabled = payload.sms_enabled
    audit.log(db, "sms.settings", user, target_type="school", target_id=user.school_id, details=payload.model_dump())
    db.commit()
    return {"status": "success", "sms_enabled": payload.sms_enabled}


@router.post("/api/sms/dispatch")
def dispatch_sms(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    """Sends the school's queued SMS now (in batches of 50)."""
    return send_queued(db, school_id_of(user), limit=50)


@router.post("/api/sms/{notification_id}/retry")
def retry_sms(notification_id: int, db: Session = Depends(get_db),
              user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    n = db.get(models.Notification, notification_id)
    if not n or n.school_id != school_id_of(user) or n.sms_status != "failed":
        raise HTTPException(status_code=404, detail="SMS introuvable ou pas en échec.")
    n.sms_status, n.sms_attempts, n.sms_error = "queued", 0, None
    db.commit()
    return send_queued(db, school_id_of(user), limit=1)


@router.get("/api/cron/send-sms")
def send_sms_cron(authorization: Optional[str] = Header(None), db: Session = Depends(get_platform_db)):
    """Vercel Cron (Authorization: Bearer CRON_SECRET): sends every school's remaining SMS."""
    if not cron_authorized(authorization):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return send_queued(db, None, limit=200)


# --------------------------------------------------------------------------- #
# Parent consent
# --------------------------------------------------------------------------- #
def _parent_records(db: Session, user: models.User):
    return db.query(models.Parent).filter(models.Parent.user_id == user.id).all()


@router.get("/api/me/sms-preference")
def get_sms_preference(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_PARENT))):
    parents = _parent_records(db, user)
    return {"sms_opt_out": any(p.sms_opt_out for p in parents)}


@router.post("/api/me/sms-preference")
def set_sms_preference(payload: SmsPreference, db: Session = Depends(get_db),
                       user: models.User = Depends(require_roles(ROLE_PARENT))):
    for p in _parent_records(db, user):
        p.sms_opt_out = payload.sms_opt_out
    audit.log(db, "sms.consent", user, details=payload.model_dump())
    db.commit()
    return {"status": "success", "sms_opt_out": payload.sms_opt_out}
