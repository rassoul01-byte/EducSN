"""Director / accountant dashboards: statistics, classes, dropout risk, alerts."""
import datetime


from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import (
    require_roles, school_id_of, get_accessible_student, get_accessible_class, teacher_class_ids,
    ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER, STAFF_ROLES,
)
from schemas.school import AlertRequest
from services.notifications import add_notification, send_after_action
from services.payments import TX_CONFIRMED, student_account
from services.risk import ALERT_THRESHOLD, CRITERIA, method as risk_method, student_metrics
from services.grading import TERMS, class_ranking

router = APIRouter(tags=["Tableau de bord"])


def school_current_term(db: Session, school_id: str) -> str:
    """Period of the most recent mark entered in the school."""
    last = db.query(models.Grade.term).filter(models.Grade.school_id == school_id) \
        .order_by(models.Grade.date.desc(), models.Grade.id.desc()).first()
    return last[0] if last and last[0] else TERMS[0]


@router.get("/api/classes/{class_id}/ranking")
def get_class_ranking(
    class_id: int,
    term: Optional[str] = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF_ROLES)),
):
    """Class ranking for a period (weighted averages, ties share the rank)."""
    cls = get_accessible_class(db, class_id, user)
    if term is not None and term not in TERMS:
        raise HTTPException(status_code=422, detail="Période inconnue.")
    term = term or school_current_term(db, school_id_of(user))
    return {"class_id": cls.id, "class_name": cls.name, "term": term, "ranking": class_ranking(db, cls.id, term)}


@router.get("/api/summary")
def get_summary(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    school_id = school_id_of(user)
    q_students = db.query(models.Student).filter(models.Student.school_id == school_id)
    q_atts = db.query(models.Attendance).filter(models.Attendance.school_id == school_id)
    q_payments = db.query(models.Payment).filter(
        models.Payment.school_id == school_id, models.Payment.status == TX_CONFIRMED
    )

    total_students = q_students.count()
    total_classes = db.query(models.Class).filter(models.Class.school_id == school_id).count()
    total_teachers = db.query(models.Teacher).filter(models.Teacher.school_id == school_id).count()

    term = school_current_term(db, school_id)
    student_averages = [r["average"] for c in db.query(models.Class.id).filter(models.Class.school_id == school_id).all()
                        for r in class_ranking(db, c[0], term)]
    # None = no data yet (shown as "—"), which is not the same as a real 0
    general_average = round(sum(student_averages) / len(student_averages), 2) if student_averages else None

    total_atts_cnt = q_atts.count()
    presents = q_atts.filter(models.Attendance.status == "Présent").count()
    attendance_rate = round((presents / total_atts_cnt) * 100, 1) if total_atts_cnt else None

    # Finances: sum of every student's account (fee plans, confirmed money only)
    accounts = [student_account(db, s) for s in q_students.all()]
    total_expected = sum(a["total_due"] for a in accounts)
    collected_from_students = sum(a["paid"] for a in accounts)
    # Money received for students deleted since then stays collected, but is no longer "due":
    # it counts in the total, not in the recovery rate of the current students.
    total_collected = collected_from_students + round(sum(
        p.amount or 0 for p in q_payments.filter(models.Payment.student_id.is_(None))))
    due_to_date = sum(a["due_to_date"] for a in accounts)
    total_overdue = sum(a["overdue_amount"] for a in accounts)
    students_overdue = sum(1 for a in accounts if a["overdue_amount"] > 0)
    recovery_rate = round((collected_from_students / total_expected) * 100, 1) if total_expected > 0 else None

    paid = q_payments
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
        "term": term,
        "attendance_rate": attendance_rate,
        "recovery_rate": recovery_rate,
        "total_collected": total_collected,
        "total_expected": total_expected,
        "due_to_date": due_to_date,
        "total_overdue": total_overdue,
        "students_overdue": students_overdue,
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
    term = school_current_term(db, school_id)
    results = []
    classes = db.query(models.Class).filter(models.Class.school_id == school_id)
    if user.role == ROLE_TEACHER:
        classes = classes.filter(models.Class.id.in_(teacher_class_ids(user) or {-1}))
    for c in classes.order_by(models.Class.name).all():
        students_count = db.query(models.Student).filter(models.Student.class_id == c.id).count()
        averages = [r["average"] for r in class_ranking(db, c.id, term)]
        atts = db.query(models.Attendance.status).join(models.Student, models.Attendance.student_id == models.Student.id) \
            .filter(models.Student.class_id == c.id).all()
        presents = sum(1 for a in atts if a[0] == "Présent")
        results.append({
            "id": c.id,
            "name": c.name,
            "level": c.level,
            "room": c.room,
            "headcount": students_count,
            "average": round(sum(averages) / len(averages), 2) if averages else None,
            "term": term,
            "attendance_rate": round((presents / len(atts)) * 100, 1) if atts else 0.0,
        })
    return results


@router.get("/api/risk/method")
def get_risk_method(user: models.User = Depends(require_roles(*STAFF_ROLES))):
    """Criteria, weights and thresholds of the dropout-risk indicator (shown next to the scores)."""
    return risk_method()


@router.get("/api/risk/students")
def get_dropout_risk(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    """Students whose risk indicator reaches the alert threshold, highest first, with the reasons."""
    risk_list = []
    for s in db.query(models.Student).filter(models.Student.school_id == school_id_of(user)).all():
        m = student_metrics(db, s)
        if m["risk_score"] < ALERT_THRESHOLD:
            continue
        # Reasons use exactly the data that fed the score
        factors = []
        if m["unjustified"] > 0:
            factors.append(f"{m['unjustified']} absence(s) non justifiée(s)")
        if m["avg"] is not None and m["avg"] < 10.0:
            factors.append(f"Moyenne faible ({m['avg']}/20)")
        if s.previous_term_avg is not None and m["avg"] is not None and s.previous_term_avg - m["avg"] > 3.0:
            factors.append(f"Moyenne en baisse ({s.previous_term_avg} → {m['avg']})")
        if m["risk_payment"] == "Impayé":
            factors.append("Frais échus non réglés")
        elif m["risk_payment"] == "Partiel":
            factors.append("Frais échus partiellement réglés")
        if s.has_disciplinary_history:
            factors.append("Antécédent disciplinaire")
        if not factors:  # name the criterion that weighs the most
            top = max(m["breakdown"], key=m["breakdown"].get)
            factors.append(CRITERIA[top][0])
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
            "factors": ", ".join(factors),
            "breakdown": m["breakdown"],
            "parent_phone": s.parent.phone if s.parent else None,
        })
    risk_list.sort(key=lambda x: x["risk_score"], reverse=True)
    return risk_list


@router.post("/api/risk/alert")
def trigger_alert(
    payload: AlertRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_ACCOUNTANT)),
):
    student = get_accessible_student(db, payload.student_id, user)
    if not student.parent or not student.parent.phone:
        raise HTTPException(status_code=404, detail="Parent non renseigné pour cet élève.")
    add_notification(db, student.parent.phone, f"ALERTE DIRECTION EDUCSN: {payload.message}",
                     kind="alert", school_id=student.school_id, student_id=student.id)
    db.commit()
    send_after_action(db, student.school_id)
    return {"status": "success", "message": f"Alerte urgente envoyée au parent de {student.first_name}."}
