"""
Security & business-rule regression tests (P0 audit fixes).

Run from the backend folder:
    pip install -r requirements.txt -r requirements-dev.txt
    python -m pytest
"""
import hashlib

import pytest
from fastapi.testclient import TestClient

from conftest import auth, register_school, PASSWORD
from main import app
from database import SessionLocal
import models_educsn as models


# --------------------------------------------------------------------------- #
# Authentication
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", [
    "/api/summary", "/api/students", "/api/students/1", "/api/saas/schools",
    "/api/risk/students", "/api/risk/method", "/api/notifications/me", "/api/director/justifications",
    "/api/v1/payments/pending",
])
def test_anonymous_access_is_refused(client, path):
    # The legacy X-School-ID header must not grant anything anymore.
    assert client.get(path, headers={"X-School-ID": "1"}).status_code == 401


def test_anonymous_write_is_refused(client):
    r = client.post("/api/grades", json={"student_id": 1, "subject": "Maths", "score": 10})
    assert r.status_code == 401


@pytest.mark.parametrize("path", ["/api/sync", "/api/saas/subscribe-payment", "/api/saas/register-school"])
def test_dangerous_endpoints_removed(client, path):
    assert client.post(path, json={}).status_code in (404, 405)


def test_forged_token_is_refused(client):
    assert client.get("/api/summary", headers=auth("forged.token.value")).status_code == 401


def test_me_returns_current_user(client, world):
    r = client.get("/api/v1/auth/me", headers=auth(world["tA"]))
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "dir.a@test.sn"


# --------------------------------------------------------------------------- #
# Registration rules
# --------------------------------------------------------------------------- #
def test_weak_password_refused(client):
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": "Xx", "director_name": "Dx", "email": "weak@test.sn", "password": "123"})
    assert r.status_code == 422


def test_invalid_email_refused(client):
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": "Xx", "director_name": "Dx", "email": "not-an-email", "password": PASSWORD})
    assert r.status_code == 422


def test_duplicate_email_refused_case_insensitive(client, world):
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": "Dup", "director_name": "Dd", "email": "DIR.A@test.sn", "password": PASSWORD})
    assert r.status_code == 400


def test_paid_plan_starts_with_trial(world):
    assert world["A"]["school"]["subscription_status"] == "Active"
    assert world["B"]["school"]["subscription_status"] == "Trial"


# --------------------------------------------------------------------------- #
# Tenant isolation
# --------------------------------------------------------------------------- #
def test_schools_only_see_their_students(client, world):
    assert len(client.get("/api/students", headers=auth(world["tA"])).json()) == 2
    assert client.get("/api/students", headers=auth(world["tB"])).json() == []


def test_cross_school_student_access_refused(client, world):
    sid = world["sid"]
    headers = {**auth(world["tB"]), "X-School-ID": world["A"]["school"]["id"]}
    assert client.get(f"/api/students/{sid}", headers=headers).status_code == 404
    assert client.post("/api/grades", headers=auth(world["tB"]),
                       json={"student_id": sid, "subject": "Maths", "score": 2}).status_code == 404
    assert client.post("/api/payments/cash", headers=auth(world["tB"]),
                       json={"student_id": sid, "amount": 90000}).status_code == 404


def test_unknown_student_is_404_not_first_student(client, world):
    assert client.get("/api/students/999999", headers=auth(world["tA"])).status_code == 404


# --------------------------------------------------------------------------- #
# Input validation
# --------------------------------------------------------------------------- #
def test_grade_must_be_between_0_and_20(client, world):
    base = {"student_id": world["sid"], "subject": "Maths"}
    assert client.post("/api/grades", headers=auth(world["tA"]), json={**base, "score": 25}).status_code == 422
    assert client.post("/api/grades", headers=auth(world["tA"]), json={**base, "score": 14, "coefficient": 4}).status_code == 200


def test_attendance_date_validated(client, world):
    base = {"student_id": world["sid"], "status": "Absent"}
    assert client.post("/api/attendance", headers=auth(world["tA"]), json={**base, "date": "2026-13-45"}).status_code == 422
    assert client.post("/api/attendance", headers=auth(world["tA"]), json=base).status_code == 200


def test_plan_student_limit_enforced(client, world):
    r = client.post("/api/students/import", headers=auth(world["tA"]), json={"students": [
        {"first_name": f"E{i}", "last_name": "Test", "class_name": "6ème A"} for i in range(60)]})
    assert r.status_code == 400


