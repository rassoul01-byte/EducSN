import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status, Response
from sqlalchemy.orm import Session

from config import settings
from database import get_db, get_platform_db
from deps import get_current_user
from services import accounts, audit, ratelimit, sessions
import models_educsn as models
from schemas import auth as schemas
from services import subscriptions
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


REFRESH_COOKIE = "educsn_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"  # sent to the authentication routes only


def _set_refresh_cookie(response: Response, token: str) -> None:
    """The long-lived token lives in a cookie the page's JavaScript cannot read: a script injected
    into the page cannot carry it away. SameSite=Strict: never sent from another site."""
    response.set_cookie(REFRESH_COOKIE, token, max_age=settings.refresh_token_days * 86400, path=REFRESH_COOKIE_PATH,
                        httponly=True, secure=settings.is_production or settings.is_serverless, samesite="strict")


def _token_response(db: Session, response: Response, user: models.User, school, session_and_jti=None) -> schemas.TokenResponse:
    """Tokens of a new session (login), or of the given one (refresh). Only identifiers in the tokens:
    role and tenant are re-read from the database on every request (see deps.get_current_user).
    The refresh token goes in the cookie only, never in the response body."""
    session, jti = session_and_jti or sessions.open_session(db, user)
    db.commit()
    _set_refresh_cookie(response, security.create_refresh_token(user.id, user.token_version, session.id, jti))
    return schemas.TokenResponse(
        access_token=security.create_access_token(user.id, user.token_version, session.id),
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None,
    )


OTP_HEADER = "X-Second-Factor"
OTP_REQUIRED = "Saisissez le code à 6 chiffres de votre application d'authentification."
OTP_INVALID = "Code de vérification incorrect ou déjà utilisé."
OTP_NOT_CONFIGURED = ("Connexion à la console refusée : la double authentification n'est pas configurée "
                      "(SUPERADMIN_TOTP_SECRET).")


def _check_second_factor(db: Session, code: Optional[str]) -> None:
    """The console account needs its authenticator code on top of the password. Each code works
    once (a code seen over someone's shoulder cannot be replayed). Without a configured secret the
    console stays closed in production; in development the password alone still works."""
    secret = settings.superadmin_totp_secret
    if not secret:
        if settings.is_production or settings.is_serverless:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=OTP_NOT_CONFIGURED)
        return
    if not code:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=OTP_REQUIRED,
                            headers={OTP_HEADER: "required"})
    counter = security.verify_totp(secret, code)
    used_key = f"otp:used:{counter}"
    if counter is None or db.query(models.LoginAttempt.id).filter(models.LoginAttempt.key == used_key).first():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=OTP_INVALID,
                            headers={OTP_HEADER: "required"})
    ratelimit.record(db, [used_key])  # kept a day, far longer than the code's 90-second life


def _revoke_sessions(db: Session, user: models.User) -> None:
    """Invalidates every token already issued to this user."""
    user.token_version = (user.token_version or 0) + 1
    sessions.revoke_all(db, user.id)


@router.post("/register-school", response_model=schemas.TokenResponse)
def register_school(payload: schemas.RegisterSchoolRequest, request: Request, response: Response,
                    db: Session = Depends(get_platform_db)):
    """Creates School + Director account. Paid plans start with a free trial."""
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
    )
    subscriptions.start_plan(school, plan)  # freemium: active; paid plan: free trial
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
              details={"name": school.name, "plan": plan, "privacy_version": payload.privacy_version}, request=request)
    db.commit()
    db.refresh(user)
    db.refresh(school)
    return _token_response(db, response, user, school)


