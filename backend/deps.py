"""
Authentication & authorization dependencies shared by every router.

Rules enforced here:
  * every business route requires a valid Bearer token;
  * the tenant (school_id) is ALWAYS taken from the authenticated user stored in
    the database, never from a client-supplied header or path parameter;
  * object-level checks (a student, a payment...) verify that the object belongs
    to the caller's school and, for parents/students, to the caller themselves;
  * a teacher only sees the classes they are assigned to (TeachingAssignment) and
    only grades the subjects they teach there.
"""
import hmac
from typing import Optional, Callable

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from database import PLATFORM, get_db, set_tenant
import models_educsn as models
import security
from config import settings
from services import sessions, subscriptions

ROLE_SUPERADMIN = "superadmin"
ROLE_DIRECTOR = "director"
ROLE_ACCOUNTANT = "accountant"
ROLE_TEACHER = "teacher"
ROLE_PARENT = "parent"
ROLE_STUDENT = "student"

STAFF_ROLES = {ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER}
ALL_SCHOOL_ROLES = STAFF_ROLES | {ROLE_PARENT, ROLE_STUDENT}

# Expired subscription: the staff keeps reading, only these writes stay possible (renewal, own account).
READ_ONLY_ALLOWED_PATHS = ("/api/subscription", "/api/me/", "/api/v1/auth/")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _unauthorized(detail: str = "Authentification requise.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> models.User:
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized()
    payload = security.decode_token(authorization.split(" ", 1)[1].strip(), security.ACCESS_TOKEN_TYPE)
    if not payload:
        raise _unauthorized("Session invalide ou expirée.")

    # The account and its session are looked up across schools, then the request is narrowed below
    set_tenant(db, PLATFORM)
    user = db.query(models.User).filter(models.User.id == str(payload["user_id"])).first()
    if not user or not user.is_active:
        raise _unauthorized("Compte introuvable ou désactivé.")
    if payload.get("ver") != (user.token_version or 0) or not sessions.is_active(db, payload.get("sid"), user.id):
        raise _unauthorized("Session révoquée. Veuillez vous reconnecter.")

    if user.role != ROLE_SUPERADMIN:
        # Every query of this request now only reaches this school's rows, in the database itself
        set_tenant(db, str(user.school_id))
        school = user.school
        if not school or not school.is_active or school.subscription_status == "Suspended":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Établissement suspendu ou inexistant.")
        if subscriptions.refresh(school):  # trial / subscription dates passed since the last request
            db.commit()
        if (subscriptions.is_read_only(school) and user.role in STAFF_ROLES and request.method not in SAFE_METHODS
                and not request.url.path.startswith(READ_ONLY_ALLOWED_PATHS)):
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Abonnement expiré : l'établissement est en lecture seule. "
                       "Le directeur peut le renouveler depuis « Mon abonnement ».",
            )
    return user


def cron_authorized(authorization: Optional[str]) -> bool:
    """Vercel Cron sends "Authorization: Bearer <CRON_SECRET>". Refused when no secret is configured;
    compared in constant time."""
    secret = settings.cron_secret
    return bool(secret) and hmac.compare_digest((authorization or "").encode(), f"Bearer {secret}".encode())


def require_roles(*roles: str) -> Callable[..., models.User]:
    allowed = set(roles)

    def checker(user: models.User = Depends(get_current_user)) -> models.User:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé pour ce rôle.")
        return user

    return checker


def school_id_of(user: models.User) -> str:
    if not user.school_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Aucun établissement associé à ce compte.")
    return str(user.school_id)


def subject_key(subject: Optional[str]) -> str:
    """Comparison key for subject names ("  mathématiques " == "Mathématiques")."""
    return " ".join((subject or "").split()).casefold()


def teacher_class_ids(user: models.User) -> set:
    """Classes a teacher is assigned to (empty set: the teacher sees no class)."""
    return {a.class_id for a in user.assignments}


def teacher_teaches(user: models.User, class_id: Optional[int], subject: str) -> bool:
    key = subject_key(subject)
    return any(a.class_id == class_id and subject_key(a.subject) == key for a in user.assignments)


def can_access_class(db: Session, user: models.User, cls: models.Class) -> bool:
    if user.role == ROLE_SUPERADMIN or str(cls.school_id) != str(user.school_id):
        return False
    if user.role in (ROLE_DIRECTOR, ROLE_ACCOUNTANT):
        return True
    if user.role == ROLE_TEACHER:
        return cls.id in teacher_class_ids(user)
    q = db.query(models.Student.id).filter(models.Student.class_id == cls.id)
    if user.role == ROLE_PARENT:
        return q.join(models.Parent, models.Student.parent_id == models.Parent.id) \
            .filter(models.Parent.user_id == user.id).first() is not None
    if user.role == ROLE_STUDENT:
        return q.filter(models.Student.user_id == user.id).first() is not None
    return False


def get_accessible_class(db: Session, class_id: int, user: models.User) -> models.Class:
    """Returns the class or raises 404 (same answer for 'missing' and 'forbidden')."""
    cls = db.get(models.Class, class_id)
    if not cls or not can_access_class(db, user, cls):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Classe non trouvée.")
    return cls


def can_access_student(user: models.User, student: models.Student) -> bool:
    if user.role == ROLE_SUPERADMIN or str(student.school_id) != str(user.school_id):
        return False
    if user.role == ROLE_TEACHER:
        return student.class_id in teacher_class_ids(user)
    if user.role in STAFF_ROLES:
        return True
    if user.role == ROLE_PARENT:
        return bool(student.parent and student.parent.user_id == user.id)
    if user.role == ROLE_STUDENT:
        return student.user_id == user.id
    return False


def get_accessible_student(db: Session, student_id: int, user: models.User) -> models.Student:
    """Returns the student or raises 404 (same answer for 'missing' and 'forbidden')."""
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student or not can_access_student(user, student):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Élève non trouvé.")
    return student
