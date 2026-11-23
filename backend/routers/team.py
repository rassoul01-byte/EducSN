"""
School account management (director only): staff accounts (accountant, teacher)
and family accounts (parent, student) with one-time activation codes.
"""
import urllib.parse
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from database import get_db
from services.school_metrics import STUDENT_LINKS
from deps import require_roles, school_id_of, ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER, ROLE_PARENT, ROLE_STUDENT
from services import accounts, audit, sessions
import models_educsn as models
from services.accounts import format_senegal_phone

router = APIRouter(prefix="/api/team", tags=["Équipe & Comptes"])

STAFF_ACCOUNT_ROLES = {ROLE_ACCOUNTANT, ROLE_TEACHER}
ROLE_LABELS = {ROLE_ACCOUNTANT: "Comptable", ROLE_TEACHER: "Enseignant", ROLE_PARENT: "Parent", ROLE_STUDENT: "Élève",
               ROLE_DIRECTOR: "Directeur"}


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    role: str
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=20)
    speciality: Optional[str] = Field(default=None, max_length=80)

    @field_validator("role")
    @classmethod
    def valid_role(cls, v: str) -> str:
        if v not in STAFF_ACCOUNT_ROLES:
            raise ValueError("Rôle invalide (comptable ou enseignant).")
        return v


class FamilyAccountRequest(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=20)


class StatusRequest(BaseModel):
    active: bool


def _user_out(u: models.User) -> dict:
    return {
        "id": u.id,
        "full_name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "role": u.role,
        "role_label": ROLE_LABELS.get(u.role, u.role),
        "status": accounts.account_status(u),
    }


def _credentials_payload(db: Session, user: models.User, code: str) -> dict:
    """What the director hands over: identifier, one-time code and a ready-to-send WhatsApp link."""
    school = db.query(models.School).filter(models.School.id == user.school_id).first()
    identifier = user.email or user.phone
    message = (
        f"Bonjour {user.full_name},\n"
        f"Votre accès EducSN pour {school.name if school else 'votre établissement'} est prêt.\n"
        f"Identifiant : {identifier}\n"
        f"Code d'activation : {code} (valable {accounts.CODE_VALIDITY_DAYS} jours)\n"
        f"Ouvrez EducSN, cliquez sur « Activer mon compte » et choisissez votre mot de passe."
    )
    whatsapp_url = None
    if user.phone:
        whatsapp_url = f"https://wa.me/{format_senegal_phone(user.phone)}?text={urllib.parse.quote(message)}"
    return {
        "user": _user_out(user),
        "identifier": identifier,
        "activation_code": code,
        "expires_in_days": accounts.CODE_VALIDITY_DAYS,
        "message": message,
        "whatsapp_url": whatsapp_url,
    }


def _school_user(db: Session, user_id: str, director: models.User) -> models.User:
    u = db.query(models.User).filter(models.User.id == user_id, models.User.school_id == school_id_of(director)).first()
    if not u:
        raise HTTPException(status_code=404, detail="Compte introuvable.")
    return u


def _school_student(db: Session, student_id: int, director: models.User) -> models.Student:
    s = db.query(models.Student).filter(models.Student.id == student_id, models.Student.school_id == school_id_of(director)).first()
    if not s:
        raise HTTPException(status_code=404, detail="Élève non trouvé.")
    return s


