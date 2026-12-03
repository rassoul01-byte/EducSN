"""
Isolation between schools enforced by PostgreSQL itself (migration 0012), checked with queries that
deliberately forget to filter by school: the database must still hide and protect the other schools.
PostgreSQL only: SQLite has no row-level security.
"""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from conftest import auth, register_school
from database import PLATFORM, SessionLocal, row_level_security_active, set_tenant
import models_educsn as models

pytestmark = pytest.mark.skipif(not SessionLocal.kw["bind"].url.get_backend_name().startswith("postgresql"),
                                reason="row-level security exists on PostgreSQL only")

TENANT_TABLES = ["schools", "users", "classes", "teachers", "parents", "students", "grades", "attendances",
                 "payments", "audit_logs", "report_cards", "fee_plans", "notifications", "teaching_assignments",
                 "timetable_slots", "homework", "subscription_invoices"]


@pytest.fixture(scope="module")
def two_schools(client):
    ids = {}
    for name, email, phone in (("Ecole RLS Un", "dir.rls1@test.sn", "770000801"), ("Ecole RLS Deux", "dir.rls2@test.sn", "770000802")):
        d = register_school(client, name, email, "freemium", None)
        tok = auth(d["access_token"])
        client.post("/api/students/import", headers=tok, json={"students": [
            {"first_name": f"Eleve {name}", "last_name": "RLS", "class_name": "5ème A", "parent_name": "P", "parent_phone": phone}]})
        sid = client.get("/api/students", headers=tok).json()[0]["id"]
        client.post("/api/grades", headers=tok, json={"student_id": sid, "subject": "Maths", "score": 12})
        ids[name] = {"school": d["school"]["id"], "student": sid}
    return ids["Ecole RLS Un"], ids["Ecole RLS Deux"]


def test_isolation_is_active(client):  # client: the application has started
    assert row_level_security_active()


def test_every_table_with_school_data_is_protected():
    """A new table holding school data must get its policy (see migration 0012)."""
    with SessionLocal() as db:
        with_school_id = {r[0] for r in db.execute(text(
            "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' AND column_name = 'school_id'"))}
        protected = {r[0] for r in db.execute(text(
            "SELECT tablename FROM pg_policies WHERE schemaname = 'public' AND policyname = 'tenant_isolation'"))}
        enabled = {r[0] for r in db.execute(text(
            "SELECT relname FROM pg_class WHERE relrowsecurity AND relnamespace = 'public'::regnamespace"))}
    assert with_school_id | {"schools"} <= protected
    assert protected <= enabled
    assert set(TENANT_TABLES) <= protected


def test_queries_run_under_a_role_that_cannot_bypass_the_rules(client):
    with SessionLocal() as db:
        role, bypass = db.execute(text("SELECT current_user, (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user)")).one()
    assert role == "educsn_app" and bypass is False


def test_a_query_without_school_filter_only_sees_its_school(two_schools):
    one, two = two_schools
    with SessionLocal() as db:
        set_tenant(db, one["school"])
        for table in TENANT_TABLES:
            column = "id" if table == "schools" else "school_id"
            others = db.execute(text(f"SELECT count(*) FROM {table} WHERE {column} IS DISTINCT FROM :s"),
                                {"s": one["school"]}).scalar()
            assert others == 0, f"{table}: {others} row(s) of other schools visible"
        assert db.get(models.Student, two["student"]) is None
        assert db.get(models.Student, one["student"]) is not None


def test_writes_into_another_school_are_refused(two_schools):
    one, two = two_schools
    with SessionLocal() as db:
        set_tenant(db, one["school"])
        db.add(models.Grade(school_id=two["school"], student_id=two["student"], subject="Pirate", score=0))
        with pytest.raises(DBAPIError):
            db.flush()
        db.rollback()

    with SessionLocal() as db:
        set_tenant(db, one["school"])
        changed = db.execute(text("UPDATE grades SET score = 0 WHERE school_id = :s"), {"s": two["school"]}).rowcount
        deleted = db.execute(text("DELETE FROM students WHERE id = :i"), {"i": two["student"]}).rowcount
        db.commit()
    assert changed == 0 and deleted == 0

    with SessionLocal() as db:  # platform scope: the data of school two is intact
        assert db.get(models.Student, two["student"]) is not None
        assert db.query(models.Grade).filter_by(school_id=two["school"], score=0).count() == 0


def test_the_school_survives_commits_and_new_transactions(two_schools):
    """The setting is re-applied to every transaction (Supabase's pooler may change connection)."""
    one, two = two_schools
    with SessionLocal() as db:
        set_tenant(db, one["school"])
        db.commit()
        db.commit()
        assert db.get(models.Student, two["student"]) is None
        assert db.execute(text("SELECT current_setting('app.tenant', true)")).scalar() == one["school"]


def test_platform_scope_sees_every_school(two_schools):
    one, two = two_schools
    with SessionLocal() as db:
        set_tenant(db, PLATFORM)
        assert db.get(models.Student, one["student"]) and db.get(models.Student, two["student"])


def test_an_unknown_or_empty_school_sees_nothing():
    with SessionLocal() as db:
        set_tenant(db, "aucune-ecole")
        assert db.query(models.Student).count() == 0 and db.query(models.User).count() == 0
        set_tenant(db, "")
        assert db.query(models.Student).count() == 0


def test_a_session_that_names_no_school_sees_nothing(two_schools):
    """A route that forgets to authenticate, or to say it works for every school, reads nothing."""
    from database import get_db, get_platform_db
    closed = next(get_db())
    try:
        assert closed.query(models.Student).count() == 0
        assert closed.query(models.School).count() == 0
    finally:
        closed.close()
    platform = next(get_platform_db())
    try:
        assert platform.query(models.Student).count() >= 2
    finally:
        platform.close()
