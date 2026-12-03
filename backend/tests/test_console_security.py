"""
Hardening of December 2026: two-step login of the console account, lockout that a stranger cannot
impose on someone else's account, director told about console codes, console in two queries.
"""
import base64
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

import models_educsn as models
import security
from config import settings
from conftest import PASSWORD, auth, register_school
from database import SessionLocal, engine
from main import app

SA = {"email": "sa@test.local", "password": "SuperAdmin123"}
SECRET = security.new_totp_secret()


def _sa_login(client, **extra):
    return client.post("/api/v1/auth/login", json={**SA, **extra})


@pytest.fixture
def totp(monkeypatch):
    monkeypatch.setattr(settings, "superadmin_totp_secret", SECRET)
    return SECRET


def _code(at=None):
    return security.totp_code(SECRET, security.totp_counter(at))


# --------------------------------------------------------------------------- #
# TOTP itself (RFC 6238 reference values, SHA-1, 8 digits truncated to the last 6)
# --------------------------------------------------------------------------- #
def test_totp_matches_the_rfc_reference_values():
    rfc_secret = base64.b32encode(b"12345678901234567890").decode()
    expected = {59: "94287082", 1111111109: "07081804", 1234567890: "89005924", 2000000000: "69279037"}
    for at, eight_digits in expected.items():
        assert security.totp_code(rfc_secret, security.totp_counter(at)) == eight_digits[-6:]


def test_totp_accepts_one_step_of_drift_and_no_more():
    now = time.time()
    assert security.verify_totp(SECRET, _code(now - 30), at=now) is not None
    assert security.verify_totp(SECRET, _code(now + 30), at=now) is not None
    assert security.verify_totp(SECRET, _code(now - 90), at=now) is None
    assert security.verify_totp(SECRET, "12a456", at=now) is None
    assert security.verify_totp("pas-du-base32!", "123456", at=now) is None


# --------------------------------------------------------------------------- #
# Console login
# --------------------------------------------------------------------------- #
def test_console_login_asks_for_the_code_after_the_password(client, totp):
    r = _sa_login(client)
    assert r.status_code == 401 and r.headers.get("X-Second-Factor") == "required"
    assert "access_token" not in r.text


def test_console_login_with_a_valid_code(client, totp):
    r = _sa_login(client, otp=_code())
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == "superadmin"


def test_a_code_works_only_once(client, totp):
    code = _code(time.time() + 30)  # next step: not used by the other tests
    assert _sa_login(client, otp=code).status_code == 200
    replay = _sa_login(client, otp=code)
    assert replay.status_code == 401 and "déjà utilisé" in replay.json()["detail"]


def test_a_wrong_code_is_refused(client, totp):
    good = _code()
    wrong = f"{(int(good) + 1) % 10 ** 6:06d}"
    assert _sa_login(client, otp=wrong).status_code == 401


def test_the_code_is_not_asked_before_the_password_is_right(client, totp):
    r = client.post("/api/v1/auth/login", json={"email": SA["email"], "password": "Mauvais12345"})
    assert r.status_code == 401 and "X-Second-Factor" not in r.headers


def test_production_console_stays_closed_without_a_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "superadmin_totp_secret", None)
    monkeypatch.setattr(settings, "env", "production")
    r = _sa_login(client)
    assert r.status_code == 403 and "SUPERADMIN_TOTP_SECRET" in r.json()["detail"]


def test_school_accounts_never_need_a_code(client, totp):
    register_school(client, "Ecole Sans Code", "dir.sanscode@test.sn", "freemium", "770009901")
    r = client.post("/api/v1/auth/login", json={"email": "dir.sanscode@test.sn", "password": PASSWORD})
    assert r.status_code == 200


# --------------------------------------------------------------------------- #
# Lockout: a stranger cannot lock the owner out
# --------------------------------------------------------------------------- #
def test_failures_from_another_address_do_not_lock_the_owner(client):
    register_school(client, "Ecole Verrou", "dir.verrou@test.sn", "freemium", "770009902")
    with TestClient(app, client=("10.20.30.40", 50000)) as stranger:
        for _ in range(settings.max_failures_per_identifier):
            stranger.post("/api/v1/auth/login", json={"email": "dir.verrou@test.sn", "password": "Mauvais123"})
        assert stranger.post("/api/v1/auth/login",
                             json={"email": "dir.verrou@test.sn", "password": PASSWORD}).status_code == 429
    # The director, from their own address, still gets in
    r = client.post("/api/v1/auth/login", json={"email": "dir.verrou@test.sn", "password": PASSWORD})
    assert r.status_code == 200


def test_guesses_spread_over_many_addresses_are_still_capped(client, monkeypatch):
    monkeypatch.setattr(settings, "max_failures_per_account", 6)
    register_school(client, "Ecole Diffuse", "dir.diffuse@test.sn", "freemium", "770009903")
    for i in range(6):
        with TestClient(app, client=(f"10.99.0.{i}", 50000)) as bot:
            bot.post("/api/v1/auth/login", json={"email": "dir.diffuse@test.sn", "password": "Mauvais123"})
    with TestClient(app, client=("10.99.1.1", 50000)) as bot:
        r = bot.post("/api/v1/auth/login", json={"email": "dir.diffuse@test.sn", "password": "Mauvais123"})
    assert r.status_code == 429


