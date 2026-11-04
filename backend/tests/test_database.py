"""Schema managed by Alembic: migrations applied and unique rules enforced by the database."""
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from conftest import auth, register_school
from database import SessionLocal, engine
import models_educsn as models
import seed_educsn


def test_database_is_at_latest_migration(client):
    head = ScriptDirectory.from_config(Config(seed_educsn.os.path.join(seed_educsn.BACKEND_DIR, "alembic.ini"))).get_current_head()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == head


@pytest.fixture(scope="module")
def school_student(client):
    d = register_school(client, "Ecole Contraintes", "dir.contraintes@test.sn", "freemium", "770000020")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Test", "last_name": "Contrainte", "class_name": "6ème A"}]})
    student = client.get("/api/students", headers=auth(tok)).json()[0]
    return d["school"]["id"], student


def _insert_twice(make):
    db = SessionLocal()
    try:
        db.add(make())
        db.commit()
        db.add(make())
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_receipt_numbers_are_unique(school_student):
    school_id, s = school_student
    _insert_twice(lambda: models.Payment(school_id=school_id, student_id=s["id"], amount=1000,
                                         status="Confirmé", receipt_number="REC-TEST-000001"))


def test_pending_transactions_are_not_limited(school_student):
    school_id, s = school_student
    db = SessionLocal()
    try:
        for i in range(3):
            db.add(models.Payment(school_id=school_id, student_id=s["id"], amount=1000, status="En attente", reference=f"T{i}"))
        db.commit()  # several transactions per student are allowed
    finally:
        db.close()


def test_one_attendance_per_student_and_day(school_student):
    school_id, s = school_student
    _insert_twice(lambda: models.Attendance(school_id=school_id, student_id=s["id"], date="2026-01-05", status="Présent"))


def test_matricule_unique_within_school(school_student):
    school_id, s = school_student
    _insert_twice(lambda: models.Student(school_id=school_id, first_name="X", last_name="Y", student_number="DUP-001"))


def test_phone_unique_across_accounts(client):
    _insert_twice(lambda: models.User(email=None, phone="701234567", full_name="X", role="parent"))
