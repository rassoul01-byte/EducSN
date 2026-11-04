import os
import re
import datetime
import secrets
import logging
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db, SessionLocal
import models_educsn as models
import security
import auth_routes
import payment_routes
import whatsapp_service
import team_routes
import accounts
import seed_educsn
from deps import (
    get_current_user, require_roles, school_id_of, get_accessible_student,
    ROLE_SUPERADMIN, ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER, ROLE_PARENT, ROLE_STUDENT,
    STAFF_ROLES, ALL_SCHOOL_ROLES,
)
from notifications import add_notification, notifications_db, SAAS_ADMIN_PHONE
from payments_core import (
    TUITION_AMOUNT, DOSSIER_STATUSES, get_dossier, apply_installment, new_reference,
)

logger = logging.getLogger("educsn")


def bootstrap_superadmin():
    """Creates the SaaS super-admin account from environment variables (if set)."""
    email = (os.getenv("SUPERADMIN_EMAIL") or "").strip().lower()
    password = os.getenv("SUPERADMIN_PASSWORD") or ""
    if not email or not password:
        logger.warning("SUPERADMIN_EMAIL / SUPERADMIN_PASSWORD absents : aucun compte super-admin créé.")
        return
    db = SessionLocal()
    try:
        if not db.query(models.User).filter(models.User.email == email).first():
            db.add(models.User(
                email=email,
                password_hash=security.hash_password(password),
                full_name="Super Admin EducSN",
                phone=None,  # the SaaS inbox is keyed by SAAS_ADMIN_PHONE, not by this account
                role=ROLE_SUPERADMIN,
                school_id=None,
            ))
            db.commit()
            logger.info("Compte super-admin créé pour %s", email)
    except IntegrityError:
        db.rollback()  # created concurrently by another instance
    finally:
        db.close()


_started = False


def startup():
    """Applies pending migrations and creates the super-admin. Idempotent and cheap
    once done; also called explicitly on Vercel where ASGI lifespan may not run."""
    global _started
    if _started:
        return
    seed_educsn.init_db()  # Alembic migrations, never drops data
    bootstrap_superadmin()
    _started = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    startup()
    yield


app = FastAPI(title="EDUCSN School Platform API", version="2.1.0", lifespan=lifespan)

app.include_router(auth_routes.router)
app.include_router(payment_routes.router)
app.include_router(whatsapp_service.router)
app.include_router(team_routes.router)

