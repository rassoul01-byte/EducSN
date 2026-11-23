"""
Server-side sessions: each login opens one, every token names it, and it can be ended.

  * Every access and refresh token carries the session id (sid): a revoked session stops
    working at once, on every device that holds its tokens (logout, stolen phone).
  * Refresh tokens rotate: each use returns a new one and retires the old. Presenting a retired
    refresh token means two parties hold the session, so it is ended for both (theft detected).
    The token retired just before is still accepted for a few seconds: two tabs refreshing at
    the same moment must not log the user out.
  * Bumping User.token_version still ends every session of the user at once (password change,
    reset, deactivation).
"""
import datetime
import secrets
import uuid
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from config import settings
import models_educsn as models

ROTATION_GRACE_SECONDS = 30


def _now() -> datetime.datetime:
    return models.utcnow_naive()


def open_session(db: Session, user: models.User) -> Tuple[models.UserSession, str]:
    """A new session for this login; returns it and the id of its first refresh token. Caller commits."""
    jti = secrets.token_urlsafe(24)
    session = models.UserSession(
        id=str(uuid.uuid4()), user_id=user.id, jti=jti, created_at=_now(), last_used_at=_now(),
        expires_at=_now() + datetime.timedelta(days=settings.refresh_token_days),
    )
    db.add(session)
    return session, jti


def is_active(db: Session, sid: Optional[str], user_id: str) -> bool:
    if not sid:
        return False
    session = db.get(models.UserSession, sid)
    return bool(session and session.user_id == user_id and session.revoked_at is None and session.expires_at > _now())


def rotate(db: Session, sid: Optional[str], jti: Optional[str], user_id: str) -> Optional[str]:
    """Exchanges a refresh token id for a new one, or None (and the session ended if it was stolen).
    Caller commits."""
    session = db.get(models.UserSession, sid) if sid else None
    if not session or session.user_id != user_id or session.revoked_at is not None or session.expires_at <= _now():
        return None
    if jti == session.jti:
        session.previous_jti, session.jti = session.jti, secrets.token_urlsafe(24)
        session.rotated_at = session.last_used_at = _now()
        return session.jti
    recent = session.rotated_at and (_now() - session.rotated_at).total_seconds() <= ROTATION_GRACE_SECONDS
    if jti and jti == session.previous_jti and recent:
        return session.jti  # the other tab's concurrent refresh: same current token for both
    session.revoked_at = _now()  # a retired token came back: someone else has it
    return None


def revoke(db: Session, sid: Optional[str]) -> None:
    session = db.get(models.UserSession, sid) if sid else None
    if session and session.revoked_at is None:
        session.revoked_at = _now()


def revoke_all(db: Session, user_id: str) -> None:
    db.query(models.UserSession).filter(models.UserSession.user_id == user_id,
                                        models.UserSession.revoked_at.is_(None)) \
        .update({"revoked_at": _now()}, synchronize_session=False)


def purge(db: Session, older_than_days: int = 30) -> int:
    """Removes sessions ended or expired for a while. Caller commits."""
    cutoff = _now() - datetime.timedelta(days=older_than_days)
    return db.query(models.UserSession).filter(
        (models.UserSession.expires_at < cutoff) | (models.UserSession.revoked_at < cutoff)
    ).delete(synchronize_session=False)
