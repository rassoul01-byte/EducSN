import os
import hmac
import hashlib
import secrets
import datetime
import logging
from typing import Optional

import bcrypt
import jwt
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("educsn.security")

# ---------------------------------------------------------------------------
# JWT secret: must come from the environment. In production we refuse to start
# without it; in development we generate an ephemeral one (tokens are then
# invalidated at every restart, which is acceptable locally).
# ---------------------------------------------------------------------------
ENVIRONMENT = os.getenv("EDUCSN_ENV", "development").lower()
SECRET_KEY = os.getenv("EDUCSN_SECRET_KEY")
if not SECRET_KEY:
    if ENVIRONMENT == "production":
        raise RuntimeError("EDUCSN_SECRET_KEY doit être défini en production.")
    SECRET_KEY = secrets.token_urlsafe(48)
    logger.warning("EDUCSN_SECRET_KEY absent : clé JWT éphémère générée (développement uniquement).")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = int(os.getenv("EDUCSN_TOKEN_HOURS", "12"))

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


def create_access_token(data: dict, expires_delta: Optional[datetime.timedelta] = None) -> str:
    to_encode = data.copy()
    now = datetime.datetime.now(datetime.timezone.utc)
    expire = now + (expires_delta or datetime.timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire, "iat": now})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
