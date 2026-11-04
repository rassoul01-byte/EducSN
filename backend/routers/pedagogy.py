"""Grades, attendance, absence justifications, timetable and homework."""
import datetime


from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, school_id_of, get_accessible_student, ROLE_DIRECTOR, ROLE_TEACHER, ROLE_PARENT, ALL_SCHOOL_ROLES
from schemas.school import GradeCreate, AttendanceCreate, JustificationRequest, ValidateJustificationRequest
from services import audit
from services.notifications import add_notification, send_after_action

router = APIRouter(tags=["Pédagogie"])


@router.post("/api/grades")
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
        kind=payload.kind,
        date=datetime.date.today().isoformat(),
    ))
    audit.log(db, "grade.create", user, target_type="student", target_id=student.id,
              details={"subject": payload.subject, "score": payload.score, "coefficient": payload.coefficient,
                       "term": payload.term, "kind": payload.kind})
    db.commit()

    if student.parent and student.parent.phone:
        add_notification(db, student.parent.phone,
                         f"INFO EDUCSN: Votre enfant {student.first_name} a reçu une note de {payload.score}/20 "
                         f"en {payload.subject} (Coeff: {payload.coefficient}).",
                         kind="grade", school_id=student.school_id, student_id=student.id)
        db.commit()
    return {"status": "success", "message": "Note enregistrée avec succès"}


@router.post("/api/attendance")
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
        add_notification(db, student.parent.phone,
                         f"ALERTE ABSENCE EDUCSN: Votre enfant {student.first_name} {student.last_name} "
                         f"a été signalé absent le {att_date}.",
                         kind="absence", school_id=student.school_id, student_id=student.id)
        db.commit()
        send_after_action(db, student.school_id)
    return {"status": "success", "message": "Présence enregistrée"}


@router.post("/api/students/{student_id}/justification")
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


@router.get("/api/director/justifications")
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


@router.post("/api/director/justifications/{attendance_id}/validate")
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
    audit.log(db, "justification.approve" if payload.approved else "justification.reject", user,
              target_type="attendance", target_id=attendance.id,
              details={"student_id": attendance.student_id, "date": attendance.date})
    db.commit()

    student = attendance.student
    if student.parent and student.parent.phone:
        add_notification(db, student.parent.phone,
                         f"INFO DIRECTION EDUCSN: Le justificatif d'absence pour {student.first_name} du {attendance.date} "
                         f"a été {'ACCEPTÉ' if payload.approved else 'REFUSÉ'} par la direction.",
                         kind="info", school_id=student.school_id, student_id=student.id)
        db.commit()
    verdict = "validé" if payload.approved else "rejeté"
    return {"status": "success", "message": f"Justificatif {verdict} pour l'absence du {attendance.date}."}


def _check_class(db: Session, class_id: int, user: models.User):
    c = db.query(models.Class).filter(models.Class.id == class_id, models.Class.school_id == school_id_of(user)).first()
    if not c:
        raise HTTPException(status_code=404, detail="Classe non trouvée.")


@router.get("/api/timetable/{class_id}")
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


@router.get("/api/homework/{class_id}")
def get_homework(class_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES))):
    _check_class(db, class_id, user)
    return [
        {"subject": "Mathématiques", "due_date": "Demain", "description": "Exercices 4 et 5 page 120 sur le calcul littéral.", "status": "À faire"},
        {"subject": "Français", "due_date": "Dans 3 jours", "description": "Lecture des chapitres 3 et 4 du roman 'Une si longue lettre'.", "status": "À faire"},
        {"subject": "Histoire-Géographie", "due_date": "La semaine prochaine", "description": "Réviser la leçon sur la géographie du Sénégal pour le contrôle.", "status": "En cours"},
    ]
