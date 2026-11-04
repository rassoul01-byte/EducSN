"""Teaching assignments, weekly timetable and homework (cahier de textes).

* The director assigns each subject of a class to one teacher, builds the timetable
  and can manage everything.
* A teacher only sees their classes, gives homework for the subjects they teach there
  and can delete their own homework.
* Parents and students read the timetable and homework of their (child's) class.
"""
import datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import (
    require_roles, school_id_of, get_accessible_class, subject_key, teacher_teaches,
    ROLE_DIRECTOR, ROLE_TEACHER, ALL_SCHOOL_ROLES,
)
from schemas.school import AssignmentCreate, TimetableSlotCreate, HomeworkCreate
from services import audit

router = APIRouter(tags=["Emploi du temps & devoirs"])

DAYS = {1: "Lundi", 2: "Mardi", 3: "Mercredi", 4: "Jeudi", 5: "Vendredi", 6: "Samedi"}


def _clean(subject: str) -> str:
    return " ".join(subject.split())


def _teacher_of_school(db: Session, user_id: str, school_id: str) -> models.User:
    teacher = db.get(models.User, user_id)
    if not teacher or teacher.role != ROLE_TEACHER or str(teacher.school_id) != school_id:
        raise HTTPException(status_code=404, detail="Enseignant non trouvé.")
    return teacher


def _assignment_out(a: models.TeachingAssignment) -> dict:
    return {"id": a.id, "class_id": a.class_id, "class_name": a.school_class.name if a.school_class else "",
            "subject": a.subject, "teacher_user_id": a.teacher_user_id,
            "teacher_name": a.teacher.full_name if a.teacher else ""}


# --------------------------------------------------------------------------- #
# Assignments
# --------------------------------------------------------------------------- #
@router.get("/api/pedagogy/assignments")
def list_assignments(db: Session = Depends(get_db),
                     user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER))):
    """Director: every assignment of the school (+ teachers and classes for the form). Teacher: their own."""
    school_id = school_id_of(user)
    q = db.query(models.TeachingAssignment).filter(models.TeachingAssignment.school_id == school_id)
    if user.role == ROLE_TEACHER:
        q = q.filter(models.TeachingAssignment.teacher_user_id == user.id)
    out = {"assignments": [_assignment_out(a) for a in q.all()]}
    out["assignments"].sort(key=lambda a: (a["class_name"], a["subject"]))
    if user.role == ROLE_DIRECTOR:
        out["teachers"] = [{"id": t.id, "name": t.full_name, "active": bool(t.is_active)} for t in db.query(models.User).filter(
            models.User.school_id == school_id, models.User.role == ROLE_TEACHER).order_by(models.User.full_name)]
        out["classes"] = [{"id": c.id, "name": c.name} for c in db.query(models.Class).filter(
            models.Class.school_id == school_id).order_by(models.Class.name)]
    return out


@router.post("/api/pedagogy/assignments")
def create_assignment(payload: AssignmentCreate, db: Session = Depends(get_db),
                      user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    school_id = school_id_of(user)
    teacher = _teacher_of_school(db, payload.teacher_user_id, school_id)
    cls = get_accessible_class(db, payload.class_id, user)
    subject = _clean(payload.subject)
    for a in db.query(models.TeachingAssignment).filter(models.TeachingAssignment.class_id == cls.id):
        if subject_key(a.subject) == subject_key(subject):
            who = a.teacher.full_name if a.teacher else "un autre enseignant"
            raise HTTPException(status_code=409, detail=f"{a.subject} en {cls.name} est déjà confiée à {who}.")
    a = models.TeachingAssignment(school_id=school_id, teacher_user_id=teacher.id, class_id=cls.id, subject=subject)
    db.add(a)
    audit.log(db, "assignment.create", user, target_type="class", target_id=cls.id,
              details={"teacher": teacher.full_name, "subject": subject})
    db.commit()
    return _assignment_out(a)


@router.post("/api/pedagogy/assignments/{assignment_id}/delete")
def delete_assignment(assignment_id: int, db: Session = Depends(get_db),
                      user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    a = db.get(models.TeachingAssignment, assignment_id)
    if not a or str(a.school_id) != school_id_of(user):
        raise HTTPException(status_code=404, detail="Affectation non trouvée.")
    audit.log(db, "assignment.delete", user, target_type="class", target_id=a.class_id,
              details={"teacher_user_id": a.teacher_user_id, "subject": a.subject})
    db.delete(a)
    db.commit()
    return {"status": "success"}


# --------------------------------------------------------------------------- #
# Timetable
# --------------------------------------------------------------------------- #
def _slot_out(s: models.TimetableSlot) -> dict:
    return {"id": s.id, "day_index": s.day, "day": DAYS.get(s.day, ""), "start_time": s.start_time,
            "end_time": s.end_time, "hours": f"{s.start_time} - {s.end_time}", "subject": s.subject,
            "room": s.room or "", "teacher_name": s.teacher.full_name if s.teacher else ""}


def _sorted(slots: List[models.TimetableSlot]) -> List[models.TimetableSlot]:
    return sorted(slots, key=lambda s: (s.day, s.start_time))


@router.get("/api/timetable/teacher/me")
def my_timetable(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_TEACHER))):
    """The teacher's week: every slot they teach, in all their classes."""
    rows = db.query(models.TimetableSlot, models.Class.name).join(
        models.Class, models.TimetableSlot.class_id == models.Class.id).filter(
        models.TimetableSlot.teacher_user_id == user.id).all()
    out = []
    for slot, class_name in sorted(rows, key=lambda r: (r[0].day, r[0].start_time)):
        item = _slot_out(slot)
        item.update(class_id=slot.class_id, class_name=class_name)
        out.append(item)
    return out


