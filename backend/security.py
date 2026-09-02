import jwt
import datetime
import hashlib
from typing import Optional
from passlib.context import CryptContext

SECRET_KEY = "educsn_secret_jwt_key_super_secure_hackathon_demo"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 7

# CryptContext configured with bcrypt
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    """
    Hashes a plain password using bcrypt (or fallback pbkdf2_sha256 if bcrypt truncates).
    """
    try:
        return pwd_context.hash(password)
    except Exception:
        # Fallback SHA256 hashing if environment has bcrypt lib compatibility edge-cases
        salt = "educsn_salt_2026_"
        return hashlib.sha256((salt + password).encode('utf-8')).hexdigest()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifies password against stored hash.
    """
    try:
        if hashed_password.startswith("$2b$") or hashed_password.startswith("$2a$"):
            return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        pass
    
    # Fallback SHA256 check
    salt = "educsn_salt_2026_"
    check_hash = hashlib.sha256((salt + plain_password).encode('utf-8')).hexdigest()
    return check_hash == hashed_password

def create_access_token(data: dict, expires_delta: Optional[datetime.timedelta] = None) -> str:
    """
    Encodes JWT token with user_id, school_id, role, school_name and expiration.
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.datetime.utcnow() + expires_delta
    else:
        expire = datetime.datetime.utcnow() + datetime.timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
        
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str) -> Optional[dict]:
    """
    Decodes JWT token and returns claim payload or None if invalid/expired.
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except Exception:
        return None
