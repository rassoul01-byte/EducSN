"""SaaS subscription lifecycle: trial, expiry, grace period, read-only mode, payments and reminders.

Timeline of a paid plan (`subscription_expires_at` = last day covered):

    Trial / Active --(expiry date passed)--> Past_Due (GRACE_DAYS, full access + warning)
                   --(grace over)----------> Expired (staff in read-only, the director can renew)

Freemium never expires. 'Suspended' is set by the super-admin only and blocks the school.
"""
import calendar
import datetime
from typing import Optional

from sqlalchemy.orm import Session

from database import platform_scope
import models_educsn as models
from services import audit
from services.notifications import SAAS_ADMIN_PHONE, add_notification
from config import settings
from services.payments import fcfa, new_reference
from services.plans import (
    GRACE_DAYS, PAID_PLANS, PLAN_LIMITS, REMINDER_DAYS, TRIAL_DAYS, plan_name, quote,
)

TRIAL, ACTIVE, PAST_DUE, EXPIRED, SUSPENDED = "Trial", "Active", "Past_Due", "Expired", "Suspended"
STATUS_LABELS = {TRIAL: "Essai gratuit", ACTIVE: "Actif", PAST_DUE: "Expiré (délai de grâce)",
                 EXPIRED: "Expiré (lecture seule)", SUSPENDED: "Suspendu"}
INV_PENDING, INV_CONFIRMED, INV_REJECTED = "En attente", "Confirmé", "Rejeté"
# Orange Money's menu code in Senegal: the payer chooses "Transfert" then types the number
OM_MENU_CODE = "#144#"


def pay_to() -> dict:
    """Where schools send their subscription: EducSN's own Wave and Orange Money numbers."""
    return {"Wave": settings.saas_wave_phone or SAAS_ADMIN_PHONE,
            "Orange Money": settings.saas_om_phone or SAAS_ADMIN_PHONE}


def today() -> datetime.date:
    return datetime.date.today()


def _parse(d: Optional[str]) -> Optional[datetime.date]:
    try:
        return datetime.date.fromisoformat(d) if d else None
    except ValueError:
        return None


def add_months(d: datetime.date, months: int) -> datetime.date:
    month = d.month - 1 + months
    year, month = d.year + month // 12, month % 12 + 1
    return datetime.date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def _director(db: Session, school: models.School) -> Optional[models.User]:
    return db.query(models.User).filter(models.User.school_id == school.id, models.User.role == "director") \
        .order_by(models.User.created_at.asc()).first()


# --------------------------------------------------------------------------- #
# Status
# --------------------------------------------------------------------------- #
def start_plan(school: models.School, plan: str, on: Optional[datetime.date] = None) -> None:
    """New school: freemium is active forever, a paid plan starts with a free trial."""
    school.subscription_plan = plan
    school.student_limit = PLAN_LIMITS[plan]
    if plan in PAID_PLANS:
        school.subscription_status = TRIAL
        school.subscription_expires_at = ((on or today()) + datetime.timedelta(days=TRIAL_DAYS - 1)).isoformat()
    else:
        school.subscription_status = ACTIVE
        school.subscription_expires_at = None


def effective_status(school: models.School, on: Optional[datetime.date] = None) -> str:
    stored = school.subscription_status or ACTIVE
    if stored == SUSPENDED:
        return SUSPENDED
    expires = _parse(school.subscription_expires_at)
    if school.subscription_plan not in PAID_PLANS or not expires:
        return ACTIVE if stored != TRIAL else TRIAL
    late = ((on or today()) - expires).days
    if late <= 0:
        return TRIAL if stored == TRIAL else ACTIVE
    return PAST_DUE if late <= GRACE_DAYS else EXPIRED


def refresh(school: models.School, on: Optional[datetime.date] = None) -> bool:
    """Stores the status computed from the dates. Returns True when it changed."""
    status = effective_status(school, on)
    if status != school.subscription_status:
        school.subscription_status = status
        return True
    return False


def is_read_only(school: Optional[models.School]) -> bool:
    return bool(school) and school.subscription_status == EXPIRED