# CORS: explicit origins only. Auth uses a Bearer header, so no credentials/cookies.
_origins = [o.strip() for o in os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_iso_date(v: Optional[str]) -> Optional[str]:
    if v is None:
        return v
    if not ISO_DATE.match(v):
        raise ValueError("Date attendue au format AAAA-MM-JJ.")
    datetime.date.fromisoformat(v)
    return v


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------
class GradeCreate(BaseModel):
    student_id: int
    subject: str = Field(min_length=1, max_length=80)
    score: float = Field(ge=0, le=20)
    coefficient: int = Field(default=1, ge=1, le=10)
    comment: Optional[str] = Field(default=None, max_length=500)
    term: str = Field(default="Trimestre 1", max_length=30)


class AttendanceCreate(BaseModel):
    student_id: int
    date: Optional[str] = None
    status: str
    reason: Optional[str] = Field(default=None, max_length=300)
    term: str = Field(default="Trimestre 1", max_length=30)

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


class PaymentRequest(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    method: str = Field(max_length=30)
    phone: str = Field(min_length=6, max_length=20)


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


class ConfigureInstallmentsRequest(BaseModel):
    total_installments: int = Field(ge=1, le=12)


class CashPaymentRequest(BaseModel):
    student_id: int
    amount: float = Field(gt=0, le=10_000_000)


class SchoolStatusUpdateRequest(BaseModel):
    status: str
    plan: Optional[str] = None

    @field_validator("status")
    @classmethod
    def valid_status(cls, v: str) -> str:
        if v not in {"Active", "Suspended", "Pending_Payment", "Expired"}:
            raise ValueError("Statut invalide.")
        return v

    @field_validator("plan")
    @classmethod
    def valid_plan(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in auth_routes.PLAN_LIMITS:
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


# ---------------------------------------------------------------------------
# Business helpers
# ---------------------------------------------------------------------------
def calculate_risk_score(s, avg, unjustified_absences, payment_status, total_atts_count):
    """Weighted heuristic (assiduité 40 %, performance 35 %, financier 15 %, historique 10 %)."""
    if total_atts_count > 0:
        att_rate = ((total_atts_count - unjustified_absences) / total_atts_count) * 100.0
    else:
        att_rate = 100.0
    assiduite_score = 100.0 - att_rate

    if avg is not None:
        performance_score = min(max((20.0 - avg) * 5.0, 0.0), 100.0)
        if s.previous_term_avg is not None and (s.previous_term_avg - avg) > 3.0:
            performance_score = min(performance_score + 30.0, 100.0)
    else:
        performance_score = 0.0

    if payment_status == "Impayé":
        financier_score = 100.0
    elif payment_status == "Partiel":
        financier_score = 50.0
    else:
        financier_score = 0.0

    historique_score = 100.0 if s.has_disciplinary_history else 0.0

    risk_score = round(assiduite_score * 0.40 + performance_score * 0.35 + financier_score * 0.15 + historique_score * 0.10, 1)
    return risk_score, {
        "assiduite": round(assiduite_score * 0.40, 1),
        "performance": round(performance_score * 0.35, 1),
        "financier": round(financier_score * 0.15, 1),
        "historique": round(historique_score * 0.10, 1),
    }


def risk_level_of(score: float) -> str:
    if score >= 70.0:
        return "Élevé"
    if score >= 40.0:
        return "Modéré"
    return "Faible"


def student_metrics(db: Session, s: models.Student) -> dict:
    grades = db.query(models.Grade.score).filter(models.Grade.student_id == s.id).all()
    avg = round(sum(g[0] for g in grades) / len(grades), 2) if grades else None
    atts = db.query(models.Attendance).filter(models.Attendance.student_id == s.id).all()
    total_absences = sum(1 for a in atts if a.status == "Absent")
    unjustified = sum(1 for a in atts if a.status == "Absent" and not a.is_justified)
    att_rate = round(((len(atts) - total_absences) / len(atts)) * 100, 1) if atts else 0.0
    dossier = get_dossier(db, s, create=False)
    payment_status = dossier.status if dossier else "Impayé"
    risk_score, breakdown = calculate_risk_score(s, avg, unjustified, payment_status, len(atts))
    return {
        "avg": avg, "atts": atts, "total_absences": total_absences, "unjustified": unjustified,
        "att_rate": att_rate, "dossier": dossier, "payment_status": payment_status,
        "risk_score": risk_score, "breakdown": breakdown, "risk_level": risk_level_of(risk_score),
    }


def phone_allowed_for(db: Session, user: models.User, phone: str) -> bool:
    """Who may read/clear the simulated SMS inbox of a phone number."""
    if user.role == ROLE_SUPERADMIN:
        return phone == SAAS_ADMIN_PHONE
    if user.phone and phone == user.phone:
        return True
    q = db.query(models.Parent).filter(models.Parent.phone == phone, models.Parent.school_id == user.school_id)
    if user.role == ROLE_PARENT:
        return q.filter(models.Parent.user_id == user.id).first() is not None
    if user.role in (ROLE_DIRECTOR, ROLE_ACCOUNTANT):
        return q.first() is not None
    return False


# ---------------------------------------------------------------------------
# Director / staff dashboards
# ---------------------------------------------------------------------------
@app.get("/api/summary")
def get_summary(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    school_id = school_id_of(user)
    q_students = db.query(models.Student).filter(models.Student.school_id == school_id)
    q_atts = db.query(models.Attendance).filter(models.Attendance.school_id == school_id)
    q_payments = db.query(models.Payment).filter(
        models.Payment.school_id == school_id, models.Payment.status.in_(DOSSIER_STATUSES)
    )

    total_students = q_students.count()
    total_classes = db.query(models.Class).filter(models.Class.school_id == school_id).count()
    total_teachers = db.query(models.Teacher).filter(models.Teacher.school_id == school_id).count()

    grades = db.query(models.Grade.score).filter(models.Grade.school_id == school_id).all()
    general_average = round(sum(g[0] for g in grades) / len(grades), 2) if grades else 0.0

    total_atts_cnt = q_atts.count()
    presents = q_atts.filter(models.Attendance.status == "Présent").count()
    attendance_rate = round((presents / total_atts_cnt) * 100, 1) if total_atts_cnt else 0.0

    total_expected = total_students * TUITION_AMOUNT
    payments = q_payments.all()
    total_collected = sum(
        p.amount if p.status == "Payé"
        else (p.amount / p.total_installments * p.paid_installments) if p.status == "Partiel" and p.total_installments
        else 0.0
        for p in payments
    )
    recovery_rate = round((total_collected / total_expected) * 100, 1) if total_expected > 0 else 0.0

    paid = q_payments.filter(models.Payment.status.in_(["Payé", "Partiel"]))
    history = []
    today = datetime.date.today()
    for i in range(6, -1, -1):
        day_str = (today - datetime.timedelta(days=i)).isoformat()
        day_total = q_atts.filter(models.Attendance.date == day_str).count()
        day_presents = q_atts.filter(models.Attendance.date == day_str, models.Attendance.status == "Présent").count()
        history.append({
            "date": (today - datetime.timedelta(days=i)).strftime("%a %d %b"),
            "rate": round((day_presents / day_total) * 100, 1) if day_total else 0.0,
        })

    return {
        "total_students": total_students,
        "total_classes": total_classes,
        "total_teachers": total_teachers,
        "general_average": general_average,
        "attendance_rate": attendance_rate,
        "recovery_rate": recovery_rate,
        "total_collected": total_collected,
        "total_expected": total_expected,
        "payments_by_method": {
            "Wave": paid.filter(models.Payment.method == "Wave").count(),
            "Orange Money": paid.filter(models.Payment.method == "Orange Money").count(),
            "Espèces": paid.filter(models.Payment.method == "Cash").count(),
        },
        "attendance_history": history,
    }


@app.get("/api/classes")
def get_classes(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF_ROLES)),
):
    school_id = school_id_of(user)
    results = []
    for c in db.query(models.Class).filter(models.Class.school_id == school_id).all():
        students_count = db.query(models.Student).filter(models.Student.class_id == c.id).count()
        grades = db.query(models.Grade.score).join(models.Student, models.Grade.student_id == models.Student.id) \
            .filter(models.Student.class_id == c.id).all()
        atts = db.query(models.Attendance.status).join(models.Student, models.Attendance.student_id == models.Student.id) \
            .filter(models.Student.class_id == c.id).all()
        presents = sum(1 for a in atts if a[0] == "Présent")
        results.append({
            "id": c.id,
            "name": c.name,
            "level": c.level,
            "room": c.room,
            "headcount": students_count,
            "average": round(sum(g[0] for g in grades) / len(grades), 2) if grades else None,
            "attendance_rate": round((presents / len(atts)) * 100, 1) if atts else 0.0,
        })
    return results


@app.get("/api/students")
def get_students(
    query: Optional[str] = None,
    class_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF_ROLES)),
):
    school_id = school_id_of(user)
    q = db.query(models.Student).join(models.Class, models.Student.class_id == models.Class.id) \
        .filter(models.Student.school_id == school_id)
    if query:
        search = f"%{query[:80]}%"
        q = q.filter(
            models.Student.first_name.like(search)
            | models.Student.last_name.like(search)
            | models.Student.student_number.like(search)
        )
    if class_id:
        q = q.filter(models.Student.class_id == class_id)

    results = []
    for s in q.order_by(models.Student.last_name.asc()).all():
        m = student_metrics(db, s)
        results.append({
            "id": s.id,
            "first_name": s.first_name,
            "last_name": s.last_name,
            "name": f"{s.first_name} {s.last_name}",
            "student_number": s.student_number,
            "class_name": s.school_class.name if s.school_class else "",
            "class_id": s.class_id,
            "average": m["avg"],
            "attendance_rate": m["att_rate"],
            "absences": m["total_absences"],
            "unjustified_absences": m["unjustified"],
            "payment_status": m["payment_status"],
            "risk_score": m["risk_score"],
            "risk_level": m["risk_level"],
            "parent_phone": s.parent.phone if s.parent else None,
            "parent_name": s.parent.name if s.parent else None,
        })
    return results


