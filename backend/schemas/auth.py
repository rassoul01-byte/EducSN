from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict
from typing import Optional

import security
from services.logos import MAX_LOGO_LENGTH, validate_logo

from services.plans import PLANS, PLAN_LIMITS  # noqa: F401  (single source of truth for plans)

ALLOWED_PLANS = {code for code, p in PLANS.items() if p["public"]}  # plans a school can register with


def check_password_strength(v: str) -> str:
    if len(v) < security.MIN_PASSWORD_LENGTH:
        raise ValueError(f"Le mot de passe doit contenir au moins {security.MIN_PASSWORD_LENGTH} caractères.")
    if len(v.encode("utf-8")) > security.MAX_PASSWORD_BYTES:
        raise ValueError("Mot de passe trop long (72 octets maximum).")
    if v.isdigit() or v.isalpha():
        raise ValueError("Le mot de passe doit mélanger lettres et chiffres.")
    return v


class RegisterSchoolRequest(BaseModel):
    school_name: str = Field(min_length=2, max_length=150)
    slug: Optional[str] = Field(default=None, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=30)
    address: Optional[str] = Field(default=None, max_length=255)
    logo_url: Optional[str] = Field(default=None, max_length=MAX_LOGO_LENGTH)  # image data URL (services/logos.py)
    director_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str
    phone_director: Optional[str] = Field(default=None, max_length=30)
    subscription_plan: str = "basic"
    privacy_version: Optional[str] = Field(default=None, max_length=30)  # privacy policy accepted

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        return check_password_strength(v)

    @field_validator("subscription_plan")
    @classmethod
    def valid_plan(cls, v: str) -> str:
        v = (v or "basic").lower()
        if v not in ALLOWED_PLANS:
            raise ValueError("Forfait inconnu.")
        return v

    @field_validator("logo_url")
    @classmethod
    def stored_logo(cls, v: Optional[str]) -> Optional[str]:
        return validate_logo(v)


class LoginRequest(BaseModel):
    # Login identifier: email OR phone number (field name kept for compatibility)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(max_length=256)
    # Six-digit code of the authenticator app (EducSN console account only)
    otp: Optional[str] = Field(default=None, max_length=12)

    @field_validator("email")
    @classmethod
    def strip_identifier(cls, v: str) -> str:
        return v.strip()


class ActivateAccountRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=254)
    code: str = Field(min_length=8, max_length=20)
    password: str

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        return check_password_strength(v)


class RefreshRequest(BaseModel):
    """Optional body: browsers send the cookie; API clients may give the token explicitly."""
    refresh_token: Optional[str] = Field(default=None, min_length=10, max_length=2000)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        return check_password_strength(v)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    school_id: Optional[str] = None
    email: Optional[str] = None
    full_name: str
    phone: Optional[str] = None
    role: str
    is_active: bool


class SchoolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    logo_url: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    subscription_plan: str
    subscription_status: Optional[str] = None
    subscription_expires_at: Optional[str] = None
    student_limit: int


class TokenResponse(BaseModel):
    access_token: str  # the refresh token is in the HttpOnly cookie only (routers/auth.py)
    token_type: str = "bearer"
    user: UserOut
    school: Optional[SchoolOut] = None


class MeResponse(BaseModel):
    user: UserOut
    school: Optional[SchoolOut] = None