@router.post("/login", response_model=schemas.TokenResponse)
def login(payload: schemas.LoginRequest, request: Request, response: Response, db: Session = Depends(get_platform_db)):
    """Unified login for every role, by email or phone number."""
    id_key = ratelimit.identifier_key("login", payload.email)
    id_ip_key = ratelimit.identifier_ip_key("login", payload.email, request)
    ip_key = ratelimit.ip_key("login", request)
    attempt = ratelimit.reserve(db, [(id_ip_key, settings.max_failures_per_identifier),
                                     (id_key, settings.max_failures_per_account),
                                     (ip_key, settings.max_failures_per_ip)])

    user = accounts.find_user_by_identifier(db, payload.email)
    # Always one password check, even without an account: the response time reveals nothing
    if not security.verify_password(payload.password, user.password_hash if user else None) or not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)
    if user.role == "superadmin":
        _check_second_factor(db, payload.otp)  # still counted as a failed attempt until it passes
    ratelimit.forget(db, attempt)

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ce compte utilisateur est désactivé.")
    school = _ensure_school_open(user)

    ratelimit.clear(db, id_key)
    ratelimit.clear(db, id_ip_key)
    audit.log(db, "auth.login", user, request=request)
    db.commit()
    return _token_response(db, response, user, school)


@router.post("/activate", response_model=schemas.TokenResponse)
def activate_account(payload: schemas.ActivateAccountRequest, request: Request, response: Response,
                     db: Session = Depends(get_platform_db)):
    """First activation or forgotten password: one-time code given by the school + new password."""
    ip_key = ratelimit.ip_key("activate", request)
    attempt = ratelimit.reserve(db, [(ip_key, settings.max_failures_per_ip)])

    user = accounts.find_user_by_identifier(db, payload.identifier)
    if not user or not user.is_active or not accounts.check_activation_code(user, payload.code):
        db.commit()  # persists the per-code failed-attempt counter
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_CODE)
    ratelimit.forget(db, attempt)

    school = _ensure_school_open(user)
    user.password_hash = security.hash_password(payload.password)
    accounts.clear_activation_code(user)
    _revoke_sessions(db, user)  # a password reset logs out every other device
    audit.log(db, "auth.activate", user, request=request)
    db.commit()
    return _token_response(db, response, user, school)


@router.post("/refresh", response_model=schemas.TokenResponse)
def refresh_session(request: Request, response: Response, payload: Optional[schemas.RefreshRequest] = None,
                    db: Session = Depends(get_platform_db)):
    """Exchanges a valid refresh token (the cookie, or one given explicitly by an API client) for new tokens."""
    token = (payload.refresh_token if payload and payload.refresh_token else None) or request.cookies.get(REFRESH_COOKIE)
    data = security.decode_token(token, security.REFRESH_TOKEN_TYPE) if token else None
    if not data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_SESSION)
    user = db.query(models.User).filter(models.User.id == str(data["user_id"])).first()
    if not user or not user.is_active or data.get("ver") != (user.token_version or 0):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_SESSION)
    new_jti = sessions.rotate(db, data.get("sid"), data.get("jti"), user.id)
    if not new_jti:
        db.commit()  # keeps the session ended when a stolen token was detected
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_SESSION)
    school = _ensure_school_open(user)
    return _token_response(db, response, user, school, (db.get(models.UserSession, data["sid"]), new_jti))


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db),
           user: models.User = Depends(get_current_user)):
    """Ends this session on the server: its access and refresh tokens stop working at once."""
    token = request.headers.get("authorization", "").split(" ", 1)[-1]
    sessions.revoke(db, (security.decode_token(token, security.ACCESS_TOKEN_TYPE) or {}).get("sid"))
    audit.log(db, "auth.logout", user, request=request)
    db.commit()
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, httponly=True,
                           secure=settings.is_production or settings.is_serverless, samesite="strict")
    return {"status": "success"}


@router.post("/change-password", response_model=schemas.TokenResponse)
def change_password(
    payload: schemas.ChangePasswordRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Changes the password, revokes every other session and returns fresh tokens for this one."""
    if not security.verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mot de passe actuel incorrect.")
    user.password_hash = security.hash_password(payload.new_password)
    accounts.clear_activation_code(user)
    _revoke_sessions(db, user)
    audit.log(db, "auth.change_password", user, request=request)
    db.commit()
    return _token_response(db, response, user, user.school if user.school_id else None)


@router.get("/me", response_model=schemas.MeResponse)
def get_me(user: models.User = Depends(get_current_user)):
    school = user.school if user.school_id else None
    return schemas.MeResponse(
        user=schemas.UserOut.model_validate(user),
        school=schemas.SchoolOut.model_validate(school) if school else None,
    )
