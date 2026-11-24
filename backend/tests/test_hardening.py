"""Security P1: brute-force limits, short revocable sessions, audit trail, security headers."""
from fastapi.testclient import TestClient

from config import settings
from conftest import auth, register_school, PASSWORD, tokens
from main import app


def _login(client, identifier, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": identifier, "password": password})


# --------------------------------------------------------------------------- #
# Brute-force protection
# --------------------------------------------------------------------------- #
def test_login_locked_after_repeated_failures_for_an_identifier(client):
    register_school(client, "Ecole Brute", "dir.brute@test.sn", "freemium", "770000030")
    for _ in range(settings.max_failures_per_identifier):
        assert _login(client, "dir.brute@test.sn", "Mauvais123").status_code == 401
    r = _login(client, "dir.brute@test.sn")  # even the right password is refused for now
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_successful_login_resets_the_identifier_counter(client):
    register_school(client, "Ecole Reset", "dir.reset@test.sn", "freemium", "770000031")
    for _ in range(settings.max_failures_per_identifier - 1):
        assert _login(client, "dir.reset@test.sn", "Mauvais123").status_code == 401
    assert _login(client, "dir.reset@test.sn").status_code == 200
    for _ in range(settings.max_failures_per_identifier - 1):
        assert _login(client, "dir.reset@test.sn", "Mauvais123").status_code == 401
    assert _login(client, "dir.reset@test.sn").status_code == 200


def test_login_locked_per_ip_across_identifiers(client, monkeypatch):
    monkeypatch.setattr(settings, "max_failures_per_ip", 3)
    with TestClient(app, client=("10.10.10.1", 40000)) as attacker:
        for i in range(3):
            assert _login(attacker, f"victime{i}@test.sn", "Mauvais123").status_code == 401
        assert _login(attacker, "autre@test.sn", "Mauvais123").status_code == 429
    # Another IP is not affected
    with TestClient(app, client=("10.10.10.2", 40000)) as other:
        assert _login(other, "autre@test.sn", "Mauvais123").status_code == 401


def test_school_registrations_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "max_registrations_per_ip_hour", 2)
    with TestClient(app, client=("10.20.20.1", 40000)) as c:
        for i in range(2):
            register_school(c, f"Ecole Spam {i}", f"spam{i}@test.sn", "freemium", f"77000004{i}")
        r = c.post("/api/v1/auth/register-school", json={
            "school_name": "Ecole Spam 3", "director_name": "Dir", "email": "spam3@test.sn", "password": PASSWORD})
        assert r.status_code == 429


def test_activation_attempts_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "max_failures_per_ip", 2)
    with TestClient(app, client=("10.30.30.1", 40000)) as c:
        body = {"identifier": "personne@test.sn", "code": "AAAA-BBBB", "password": "Nouveau123"}
        assert c.post("/api/v1/auth/activate", json=body).status_code == 400
        assert c.post("/api/v1/auth/activate", json=body).status_code == 400
        assert c.post("/api/v1/auth/activate", json=body).status_code == 429


# --------------------------------------------------------------------------- #
# Sessions: short access token, refresh token, revocation
# --------------------------------------------------------------------------- #
def test_refresh_flow_and_token_types(client):
    d = register_school(client, "Ecole Session", "dir.session@test.sn", "freemium", "770000050")
    access, refresh = d["access_token"], d["refresh_token"]

    r = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(r.json()["access_token"])).status_code == 200

    # A refresh token is not accepted as an access token, and vice versa.
    assert client.get("/api/v1/auth/me", headers=auth(refresh)).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": access}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 40}).status_code == 401


def test_password_change_revokes_other_sessions(client):
    d = register_school(client, "Ecole Revoc", "dir.revoc@test.sn", "freemium", "770000051")
    old_access, old_refresh = d["access_token"], d["refresh_token"]
    other_device = tokens(_login(client, "dir.revoc@test.sn"))

    r = client.post("/api/v1/auth/change-password", headers=auth(old_access),
                    json={"current_password": PASSWORD, "new_password": "Nouveau456"})
    assert r.status_code == 200
    new_access = r.json()["access_token"]

    assert client.get("/api/v1/auth/me", headers=auth(new_access)).status_code == 200
    for token in (old_access, other_device["access_token"]):
        assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401
    for token in (old_refresh, other_device["refresh_token"]):
        assert client.post("/api/v1/auth/refresh", json={"refresh_token": token}).status_code == 401


