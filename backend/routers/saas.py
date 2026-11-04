"""SaaS super-admin console: schools and subscriptions."""
import datetime


from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, ROLE_SUPERADMIN, ROLE_DIRECTOR
from schemas.auth import PLAN_LIMITS
from schemas.school import SchoolStatusUpdateRequest
from services import audit
from services.notifications import add_notification

router = APIRouter(tags=["Console SaaS"])


@router.get("/api/saas/schools")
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

    school.subscription_status = payload.status
    if payload.plan:
        school.subscription_plan = payload.plan
        school.student_limit = PLAN_LIMITS[payload.plan]
    if payload.status == "Active":
        school.subscription_expires_at = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    audit.log(db, "school.status", user, school_id=school.id, target_type="school", target_id=school.id,
              details={"status": payload.status, "plan": school.subscription_plan})
    db.commit()

    director = db.query(models.User).filter(models.User.school_id == school.id, models.User.role == ROLE_DIRECTOR).first()
    if director and director.phone:
        add_notification(db, director.phone,
                         f"NOTIFICATION SAAS EDUCSN: Le statut de votre établissement {school.name} a été mis à jour : "
                         f"{payload.status} (Forfait : {school.subscription_plan.upper()}).",
                         kind="saas", school_id=school.id)
        db.commit()
    return {"status": "success", "message": f"Statut de l'établissement {school.name} mis à jour : {payload.status}"}
