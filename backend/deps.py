"""
Authentication & authorization dependencies shared by every router.

Rules enforced here:
  * every business route requires a valid Bearer token;
  * the tenant (school_id) is ALWAYS taken from the authenticated user stored in
    the database, never from a client-supplied header or path parameter;
  * object-level checks (a student, a payment...) verify that the object belongs
    to the caller's school and, for parents/students, to the caller themselves.
"""
from typing import Optional, Callable

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
import security

ROLE_SUPERADMIN = "superadmin"
ROLE_DIRECTOR = "director"
ROLE_ACCOUNTANT = "accountant"
ROLE_TEACHER = "teacher"
ROLE_PARENT = "parent"
ROLE_STUDENT = "student"

STAFF_ROLES = {ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER}
ALL_SCHOOL_ROLES = STAFF_ROLES | {ROLE_PARENT, ROLE_STUDENT}


def _unauthorized(detail: str = "Authentification requise.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> models.User:
    if not authorization or not authorization.startswith("Bearer "):
        raise _unauthorized()
    payload = security.decode_token(authorization.split(" ", 1)[1].strip(), security.ACCESS_TOKEN_TYPE)
    if not payload:
        raise _unauthorized("Session invalide ou expirée.")

    user = db.query(models.User).filter(models.User.id == str(payload["user_id"])).first()
    if not user or not user.is_active:
        raise _unauthorized("Compte introuvable ou désactivé.")
    if payload.get("ver") != (user.token_version or 0):
        raise _unauthorized("Session révoquée. Veuillez vous reconnecter.")

    if user.role != ROLE_SUPERADMIN:
        school = user.school
        if not school or not school.is_active or school.subscription_status == "Suspended":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Établissement suspendu ou inexistant.")
    return user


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


def can_access_student(user: models.User, student: models.Student) -> bool:
    if user.role == ROLE_SUPERADMIN or str(student.school_id) != str(user.school_id):
        return False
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
