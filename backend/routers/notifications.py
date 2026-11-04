"""Simulated SMS inboxes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import get_current_user, ROLE_SUPERADMIN
from services.notifications import notifications_db, phone_allowed_for, SAAS_ADMIN_PHONE

router = APIRouter(tags=["Notifications"])


@router.get("/api/notifications/me")
def get_my_notifications(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if user.role == ROLE_SUPERADMIN:
        return notifications_db.get(SAAS_ADMIN_PHONE, [])
    return notifications_db.get(user.phone, []) if user.phone else []


@router.get("/api/notifications/{phone}")
def get_notifications(phone: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not phone_allowed_for(db, user, phone):
        raise HTTPException(status_code=403, detail="Accès refusé à cette boîte de notifications.")
    return notifications_db.get(phone, [])


@router.post("/api/notifications/{phone}/clear")
def clear_notifications(phone: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not phone_allowed_for(db, user, phone):
        raise HTTPException(status_code=403, detail="Accès refusé à cette boîte de notifications.")
    notifications_db[phone] = []
    return {"status": "success", "message": "Notifications vidées"}
