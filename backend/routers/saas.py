"""SaaS super-admin console: schools and subscriptions."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, ROLE_SUPERADMIN, ROLE_DIRECTOR
from schemas.school import SchoolStatusUpdateRequest
from services import audit, subscriptions as subs, accounts, school_deletion
from services.notifications import add_notification
from services.plans import PLANS, PLAN_LIMITS, plan_name

router = APIRouter(tags=["Console SaaS"])


@router.get("/api/saas/schools")
def get_saas_schools(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_SUPERADMIN))):
    results = []
    changed = False
    # Two queries for the whole console, not two per school
    directors = {}
    for d in db.query(models.User).filter(models.User.role == ROLE_DIRECTOR).order_by(models.User.created_at.asc()):
        directors.setdefault(d.school_id, d)
    counts = dict(db.query(models.Student.school_id, func.count(models.Student.id)).group_by(models.Student.school_id).all())
    for s in db.query(models.School).order_by(models.School.name).all():
        changed |= subs.refresh(s)
        price = PLANS.get(s.subscription_plan, {}).get("monthly_price") or 0
        director = directors.get(s.id)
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
            "plan_name": plan_name(s.subscription_plan),
            "status": s.subscription_status or "Active",
            "status_label": subs.STATUS_LABELS.get(s.subscription_status, s.subscription_status),
            "expires_at": s.subscription_expires_at,
            # Monthly recurring revenue counts paying schools only (not trials, not expired ones)
            "monthly_value": price if s.subscription_status in (subs.ACTIVE, subs.PAST_DUE) else 0,
            "last_payment_ref": s.last_payment_ref,
            "student_count": counts.get(s.id, 0),
            "student_limit": s.student_limit or 200,
            "created_at": s.created_at or "",
        })
    if changed:
        db.commit()
    return results


@router.post("/api/saas/schools/{school_id}/director-code")
def director_activation_code(school_id: str, db: Session = Depends(get_db),
                             user: models.User = Depends(require_roles(ROLE_SUPERADMIN))):
    """A director who lost their password (or whose old password was retired) gets a one-time code
    from the EducSN console, as staff and families get theirs from the director."""
    director = db.query(models.User).filter(models.User.school_id == school_id, models.User.role == "director") \
        .order_by(models.User.created_at.asc()).first()
    if not director:
        raise HTTPException(status_code=404, detail="Directeur introuvable pour cet établissement.")
    code = accounts.issue_activation_code(director)
    audit.log(db, "saas.director_code", user, school_id=school_id, target_type="user", target_id=director.id)
    # The director is told: a code they did not ask for means someone is trying to take the account
    if director.phone:
        add_notification(db, director.phone,
                         "EDUCSN : un code d'activation vient d'être émis pour votre compte directeur par la console "
                         "EducSN. Si vous ne l'avez pas demandé, contactez EducSN immédiatement.",
                         kind="alert", school_id=school_id)
    db.commit()
    return {"identifier": director.email or director.phone, "activation_code": code,
            "expires_in_days": accounts.CODE_VALIDITY_DAYS}


@router.post("/api/saas/schools/{school_id}/update-status")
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

    if payload.plan:
        school.subscription_plan = payload.plan
        school.student_limit = PLAN_LIMITS[payload.plan]
    if payload.expires_at:
        school.subscription_expires_at = payload.expires_at
        school.subscription_reminder = None
    if payload.status == "Suspended":
        school.subscription_status = subs.SUSPENDED
    else:  # reactivation: the status follows the dates again (paid period, grace, read-only)
        if school.subscription_status in (subs.SUSPENDED, subs.TRIAL) and payload.expires_at:
            school.subscription_status = subs.ACTIVE
        elif school.subscription_status == subs.SUSPENDED:
            school.subscription_status = subs.ACTIVE
        subs.refresh(school)
    audit.log(db, "school.status", user, school_id=school.id, target_type="school", target_id=school.id,
              details={"status": school.subscription_status, "plan": school.subscription_plan,
                       "expires_at": school.subscription_expires_at})
    db.commit()

    director = db.query(models.User).filter(models.User.school_id == school.id, models.User.role == ROLE_DIRECTOR).first()
    if director and director.phone:
        add_notification(db, director.phone,
                         f"NOTIFICATION SAAS EDUCSN: Le statut de votre établissement {school.name} a été mis à jour : "
                         f"{subs.STATUS_LABELS.get(school.subscription_status, school.subscription_status)} "
                         f"(Forfait : {plan_name(school.subscription_plan)}).",
                         kind="saas", school_id=school.id)
        db.commit()
    return {"status": "success", "subscription_status": school.subscription_status,
            "message": f"Établissement {school.name} : {subs.STATUS_LABELS.get(school.subscription_status)}"}


class SchoolDeleteRequest(BaseModel):
    # The school's exact name, typed by the super-admin: a deletion is never one click away
    confirm_name: str = Field(min_length=1, max_length=200)


@router.post("/api/saas/schools/{school_id}/delete")
def delete_saas_school(
    school_id: str,
    payload: SchoolDeleteRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_SUPERADMIN)),
):
    """Deletes a school and ALL its data (a demo or test school, a school that left). Irreversible."""
    school = db.get(models.School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="Établissement non trouvé")
    if payload.confirm_name.strip() != (school.name or "").strip():
        raise HTTPException(status_code=400, detail="Le nom saisi ne correspond pas exactement à celui de l'établissement.")
    result = school_deletion.delete_school(db, school, user)
    db.commit()
    return {"status": "deleted", "name": result["name"],
            "removed": {k: v for k, v in result["removed"].items() if v}}
