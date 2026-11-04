"""Audit trail consultation: a director sees their school, the super-admin sees everything."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, school_id_of, ROLE_DIRECTOR, ROLE_SUPERADMIN

router = APIRouter(tags=["Journal d'audit"])


@router.get("/api/audit")
def list_audit_entries(
    action: Optional[str] = Query(default=None, max_length=60),
    school_id: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_SUPERADMIN)),
):
    q = db.query(models.AuditLog, models.User.full_name).outerjoin(
        models.User, models.AuditLog.user_id == models.User.id
    )
    if user.role == ROLE_DIRECTOR:
        q = q.filter(models.AuditLog.school_id == school_id_of(user))  # never another school's entries
    elif school_id:
        q = q.filter(models.AuditLog.school_id == school_id)
    if action:
        q = q.filter(models.AuditLog.action.like(f"{action}%"))

    rows = q.order_by(models.AuditLog.created_at.desc(), models.AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": entry.id,
            "created_at": entry.created_at.isoformat() + "Z",
            "action": entry.action,
            "user_name": name,
            "user_role": entry.user_role,
            "target_type": entry.target_type,
            "target_id": entry.target_id,
            "details": json.loads(entry.details) if entry.details else None,
            "ip": entry.ip,
        }
        for entry, name in rows
    ]
