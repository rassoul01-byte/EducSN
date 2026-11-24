"""
Account helpers: login identifiers (email or Senegalese phone number) and
one-time activation codes.

Accounts created by a director have no password: the director hands over a
one-time code (printed, SMS or WhatsApp) and the person chooses their own
password when activating. The same mechanism is used to reset a forgotten
password. Only a hash of the code is stored.
"""
import datetime
import hashlib
import hmac
import re
import secrets
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from database import platform_scope
import models_educsn as models

CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L ambiguity
CODE_VALIDITY_DAYS = 7
MAX_CODE_ATTEMPTS = 5


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    """'+221 77 123 45 67' -> '771234567'. Returns None for empty / too short values."""
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("00221"):
        digits = digits[5:]
    elif digits.startswith("221") and len(digits) == 12:
        digits = digits[3:]
    return digits if len(digits) >= 7 else None


def format_senegal_phone(phone: str) -> str:
    """Formats a Senegalese phone number to international 221XXXXXXXXX format (wa.me links)."""
    clean = phone.replace(" ", "").replace("+", "").replace("-", "")
    if not clean.startswith("221") and len(clean) == 9:
        clean = "221" + clean
    return clean


def normalize_email(email: Optional[str]) -> Optional[str]:
    email = (email or "").strip().lower()
    return email or None


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _hash_code(code: str) -> str:
    clean = re.sub(r"[^A-Z0-9]", "", code.upper())
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()


def issue_activation_code(user: models.User) -> str:
    """Generates a new one-time code for the user (invalidates any previous one)."""
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    user.activation_code_hash = _hash_code(raw)
    user.activation_expires_at = (_now() + datetime.timedelta(days=CODE_VALIDITY_DAYS)).isoformat()
    user.activation_attempts = 0
    return f"{raw[:4]}-{raw[4:]}"


def check_activation_code(user: models.User, code: str) -> bool:
    """Verifies the code; counts failed attempts. Caller must commit."""
    if not user.activation_code_hash or not user.activation_expires_at:
        return False
    if (user.activation_attempts or 0) >= MAX_CODE_ATTEMPTS:
        return False
    if datetime.datetime.fromisoformat(user.activation_expires_at) < _now():
        return False
    if hmac.compare_digest(user.activation_code_hash, _hash_code(code)):
        return True
    user.activation_attempts = (user.activation_attempts or 0) + 1
    return False


def clear_activation_code(user: models.User) -> None:
    user.activation_code_hash = None
    user.activation_expires_at = None
    user.activation_attempts = 0


def find_user_by_identifier(db: Session, identifier: str) -> Optional[models.User]:
    """Finds a user by email, or by phone number when the identifier has no '@'."""
    identifier = (identifier or "").strip()
    if "@" in identifier:
        return db.query(models.User).filter(models.User.email == identifier.lower()).first()
    phone = normalize_phone(identifier)
    if not phone:
        return None
    matches = db.query(models.User).filter(models.User.phone == phone).limit(2).all()
    return matches[0] if len(matches) == 1 else None


def ensure_identifiers_available(db: Session, email: Optional[str], phone: Optional[str]) -> None:
    """Email and phone are login identifiers: each must belong to a single account, in every school.
    The check looks across schools (platform scope) but only answers yes or no."""
    with platform_scope(db):
        email_taken = bool(email and db.query(models.User.id).filter(models.User.email == email).first())
        phone_taken = bool(phone and db.query(models.User.id).filter(models.User.phone == phone).first())
    if email_taken:
        raise HTTPException(status_code=400, detail="Un compte utilise déjà cet email.")
    if phone_taken:
        raise HTTPException(status_code=400, detail="Un compte utilise déjà ce numéro de téléphone. Renseignez un email à la place.")


def account_status(user: Optional[models.User]) -> str:
    if user is None:
        return "none"
    if not user.is_active:
        return "disabled"
    if not user.password_hash:
        return "pending"
    return "active"
