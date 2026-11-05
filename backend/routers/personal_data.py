"""Export and deletion of personal data, and the scheduled retention purge."""
import json
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from deps import get_accessible_student, require_roles, school_id_of, ROLE_DIRECTOR, ROLE_PARENT
import models_educsn as models
from services import audit, personal_data

router = APIRouter(tags=["Données personnelles"])


class DeleteStudentRequest(BaseModel):
    # Typed by the director: an irreversible action cannot be done by a stray click
    student_number: str = Field(min_length=1, max_length=60)


def _json_download(data: dict, filename: str) -> Response:
    return Response(content=json.dumps(data, ensure_ascii=False, indent=2, default=str),
                    media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/api/students/{student_id}/export")
def export_student(student_id: int, db: Session = Depends(get_db),
                   user: models.User = Depends(require_roles(ROLE_DIRECTOR, ROLE_PARENT))):
    """Right of access: everything about a student, for the school or the student's parent."""
    student = get_accessible_student(db, student_id, user)
    data = personal_data.export_student(db, student)
    audit.log(db, "student.export", user, target_type="student", target_id=student.id)
    db.commit()
    return _json_download(data, f"eleve_{student_id}.json")


@router.post("/api/students/{student_id}/delete")
def delete_student(student_id: int, payload: DeleteStudentRequest, db: Session = Depends(get_db),
                   user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    student = get_accessible_student(db, student_id, user)
    if payload.student_number.strip() != student.student_number:
        raise HTTPException(status_code=422, detail="Le matricule saisi ne correspond pas à cet élève.")
    result = personal_data.delete_student(db, student, user)
    db.commit()
    return {"status": "success", **result}


@router.get("/api/school/export")
def export_school(db: Session = Depends(get_db), user: models.User = Depends(require_roles(ROLE_DIRECTOR))):
    school = db.get(models.School, school_id_of(user))
    data = personal_data.export_school(db, school)
    audit.log(db, "school.export", user, target_type="school", target_id=school.id)
    db.commit()
    return _json_download(data, "donnees_etablissement.json")


@router.get("/api/cron/retention")
def retention_cron(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    """Vercel Cron (Authorization: Bearer CRON_SECRET): removes what has outlived its retention period."""
    if not settings.cron_secret or authorization != f"Bearer {settings.cron_secret}":
        raise HTTPException(status_code=401, detail="Unauthorized")
    result = personal_data.purge_expired(db)
    db.commit()
    return result