def info(db: Session, school: models.School, with_invoices: bool = False) -> dict:
    expires = _parse(school.subscription_expires_at)
    status = school.subscription_status or ACTIVE
    out = {
        "plan": school.subscription_plan, "plan_name": plan_name(school.subscription_plan),
        "status": status, "status_label": STATUS_LABELS.get(status, status),
        "expires_at": school.subscription_expires_at,
        "days_left": (expires - today()).days if expires else None,
        "grace_ends_at": (expires + datetime.timedelta(days=GRACE_DAYS)).isoformat() if expires else None,
        "read_only": status == EXPIRED,
        "student_count": db.query(models.Student).filter(models.Student.school_id == school.id).count(),
        "student_limit": school.student_limit,
    }
    if with_invoices:
        out["pay_to"] = pay_to()
        out["om_menu_code"] = OM_MENU_CODE
        rows = db.query(models.SubscriptionInvoice).filter(models.SubscriptionInvoice.school_id == school.id) \
            .order_by(models.SubscriptionInvoice.id.desc()).limit(24).all()
        out["invoices"] = [invoice_out(i) for i in rows]
    return out


def invoice_out(i: models.SubscriptionInvoice) -> dict:
    return {"id": i.id, "school_id": i.school_id, "school_name": i.school.name if i.school else "",
            "plan": i.plan, "plan_name": plan_name(i.plan), "months": i.months, "amount": i.amount,
            "method": i.method, "payer_phone": i.payer_phone, "operator_ref": i.operator_ref,
            "reference": i.reference, "status": i.status,
            "period_start": i.period_start, "period_end": i.period_end,
            "date": i.created_at.strftime("%d/%m/%Y %H:%M") if i.created_at else ""}


# --------------------------------------------------------------------------- #
# Payments
# --------------------------------------------------------------------------- #
def create_invoice(db: Session, school: models.School, user: models.User, plan: str, months: int,
                   method: str, phone: str, operator_ref: Optional[str] = None) -> dict:
    """The director has sent the money to EducSN's number and gives the SMS transaction ID: the
    payment waits for the console to check it. The amount always comes from the catalogue."""
    amount = quote(plan, months)  # ValueError on unknown plan / duration
    number = pay_to()[method]
    ref = new_reference(method)
    inv = models.SubscriptionInvoice(school_id=school.id, plan=plan, months=months, amount=amount, method=method,
                                     payer_phone=phone, operator_ref=operator_ref, reference=ref,
                                     status=INV_PENDING, created_by=user.id)
    db.add(inv)
    school.last_payment_ref = ref
    audit.log(db, "subscription.payment_request", user, target_type="school", target_id=school.id,
              details={"plan": plan, "months": months, "amount": amount, "method": method, "reference": ref,
                       "operator_ref": operator_ref})
    with platform_scope(db):  # a message for the platform's inbox, not for this school
        add_notification(db, SAAS_ADMIN_PHONE,
                         f"PAIEMENT À VÉRIFIER : {fcfa(amount)} via {method} depuis le {phone} pour {school.name} "
                         f"({plan_name(plan)}, {months} mois). ID de transaction : {operator_ref or 'non fourni'}. "
                         f"Comparez avec le SMS reçu sur le {number}, puis confirmez dans la console.",
                         kind="saas")
        db.flush()
    return {"invoice": invoice_out(inv), "pay_to": number,
            "checkout_url": None, "ussd_code": OM_MENU_CODE if method == "Orange Money" else None,
            "message": f"Paiement de {fcfa(amount)} enregistré (ID {operator_ref or '—'}). EducSN le compare au SMS "
                       f"reçu sur le {number} ; votre abonnement est prolongé dès la vérification."}


