import base64
import binascii
import datetime
import hashlib
import hmac
import logging
import secrets
import struct
import time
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


def hash_password(password: str) -> str:
    """Hashes a password with bcrypt. Never falls back to a weaker algorithm."""
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        raise ValueError("Mot de passe trop long (72 octets maximum).")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def is_legacy_hash(hashed_password: str) -> bool:
    return not (hashed_password or "").startswith("$2")


# Checked when there is no account or no password yet: the answer then takes as long as for a real
# account, so the response time does not reveal which emails and phone numbers have an account.
_DUMMY_HASH = bcrypt.hashpw(b"educsn-timing-equaliser", bcrypt.gensalt())


def verify_password(plain_password: str, hashed_password: Optional[str]) -> bool:
    if not hashed_password:
        bcrypt.checkpw(b"educsn-timing-equaliser", _DUMMY_HASH)
        return False
    raw = plain_password.encode("utf-8")
    if is_legacy_hash(hashed_password) or len(raw) > MAX_PASSWORD_BYTES:
        # The old SHA-256 scheme is no longer accepted (migration 0013 removed such hashes)
        bcrypt.checkpw(b"educsn-timing-equaliser", _DUMMY_HASH)
        return False
    try:
        return bcrypt.checkpw(raw, hashed_password.encode("utf-8"))
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Two-step login of the EducSN console account (TOTP, RFC 6238): the six-digit code of an
# authenticator app (Google Authenticator, Aegis, 2FAS...). 30-second steps, one step of drift
# accepted each way. A password alone must not be enough: this account can hand any school's
# director a new activation code.
# ---------------------------------------------------------------------------
TOTP_STEP_SECONDS = 30
TOTP_DIGITS = 6


def _totp_key(secret: str) -> bytes:
    clean = "".join((secret or "").split()).upper()
    return base64.b32decode(clean + "=" * (-len(clean) % 8))


def totp_code(secret: str, counter: int) -> str:
    digest = hmac.new(_totp_key(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10 ** TOTP_DIGITS).zfill(TOTP_DIGITS)


def totp_counter(at: Optional[float] = None) -> int:
    return int((time.time() if at is None else at) // TOTP_STEP_SECONDS)


def verify_totp(secret: str, code: Optional[str], at: Optional[float] = None) -> Optional[int]:
    """Returns the time step the code belongs to (so that it can be used only once), or None."""
    code = "".join((code or "").split())
    if not secret or not code.isdigit() or len(code) != TOTP_DIGITS:
        return None
    now = totp_counter(at)
    try:
        for counter in (now - 1, now, now + 1):
            if hmac.compare_digest(totp_code(secret, counter), code):
                return counter
    except (ValueError, binascii.Error):
        logger.error("SUPERADMIN_TOTP_SECRET n'est pas une clé base32 valide.")
    return None


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii")


def _encode(user_id: str, token_version: int, token_type: str, lifetime: datetime.timedelta,
            sid: str, jti: Optional[str] = None) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "user_id": user_id,
        "ver": token_version or 0,  # bumping it revokes every session of the user
        "sid": sid,                 # the server-side session (services/sessions.py)
        "typ": token_type,
        "iat": now,
        "exp": now + lifetime,
    }
    if jti:
        payload["jti"] = jti
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_access_token(user_id: str, token_version: int, sid: str) -> str:
    """Short-lived token sent with every API call."""
    return _encode(user_id, token_version, ACCESS_TOKEN_TYPE,
                   datetime.timedelta(minutes=settings.access_token_minutes), sid)


def create_refresh_token(user_id: str, token_version: int, sid: str, jti: str) -> str:
    """Longer-lived token only used, once, to obtain a new pair of tokens."""
    return _encode(user_id, token_version, REFRESH_TOKEN_TYPE,
                   datetime.timedelta(days=settings.refresh_token_days), sid, jti)


def decode_token(token: str, expected_type: str) -> Optional[dict]:
    """Returns the payload if the signature, expiry and token type are valid."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != expected_type or not payload.get("user_id"):
        return None
    return payload
