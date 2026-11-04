import hmac
import hashlib
import secrets
import datetime
import logging
from typing import Optional

import bcrypt
import jwt

from config import settings

logger = logging.getLogger("educsn.security")

# ---------------------------------------------------------------------------
# JWT secret: must come from the environment. In production we refuse to start
# without it; in development we generate an ephemeral one (tokens are then
# invalidated at every restart, which is acceptable locally).
# ---------------------------------------------------------------------------
SECRET_KEY = settings.secret_key
if not SECRET_KEY:
    if settings.is_production:
        raise RuntimeError("EDUCSN_SECRET_KEY doit être défini en production.")
    SECRET_KEY = secrets.token_urlsafe(48)
    logger.warning("EDUCSN_SECRET_KEY absent : clé JWT éphémère générée (développement uniquement).")

ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"

# bcrypt only considers the first 72 bytes of a password.
MAX_PASSWORD_BYTES = 72
MIN_PASSWORD_LENGTH = 8

# Legacy hashes created by the old SHA-256 fallback (static salt). They are still
# accepted at login so existing accounts keep working, then re-hashed with bcrypt.
_LEGACY_SALT = "educsn_salt_2026_"


def hash_password(password: str) -> str:
    """Hashes a password with bcrypt. Never falls back to a weaker algorithm."""
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        raise ValueError("Mot de passe trop long (72 octets maximum).")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def is_legacy_hash(hashed_password: str) -> bool:
    return not (hashed_password or "").startswith("$2")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    raw = plain_password.encode("utf-8")
    if not is_legacy_hash(hashed_password):
        if len(raw) > MAX_PASSWORD_BYTES:
            return False
        try:
            return bcrypt.checkpw(raw, hashed_password.encode("utf-8"))
        except ValueError:
            return False
    legacy = hashlib.sha256((_LEGACY_SALT + plain_password).encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, hashed_password)


def _encode(user_id: str, token_version: int, token_type: str, lifetime: datetime.timedelta) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "user_id": user_id,
        "ver": token_version or 0,  # session version: bumping it revokes the token
        "typ": token_type,
        "iat": now,
        "exp": now + lifetime,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_access_token(user_id: str, token_version: int = 0) -> str:
    """Short-lived token sent with every API call."""
    return _encode(user_id, token_version, ACCESS_TOKEN_TYPE,
                   datetime.timedelta(minutes=settings.access_token_minutes))


def create_refresh_token(user_id: str, token_version: int = 0) -> str:
    """Longer-lived token only used to obtain a new access token."""
    return _encode(user_id, token_version, REFRESH_TOKEN_TYPE,
                   datetime.timedelta(days=settings.refresh_token_days))


def decode_token(token: str, expected_type: str) -> Optional[dict]:
    """Returns the payload if the signature, expiry and token type are valid."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != expected_type or not payload.get("user_id"):
        return None
    return payload
