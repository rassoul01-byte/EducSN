"""Students: lists, profile, accounts' linked students, bulk import."""
import datetime
import secrets

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import (
    require_roles, school_id_of, get_accessible_student,
    ROLE_DIRECTOR, ROLE_PARENT, ROLE_STUDENT, STAFF_ROLES, ALL_SCHOOL_ROLES,
)
from schemas.school import StudentImportRequest
from services import accounts, audit
from services.payments import TUITION_AMOUNT
from services.risk import student_metrics
from services.grading import TERMS, student_report

router = APIRouter(tags=["Élèves"])


@router.get("/api/students")
def get_students(
    query: Optional[str] = None,
    class_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF_ROLES)),
):
    school_id = school_id_of(user)
    q = db.query(models.Student).join(models.Class, models.Student.class_id == models.Class.id) \
        .filter(models.Student.school_id == school_id)
    if query:
        search = f"%{query[:80]}%"
        q = q.filter(
            models.Student.first_name.like(search)
            | models.Student.last_name.like(search)
            | models.Student.student_number.like(search)
        )
    if class_id:
        q = q.filter(models.Student.class_id == class_id)

    results = []
    for s in q.order_by(models.Student.last_name.asc()).all():
        m = student_metrics(db, s)
        results.append({
            "id": s.id,
            "first_name": s.first_name,
            "last_name": s.last_name,
            "name": f"{s.first_name} {s.last_name}",
            "student_number": s.student_number,
            "class_name": s.school_class.name if s.school_class else "",
            "class_id": s.class_id,
            "average": m["avg"],
            "attendance_rate": m["att_rate"],
            "absences": m["total_absences"],
            "unjustified_absences": m["unjustified"],
            "payment_status": m["payment_status"],
            "risk_score": m["risk_score"],
            "risk_level": m["risk_level"],
            "parent_phone": s.parent.phone if s.parent else None,
            "parent_name": s.parent.name if s.parent else None,
        })
    return results


@router.get("/api/me/students")
def get_my_students(
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_PARENT, ROLE_STUDENT)),
):
    """Children linked to a parent account, or the student linked to a student account."""
    q = db.query(models.Student).filter(models.Student.school_id == school_id_of(user))
    if user.role == ROLE_PARENT:
        q = q.join(models.Parent, models.Student.parent_id == models.Parent.id).filter(models.Parent.user_id == user.id)
    else:
        q = q.filter(models.Student.user_id == user.id)
    return [
        {"id": s.id, "name": f"{s.first_name} {s.last_name}", "class_name": s.school_class.name if s.school_class else ""}
        for s in q.all()
    ]


@router.get("/api/students/{student_id}")
def get_student_detail(
    student_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    student = get_accessible_student(db, student_id, user)
    m = student_metrics(db, student)

    grades = db.query(models.Grade).filter(models.Grade.student_id == student.id).order_by(models.Grade.date.desc()).all()
    atts = sorted(m["atts"], key=lambda a: a.date or "", reverse=True)
    dossier = m["dossier"]
    parent = student.parent

    return {
        "id": student.id,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "name": f"{student.first_name} {student.last_name}",
        "student_number": student.student_number,
        "birth_date": student.birth_date,
        "class_id": student.class_id,
        "class_name": student.school_class.name if student.school_class else "",
        "photo_url": student.photo_url,
        "parent": {
            "id": parent.id if parent else None,
            "name": parent.name if parent else "Non renseigné",
            "phone": parent.phone if parent else "Non renseigné",
            "email": parent.email if parent else "Non renseigné",
        },
        "average": m["avg"],
        "attendance_rate": m["att_rate"],
        "absences_count": m["total_absences"],
        "unjustified_absences_count": m["unjustified"],
        "grades": [
            {"id": g.id, "subject": g.subject, "score": g.score, "coefficient": g.coefficient,
             "date": g.date, "term": g.term, "kind": g.kind, "comment": g.comment}
            for g in grades
        ],
        "attendances": [
            {"id": a.id, "date": a.date, "status": a.status, "reason": a.reason, "is_justified": a.is_justified,
             "justification_status": a.justification_status, "justification_text": a.justification_text}
            for a in atts
        ],
        "payment": {
            "status": dossier.status if dossier else "Impayé",
            "amount": dossier.amount if dossier else TUITION_AMOUNT,
            "date": dossier.date if dossier else None,
            "method": dossier.method if dossier else None,
            "reference": dossier.reference if dossier else None,
            "total_installments": dossier.total_installments if dossier else 1,
            "paid_installments": dossier.paid_installments if dossier else 0,
        },
        "risk_score": m["risk_score"],
        "risk_level": m["risk_level"],
        "risk_breakdown": m["breakdown"],
        "has_disciplinary_history": student.has_disciplinary_history,
        "previous_term_avg": student.previous_term_avg,
        "report": student_report(db, student),
    }


@router.post("/api/students/import")
def import_students_batch(
    payload: StudentImportRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    school = user.school
    existing_count = db.query(models.Student).filter(models.Student.school_id == school.id).count()
    limit = school.student_limit or 0
    if limit and existing_count + len(payload.students) > limit:
        raise HTTPException(
            status_code=400,
            detail=f"Limite du forfait atteinte : {existing_count} élèves inscrits, {len(payload.students)} à importer, "
                   f"maximum {limit}. Passez à un forfait supérieur.",
        )

    created_students = []
    year = datetime.date.today().year
    for idx, item in enumerate(payload.students, start=1):
        c = db.query(models.Class).filter(models.Class.school_id == school.id, models.Class.name == item.class_name).first()
        if not c:
            c = models.Class(school_id=school.id, name=item.class_name, level=item.class_name.split()[0], room="Salle 01")
            db.add(c)
            db.flush()

        parent = None
        parent_phone = accounts.normalize_phone(item.parent_phone)
        if parent_phone:
            parent = db.query(models.Parent).filter(
                models.Parent.school_id == school.id, models.Parent.phone == parent_phone
            ).first()
        if not parent:
            parent = models.Parent(
                school_id=school.id,
                name=item.parent_name or f"Parent {item.last_name}",
                phone=parent_phone,
                email=None,
            )
            db.add(parent)
            db.flush()

        db.add(models.Student(
            school_id=school.id,
            first_name=item.first_name,
            last_name=item.last_name,
            student_number=f"SC-{year}-{existing_count + idx:04d}-{secrets.token_hex(2).upper()}",
            birth_date=item.birth_date,
            class_id=c.id,
            parent_id=parent.id,
            has_disciplinary_history=False,
            previous_term_avg=None,
        ))
        created_students.append(f"{item.first_name} {item.last_name} ({item.class_name})")

    audit.log(db, "students.import", user, target_type="school", target_id=school.id,
              details={"count": len(created_students)})
    db.commit()
    return {
        "status": "success",
        "message": f"{len(created_students)} élève(s) importé(s) avec succès dans les classes !",
        "imported_count": len(created_students),
        "students": created_students,
    }


@router.get("/api/students/{student_id}/report")
def get_student_report(
    student_id: int,
    term: Optional[str] = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    """Report card data for a period: subject averages, weighted average, rank, mention."""
    if term is not None and term not in TERMS:
        raise HTTPException(status_code=422, detail="Période inconnue.")
    student = get_accessible_student(db, student_id, user)
    return student_report(db, student, term)

