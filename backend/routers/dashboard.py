"""Director / accountant dashboards: statistics, classes, dropout risk, alerts."""
import datetime


from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, school_id_of, get_accessible_student, ROLE_DIRECTOR, ROLE_ACCOUNTANT, STAFF_ROLES
from schemas.school import AlertRequest
from services.notifications import add_notification
from services.payments import TUITION_AMOUNT, DOSSIER_STATUSES
from services.risk import student_metrics

router = APIRouter(tags=["Tableau de bord"])


@router.get("/api/summary")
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


@router.get("/api/classes")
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


@router.get("/api/ai/dropout-risk")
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


@router.post("/api/ai/trigger-alert")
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
