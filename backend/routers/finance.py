"""Fee plans (grilles de frais) and accounting exports."""
import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, school_id_of, get_accessible_class, ROLE_DIRECTOR, ROLE_ACCOUNTANT
from services import audit
from services.accounts import normalize_phone
from services.payments import plan_for, schedule
from services.school_metrics import STUDENT_LINKS, SchoolMetrics
from services.school_year import school_year

router = APIRouter(tags=["Finances"])


class PaymentAccountsRequest(BaseModel):
    wave_phone: Optional[str] = Field(default=None, max_length=20)
    orange_money_phone: Optional[str] = Field(default=None, max_length=20)


def _accounts_out(school: models.School) -> dict:
    return {"wave_phone": school.payment_wave_phone, "orange_money_phone": school.payment_om_phone}


def _account_number(value: Optional[str], label: str) -> Optional[str]:
    if not (value or "").strip():
        return None
    number = normalize_phone(value)
    if not number:
        raise HTTPException(status_code=422, detail=f"Numéro {label} invalide.")
    return number


@router.get("/api/finance/payment-accounts")
def get_payment_accounts(db: Session = Depends(get_db),
                         user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT))):
    """Numbers on which the school receives Mobile Money (shown to the parents)."""
    return _accounts_out(db.get(models.School, school_id_of(user)))


@router.post("/api/finance/payment-accounts")
def save_payment_accounts(payload: PaymentAccountsRequest, db: Session = Depends(get_db),
                          user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    """Director only, and audited: changing these numbers changes where parents send money."""
    school = db.get(models.School, school_id_of(user))
    before = _accounts_out(school)
    school.payment_wave_phone = _account_number(payload.wave_phone, "Wave")
    school.payment_om_phone = _account_number(payload.orange_money_phone, "Orange Money")
    audit.log(db, "school.payment_accounts", user, target_type="school", target_id=school.id,
              details={"before": before, "after": _accounts_out(school)})
    db.commit()
    return _accounts_out(school)


class FeePlanRequest(BaseModel):
    class_id: Optional[int] = None  # None = default plan of the school
    registration_fee: int = Field(ge=0, le=5_000_000)
    monthly_fee: int = Field(ge=0, le=5_000_000)
    months: int = Field(ge=1, le=12)
    first_month: int = Field(ge=1, le=12)
    due_day: int = Field(ge=1, le=28)


def _plan_out(plan: Optional[models.FeePlan], year: str) -> Optional[dict]:
    if plan is None:
        return None
    items = schedule(plan, year)
    return {
        "id": plan.id, "class_id": plan.class_id, "registration_fee": plan.registration_fee,
        "monthly_fee": plan.monthly_fee, "months": plan.months, "first_month": plan.first_month,
        "due_day": plan.due_day, "total": sum(i["amount"] for i in items),
    }


@router.get("/api/fees/plans")
def list_fee_plans(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT))):
    school_id = school_id_of(user)
    year = school_year()
    default = plan_for(db, school_id, None, year)
    classes = db.query(models.Class).filter(models.Class.school_id == school_id).order_by(models.Class.name).all()
    rows = []
    for c in classes:
        own = db.query(models.FeePlan).filter(models.FeePlan.school_id == school_id, models.FeePlan.class_id == c.id,
                                              models.FeePlan.school_year == year).first()
        effective = schedule(own or default, year)
        rows.append({"class_id": c.id, "class_name": c.name, "own_plan": _plan_out(own, year),
                     "uses_default": own is None, "total": sum(i["amount"] for i in effective)})
    return {"school_year": year, "default_plan": _plan_out(default, year), "classes": rows}


@router.post("/api/fees/plans")
def save_fee_plan(
    payload: FeePlanRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    school_id = school_id_of(user)
    year = school_year()
    if payload.class_id is not None and not db.query(models.Class).filter(
            models.Class.id == payload.class_id, models.Class.school_id == school_id).first():
        raise HTTPException(status_code=404, detail="Classe non trouvée.")
    plan = db.query(models.FeePlan).filter(
        models.FeePlan.school_id == school_id, models.FeePlan.school_year == year,
        models.FeePlan.class_id.is_(None) if payload.class_id is None else models.FeePlan.class_id == payload.class_id,
    ).first()
    if plan is None:
        plan = models.FeePlan(school_id=school_id, class_id=payload.class_id, school_year=year)
        db.add(plan)
    for field in ("registration_fee", "monthly_fee", "months", "first_month", "due_day"):
        setattr(plan, field, getattr(payload, field))
    audit.log(db, "fees.plan", user, target_type="class" if payload.class_id else "school",
              target_id=payload.class_id or school_id, details=payload.model_dump())
    db.commit()
    return {"status": "success", "plan": _plan_out(plan, year)}


@router.post("/api/fees/plans/{class_id}/reset")
def reset_class_plan(class_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    """The class goes back to the school's default plan."""
    get_accessible_class(db, class_id, user)  # 404 for a class of another school
    plan = db.query(models.FeePlan).filter(models.FeePlan.school_id == school_id_of(user),
                                           models.FeePlan.class_id == class_id,
                                           models.FeePlan.school_year == school_year()).first()
    if plan:
        db.delete(plan)
        audit.log(db, "fees.plan_reset", user, target_type="class", target_id=class_id)
        db.commit()
    return {"status": "success"}


# --------------------------------------------------------------------------- #
# Exports (CSV for Excel: ';' separator, UTF-8 with BOM so that accents display)
# --------------------------------------------------------------------------- #
def _safe_cell(value):
    """Neutralises spreadsheet formulas (CSV injection): '=cmd|...' typed as a name must stay text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _csv_response(rows, header, filename: str) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(header)
    writer.writerows([_safe_cell(v) for v in row] for row in rows)
    return Response(content="﻿" + buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _students(db: Session, user: models.User):
    return db.query(models.Student).options(*STUDENT_LINKS).filter(models.Student.school_id == school_id_of(user)) \
        .order_by(models.Student.last_name, models.Student.first_name).all()


@router.get("/api/finance/export/balances.csv")
def export_balances(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT))):
    rows = []
    data = SchoolMetrics(db, school_id_of(user))
    for s in _students(db, user):
        a = data.account(s)
        rows.append([s.student_number, s.last_name, s.first_name, s.school_class.name if s.school_class else "",
                     s.parent.name if s.parent else "", s.parent.phone if s.parent else "",
                     a["total_due"], a["paid"], a["balance"], a["overdue_amount"], a["pending"], a["status"]])
    header = ["Matricule", "Nom", "Prénom", "Classe", "Parent", "Téléphone parent", "Dû (année)", "Payé",
              "Reste à payer", "En retard", "En attente de confirmation", "Statut"]
    return _csv_response(rows, header, f"soldes_scolarite_{school_year().replace(' ', '')}.csv")


@router.get("/api/finance/export/transactions.csv")
def export_transactions(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT))):
    # Outer join: the money received for a deleted student stays in the journal, without a name
    q = db.query(models.Payment, models.Student).outerjoin(models.Student, models.Payment.student_id == models.Student.id) \
        .filter(models.Payment.school_id == school_id_of(user)).order_by(models.Payment.id.asc())
    rows = [[p.date, p.receipt_number or "", p.reference or "", f"{s.last_name} {s.first_name}" if s else "Élève supprimé",
             s.school_class.name if s and s.school_class else "", p.method or "", p.amount, p.status, p.note or ""]
            for p, s in q.all()]
    header = ["Date", "N° reçu", "Référence", "Élève", "Classe", "Mode", "Montant (FCFA)", "Statut", "Note"]
    return _csv_response(rows, header, "journal_encaissements.csv")
