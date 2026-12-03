"""Request bodies of the school (tenant) API."""
import datetime
import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from schemas.auth import PLAN_LIMITS
from services.grading import TERMS, DEFAULT_TERM, GRADE_KINDS

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_term(v: str) -> str:
    if v not in TERMS:
        raise ValueError("Période inconnue. Valeurs possibles : " + ", ".join(TERMS) + ".")
    return v


def _validate_iso_date(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    if not ISO_DATE.match(v):
        raise ValueError("Date attendue au format AAAA-MM-JJ.")
    datetime.date.fromisoformat(v)
    return v


class GradeCreate(BaseModel):
    student_id: int
    subject: str = Field(min_length=1, max_length=80)
    score: float = Field(ge=0, le=20)
    coefficient: int = Field(default=1, ge=1, le=10)
    comment: Optional[str] = Field(default=None, max_length=500)
    term: str = Field(default=DEFAULT_TERM, max_length=30)
    kind: str = Field(default="devoir", max_length=20)

    @field_validator("term")
    @classmethod
    def valid_term(cls, v: str) -> str:
        return _validate_term(v)

    @field_validator("kind")
    @classmethod
    def valid_kind(cls, v: str) -> str:
        if v not in GRADE_KINDS:
            raise ValueError("Type d'évaluation invalide (devoir ou composition).")
        return v


class AttendanceCreate(BaseModel):
    student_id: int
    date: Optional[str] = None
    status: str
    reason: Optional[str] = Field(default=None, max_length=300)
    term: str = Field(default=DEFAULT_TERM, max_length=30)

    @field_validator("term")
    @classmethod
    def valid_term(cls, v: str) -> str:
        return _validate_term(v)

    @field_validator("date")
    @classmethod
    def valid_date(cls, v: Optional[str]) -> Optional[str]:
        return _validate_iso_date(v)

    @field_validator("status")
    @classmethod
    def valid_status(cls, v: str) -> str:
        if v not in {"Présent", "Absent", "Retard"}:
            raise ValueError("Statut invalide.")
        return v


class AttendanceEntry(BaseModel):
    student_id: int
    status: str
    reason: Optional[str] = Field(default=None, max_length=300)

    @field_validator("status")
    @classmethod
    def valid_status(cls, v: str) -> str:
        if v not in {"Présent", "Absent", "Retard"}:
            raise ValueError("Statut invalide.")
        return v


class AttendanceSheet(BaseModel):
    """A whole class's attendance for one day, possibly taken offline and sent later."""
    date: str
    entries: List[AttendanceEntry] = Field(min_length=1, max_length=300)

    @field_validator("date")
    @classmethod
    def valid_date(cls, v: str) -> str:
        return _validate_iso_date(v)


class PaymentRequest(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    method: str = Field(max_length=30)
    phone: str = Field(min_length=6, max_length=20)
    # Transaction ID of the Wave / Orange Money SMS (payment sent straight to the school's number)
    operator_ref: Optional[str] = Field(default=None, max_length=60)


class AlertRequest(BaseModel):
    student_id: int
    message: str = Field(min_length=1, max_length=1000)


class JustificationRequest(BaseModel):
    date: str
    text: str = Field(min_length=3, max_length=1000)

    @field_validator("date")
    @classmethod
    def valid_date(cls, v: str) -> str:
        return _validate_iso_date(v)


class ValidateJustificationRequest(BaseModel):
    approved: bool


class CashPaymentRequest(BaseModel):
    student_id: int
    amount: float = Field(gt=0, le=10_000_000)
    note: Optional[str] = Field(default=None, max_length=200)


class SchoolStatusUpdateRequest(BaseModel):
    """Super-admin: suspend / reactivate a school, change its plan or its expiry date (e.g. Entreprise)."""
    status: str
    plan: Optional[str] = None
    expires_at: Optional[str] = None

    @field_validator("status")
    @classmethod
    def valid_status(cls, v: str) -> str:
        if v not in {"Active", "Suspended"}:
            raise ValueError("Statut invalide (Active ou Suspended).")
        return v

    @field_validator("expires_at")
    @classmethod
    def valid_expiry(cls, v: Optional[str]) -> Optional[str]:
        return _validate_iso_date(v)

    @field_validator("plan")
    @classmethod
    def valid_plan(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in PLAN_LIMITS:
            raise ValueError("Forfait inconnu.")
        return v


class StudentImportItem(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    gender: Optional[str] = Field(default="M", max_length=10)
    birth_date: Optional[str] = Field(default=None, max_length=20)
    class_name: str = Field(min_length=1, max_length=40)
    parent_name: Optional[str] = Field(default=None, max_length=120)
    parent_phone: Optional[str] = Field(default=None, max_length=20)


class StudentImportRequest(BaseModel):
    students: List[StudentImportItem] = Field(max_length=2000)


# --------------------------------------------------------------------------- #
# Pedagogy: assignments, timetable, homework
# --------------------------------------------------------------------------- #
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class AssignmentCreate(BaseModel):
    teacher_user_id: str = Field(min_length=1, max_length=64)
    class_id: int
    subject: str = Field(min_length=1, max_length=80)


class TimetableSlotCreate(BaseModel):
    day: int = Field(ge=1, le=6)  # 1 = Monday ... 6 = Saturday
    start_time: str = Field(pattern=HHMM)
    end_time: str = Field(pattern=HHMM)
    subject: str = Field(min_length=1, max_length=80)
    room: Optional[str] = Field(default=None, max_length=40)
    teacher_user_id: Optional[str] = Field(default=None, max_length=64)


class HomeworkCreate(BaseModel):
    class_id: int
    subject: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=3, max_length=1000)
    due_date: str

    @field_validator("due_date")
    @classmethod
    def valid_date(cls, v: str) -> str:
        return _validate_iso_date(v)
