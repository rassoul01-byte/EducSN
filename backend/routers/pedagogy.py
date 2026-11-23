"""Grades, attendance and absence justifications."""
import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import require_roles, school_id_of, get_accessible_student, teacher_teaches, ROLE_DIRECTOR, ROLE_TEACHER, ROLE_PARENT
from schemas.school import GradeCreate, AttendanceCreate, AttendanceSheet, JustificationRequest, ValidateJustificationRequest
from services import audit
from services.grading import current_term
from services.notifications import add_notification, send_after_action

router = APIRouter(tags=["Pédagogie"])


@router.post("/api/grades")
def add_grade(
    payload: GradeCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER)),
):
    student = get_accessible_student(db, payload.student_id, user)
    if user.role == ROLE_TEACHER and not teacher_teaches(user, student.class_id, payload.subject):
        raise HTTPException(status_code=403, detail="Vous n'enseignez pas cette matière dans cette classe.")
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


# A sheet kept on a phone without network can arrive days later, but not from far away:
# beyond these limits the phone's clock or the sheet is wrong.
SHEET_MAX_AGE_DAYS = 30
SHEET_MAX_AHEAD_DAYS = 1  # a phone slightly ahead of the server around midnight


@router.post("/api/attendance/sheet")
def save_attendance_sheet(
    payload: AttendanceSheet,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER)),
):
    """
    Records a class's attendance in one all-or-nothing request. Safe to send again (a phone
    retries when it never got the answer): each student keeps one record per day, and the
    parent is only alerted when the student becomes absent, so a retry alerts nobody twice.
    """
    today = datetime.date.today()
    day = datetime.date.fromisoformat(payload.date)
    if day > today + datetime.timedelta(days=SHEET_MAX_AHEAD_DAYS):
        raise HTTPException(status_code=422, detail="La date de cet appel est dans le futur.")
    if day < today - datetime.timedelta(days=SHEET_MAX_AGE_DAYS):
        raise HTTPException(status_code=422, detail=f"Cet appel date de plus de {SHEET_MAX_AGE_DAYS} jours.")

    # Every student is checked first: one refused student refuses the whole sheet
    rows = [(get_accessible_student(db, e.student_id, user), e) for e in payload.entries]
    newly_absent = []
    for student, entry in rows:
        existing = db.query(models.Attendance).filter(
            models.Attendance.student_id == student.id, models.Attendance.date == payload.date
        ).first()
        reason = entry.reason if entry.status != "Présent" else None
        if existing:
            was_absent = existing.status == "Absent"
            existing.status, existing.reason = entry.status, reason
        else:
            was_absent = False
            db.add(models.Attendance(
                school_id=student.school_id, student_id=student.id, date=payload.date,
                status=entry.status, reason=reason, term=current_term(db, student.id),
            ))
        if entry.status == "Absent" and not was_absent:
            newly_absent.append(student)
    db.commit()

    for student in newly_absent:
        if student.parent and student.parent.phone:
            add_notification(db, student.parent.phone,
                             f"ALERTE ABSENCE EDUCSN: Votre enfant {student.first_name} {student.last_name} "
                             f"a été signalé absent le {payload.date}.",
                             kind="absence", school_id=student.school_id, student_id=student.id)
    if newly_absent:
        db.commit()
        send_after_action(db, newly_absent[0].school_id)
    return {"status": "success", "date": payload.date, "saved": len(rows), "newly_absent": len(newly_absent)}


@router.post("/api/students/{student_id}/justification")
def submit_justification(
    student_id: int,
    payload: JustificationRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT)),
):
    student = get_accessible_student(db, student_id, user)
    # One record per student and day, whatever was recorded (a late arrival can be justified too)
    attendance = db.query(models.Attendance).filter(
        models.Attendance.student_id == student.id,
        models.Attendance.date == payload.date,
    ).first()
    if not attendance:
        attendance = models.Attendance(
            school_id=student.school_id, student_id=student.id, date=payload.date,
            status="Absent", reason=payload.text, term=current_term(db, student.id),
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
