from fastapi import APIRouter, Depends, HTTPException, status, Header
from sqlalchemy.orm import Session
from database import get_db
import models_educsn as models
import schemas_saas as schemas
import security
from typing import Optional
import re

router = APIRouter(prefix="/api/v1/auth", tags=["Auth & Onboarding"])

def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    return re.sub(r'[\s_-]+', '-', text)

@router.post("/register-school", response_model=schemas.TokenResponse)
def register_school(payload: schemas.RegisterSchoolRequest, db: Session = Depends(get_db)):
    """
    School Onboarding Atomic Transaction
    Creates School + First User (Director account) + Generates JWT
    """
    # 1. Check if email exists
    existing_user = db.query(models.User).filter(models.User.email == payload.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Un compte avec cet email existe déjà."
        )

    # 2. Determine Slug
    slug = payload.slug or slugify(payload.school_name)
    existing_school = db.query(models.School).filter(models.School.slug == slug).first()
    if existing_school:
        slug = f"{slug}-{models.generate_uuid()[:4]}"

    # 3. Determine Student Limit according to Plan
    plan_limits = {
        "freemium": 50,
        "basic": 200,
        "premium": 1000,
        "entreprise": 10000
    }
    limit = plan_limits.get(payload.subscription_plan.lower(), 200)

    # 4. Atomic Transaction: Create School and Director User
    school = models.School(
        name=payload.school_name,
        slug=slug,
        phone=payload.phone,
        address=payload.address,
        logo_url=payload.logo_url or "https://images.unsplash.com/photo-1580582932707-520aed937b7b?w=150&auto=format&fit=crop&q=80",
        subscription_plan=payload.subscription_plan.lower(),
        student_limit=limit
    )
    db.add(school)
    db.flush() # Populate school.id

    hashed_pwd = security.hash_password(payload.password)
    user = models.User(
        school_id=school.id,
        email=payload.email,
        password_hash=hashed_pwd,
        full_name=payload.director_name,
        phone=payload.phone_director or payload.phone,
        role="director"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.refresh(school)

    # 5. Create JWT token payload
    token_data = {
        "user_id": user.id,
        "school_id": school.id,
        "role": user.role,
        "email": user.email,
        "school_name": school.name,
        "plan": school.subscription_plan
    }
    access_token = security.create_access_token(data=token_data)

    return schemas.TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school)
    )


@router.post("/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    """
    Unified Single Login for all roles (Director, Accountant, Teacher, Parent, Student)
    """
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou mot de passe incorrect."
        )

    if not security.verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou mot de passe incorrect."
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce compte utilisateur est désactivé."
        )

    school = db.query(models.School).filter(models.School.id == user.school_id).first() if user.school_id else None

    token_data = {
        "user_id": user.id,
        "school_id": user.school_id,
        "role": user.role,
        "email": user.email,
        "school_name": school.name if school else "EducSN Default",
        "plan": school.subscription_plan if school else "basic"
    }
    access_token = security.create_access_token(data=token_data)

    return schemas.TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None
    )


@router.get("/me", response_model=schemas.MeResponse)
def get_me(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    """
    Returns current authenticated user details from Bearer Token
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token manquant.")
    
    token = authorization.split(" ")[1]
    payload = security.decode_access_token(token)
    if not payload or "user_id" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalide ou expiré.")

    user = db.query(models.User).filter(models.User.id == payload["user_id"]).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur non trouvé.")

    school = db.query(models.School).filter(models.School.id == user.school_id).first() if user.school_id else None

    return schemas.MeResponse(
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None
    )
