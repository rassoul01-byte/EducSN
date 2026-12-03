"""
Tuition finances: fee plans, payment schedule (échéancier), ledger and balance.

Model:
  * FeePlan (per class, or school default) -> schedule: registration fee then one
    monthly fee per month, each with a due date;
  * Payment rows are a ledger of real amounts: only 'Confirmé' money counts;
    'En attente' are Mobile Money requests awaiting the school's confirmation;
  * confirmed money is allocated to the schedule items oldest first: an item is
    paid, partially paid or due; it is overdue once its due date has passed.
Without any fee plan, a single annual fee of EDUCSN_TUITION_AMOUNT applies.
"""
import datetime
import secrets
from typing import List, Optional

from sqlalchemy.orm import Session

from config import settings
from database import platform_scope
import models_educsn as models
from services.school_year import school_year, start_year

TUITION_AMOUNT = settings.tuition_amount  # fallback annual fee when no plan is configured

TX_PENDING = "En attente"
TX_CONFIRMED = "Confirmé"
TX_REJECTED = "Rejeté"

MONTHS_FR = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août",
             "Septembre", "Octobre", "Novembre", "Décembre"]

_PREFIX = {"Wave": "WAVE", "Orange Money": "OM", "Cash": "CS", "Carte Bancaire": "CB"}


def fcfa(amount) -> str:
    """French formatting: 30000 -> '30 000 FCFA'."""
    return f"{round(amount or 0):,}".replace(",", " ") + " FCFA"


def new_reference(method: str) -> str:
    prefix = _PREFIX.get(method, "PAY")
    return f"TXN-{prefix}-{datetime.date.today():%Y%m%d}-{secrets.token_hex(4).upper()}"


# --------------------------------------------------------------------------- #
# Payments sent straight to a Wave / Orange Money number (no gateway)
# --------------------------------------------------------------------------- #
OPERATOR_REF_HELP = ("Saisissez l'ID de transaction du SMS de confirmation Wave ou Orange Money "
                     "(6 à 40 lettres ou chiffres).")


def normalize_operator_ref(value: Optional[str]) -> Optional[str]:
    """The transaction ID of the operator's SMS (Wave: 'T_ABC…', Orange Money: 'MP231203.1234.A12345'),
    upper-cased without spaces. None when it does not look like one."""
    ref = "".join((value or "").split()).upper()
    if not (6 <= len(ref) <= 40) or not all(c.isalnum() or c in "._-" for c in ref):
        return None
    return ref


def operator_ref_used(db: Session, method: str, ref: str) -> bool:
    """A transaction ID pays only once: any school's tuition or any subscription that is not
    rejected already carries it. Looked up across every school."""
    with platform_scope(db):
        for model in (models.Payment, models.SubscriptionInvoice):
            if db.query(model.id).filter(model.method == method, model.operator_ref == ref,
                                         model.status != TX_REJECTED).first():
                return True
    return False


def confirm_transaction(db: Session, tx: models.Payment, user: Optional[models.User]) -> None:
    """Marks money as received and gives it a receipt number (unique, sequential by id)."""
    tx.status = TX_CONFIRMED
    tx.confirmed_at = models.utcnow_naive()
    if user is not None and not tx.recorded_by:
        tx.recorded_by = user.id
    db.flush()  # the id is needed for the receipt number
    tx.receipt_number = f"REC-{datetime.date.today().year}-{tx.id:06d}"


# --------------------------------------------------------------------------- #
# Fee plans and schedule
# --------------------------------------------------------------------------- #
def plan_for(db: Session, school_id: str, class_id: Optional[int], year: str) -> Optional[models.FeePlan]:
    """Plan of the class for the year, otherwise the school's default plan."""
    q = db.query(models.FeePlan).filter(models.FeePlan.school_id == school_id, models.FeePlan.school_year == year)
    if class_id is not None:
        own = q.filter(models.FeePlan.class_id == class_id).first()
        if own:
            return own
    return q.filter(models.FeePlan.class_id.is_(None)).first()


def _due_date(year: int, month: int, day: int) -> datetime.date:
    return datetime.date(year, month, min(max(day, 1), 28))