def test_disabled_account_cannot_refresh(client):
    d = register_school(client, "Ecole Desactiv", "dir.desactiv@test.sn", "freemium", "770000052")
    tok = d["access_token"]
    staff = client.post("/api/team/staff", headers=auth(tok),
                        json={"full_name": "Compta", "role": "accountant", "email": "compta.desactiv@test.sn"}).json()
    session = tokens(client.post("/api/v1/auth/activate", json={
        "identifier": "compta.desactiv@test.sn", "code": staff["activation_code"], "password": "Compta123"}))

    client.post(f"/api/team/users/{staff['user']['id']}/status", headers=auth(tok), json={"active": False})
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]}).status_code == 401
    # Re-enabling does not revive the old sessions
    client.post(f"/api/team/users/{staff['user']['id']}/status", headers=auth(tok), json={"active": True})
    assert client.get("/api/v1/auth/me", headers=auth(session["access_token"])).status_code == 401


# --------------------------------------------------------------------------- #
# Audit trail
# --------------------------------------------------------------------------- #
def test_sensitive_actions_are_audited_and_scoped(client, world):
    # Own school: does not alter the students shared with the other test modules.
    d = register_school(client, "Ecole Audit", "dir.audit@test.sn", "freemium", "770000053")
    tA, tB = d["access_token"], world["tB"]
    client.post("/api/students/import", headers=auth(tA), json={"students": [
        {"first_name": "Audit", "last_name": "Eleve", "class_name": "6ème A"}]})
    sid = client.get("/api/students", headers=auth(tA)).json()[0]["id"]
    client.post("/api/grades", headers=auth(tA), json={"student_id": sid, "subject": "SVT", "score": 12, "coefficient": 2})
    client.post("/api/payments/cash", headers=auth(tA), json={"student_id": sid, "amount": 30000})

    entries = client.get("/api/audit", headers=auth(tA)).json()
    actions = [e["action"] for e in entries]
    assert {"school.register", "students.import", "grade.create", "payment.cash"} <= set(actions)
    grade = next(e for e in entries if e["action"] == "grade.create")
    assert grade["user_name"] == "Dir Ecole Audit" and grade["details"]["subject"] == "SVT"

    # School B never sees school A's entries
    b_entries = client.get("/api/audit", headers=auth(tB)).json()
    assert all(e["target_id"] != str(sid) for e in b_entries if e["action"] == "grade.create")

    # Filter by action prefix
    only_payments = client.get("/api/audit?action=payment.", headers=auth(tA)).json()
    assert only_payments and all(e["action"].startswith("payment.") for e in only_payments)


def test_audit_reserved_to_director_and_superadmin(client, world):
    assert client.get("/api/audit").status_code == 401
    staff = client.post("/api/team/staff", headers=auth(world["tA"]),
                        json={"full_name": "Prof Audit", "role": "teacher", "email": "prof.audit@test.sn"}).json()
    teacher = client.post("/api/v1/auth/activate", json={
        "identifier": "prof.audit@test.sn", "code": staff["activation_code"], "password": "Prof12345"}).json()
    assert client.get("/api/audit", headers=auth(teacher["access_token"])).status_code == 403

    sa = _login(client, "sa@test.local", "SuperAdmin123").json()["access_token"]
    all_entries = client.get("/api/audit?limit=500", headers=auth(sa)).json()
    assert {e["action"] for e in all_entries} >= {"school.register", "auth.login"}


# --------------------------------------------------------------------------- #
# Security headers
# --------------------------------------------------------------------------- #
def test_security_headers_on_api_responses(client, world):
    for r in (client.get("/api/summary", headers=auth(world["tA"])), client.get("/api/summary")):
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
        assert r.headers["Cache-Control"] == "no-store"
    assert "Strict-Transport-Security" not in client.get("/api/summary").headers  # production only