# --------------------------------------------------------------------------- #
# Console: codes for directors, list of schools
# --------------------------------------------------------------------------- #
@pytest.fixture
def sa_token(client):
    return _sa_login(client).json()["access_token"]  # test environment: no second factor configured


def test_the_director_is_told_when_the_console_issues_a_code(client, sa_token):
    d = register_school(client, "Ecole Alerte", "dir.alerte@test.sn", "freemium", "770009904")
    r = client.post(f"/api/saas/schools/{d['school']['id']}/director-code", headers=auth(sa_token))
    assert r.status_code == 200
    with SessionLocal() as db:
        alert = db.query(models.Notification).filter(models.Notification.phone == "770009904",
                                                      models.Notification.kind == "alert").first()
    assert alert and "console EducSN" in alert.text


def test_console_list_does_not_query_once_per_school(client, sa_token):
    for i in range(3):
        register_school(client, f"Ecole Console {i}", f"dir.console{i}@test.sn", "freemium", f"77000991{i}")

    def count_queries():
        statements = []
        listener = lambda *a, **k: statements.append(1)  # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            r = client.get("/api/saas/schools", headers=auth(sa_token))
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        assert r.status_code == 200
        return len(r.json()), len(statements)

    schools_before, queries_before = count_queries()
    register_school(client, "Ecole Console 9", "dir.console9@test.sn", "freemium", "770009919")
    schools_after, queries_after = count_queries()
    assert schools_after == schools_before + 1
    assert queries_after == queries_before  # one more school, not one more query


# --------------------------------------------------------------------------- #
# Deleting a school (demo or test school)
# --------------------------------------------------------------------------- #
def test_the_console_deletes_a_school_and_everything_it_owns(client, sa_token):
    d = register_school(client, "Ecole Demo A Supprimer", "dir.demo.suppr@test.sn", "basic", "770009930")
    tok, sid = d["access_token"], d["school"]["id"]
    assert client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Awa", "last_name": "Demo", "class_name": "CM2", "parent_name": "M. Demo", "parent_phone": "770009931"},
    ]}).status_code == 200
    student = client.get("/api/students", headers=auth(tok)).json()[0]
    assert client.post("/api/payments/cash", headers=auth(tok), json={"student_id": student["id"], "amount": 5000}).status_code == 200
    assert client.post("/api/subscription/checkout", headers=auth(tok), json={
        "plan": "basic", "months": 1, "method": "Wave", "phone_number": "770009930", "operator_ref": "T_DEMO_DELETE_1"}).status_code == 200

    url = f"/api/saas/schools/{sid}/delete"
    # A wrong name, or a director, deletes nothing
    assert client.post(url, headers=auth(sa_token), json={"confirm_name": "Ecole Demo"}).status_code == 400
    assert client.post(url, headers=auth(tok), json={"confirm_name": "Ecole Demo A Supprimer"}).status_code == 403

    r = client.post(url, headers=auth(sa_token), json={"confirm_name": "Ecole Demo A Supprimer"})
    assert r.status_code == 200, r.text
    assert r.json()["removed"]["students"] == 1 and r.json()["removed"]["users"] >= 1

    with SessionLocal() as db:
        assert db.get(models.School, sid) is None
        for model in (models.User, models.Student, models.Payment, models.SubscriptionInvoice, models.Class):
            assert db.query(model).filter(model.school_id == sid).count() == 0, model.__tablename__
        trace = db.query(models.AuditLog).filter(models.AuditLog.action == "saas.school_delete",
                                                 models.AuditLog.target_id == sid).one()
        assert "Ecole Demo A Supprimer" in trace.details
    # The director's session is gone with the account; the school no longer appears in the console
    assert client.get("/api/students", headers=auth(tok)).status_code == 401
    assert all(s["id"] != sid for s in client.get("/api/saas/schools", headers=auth(sa_token)).json())
    # Already gone
    assert client.post(url, headers=auth(sa_token), json={"confirm_name": "x"}).status_code == 404


def test_deleting_a_school_leaves_the_others_untouched(client, sa_token):
    keep = register_school(client, "Ecole Qui Reste", "dir.reste@test.sn", "freemium", "770009940")
    gone = register_school(client, "Ecole Qui Part", "dir.part@test.sn", "freemium", "770009941")
    assert client.post(f"/api/saas/schools/{gone['school']['id']}/delete", headers=auth(sa_token),
                       json={"confirm_name": "Ecole Qui Part"}).status_code == 200
    assert client.get("/api/subscription", headers=auth(keep["access_token"])).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "dir.reste@test.sn", "password": PASSWORD}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "dir.part@test.sn", "password": PASSWORD}).status_code == 401