def schedule(plan: Optional[models.FeePlan], year: str) -> List[dict]:
    first_year = start_year(year)
    if plan is None:
        return [{"label": "Scolarité annuelle", "amount": round(TUITION_AMOUNT),
                 "due_date": _due_date(first_year, 10, 5).isoformat()}]
    items = []
    if plan.registration_fee:
        items.append({"label": "Inscription", "amount": plan.registration_fee,
                      "due_date": _due_date(first_year, plan.first_month, plan.due_day).isoformat()})
    for i in range(plan.months if plan.monthly_fee else 0):
        index = plan.first_month - 1 + i
        y, m = first_year + index // 12, index % 12 + 1
        items.append({"label": f"Mensualité {MONTHS_FR[m]} {y}", "amount": plan.monthly_fee,
                      "due_date": _due_date(y, m, plan.due_day).isoformat()})
    return items


# --------------------------------------------------------------------------- #
# Student account
# --------------------------------------------------------------------------- #
def _tx_out(p: models.Payment) -> dict:
    return {"id": p.id, "date": p.date, "amount": p.amount, "method": p.method, "status": p.status,
            "reference": p.reference, "receipt_number": p.receipt_number, "note": p.note,
            "operator_ref": p.operator_ref}


def _payment_options(school: Optional[models.School]) -> dict:
    """How a parent can pay: online through the gateway, else on the school's own numbers."""
    return {
        "online": settings.payment_provider != "manual",
        "wave_phone": school.payment_wave_phone if school else None,
        "orange_money_phone": school.payment_om_phone if school else None,
        "school_phone": school.phone if school else None,
    }


def plans_of_school(db: Session, school_id: str, year: str) -> dict:
    """Every plan of the school for the year, by class (None = default plan)."""
    plans = db.query(models.FeePlan).filter(models.FeePlan.school_id == school_id, models.FeePlan.school_year == year)
    return {p.class_id: p for p in plans}


def pick_plan(plans: dict, class_id: Optional[int]) -> Optional[models.FeePlan]:
    return plans.get(class_id) or plans.get(None)


def student_account(db: Session, student: models.Student, today: Optional[datetime.date] = None) -> dict:
    today = today or datetime.date.today()
    year = school_year(today)
    plan = plan_for(db, student.school_id, student.class_id, year)
    txs = db.query(models.Payment).filter(models.Payment.student_id == student.id) \
        .order_by(models.Payment.id.asc()).all()
    return account_from(plan, txs, student.school, today, year)


def account_from(plan: Optional[models.FeePlan], txs: list, school: Optional[models.School],
                 today: datetime.date, year: str) -> dict:
    """The account of a student from data already read: txs oldest first (rows or Payment objects)."""
    items = schedule(plan, year)
    confirmed = [p for p in txs if p.status == TX_CONFIRMED]
    paid = round(sum(p.amount or 0 for p in confirmed))
    pending = round(sum(p.amount or 0 for p in txs if p.status == TX_PENDING))

    remaining = paid
    for item in items:
        item["paid"] = min(remaining, item["amount"])
        remaining -= item["paid"]
        item["remaining"] = item["amount"] - item["paid"]
        item["status"] = "Payé" if item["remaining"] == 0 else ("Partiel" if item["paid"] else "À payer")
        item["overdue"] = item["remaining"] > 0 and item["due_date"] < today.isoformat()

    total_due = sum(i["amount"] for i in items)
    due_to_date = sum(i["amount"] for i in items if i["due_date"] <= today.isoformat())
    overdue = max(0, due_to_date - paid)
    if total_due == 0 or paid >= total_due:
        status = "Payé"
    else:
        status = "Partiel" if paid > 0 else "Impayé"
    next_item = next((i for i in items if i["remaining"] > 0), None)
    last = confirmed[-1] if confirmed else None

    return {
        "school_year": year,
        "status": status,
        "up_to_date": overdue == 0,
        "total_due": total_due,
        "due_to_date": due_to_date,
        "paid": paid,
        "pending": pending,
        "balance": total_due - paid,           # negative = paid in advance
        "overdue_amount": overdue,
        "next_due": {"label": next_item["label"], "amount": next_item["remaining"],
                     "due_date": next_item["due_date"]} if next_item else None,
        "schedule": items,
        "transactions": [_tx_out(p) for p in reversed(txs)],
        "payment_options": _payment_options(school),
        # Last payment (kept for the screens that show it)
        "date": last.date if last else None,
        "method": last.method if last else None,
        "reference": last.reference if last else None,
        "receipt_number": last.receipt_number if last else None,
    }


def risk_payment_status(account: dict) -> str:
    """What matters for the dropout-risk indicator: being behind schedule."""
    if account["overdue_amount"] == 0:
        return "Payé"
    return "Partiel" if account["paid"] > 0 else "Impayé"