@router.get("")
def get_team(db: Session = Depends(get_db), director: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    school_id = school_id_of(director)
    staff = db.query(models.User).filter(
        models.User.school_id == school_id,
        models.User.role.in_([ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER]),
    ).order_by(models.User.role, models.User.full_name).all()

    users_by_id = {u.id: u for u in db.query(models.User).filter(
        models.User.school_id == school_id, models.User.role.in_([ROLE_PARENT, ROLE_STUDENT])).all()}

    families = []
    students = db.query(models.Student).options(*STUDENT_LINKS).filter(models.Student.school_id == school_id) \
        .order_by(models.Student.last_name, models.Student.first_name).all()
    for s in students:
        parent = s.parent
        families.append({
            "student_id": s.id,
            "student_name": f"{s.first_name} {s.last_name}",
            "class_name": s.school_class.name if s.school_class else "",
            "parent_name": parent.name if parent else None,
            "parent_phone": parent.phone if parent else None,
            "parent_account_status": accounts.account_status(users_by_id.get(parent.user_id) if parent and parent.user_id else None),
            "parent_user_id": parent.user_id if parent else None,
            "student_account_status": accounts.account_status(users_by_id.get(s.user_id) if s.user_id else None),
            "student_user_id": s.user_id,
        })
    return {"staff": [_user_out(u) for u in staff], "families": families}


@router.post("/staff")
def create_staff_account(
    payload: StaffCreateRequest,
    db: Session = Depends(get_db),
    director: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    email = accounts.normalize_email(payload.email)
    phone = accounts.normalize_phone(payload.phone)
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Renseignez un email ou un numéro de téléphone (identifiant de connexion).")
    accounts.ensure_identifiers_available(db, email, phone)

    user = models.User(
        school_id=school_id_of(director), email=email, phone=phone, full_name=payload.full_name.strip(),
        role=payload.role, password_hash=None, is_active=True,
    )
    db.add(user)
    db.flush()
    if payload.role == ROLE_TEACHER:
        db.add(models.Teacher(school_id=user.school_id, user_id=user.id, name=user.full_name,
                              speciality=payload.speciality, email=email, phone=phone))
    code = accounts.issue_activation_code(user)
    audit.log(db, "account.create", director, target_type="user", target_id=user.id,
              details={"role": user.role, "name": user.full_name})
    db.commit()
    return _credentials_payload(db, user, code)


@router.post("/students/{student_id}/parent-account")
def create_parent_account(
    student_id: int,
    payload: FamilyAccountRequest,
    db: Session = Depends(get_db),
    director: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    student = _school_student(db, student_id, director)
    parent = student.parent
    if not parent:
        raise HTTPException(status_code=400, detail="Aucun parent n'est renseigné pour cet élève.")
    if parent.user_id:
        raise HTTPException(status_code=409, detail="Ce parent a déjà un compte. Générez un nouveau code si besoin.")

    email = accounts.normalize_email(payload.email) or accounts.normalize_email(parent.email)
    phone = accounts.normalize_phone(payload.phone) or accounts.normalize_phone(parent.phone)
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Renseignez le téléphone ou l'email du parent.")
    accounts.ensure_identifiers_available(db, email, phone)

    user = models.User(school_id=student.school_id, email=email, phone=phone,
                       full_name=parent.name or f"Parent {student.last_name}", role=ROLE_PARENT, password_hash=None)
    db.add(user)
    db.flush()
    parent.user_id = user.id  # links every child of this parent at once
    if phone:
        parent.phone = phone
    code = accounts.issue_activation_code(user)
    audit.log(db, "account.create", director, target_type="user", target_id=user.id,
              details={"role": ROLE_PARENT, "name": user.full_name, "student_id": student.id})
    db.commit()
    return _credentials_payload(db, user, code)


@router.post("/students/{student_id}/student-account")
def create_student_account(
    student_id: int,
    payload: FamilyAccountRequest,
    db: Session = Depends(get_db),
    director: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    student = _school_student(db, student_id, director)
    if student.user_id:
        raise HTTPException(status_code=409, detail="Cet élève a déjà un compte. Générez un nouveau code si besoin.")
    email = accounts.normalize_email(payload.email)
    phone = accounts.normalize_phone(payload.phone)
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Renseignez un email ou un numéro de téléphone pour l'élève.")
    accounts.ensure_identifiers_available(db, email, phone)

    user = models.User(school_id=student.school_id, email=email, phone=phone,
                       full_name=f"{student.first_name} {student.last_name}", role=ROLE_STUDENT, password_hash=None)
    db.add(user)
    db.flush()
    student.user_id = user.id
    code = accounts.issue_activation_code(user)
    audit.log(db, "account.create", director, target_type="user", target_id=user.id,
              details={"role": ROLE_STUDENT, "name": user.full_name, "student_id": student.id})
    db.commit()
    return _credentials_payload(db, user, code)


@router.post("/users/{user_id}/activation-code")
def regenerate_activation_code(
    user_id: str,
    db: Session = Depends(get_db),
    director: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    """New one-time code: first activation or forgotten password."""
    user = _school_user(db, user_id, director)
    if user.id == director.id:
        raise HTTPException(status_code=400, detail="Utilisez « Changer mon mot de passe » pour votre propre compte.")
    code = accounts.issue_activation_code(user)
    audit.log(db, "account.new_code", director, target_type="user", target_id=user.id, details={"name": user.full_name})
    db.commit()
    return _credentials_payload(db, user, code)


@router.post("/users/{user_id}/status")
def set_account_status(
    user_id: str,
    payload: StatusRequest,
    db: Session = Depends(get_db),
    director: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    user = _school_user(db, user_id, director)
    if user.id == director.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas désactiver votre propre compte.")
    user.is_active = payload.active
    if not payload.active:
        user.token_version = (user.token_version or 0) + 1  # revoke its open sessions
        sessions.revoke_all(db, user.id)
    audit.log(db, "account.enable" if payload.active else "account.disable", director,
              target_type="user", target_id=user.id, details={"name": user.full_name})
    db.commit()
    return {"status": "success", "user": _user_out(user)}
