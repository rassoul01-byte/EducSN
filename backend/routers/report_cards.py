"""Report cards: school information, class overview, publication (archiving), PDF downloads."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
import models_educsn as models
from deps import (
    require_roles, get_accessible_student, get_accessible_class, can_access_student,
    ROLE_DIRECTOR, STAFF_ROLES, ALL_SCHOOL_ROLES,
)
from services import audit
from services.logos import MAX_LOGO_LENGTH, validate_logo
from services.grading import TERMS, class_ranking, current_term
from services.notifications import add_notification, send_after_action
from services.report_cards import (
    build_snapshot, card_summary, latest_cards_by_student, publish_class, render_pdf,
)

router = APIRouter(tags=["Bulletins"])


class SchoolSettings(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    address: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=30)
    academy: Optional[str] = Field(default=None, max_length=80)
    ief: Optional[str] = Field(default=None, max_length=80)
    motto: Optional[str] = Field(default=None, max_length=120)


class PublishRequest(BaseModel):
    term: str

    def validated_term(self) -> str:
        if self.term not in TERMS:
            raise HTTPException(status_code=422, detail="Période inconnue.")
        return self.term


def _pdf_response(content: bytes, filename: str) -> Response:
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{filename}"'})


def _filename(snapshot: dict) -> str:
    s = snapshot["student"]
    safe = "".join(c if c.isalnum() else "_" for c in f"{s['last_name']}_{s['first_name']}_{snapshot['term']}")
    return f"bulletin_{safe}.pdf"


def _school_class(db: Session, class_id: int, user: models.User) -> models.Class:
    return get_accessible_class(db, class_id, user)


# --------------------------------------------------------------------------- #
# School information printed on the bulletin
# --------------------------------------------------------------------------- #
class LogoRequest(BaseModel):
    logo: Optional[str] = Field(default=None, max_length=MAX_LOGO_LENGTH)  # None removes the logo


@router.post("/api/school/logo")
def update_school_logo(payload: LogoRequest, db: Session = Depends(get_db),
                       user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    """The school's logo, as an image file stored with the school (never an outside address)."""
    try:
        logo = validate_logo(payload.logo)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    user.school.logo_url = logo
    audit.log(db, "school.logo", user, target_type="school", target_id=user.school_id,
              details={"logo": "removed" if logo is None else f"{len(logo)} characters"})
    db.commit()
    return {"logo_url": logo}


@router.get("/api/school/settings")
def get_school_settings(db: Session = Depends(get_db), user: models.User = Depends(require_roles(*STAFF_ROLES))):
    s = user.school
    return {"name": s.name, "address": s.address, "phone": s.phone, "academy": s.academy, "ief": s.ief, "motto": s.motto}


@router.post("/api/school/settings")
def update_school_settings(
    payload: SchoolSettings,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    school = user.school
    for field, value in payload.model_dump().items():
        setattr(school, field, value.strip() if isinstance(value, str) else value)
    audit.log(db, "school.settings", user, target_type="school", target_id=school.id, details=payload.model_dump())
    db.commit()
    return {"status": "success", "message": "Informations de l'établissement enregistrées."}


# --------------------------------------------------------------------------- #
# Director: class overview, preview, publication
# --------------------------------------------------------------------------- #
@router.get("/api/classes/{class_id}/report-cards")
def class_report_cards(
    class_id: int,
    term: str = Query(max_length=30),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF_ROLES)),
):
    if term not in TERMS:
        raise HTTPException(status_code=422, detail="Période inconnue.")
    cls = _school_class(db, class_id, user)
    ranking = {r["student_id"]: r for r in class_ranking(db, cls.id, term)}
    students = db.query(models.Student).filter(models.Student.class_id == cls.id) \
        .order_by(models.Student.last_name, models.Student.first_name).all()
    published = latest_cards_by_student(db, [s.id for s in students], term)
    rows = []
    for s in students:
        r = ranking.get(s.id)
        card = published.get(s.id)
        rows.append({
            "student_id": s.id,
            "name": f"{s.first_name} {s.last_name}",
            "average": r["average"] if r else None,
            "rank_label": r["rank_label"] if r else None,
            "decision": r["decision"] if r else None,
            "published": card_summary(card) if card else None,
        })
    return {"class_id": cls.id, "class_name": cls.name, "term": term, "students": rows}


@router.post("/api/classes/{class_id}/report-cards/publish")
def publish_class_report_cards(
    class_id: int,
    payload: PublishRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(ROLE_DIRECTOR)),
):
    """Archives the bulletins of the class for the period and notifies the parents."""
    term = payload.validated_term()
    cls = _school_class(db, class_id, user)
    cards = publish_class(db, cls, term, user)
    if not cards:
        raise HTTPException(status_code=400, detail="Aucune note pour cette période : rien à publier.")
    audit.log(db, "report_cards.publish", user, target_type="class", target_id=cls.id,
              details={"term": term, "count": len(cards)})
    db.commit()
    for card in cards:
        student = db.get(models.Student, card.student_id)
        if student and student.parent and student.parent.phone:
            add_notification(db, student.parent.phone,
                             f"EDUCSN: Le bulletin {term} de {student.first_name} est disponible dans votre Espace Parent.",
                             kind="bulletin", school_id=student.school_id, student_id=student.id)
    db.commit()
    send_after_action(db, cls.school_id)
    return {"status": "success", "published": len(cards), "message": f"{len(cards)} bulletin(s) publié(s) pour {cls.name}."}


@router.get("/api/students/{student_id}/report.pdf")
def provisional_report_pdf(
    student_id: int,
    term: Optional[str] = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*STAFF_ROLES)),
):
    """Preview built from the current marks (marked PROVISOIRE, not archived)."""
    if term is not None and term not in TERMS:
        raise HTTPException(status_code=422, detail="Période inconnue.")
    student = get_accessible_student(db, student_id, user)
    snapshot = build_snapshot(db, student, term or current_term(db, student.id))
    return _pdf_response(render_pdf(snapshot, provisional=True), _filename(snapshot))


# --------------------------------------------------------------------------- #
# Published bulletins (staff, parents, students)
# --------------------------------------------------------------------------- #
@router.get("/api/students/{student_id}/report-cards")
def student_report_cards(
    student_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    student = get_accessible_student(db, student_id, user)
    cards = db.query(models.ReportCard).filter(models.ReportCard.student_id == student.id) \
        .order_by(models.ReportCard.created_at.desc(), models.ReportCard.version.desc()).all()
    latest = {}
    for c in cards:
        latest.setdefault(c.term, c)  # most recent version of each period
    return [card_summary(c) for c in latest.values()]


@router.get("/api/report-cards/{card_id}/pdf")
def published_report_pdf(
    card_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(require_roles(*ALL_SCHOOL_ROLES)),
):
    card = db.get(models.ReportCard, card_id)
    student = db.get(models.Student, card.student_id) if card else None
    if not card or not student or not can_access_student(user, student):
        raise HTTPException(status_code=404, detail="Bulletin introuvable.")
    snapshot = json.loads(card.data)
    reference = (f"Bulletin officiel n° {card.id} - version {card.version} - publié le "
                 f"{card.created_at.strftime('%d/%m/%Y')}")
    return _pdf_response(render_pdf(snapshot, reference=reference), _filename(snapshot))
