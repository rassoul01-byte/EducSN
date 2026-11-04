from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict
from typing import Optional

import security

ALLOWED_PLANS = {"freemium", "basic", "premium", "entreprise"}


class RegisterSchoolRequest(BaseModel):
    school_name: str = Field(min_length=2, max_length=150)
    slug: Optional[str] = Field(default=None, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=30)
    address: Optional[str] = Field(default=None, max_length=255)
    logo_url: Optional[str] = Field(default=None, max_length=500)
    director_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str
    phone_director: Optional[str] = Field(default=None, max_length=30)
    subscription_plan: str = "basic"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        if len(v) < security.MIN_PASSWORD_LENGTH:
            raise ValueError(f"Le mot de passe doit contenir au moins {security.MIN_PASSWORD_LENGTH} caractères.")
        if len(v.encode("utf-8")) > security.MAX_PASSWORD_BYTES:
            raise ValueError("Mot de passe trop long (72 octets maximum).")
        if v.isdigit() or v.isalpha():
            raise ValueError("Le mot de passe doit mélanger lettres et chiffres.")
        return v

    @field_validator("subscription_plan")
    @classmethod
    def valid_plan(cls, v: str) -> str:
        v = (v or "basic").lower()
        if v not in ALLOWED_PLANS:
            raise ValueError("Forfait inconnu.")
        return v

    @field_validator("logo_url")
    @classmethod
    def https_logo(cls, v: Optional[str]) -> Optional[str]:
        if v and not v.startswith("https://"):
            raise ValueError("L'URL du logo doit commencer par https://")
        return v


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    school_id: Optional[str] = None
    email: str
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
    student_limit: int


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    school: Optional[SchoolOut] = None


class MeResponse(BaseModel):
    user: UserOut
    school: Optional[SchoolOut] = None