@app.get("/api/me/students")
def get_my_students(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT, ROLE_STUDENT)),
):
    """Children linked to a parent account, or the student linked to a student account."""
    q = db.query(models.Student).filter(models.Student.school_id == school_id_of(user))
    if user.role == ROLE_PARENT:
        q = q.join(models.Parent, models.Student.parent_id == models.Parent.id).filter(models.Parent.user_id == user.id)
    else:
        q = q.filter(models.Student.user_id == user.id)
    return [
        {"id": s.id, "name": f"{s.first_name} {s.last_name}", "class_name": s.school_class.name if s.school_class else ""}
        for s in q.all()
    ]


@app.get("/api/students/{student_id}")
def get_student_detail(
    student_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    student = get_accessible_student(db, student_id, user)
    m = student_metrics(db, student)

    grades = db.query(models.Grade).filter(models.Grade.student_id == student.id).order_by(models.Grade.date.desc()).all()
    atts = sorted(m["atts"], key=lambda a: a.date or "", reverse=True)
    dossier = m["dossier"]
    parent = student.parent

    return {
        "id": student.id,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "name": f"{student.first_name} {student.last_name}",
        "student_number": student.student_number,
        "birth_date": student.birth_date,
        "class_id": student.class_id,
        "class_name": student.school_class.name if student.school_class else "",
        "photo_url": student.photo_url,
        "parent": {
            "id": parent.id if parent else None,
            "name": parent.name if parent else "Non renseigné",
            "phone": parent.phone if parent else "Non renseigné",
            "email": parent.email if parent else "Non renseigné",
        },
        "average": m["avg"],
        "attendance_rate": m["att_rate"],
        "absences_count": m["total_absences"],
        "unjustified_absences_count": m["unjustified"],
        "grades": [
            {"id": g.id, "subject": g.subject, "score": g.score, "coefficient": g.coefficient,
             "date": g.date, "term": g.term, "comment": g.comment}
            for g in grades
        ],
        "attendances": [
            {"id": a.id, "date": a.date, "status": a.status, "reason": a.reason, "is_justified": a.is_justified,
             "justification_status": a.justification_status, "justification_text": a.justification_text}
            for a in atts
        ],
        "payment": {
            "status": dossier.status if dossier else "Impayé",
            "amount": dossier.amount if dossier else TUITION_AMOUNT,
            "date": dossier.date if dossier else None,
            "method": dossier.method if dossier else None,
            "reference": dossier.reference if dossier else None,
            "total_installments": dossier.total_installments if dossier else 1,
            "paid_installments": dossier.paid_installments if dossier else 0,
        },
        "risk_score": m["risk_score"],
        "risk_level": m["risk_level"],
        "risk_breakdown": m["breakdown"],
        "has_disciplinary_history": student.has_disciplinary_history,
        "previous_term_avg": student.previous_term_avg,
    }


@app.post("/api/grades")
def add_grade(
    payload: GradeCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER)),
):
    student = get_accessible_student(db, payload.student_id, user)
    db.add(models.Grade(
        school_id=student.school_id,
        student_id=student.id,
        subject=payload.subject,
        score=payload.score,
        coefficient=payload.coefficient,
        comment=payload.comment,
        term=payload.term,
        date=datetime.date.today().isoformat(),
    ))
    db.commit()

    if student.parent and student.parent.phone:
        add_notification(student.parent.phone,
                         f"INFO EDUCSN: Votre enfant {student.first_name} a reçu une note de {payload.score}/20 "
                         f"en {payload.subject} (Coeff: {payload.coefficient}).")
    return {"status": "success", "message": "Note enregistrée avec succès"}