# --------------------------------------------------------------------------- #
# Payments are never validated automatically
# --------------------------------------------------------------------------- #
def test_mobile_money_payment_flow(client, world):
    tA, tB, sid = world["tA"], world["tB"], world["sid"]

    r = client.post(f"/api/payments/{sid}/pay", headers=auth(tA),
                    json={"amount": 1, "method": "Wave", "phone": "771112233"})
    assert r.status_code == 200 and r.json()["status"] == "pending"
    ref = r.json()["reference"]
    assert client.get(f"/api/students/{sid}", headers=auth(tA)).json()["payment"]["status"] == "Impayé"

    r = client.post("/api/v1/payments/initiate", headers=auth(tA), json={
        "payment_type": "tuition", "student_id": sid, "amount": 45000,
        "method": "Orange Money", "phone_number": "771112233"})
    assert r.status_code == 200 and r.json()["status"] == "PENDING"

    assert len(client.get("/api/v1/payments/pending", headers=auth(tA)).json()) == 2
    assert client.get("/api/v1/payments/pending", headers=auth(tB)).json() == []

    assert client.post(f"/api/v1/payments/{ref}/confirm", headers=auth(tB), json={"approved": True}).status_code == 404
    assert client.post(f"/api/v1/payments/{ref}/confirm", headers=auth(tA), json={"approved": True}).status_code == 200
    # Only the confirmed amount (1 FCFA) counts: the year is far from paid
    account = client.get(f"/api/students/{sid}", headers=auth(tA)).json()["payment"]
    assert account["status"] == "Partiel" and account["paid"] == 1 and account["pending"] == 45000
    assert client.post(f"/api/v1/payments/{ref}/confirm", headers=auth(tA), json={"approved": True}).status_code == 409

    # Only confirmed money counts in the recovery statistics.
    assert client.get("/api/summary", headers=auth(tA)).json()["total_collected"] == 1


def test_unknown_payment_reference_is_not_completed(client, world):
    assert client.get("/api/v1/payments/verify/INVENTED-REF", headers=auth(world["tA"])).status_code == 404


# --------------------------------------------------------------------------- #
# Simulated SMS inboxes
# --------------------------------------------------------------------------- #
def test_notification_inbox_access(client, world):
    client.post("/api/attendance", headers=auth(world["tA"]), json={"student_id": world["sid"], "status": "Absent"})
    r = client.post("/api/notifications/inbox", json={"phone": "771112233"}, headers=auth(world["tA"]))
    assert r.status_code == 200 and len(r.json()) >= 1
    assert client.post("/api/notifications/inbox", json={"phone": "771112233"}, headers=auth(world["tB"])).status_code == 403
    assert client.post("/api/notifications/inbox", json={"phone": "782373942"}, headers=auth(world["tA"])).status_code == 403


# --------------------------------------------------------------------------- #
# Super admin
# --------------------------------------------------------------------------- #
def _superadmin_token(client):
    r = client.post("/api/v1/auth/login", json={"email": "sa@test.local", "password": "SuperAdmin123"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "superadmin"
    return r.json()["access_token"]


def test_saas_console_reserved_to_superadmin(client, world):
    assert client.get("/api/saas/schools", headers=auth(world["tA"])).status_code == 403
    r = client.post(f"/api/saas/schools/{world['B']['school']['id']}/update-status",
                    headers=auth(world["tB"]), json={"status": "Active"})
    assert r.status_code == 403

    tSA = _superadmin_token(client)
    assert client.get("/api/saas/schools", headers=auth(tSA)).status_code == 200
    assert client.get("/api/summary", headers=auth(tSA)).status_code == 403


def test_suspended_school_is_locked_out(client):
    c = register_school(client, "Ecole Gamma", "dir.c@test.sn", "freemium", "770000003")
    tSA = _superadmin_token(client)
    r = client.post(f"/api/saas/schools/{c['school']['id']}/update-status",
                    headers=auth(tSA), json={"status": "Suspended"})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(c["access_token"])).status_code == 403
    assert client.post("/api/v1/auth/login", json={"email": "dir.c@test.sn", "password": PASSWORD}).status_code == 403


# --------------------------------------------------------------------------- #
# Password hashing & persistence
# --------------------------------------------------------------------------- #
def test_legacy_sha256_hash_is_migrated_to_bcrypt(client):
    register_school(client, "Ecole Delta", "dir.d@test.sn", "freemium", "770000004")
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.email == "dir.d@test.sn").first()
        user.password_hash = hashlib.sha256(("educsn_salt_2026_" + "AncienMdp1").encode()).hexdigest()
        db.commit()
    finally:
        db.close()

    assert client.post("/api/v1/auth/login", json={"email": "dir.d@test.sn", "password": "AncienMdp1"}).status_code == 200

    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.email == "dir.d@test.sn").first()
        assert user.password_hash.startswith("$2")
    finally:
        db.close()


def test_data_survives_application_restart(client, world):
    # Starting the app again must never drop existing data.
    with TestClient(app) as restarted:
        r = restarted.post("/api/v1/auth/login", json={"email": "dir.a@test.sn", "password": PASSWORD})
        assert r.status_code == 200
        students = restarted.get("/api/students", headers=auth(r.json()["access_token"])).json()
        assert len(students) == 2
