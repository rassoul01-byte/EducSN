"""
Audit trail of sensitive actions (who did what, when, from where).

`log()` only adds the entry to the session: it is committed together with the
action itself, so an action and its audit entry succeed or fail together.
"""
import json
from typing import Any, Optional

from fastapi import Request
from sqlalchemy.orm import Session

import models_educsn as models
from services.ratelimit import client_ip


def log(
    db: Session,
    action: str,
    user: Optional[models.User] = None,
    *,
    school_id: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Any = None,
    details: Optional[dict] = None,
    request: Optional[Request] = None,
) -> None:
    db.add(models.AuditLog(
        school_id=school_id if school_id is not None else (user.school_id if user else None),
        user_id=user.id if user else None,
        user_role=user.role if user else None,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        details=json.dumps(details, ensure_ascii=False, default=str) if details else None,
        ip=client_ip(request) if request is not None else None,
    ))