@app.post("/api/attendance")
def add_attendance(
    payload: AttendanceCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER)),
):
    student = get_accessible_student(db, payload.student_id, user)
    att_date = payload.date or datetime.date.today().isoformat()

    existing = db.query(models.Attendance).filter(
        models.Attendance.student_id == student.id, models.Attendance.date == att_date
    ).first()
    if existing:
        existing.status = payload.status
        existing.reason = payload.reason
    else:
        db.add(models.Attendance(
            school_id=student.school_id, student_id=student.id, date=att_date,
            status=payload.status, reason=payload.reason, term=payload.term,
        ))
    db.commit()

    if payload.status == "Absent" and student.parent and student.parent.phone:
        add_notification(student.parent.phone,
                         f"ALERTE ABSENCE EDUCSN: Votre enfant {student.first_name} {student.last_name} "
                         f"a été signalé absent le {att_date}.")
    return {"status": "success", "message": "Présence enregistrée"}


# ---------------------------------------------------------------------------
# Payments (tuition)
# ---------------------------------------------------------------------------
@app.post("/api/payments/{student_id}/pay")
def pay_fees(
    student_id: int,
    payload: PaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT, ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    """
    Records a Mobile Money payment REQUEST. Nothing is marked as paid here: the
    transaction stays 'En attente' until the school (or, later, a signed operator
    webhook) confirms it via POST /api/v1/payments/{reference}/confirm.
    """
    student = get_accessible_student(db, student_id, user)
    if payload.method not in ("Wave", "Orange Money"):
        raise HTTPException(status_code=400, detail="Moyen de paiement non supporté.")

    ref = new_reference(payload.method)
    db.add(models.Payment(
        school_id=student.school_id,
        student_id=student.id,
        amount=payload.amount,
        date=datetime.date.today().isoformat(),
        status="En attente",
        method=payload.method,
        reference=ref,
    ))
    db.commit()

    return {
        "status": "pending",
        "message": f"Demande de paiement de {payload.amount:,.0f} FCFA via {payload.method} enregistrée. "
                   f"Elle sera validée par l'établissement après réception des fonds.",
        "reference": ref,
    }


@app.post("/api/payments/{student_id}/configure-installments")
def configure_installments(
    student_id: int,
    payload: ConfigureInstallmentsRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    student = get_accessible_student(db, student_id, user)
    dossier = get_dossier(db, student, create=True)
    dossier.total_installments = payload.total_installments
    dossier.paid_installments = 0
    dossier.status = "Impayé"
    dossier.date = None
    dossier.reference = None
    dossier.method = None
    db.commit()
    return {"status": "success", "message": f"Scolarité configurée en {payload.total_installments} tranches."}


@app.post("/api/payments/cash")
def pay_cash(
    payload: CashPaymentRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_ACCOUNTANT, ROLE_DIRECTOR)),
):
    """Cash received in person at the school counter: recorded immediately by staff."""
    student = get_accessible_student(db, payload.student_id, user)
    dossier = get_dossier(db, student, create=True)
    ref = new_reference("Cash")
    apply_installment(dossier, "Cash", ref)
    db.commit()

    if student.parent and student.parent.phone:
        add_notification(student.parent.phone,
                         f"REÇU CASH EDUCSN: Paiement de {payload.amount:,.0f} FCFA pour la scolarité de "
                         f"{student.first_name} enregistré au secrétariat. Réf: {ref}.")
    return {"status": "success", "message": f"Paiement Cash de {payload.amount:,.0f} FCFA enregistré avec succès.", "reference": ref}


