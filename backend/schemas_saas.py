from pydantic import BaseModel, EmailStr
from typing import Optional, List

class RegisterSchoolRequest(BaseModel):
    school_name: str
    slug: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    logo_url: Optional[str] = None
    director_name: str
    email: str
    password: str
    phone_director: Optional[str] = None
    subscription_plan: str = "basic" # 'freemium', 'basic', 'premium', 'entreprise'

class LoginRequest(BaseModel):
    email: str
    password: str

class UserOut(BaseModel):
    id: str
    school_id: Optional[str] = None
    email: str
    full_name: str
    phone: Optional[str] = None
    role: str
    is_active: bool

    class Config:
        from_attributes = True

class SchoolOut(BaseModel):
    id: str
    name: str
    slug: str
    logo_url: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    subscription_plan: str
    student_limit: int

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    school: Optional[SchoolOut] = None

class MeResponse(BaseModel):
    user: UserOut
    school: Optional[SchoolOut] = None