@router.get("/api/timetable/{class_id}")
def get_timetable(class_id: int, db: Session = Depends(get_db),
                  user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES))):
    cls = get_accessible_class(db, class_id, user)
    slots = db.query(models.TimetableSlot).filter(models.TimetableSlot.class_id == cls.id).all()
    return [_slot_out(s) for s in _sorted(slots)]


@router.post("/api/timetable/{class_id}/slots")
def add_slot(class_id: int, payload: TimetableSlotCreate, db: Session = Depends(get_db),
             user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    cls = get_accessible_class(db, class_id, user)
    school_id = school_id_of(user)
    if payload.start_time >= payload.end_time:
        raise HTTPException(status_code=422, detail="L'heure de fin doit être après l'heure de début.")
    subject = _clean(payload.subject)

    teacher_id = payload.teacher_user_id
    if teacher_id:
        _teacher_of_school(db, teacher_id, school_id)
    else:  # default: the teacher assigned to this subject in this class
        a = next((a for a in db.query(models.TeachingAssignment).filter(models.TeachingAssignment.class_id == cls.id)
                  if subject_key(a.subject) == subject_key(subject)), None)
        teacher_id = a.teacher_user_id if a else None

    def overlapping(q):
        return q.filter(models.TimetableSlot.day == payload.day,
                        models.TimetableSlot.start_time < payload.end_time,
                        models.TimetableSlot.end_time > payload.start_time).first()

    clash = overlapping(db.query(models.TimetableSlot).filter(models.TimetableSlot.class_id == cls.id))
    if clash:
        raise HTTPException(status_code=409, detail=f"La classe a déjà {clash.subject} de {clash.start_time} à {clash.end_time}.")
    if teacher_id:
        clash = overlapping(db.query(models.TimetableSlot).filter(models.TimetableSlot.teacher_user_id == teacher_id))
        if clash:
            other = db.get(models.Class, clash.class_id)
            raise HTTPException(status_code=409, detail=f"L'enseignant a déjà cours en {other.name if other else 'autre classe'} "
                                                        f"de {clash.start_time} à {clash.end_time}.")

    slot = models.TimetableSlot(school_id=school_id, class_id=cls.id, day=payload.day, start_time=payload.start_time,
                                end_time=payload.end_time, subject=subject, room=(payload.room or "").strip() or None,
                                teacher_user_id=teacher_id)
    db.add(slot)
    audit.log(db, "timetable.add", user, target_type="class", target_id=cls.id,
              details={"day": payload.day, "start": payload.start_time, "end": payload.end_time, "subject": subject})
    db.commit()
    return _slot_out(slot)


@router.post("/api/timetable/slots/{slot_id}/delete")
def delete_slot(slot_id: int, db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    slot = db.get(models.TimetableSlot, slot_id)
    if not slot or str(slot.school_id) != school_id_of(user):
        raise HTTPException(status_code=404, detail="Créneau non trouvé.")
    audit.log(db, "timetable.delete", user, target_type="class", target_id=slot.class_id,
              details={"day": slot.day, "start": slot.start_time, "subject": slot.subject})
    db.delete(slot)
    db.commit()
    return {"status": "success"}


# --------------------------------------------------------------------------- #
# Homework
# --------------------------------------------------------------------------- #
def _homework_out(h: models.Homework, user: models.User, today: str) -> dict:
    return {"id": h.id, "class_id": h.class_id, "subject": h.subject, "description": h.description,
            "due_date": h.due_date, "status": "À faire" if h.due_date >= today else "Terminé",
            "author": h.author.full_name if h.author else "",
            "can_delete": user.role == ROLE_DIRECTOR or h.created_by == user.id}


@router.get("/api/homework/{class_id}")
def get_homework(class_id: int, days_back: int = Query(default=14, ge=0, le=365), db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES))):
    """Homework of the class due from `days_back` days ago onwards, soonest first."""
    cls = get_accessible_class(db, class_id, user)
    today = datetime.date.today()
    since = (today - datetime.timedelta(days=days_back)).isoformat()
    rows = db.query(models.Homework).filter(models.Homework.class_id == cls.id, models.Homework.due_date >= since) \
        .order_by(models.Homework.due_date.asc(), models.Homework.id.asc()).all()
    return [_homework_out(h, user, today.isoformat()) for h in rows]


@router.post("/api/homework")
def add_homework(payload: HomeworkCreate, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER))):
    cls = get_accessible_class(db, payload.class_id, user)
    subject = _clean(payload.subject)
    if user.role == ROLE_TEACHER and not teacher_teaches(user, cls.id, subject):
        raise HTTPException(status_code=403, detail="Vous n'enseignez pas cette matière dans cette classe.")
    h = models.Homework(school_id=school_id_of(user), class_id=cls.id, subject=subject,
                        description=payload.description.strip(), due_date=payload.due_date, created_by=user.id)
    db.add(h)
    audit.log(db, "homework.create", user, target_type="class", target_id=cls.id,
              details={"subject": subject, "due_date": payload.due_date})
    db.commit()
    return _homework_out(h, user, datetime.date.today().isoformat())


@router.post("/api/homework/{homework_id}/delete")
def delete_homework(homework_id: int, db: Session = Depends(get_db),
                    user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_TEACHER))):
    h = db.get(models.Homework, homework_id)
    if not h or str(h.school_id) != school_id_of(user) or (user.role == ROLE_TEACHER and h.created_by != user.id):
        raise HTTPException(status_code=404, detail="Devoir non trouvé.")
    db.delete(h)
    db.commit()
    return {"status": "success"}