# ---------------------------------------------------------------------------
# Dropout risk & alerts
# ---------------------------------------------------------------------------
@app.get("/api/ai/dropout-risk")
def get_dropout_risk(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    risk_list = []
    for s in db.query(models.Student).filter(models.Student.school_id == school_id_of(user)).all():
        m = student_metrics(db, s)
        if m["risk_score"] < 40.0:
            continue
        factors = []
        if m["avg"] is not None and m["avg"] < 10.0:
            factors.append(f"Moyenne faible ({m['avg']}/20)")
        if m["unjustified"] > 0:
            factors.append(f"Absentéisme non justifié ({m['unjustified']} cours)")
        if m["payment_status"] == "Impayé":
            factors.append("Retard de paiement de scolarité")
        elif m["payment_status"] == "Partiel":
            factors.append("Scolarité partiellement impayée")
        if s.has_disciplinary_history:
            factors.append("Antécédent disciplinaire")
        risk_list.append({
            "student_id": s.id,
            "name": f"{s.first_name} {s.last_name}",
            "class_name": s.school_class.name if s.school_class else "",
            "average": m["avg"],
            "absences": m["total_absences"],
            "unjustified_absences": m["unjustified"],
            "attendance_rate": m["att_rate"],
            "risk_score": m["risk_score"],
            "risk_level": m["risk_level"],
            "factors": ", ".join(factors) if factors else "Facteurs multiples",
            "parent_phone": s.parent.phone if s.parent else None,
        })
    risk_list.sort(key=lambda x: x["risk_score"], reverse=True)
    return risk_list


@app.post("/api/ai/trigger-alert")
def trigger_alert(
    payload: AlertRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    student = get_accessible_student(db, payload.student_id, user)
    if not student.parent or not student.parent.phone:
        raise HTTPException(status_code=404, detail="Parent non renseigné pour cet élève.")
    add_notification(student.parent.phone, f"ALERTE DIRECTION EDUCSN: {payload.message}")
    return {"status": "success", "message": f"Alerte urgente envoyée au parent de {student.first_name}."}


# ---------------------------------------------------------------------------
# Simulated SMS inbox
# ---------------------------------------------------------------------------
@app.get("/api/notifications/me")
def get_my_notifications(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if user.role == ROLE_SUPERADMIN:
        return notifications_db.get(SAAS_ADMIN_PHONE, [])
    return notifications_db.get(user.phone, []) if user.phone else []


@app.get("/api/notifications/{phone}")
def get_notifications(phone: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not phone_allowed_for(db, user, phone):
        raise HTTPException(status_code=403, detail="Accès refusé à cette boîte de notifications.")
    return notifications_db.get(phone, [])


@app.post("/api/notifications/{phone}/clear")
def clear_notifications(phone: str, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    if not phone_allowed_for(db, user, phone):
        raise HTTPException(status_code=403, detail="Accès refusé à cette boîte de notifications.")
    notifications_db[phone] = []
    return {"status": "success", "message": "Notifications vidées"}


# ---------------------------------------------------------------------------
# Absence justifications
# ---------------------------------------------------------------------------
@app.post("/api/students/{student_id}/justification")
def submit_justification(
    student_id: int,
    payload: JustificationRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT)),
):
    student = get_accessible_student(db, student_id, user)
    attendance = db.query(models.Attendance).filter(
        models.Attendance.student_id == student.id,
        models.Attendance.date == payload.date,
        models.Attendance.status == "Absent",
    ).first()
    if not attendance:
        attendance = models.Attendance(
            school_id=student.school_id, student_id=student.id, date=payload.date,
            status="Absent", reason=payload.text, term="Trimestre 1",
        )
        db.add(attendance)

    attendance.justification_text = payload.text
    attendance.justification_status = "Pending"
    attendance.is_justified = False  # until the director validates it
    db.commit()
    return {"status": "success", "message": "Justificatif soumis à l'établissement."}


@app.get("/api/director/justifications")
def get_pending_justifications(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    pending = db.query(models.Attendance).join(models.Student, models.Attendance.student_id == models.Student.id).filter(
        models.Attendance.justification_status == "Pending",
        models.Student.school_id == school_id_of(user),
    ).all()
    return [
        {
            "attendance_id": a.id,
            "student_id": a.student_id,
            "student_name": f"{a.student.first_name} {a.student.last_name}",
            "class_name": a.student.school_class.name if a.student.school_class else "",
            "date": a.date,
            "text": a.justification_text or (f"Absence pour {a.reason}" if a.reason else "Motif d'absence transmis par la famille"),
        }
        for a in pending
    ]


@app.post("/api/director/justifications/{attendance_id}/validate")
def validate_justification(
    attendance_id: int,
    payload: ValidateJustificationRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    attendance = db.query(models.Attendance).filter(models.Attendance.id == attendance_id).first()
    if not attendance or not attendance.student or str(attendance.student.school_id) != school_id_of(user):
        raise HTTPException(status_code=404, detail="Absence non trouvée")

    attendance.justification_status = "Approved" if payload.approved else "Rejected"
    attendance.is_justified = payload.approved
    db.commit()

    student = attendance.student
    if student.parent and student.parent.phone:
        add_notification(student.parent.phone,
                         f"INFO DIRECTION EDUCSN: Le justificatif d'absence pour {student.first_name} du {attendance.date} "
                         f"a été {'ACCEPTÉ' if payload.approved else 'REFUSÉ'} par la direction.")
    verdict = "validé" if payload.approved else "rejeté"
    return {"status": "success", "message": f"Justificatif {verdict} pour l'absence du {attendance.date}."}


# ---------------------------------------------------------------------------
# Timetable / homework (static content for now, but authenticated & scoped)
# ---------------------------------------------------------------------------
def _check_class(db: Session, class_id: int, user: models.User):
    c = db.query(models.Class).filter(models.Class.id == class_id, models.Class.school_id == school_id_of(user)).first()
    if not c:
        raise HTTPException(status_code=404, detail="Classe non trouvée.")


@app.get("/api/timetable/{class_id}")
def get_timetable(class_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES))):
    _check_class(db, class_id, user)
    return [
        {"day": "Lundi", "hours": "08h - 10h", "subject": "Mathématiques", "room": "Salle B1"},
        {"day": "Lundi", "hours": "10h - 12h", "subject": "Français", "room": "Salle B1"},
        {"day": "Mardi", "hours": "08h - 10h", "subject": "Histoire-Géographie", "room": "Salle B1"},
        {"day": "Mardi", "hours": "10h - 12h", "subject": "Anglais", "room": "Salle B1"},
        {"day": "Mercredi", "hours": "08h - 12h", "subject": "Sciences de la Vie et de la Terre", "room": "Labo A"},
        {"day": "Jeudi", "hours": "08h - 10h", "subject": "Français", "room": "Salle B1"},
        {"day": "Jeudi", "hours": "10h - 12h", "subject": "Mathématiques", "room": "Salle B1"},
        {"day": "Vendredi", "hours": "08h - 10h", "subject": "Anglais", "room": "Salle B1"},
        {"day": "Vendredi", "hours": "10h - 12h", "subject": "Éducation Physique et Sportive", "room": "Terrain Sport"},
    ]


@app.get("/api/homework/{class_id}")
def get_homework(class_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES))):
    _check_class(db, class_id, user)
    return [
        {"subject": "Mathématiques", "due_date": "Demain", "description": "Exercices 4 et 5 page 120 sur le calcul littéral.", "status": "À faire"},
        {"subject": "Français", "due_date": "Dans 3 jours", "description": "Lecture des chapitres 3 et 4 du roman 'Une si longue lettre'.", "status": "À faire"},
        {"subject": "Histoire-Géographie", "due_date": "La semaine prochaine", "description": "Réviser la leçon sur la géographie du Sénégal pour le contrôle.", "status": "En cours"},
    ]


# ---------------------------------------------------------------------------
# SaaS super-admin console
# ---------------------------------------------------------------------------
@app.get("/api/saas/schools")
def get_saas_schools(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_SUPERADMIN))):
    results = []
    for s in db.query(models.School).all():
        director = db.query(models.User).filter(models.User.school_id == s.id, models.User.role == ROLE_DIRECTOR).first()
        results.append({
            "id": str(s.id),
            "name": s.name,
            "slug": s.slug,
            "phone": s.phone or "",
            "address": s.address or "",
            "director_name": director.full_name if director else "",
            "director_email": director.email if director else "",
            "director_phone": (director.phone if director and director.phone else s.phone) or "",
            "plan": s.subscription_plan or "basic",
            "status": s.subscription_status or "Active",
            "last_payment_ref": s.last_payment_ref,
            "student_count": db.query(models.Student).filter(models.Student.school_id == s.id).count(),
            "student_limit": s.student_limit or 200,
            "created_at": s.created_at or "",
        })
    return results


