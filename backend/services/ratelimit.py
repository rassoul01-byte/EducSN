"""
Brute-force protection stored in the database (shared by every serverless
instance, unlike an in-memory counter).

Failed attempts are recorded per key: account + address (tight limit), account alone (looser
limit, against guesses spread over many addresses) and address alone. Once a key reaches its
limit within the window, further attempts get HTTP 429 until the oldest failure leaves the
window. A successful login clears the account keys.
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


def identifier_ip_key(prefix: str, identifier: str, request: Optional[Request]) -> str:
    """One account tried from one address: the tight limit. A stranger who types someone's email
    wrong on purpose only locks themselves out, not the owner of the account."""
    return f"{identifier_key(prefix, identifier)}|ip:{client_ip(request)}"


def ip_key(prefix: str, request: Optional[Request]) -> str:
    return f"{prefix}:ip:{client_ip(request)}"


def _window_start(minutes: int) -> datetime.datetime:
    return models.utcnow_naive() - datetime.timedelta(minutes=minutes)


def check(db: Session, limits: Iterable[Limit], window_minutes: Optional[int] = None,
          including_current: bool = False) -> None:
    """Raises 429 if any key already reached its limit within the window.
    including_current: the attempt being made is already recorded (see reserve())."""
    minutes = window_minutes or settings.rate_limit_window_minutes
    since = _window_start(minutes)
    for key, max_failures in limits:
        rows = db.query(models.LoginAttempt.created_at).filter(
            models.LoginAttempt.key == key, models.LoginAttempt.created_at >= since
        ).order_by(models.LoginAttempt.created_at.asc()).all()
        if len(rows) > max_failures if including_current else len(rows) >= max_failures:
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


def reserve(db: Session, limits: Iterable[Limit], window_minutes: Optional[int] = None) -> list:
    """Counts this attempt before the password or code is checked, then enforces the limits.

    Checking first and recording only failures leaves a window: many requests sent at the same
    moment all pass the check before any failure is recorded. Here each request is recorded and
    committed first, so simultaneous requests see each other. Returns the rows (see forget()).
    Commits."""
    limits = list(limits)
    check(db, limits, window_minutes)          # already blocked: nothing more is recorded
    rows = [models.LoginAttempt(key=key) for key, _ in limits]
    db.add_all(rows)
    db.flush()
    ids = [row.id for row in rows]
    db.commit()
    check(db, limits, window_minutes, including_current=True)
    return ids


def forget(db: Session, ids: list) -> None:
    """The attempt succeeded: it is not a failure. Caller commits."""
    db.query(models.LoginAttempt).filter(models.LoginAttempt.id.in_(ids)).delete(synchronize_session=False)


def clear(db: Session, key: str) -> None:
    db.query(models.LoginAttempt).filter(models.LoginAttempt.key == key).delete(synchronize_session=False)
