"""Director / accountant dashboards: statistics, classes, dropout risk, alerts."""
import datetime
from collections import Counter, defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import (
    require_roles, school_id_of, get_accessible_student, get_accessible_class, teacher_class_ids,
    ROLE_DIRECTOR, ROLE_ACCOUNTANT, ROLE_TEACHER, STAFF_ROLES,
)
from schemas.school import AlertRequest
from services.notifications import add_notification, send_after_action
from services.payments import TX_CONFIRMED
from services.school_metrics import STUDENT_LINKS, SchoolMetrics
from services.risk import ALERT_THRESHOLD, CRITERIA, method as risk_method
from services.grading import TERMS, class_ranking, weighted_average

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
    students = db.query(models.Student).filter(models.Student.school_id == school_id).all()
    data = SchoolMetrics(db, school_id)

    total_students = len(students)
    total_classes = db.query(models.Class).filter(models.Class.school_id == school_id).count()
    total_teachers = db.query(models.Teacher).filter(models.Teacher.school_id == school_id).count()

    term = school_current_term(db, school_id)
    student_averages = []
    for s in students:
        average = weighted_average(g for g in data.grades[s.id] if g.term == term) if s.class_id else None
        if average is not None:
            student_averages.append(average)
    # None = no data yet (shown as "—"), which is not the same as a real 0
    general_average = round(sum(student_averages) / len(student_averages), 2) if student_averages else None

    today = datetime.date.today()
    days = [(today - datetime.timedelta(days=i)) for i in range(6, -1, -1)]
    a = models.Attendance
    by_day = defaultdict(lambda: [0, 0])  # date -> [records, present]
    for date, status, count in db.query(a.date, a.status, func.count()).filter(
            a.school_id == school_id, a.date >= days[0].isoformat(), a.date <= today.isoformat()).group_by(a.date, a.status):
        by_day[date][0] += count
        by_day[date][1] += count if status == "Présent" else 0
    history = []
    for day in days:
        total, present = by_day[day.isoformat()]
        history.append({"date": day.strftime("%a %d %b"), "rate": round((present / total) * 100, 1) if total else 0.0})

    total_atts_cnt = sum(len(rows) for rows in data.attendances.values())
    presents = sum(1 for rows in data.attendances.values() for r in rows if r.status == "Présent")
    attendance_rate = round((presents / total_atts_cnt) * 100, 1) if total_atts_cnt else None

    # Finances: sum of every student's account (fee plans, confirmed money only)
    accounts = [data.account(s) for s in students]
    total_expected = sum(acc["total_due"] for acc in accounts)
    collected_from_students = sum(acc["paid"] for acc in accounts)
    # Money received for students deleted since then stays collected, but is no longer "due":
    # it counts in the total, not in the recovery rate of the current students.
    confirmed = [p for rows in data.payments.values() for p in rows if p.status == TX_CONFIRMED]
    total_collected = collected_from_students + round(sum(p.amount or 0 for p in data.payments[None] if p.status == TX_CONFIRMED))
    due_to_date = sum(acc["due_to_date"] for acc in accounts)
    total_overdue = sum(acc["overdue_amount"] for acc in accounts)
    students_overdue = sum(1 for acc in accounts if acc["overdue_amount"] > 0)
    recovery_rate = round((collected_from_students / total_expected) * 100, 1) if total_expected > 0 else None
    methods = Counter(p.method for p in confirmed)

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
            "Wave": methods["Wave"],
            "Orange Money": methods["Orange Money"],
            "Espèces": methods["Cash"],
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
    classes = classes.order_by(models.Class.name).all()
    class_ids = [c.id for c in classes]

    s, a, g = models.Student, models.Attendance, models.Grade
    headcount = dict(db.query(s.class_id, func.count()).filter(s.class_id.in_(class_ids)).group_by(s.class_id).all())
    attendance = defaultdict(lambda: [0, 0])  # class -> [records, present]
    for cid, status, count in db.query(s.class_id, a.status, func.count()).join(s, a.student_id == s.id) \
            .filter(s.class_id.in_(class_ids)).group_by(s.class_id, a.status):
        attendance[cid][0] += count
        attendance[cid][1] += count if status == "Présent" else 0
    grades_by_student = defaultdict(list)
    class_of = {}
    for row in db.query(s.class_id, g.student_id, g.subject, g.score, g.coefficient, g.kind).join(s, g.student_id == s.id) \
            .filter(s.class_id.in_(class_ids), g.term == term):
        grades_by_student[row.student_id].append(row)
        class_of[row.student_id] = row.class_id
    averages_by_class = defaultdict(list)
    for student_id, grades in grades_by_student.items():
        average = weighted_average(grades)
        if average is not None:
            averages_by_class[class_of[student_id]].append(average)

    results = []
    for c in classes:
        averages = averages_by_class[c.id]
        records, presents = attendance[c.id]
        results.append({
            "id": c.id,
            "name": c.name,
            "level": c.level,
            "room": c.room,
            "headcount": headcount.get(c.id, 0),
            "average": round(sum(averages) / len(averages), 2) if averages else None,
            "term": term,
            "attendance_rate": round((presents / records) * 100, 1) if records else 0.0,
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
    school_id = school_id_of(user)
    data = SchoolMetrics(db, school_id)
    for s in db.query(models.Student).options(*STUDENT_LINKS).filter(models.Student.school_id == school_id).all():
        m = data.metrics(s)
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