@app.post("/api/saas/schools/{school_id}/update-status")
def update_saas_school_status(
    school_id: str,
    payload: SchoolStatusUpdateRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_SUPERADMIN)),
):
    """Super-admin activates a school after checking the payment on the merchant account."""
    school = db.query(models.School).filter(models.School.id == school_id).first()
    if not school:
        raise HTTPException(status_code=404, detail="Établissement non trouvé")

    school.subscription_status = payload.status
    if payload.plan:
        school.subscription_plan = payload.plan
        school.student_limit = auth_routes.PLAN_LIMITS[payload.plan]
    if payload.status == "Active":
        school.subscription_expires_at = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    db.commit()

    director = db.query(models.User).filter(models.User.school_id == school.id, models.User.role == ROLE_DIRECTOR).first()
    if director and director.phone:
        add_notification(director.phone,
                         f"NOTIFICATION SAAS EDUCSN: Le statut de votre établissement {school.name} a été mis à jour : "
                         f"{payload.status} (Forfait : {school.subscription_plan.upper()}).")
    return {"status": "success", "message": f"Statut de l'établissement {school.name} mis à jour : {payload.status}"}


# ---------------------------------------------------------------------------
# Bulk student import (tenant taken from the token, never from the URL)
# ---------------------------------------------------------------------------
@app.post("/api/students/import")
def import_students_batch(
    payload: StudentImportRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    school = user.school
    existing_count = db.query(models.Student).filter(models.Student.school_id == school.id).count()
    limit = school.student_limit or 0
    if limit and existing_count + len(payload.students) > limit:
        raise HTTPException(
            status_code=400,
            detail=f"Limite du forfait atteinte : {existing_count} élèves inscrits, {len(payload.students)} à importer, "
                   f"maximum {limit}. Passez à un forfait supérieur.",
        )

    created_students = []
    year = datetime.date.today().year
    for idx, item in enumerate(payload.students, start=1):
        c = db.query(models.Class).filter(models.Class.school_id == school.id, models.Class.name == item.class_name).first()
        if not c:
            c = models.Class(school_id=school.id, name=item.class_name, level=item.class_name.split()[0], room="Salle 01")
            db.add(c)
            db.flush()

        parent = None
        parent_phone = accounts.normalize_phone(item.parent_phone)
        if parent_phone:
            parent = db.query(models.Parent).filter(
                models.Parent.school_id == school.id, models.Parent.phone == parent_phone
            ).first()
        if not parent:
            parent = models.Parent(
                school_id=school.id,
                name=item.parent_name or f"Parent {item.last_name}",
                phone=parent_phone,
                email=None,
            )
            db.add(parent)
            db.flush()

        db.add(models.Student(
            school_id=school.id,
            first_name=item.first_name,
            last_name=item.last_name,
            student_number=f"SC-{year}-{existing_count + idx:04d}-{secrets.token_hex(2).upper()}",
            birth_date=item.birth_date,
            class_id=c.id,
            parent_id=parent.id,
            has_disciplinary_history=False,
            previous_term_avg=None,
        ))
        created_students.append(f"{item.first_name} {item.last_name} ({item.class_name})")

    db.commit()
    return {
        "status": "success",
        "message": f"{len(created_students)} élève(s) importé(s) avec succès dans les classes !",
        "imported_count": len(created_students),
        "students": created_students,
    }
