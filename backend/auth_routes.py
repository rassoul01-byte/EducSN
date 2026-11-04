import re

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
import models_educsn as models
import schemas_saas as schemas
import security

router = APIRouter(prefix="/api/v1/auth", tags=["Auth & Onboarding"])

PLAN_LIMITS = {"freemium": 50, "basic": 200, "premium": 1000, "entreprise": 10000}
DEFAULT_CLASSES = ["6ème A", "5ème A", "4ème A", "3ème A"]

INVALID_CREDENTIALS = "Email ou mot de passe incorrect."


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s_-]+", "-", text).strip("-") or "ecole"


def _token_for(user: models.User) -> str:
    # Only identifiers in the token: role and tenant are re-read from the DB on
    # every request (see deps.get_current_user).
    return security.create_access_token({"user_id": user.id})


@router.post("/register-school", response_model=schemas.TokenResponse)
def register_school(payload: schemas.RegisterSchoolRequest, db: Session = Depends(get_db)):
    """Creates School + Director account. Paid plans start in 'Pending_Payment'."""
    if db.query(models.User).filter(models.User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Un compte avec cet email existe déjà.")

    slug = slugify(payload.slug or payload.school_name)
    if db.query(models.School).filter(models.School.slug == slug).first():
        slug = f"{slug}-{models.generate_uuid()[:4]}"

    plan = payload.subscription_plan
    school = models.School(
        name=payload.school_name.strip(),
        slug=slug,
        phone=payload.phone,
        address=payload.address,
        logo_url=payload.logo_url,
        subscription_plan=plan,
        # A paid plan is only activated once the payment has been verified.
        subscription_status="Active" if plan == "freemium" else "Pending_Payment",
        student_limit=PLAN_LIMITS[plan],
    )
    db.add(school)
    db.flush()

    user = models.User(
        school_id=school.id,
        email=payload.email,
        password_hash=security.hash_password(payload.password),
        full_name=payload.director_name.strip(),
        phone=payload.phone_director or payload.phone,
        role="director",
    )
    db.add(user)

    for c_name in DEFAULT_CLASSES:
        db.add(models.Class(school_id=school.id, name=c_name, level=c_name.split()[0], room="Salle 01"))

    db.commit()
    db.refresh(user)
    db.refresh(school)

    return schemas.TokenResponse(
        access_token=_token_for(user),
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school),
    )


@router.post("/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, db: Session = Depends(get_db)):
    """Unified login for every role."""
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user or not security.verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ce compte utilisateur est désactivé.")

    school = user.school if user.school_id else None
    if user.role != "superadmin" and (not school or not school.is_active or school.subscription_status == "Suspended"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Établissement suspendu. Contactez EducSN.")

    # Transparent migration of hashes produced by the old SHA-256 fallback.
    if security.is_legacy_hash(user.password_hash) and len(payload.password.encode("utf-8")) <= security.MAX_PASSWORD_BYTES:
        user.password_hash = security.hash_password(payload.password)
        db.commit()

    return schemas.TokenResponse(
        access_token=_token_for(user),
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None,
    )


@router.get("/me", response_model=schemas.MeResponse)
def get_me(user: models.User = Depends(get_current_user)):
    school = user.school if user.school_id else None
    return schemas.MeResponse(
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None,
    )
