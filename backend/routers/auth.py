import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from deps import get_current_user
from services import accounts, audit, ratelimit
import models_educsn as models
from schemas import auth as schemas
from schemas.auth import PLAN_LIMITS
import security

router = APIRouter(prefix="/api/v1/auth", tags=["Auth & Onboarding"])

DEFAULT_CLASSES = ["6ème A", "5ème A", "4ème A", "3ème A"]

INVALID_CREDENTIALS = ("Identifiant ou mot de passe incorrect. Si votre établissement vous a remis un code "
                       "d'activation, activez d'abord votre compte.")
INVALID_CODE = "Identifiant ou code d'activation invalide ou expiré. Demandez un nouveau code à votre établissement."
INVALID_SESSION = "Session expirée. Veuillez vous reconnecter."


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s_-]+", "-", text).strip("-") or "ecole"


def _ensure_school_open(user: models.User) -> models.School:
    school = user.school if user.school_id else None
    if user.role != "superadmin" and (not school or not school.is_active or school.subscription_status == "Suspended"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Établissement suspendu. Contactez EducSN.")
    return school


def _token_response(user: models.User, school) -> schemas.TokenResponse:
    # Only identifiers in the tokens: role and tenant are re-read from the DB on
    # every request (see deps.get_current_user).
    return schemas.TokenResponse(
        access_token=security.create_access_token(user.id, user.token_version),
        refresh_token=security.create_refresh_token(user.id, user.token_version),
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None,
    )


def _revoke_sessions(user: models.User) -> None:
    """Invalidates every token already issued to this user."""
    user.token_version = (user.token_version or 0) + 1


@router.post("/register-school", response_model=schemas.TokenResponse)
def register_school(payload: schemas.RegisterSchoolRequest, request: Request, db: Session = Depends(get_db)):
    """Creates School + Director account. Paid plans start in 'Pending_Payment'."""
    ip_key = ratelimit.ip_key("register", request)
    ratelimit.check(db, [(ip_key, settings.max_registrations_per_ip_hour)], window_minutes=60)
    ratelimit.record(db, [ip_key])
    db.commit()

    director_phone = accounts.normalize_phone(payload.phone_director or payload.phone)
    if db.query(models.User).filter(models.User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Un compte avec cet email existe déjà.")
    if director_phone and db.query(models.User).filter(models.User.phone == director_phone).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Un compte utilise déjà ce numéro de téléphone.")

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
        phone=director_phone,
        role="director",
    )
    db.add(user)
    db.flush()

    for c_name in DEFAULT_CLASSES:
        db.add(models.Class(school_id=school.id, name=c_name, level=c_name.split()[0], room="Salle 01"))

    audit.log(db, "school.register", user, target_type="school", target_id=school.id,
              details={"name": school.name, "plan": plan}, request=request)
    db.commit()
    db.refresh(user)
    db.refresh(school)
    return _token_response(user, school)


@router.post("/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Unified login for every role, by email or phone number."""
    id_key = ratelimit.identifier_key("login", payload.email)
    ip_key = ratelimit.ip_key("login", request)
    ratelimit.check(db, [(id_key, settings.max_failures_per_identifier), (ip_key, settings.max_failures_per_ip)])

    user = accounts.find_user_by_identifier(db, payload.email)
    if not user or not security.verify_password(payload.password, user.password_hash):
        ratelimit.record(db, [id_key, ip_key])
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ce compte utilisateur est désactivé.")
    school = _ensure_school_open(user)

    # Transparent migration of hashes produced by the old SHA-256 fallback.
    if security.is_legacy_hash(user.password_hash) and len(payload.password.encode("utf-8")) <= security.MAX_PASSWORD_BYTES:
        user.password_hash = security.hash_password(payload.password)

    ratelimit.clear(db, id_key)
    audit.log(db, "auth.login", user, request=request)
    db.commit()
    return _token_response(user, school)


@router.post("/activate", response_model=schemas.TokenResponse)
def activate_account(payload: schemas.ActivateAccountRequest, request: Request, db: Session = Depends(get_db)):
    """First activation or forgotten password: one-time code given by the school + new password."""
    ip_key = ratelimit.ip_key("activate", request)
    ratelimit.check(db, [(ip_key, settings.max_failures_per_ip)])

    user = accounts.find_user_by_identifier(db, payload.identifier)
    if not user or not user.is_active or not accounts.check_activation_code(user, payload.code):
        ratelimit.record(db, [ip_key])
        db.commit()  # also persists the per-code failed-attempt counter
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_CODE)

    school = _ensure_school_open(user)
    user.password_hash = security.hash_password(payload.password)
    accounts.clear_activation_code(user)
    _revoke_sessions(user)  # a password reset logs out every other device
    audit.log(db, "auth.activate", user, request=request)
    db.commit()
    return _token_response(user, school)


@router.post("/refresh", response_model=schemas.TokenResponse)
def refresh_session(payload: schemas.RefreshRequest, db: Session = Depends(get_db)):
    """Exchanges a valid refresh token for a new pair of tokens."""
    data = security.decode_token(payload.refresh_token, security.REFRESH_TOKEN_TYPE)
    if not data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_SESSION)
    user = db.query(models.User).filter(models.User.id == str(data["user_id"])).first()
    if not user or not user.is_active or data.get("ver") != (user.token_version or 0):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_SESSION)
    school = _ensure_school_open(user)
    return _token_response(user, school)


@router.post("/change-password", response_model=schemas.TokenResponse)
def change_password(
    payload: schemas.ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Changes the password, revokes every other session and returns fresh tokens for this one."""
    if not security.verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mot de passe actuel incorrect.")
    user.password_hash = security.hash_password(payload.new_password)
    accounts.clear_activation_code(user)
    _revoke_sessions(user)
    audit.log(db, "auth.change_password", user, request=request)
    db.commit()
    return _token_response(user, user.school if user.school_id else None)


@router.get("/me", response_model=schemas.MeResponse)
def get_me(user: models.User = Depends(get_current_user)):
    school = user.school if user.school_id else None
    return schemas.MeResponse(
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None,
    )
