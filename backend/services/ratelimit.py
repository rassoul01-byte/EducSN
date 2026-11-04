"""
Brute-force protection stored in the database (shared by every serverless
instance, unlike an in-memory counter).

Failed attempts are recorded per key (identifier and IP address). Once a key
reaches its limit within the window, further attempts get HTTP 429 until the
oldest failure leaves the window. A successful login clears the identifier key.
"""
import datetime
from typing import Iterable, Optional, Tuple

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from config import settings
import models_educsn as models
from services.accounts import normalize_phone

Limit = Tuple[str, int]  # (key, max failures in the window)


def client_ip(request: Optional[Request]) -> str:
    if request is None:
        return "unknown"
    if settings.behind_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def identifier_key(prefix: str, identifier: str) -> str:
    identifier = (identifier or "").strip().lower()
    if "@" not in identifier:
        identifier = normalize_phone(identifier) or identifier
    return f"{prefix}:id:{identifier}"


def ip_key(prefix: str, request: Optional[Request]) -> str:
    return f"{prefix}:ip:{client_ip(request)}"


def _window_start(minutes: int) -> datetime.datetime:
    return models.utcnow_naive() - datetime.timedelta(minutes=minutes)


def check(db: Session, limits: Iterable[Limit], window_minutes: Optional[int] = None) -> None:
    """Raises 429 if any key already reached its limit within the window."""
    minutes = window_minutes or settings.rate_limit_window_minutes
    since = _window_start(minutes)
    for key, max_failures in limits:
        rows = db.query(models.LoginAttempt.created_at).filter(
            models.LoginAttempt.key == key, models.LoginAttempt.created_at >= since
        ).order_by(models.LoginAttempt.created_at.asc()).all()
        if len(rows) >= max_failures:
            retry_after = int((rows[0][0] + datetime.timedelta(minutes=minutes) - models.utcnow_naive()).total_seconds()) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Trop de tentatives. Réessayez dans quelques minutes.",
                headers={"Retry-After": str(max(retry_after, 1))},
            )


def record(db: Session, keys: Iterable[str]) -> None:
    """Records one attempt per key and prunes old rows. Caller commits."""
    for key in keys:
        db.add(models.LoginAttempt(key=key))
    cutoff = models.utcnow_naive() - datetime.timedelta(days=1)
    db.query(models.LoginAttempt).filter(models.LoginAttempt.created_at < cutoff).delete(synchronize_session=False)


def clear(db: Session, key: str) -> None:
    db.query(models.LoginAttempt).filter(models.LoginAttempt.key == key).delete(synchronize_session=False)