def confirm_invoice(db: Session, inv: models.SubscriptionInvoice, admin: models.User, approved: bool) -> None:
    school = inv.school
    if not approved:
        inv.status = INV_REJECTED
        audit.log(db, "subscription.reject", admin, school_id=school.id, target_type="subscription_invoice",
                  target_id=inv.id, details={"reference": inv.reference})
        _notify_director(db, school, f"EDUCSN : votre paiement d'abonnement (Réf: {inv.reference}) n'a pas pu être "
                                     f"vérifié (ID de transaction introuvable ou montant différent). Contactez EducSN au {SAAS_ADMIN_PHONE}.")
        return

    # The paid period starts after the current one if it is still running (trial included).
    expires = _parse(school.subscription_expires_at)
    start = today()
    if expires and expires >= start and school.subscription_status != SUSPENDED:
        start = expires + datetime.timedelta(days=1)
    end = add_months(start, inv.months) - datetime.timedelta(days=1)

    inv.status, inv.period_start, inv.period_end = INV_CONFIRMED, start.isoformat(), end.isoformat()
    inv.confirmed_by, inv.confirmed_at = admin.id, models.utcnow_naive()
    school.subscription_plan = inv.plan
    school.student_limit = PLAN_LIMITS[inv.plan]
    school.subscription_expires_at = end.isoformat()
    school.subscription_status = ACTIVE
    school.subscription_reminder = None
    audit.log(db, "subscription.confirm", admin, school_id=school.id, target_type="subscription_invoice",
              target_id=inv.id, details={"reference": inv.reference, "plan": inv.plan, "until": end.isoformat()})
    _notify_director(db, school, f"EDUCSN : paiement reçu ({fcfa(inv.amount)}, Réf: {inv.reference}). "
                                 f"Forfait {plan_name(inv.plan)} actif jusqu'au {end.strftime('%d/%m/%Y')}. Merci !")


# --------------------------------------------------------------------------- #
# Daily job: statuses and reminders
# --------------------------------------------------------------------------- #
def _notify_director(db: Session, school: models.School, text: str) -> None:
    director = _director(db, school)
    if director and director.phone:
        add_notification(db, director.phone, text, kind="alert", school_id=school.id)


def run_daily(db: Session, on: Optional[datetime.date] = None) -> dict:
    """Updates every school's status and sends each reminder once (director, and EducSN on expiry)."""
    on = on or today()
    counts = {"checked": 0, "reminders": 0, "expired": 0}
    schools = db.query(models.School).filter(models.School.subscription_plan.in_(PAID_PLANS),
                                             models.School.subscription_expires_at.isnot(None)).all()
    for school in schools:
        counts["checked"] += 1
        refresh(school, on)
        expires = _parse(school.subscription_expires_at)
        if not expires or school.subscription_status == SUSPENDED:
            continue
        days_left = (expires - on).days
        event, text = None, None
        what = "votre essai gratuit" if school.subscription_status == TRIAL else "votre abonnement EducSN"
        if days_left in REMINDER_DAYS:
            event = str(days_left)
            text = (f"EDUCSN : {what} se termine le {expires.strftime('%d/%m/%Y')} (dans {days_left} jour(s)). "
                    f"Renouvelez depuis « Mon abonnement » pour éviter toute interruption.")
        elif school.subscription_status == PAST_DUE:
            event = "past_due"
            grace_end = expires + datetime.timedelta(days=GRACE_DAYS)
            text = (f"EDUCSN : {what} a expiré le {expires.strftime('%d/%m/%Y')}. Sans renouvellement, l'établissement "
                    f"passera en lecture seule le {(grace_end + datetime.timedelta(days=1)).strftime('%d/%m/%Y')}.")
        elif school.subscription_status == EXPIRED:
            event = "expired"
            text = ("EDUCSN : votre abonnement a expiré, l'établissement est en lecture seule. "
                    "Renouvelez depuis « Mon abonnement » pour retrouver toutes les fonctions.")
        key = f"{school.subscription_expires_at}:{event}"
        if event and school.subscription_reminder != key:
            school.subscription_reminder = key
            _notify_director(db, school, text)
            counts["reminders"] += 1
            if event == "expired":
                counts["expired"] += 1
                add_notification(db, SAAS_ADMIN_PHONE, f"ABONNEMENT EXPIRÉ : {school.name} est passé en lecture seule.",
                                 kind="saas")
    db.commit()
    return counts
