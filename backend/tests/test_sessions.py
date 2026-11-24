"""Server-side sessions, brute-force limits that hold under simultaneous requests, timing, dev tools."""
import datetime

import jwt
import pytest

from conftest import PASSWORD, auth, register_school, tokens
from config import settings
from database import SessionLocal
import models_educsn as models
import security
from services import ratelimit, sessions


@pytest.fixture(scope="module")
def director(client):
    register_school(client, "Ecole Sessions", "dir.sessions@test.sn", "freemium", "770000781")
    return "dir.sessions@test.sn"


def _login(client, email):
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return tokens(r)


def _refresh(client, token):
    return client.post("/api/v1/auth/refresh", json={"refresh_token": token})


def test_refresh_rotates_and_a_stolen_token_ends_the_session(client, director, monkeypatch):
    monkeypatch.setattr(sessions, "ROTATION_GRACE_SECONDS", 0)
    first = _login(client, director)
    second = _refresh(client, first["refresh_token"])
    assert second.status_code == 200
    assert tokens(second)["refresh_token"] != first["refresh_token"]

    # The old refresh token comes back: someone else holds the session, it is ended for both
    assert _refresh(client, first["refresh_token"]).status_code == 401
    assert _refresh(client, tokens(second)["refresh_token"]).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth(second.json()["access_token"])).status_code == 401
    # Another login of the same person is not affected
    assert client.get("/api/v1/auth/me", headers=auth(_login(client, director)["access_token"])).status_code == 200


def test_two_tabs_refreshing_together_stay_logged_in(client, director):
    first = _login(client, director)
    a = _refresh(client, first["refresh_token"])
    b = _refresh(client, first["refresh_token"])  # the other tab, a moment later, with the same token
    assert a.status_code == b.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(b.json()["access_token"])).status_code == 200
    assert _refresh(client, tokens(a)["refresh_token"]).status_code == 200


def test_logout_ends_the_session_on_the_server(client, director):
    tokens = _login(client, director)
    other = _login(client, director)  # another device
    assert client.post("/api/v1/auth/logout", headers=auth(tokens["access_token"])).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(tokens["access_token"])).status_code == 401
    assert _refresh(client, tokens["refresh_token"]).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth(other["access_token"])).status_code == 200


def test_password_change_ends_every_session(client, director):
    a, b = _login(client, director), _login(client, director)
    r = client.post("/api/v1/auth/change-password", headers=auth(a["access_token"]),
                    json={"current_password": PASSWORD, "new_password": PASSWORD})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(b["access_token"])).status_code == 401
    assert _refresh(client, b["refresh_token"]).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth(r.json()["access_token"])).status_code == 200


def test_a_token_without_session_is_refused(client, director):
    tokens = _login(client, director)
    payload = jwt.decode(tokens["access_token"], security.SECRET_KEY, algorithms=[security.ALGORITHM])
    payload.pop("sid")
    forged = jwt.encode(payload, security.SECRET_KEY, algorithm=security.ALGORITHM)
    assert client.get("/api/v1/auth/me", headers=auth(forged)).status_code == 401


def test_the_attempt_is_counted_before_the_password_is_checked(client, director, monkeypatch):
    """Simultaneous requests cannot all pass the check before any failure is recorded."""
    key = ratelimit.identifier_key("login", director)
    seen = []
    real = security.verify_password

    def spy(password, hashed):
        with SessionLocal() as db:
            seen.append(db.query(models.LoginAttempt).filter_by(key=key).count())
        return real(password, hashed)

    monkeypatch.setattr(security, "verify_password", spy)
    client.post("/api/v1/auth/login", json={"email": director, "password": "Mauvais1234"})
    assert seen and seen[0] >= 1


def test_a_burst_of_attempts_is_capped(client):
    """Attempts already recorded by requests running at the same time count against the next ones."""
    key = ratelimit.identifier_key("login", "rafale@test.sn")
    with SessionLocal() as db:
        db.add_all([models.LoginAttempt(key=key) for _ in range(settings.max_failures_per_identifier)])
        db.commit()
    r = client.post("/api/v1/auth/login", json={"email": "rafale@test.sn", "password": "Mauvais1234"})
    assert r.status_code == 429


def test_a_success_is_not_counted_as_a_failure(client):
    register_school(client, "Ecole Succes", "dir.succes@test.sn", "freemium", "770000783")
    for _ in range(settings.max_failures_per_identifier + 2):
        _login(client, "dir.succes@test.sn")


def test_unknown_accounts_take_as_long_as_real_ones(client, monkeypatch):
    calls = []
    real = security.bcrypt.checkpw
    monkeypatch.setattr(security.bcrypt, "checkpw", lambda *a: calls.append(1) or real(*a))
    client.post("/api/v1/auth/login", json={"email": "personne.inconnue@test.sn", "password": "Mauvais1234"})
    assert calls == [1]


def test_development_simulators_are_refused_on_vercel(monkeypatch):
    from services.gateway import GatewayError, SimulatorGateway
    from services.sms import get_sms_provider
    monkeypatch.setattr(settings, "vercel", "1")
    monkeypatch.setattr(settings, "sms_provider", "simulator")
    with pytest.raises(GatewayError):
        SimulatorGateway()
    assert get_sms_provider() is None


def test_cron_secret_is_compared_safely(client, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "secret-cron-de-test")
    for value in (None, "", "Bearer ", "Bearer secret-cron-de-tes", "Bearer secret-cron-de-test-plus"):
        headers = {"Authorization": value} if value is not None else {}
        assert client.get("/api/cron/retention", headers=headers).status_code == 401
    assert client.get("/api/cron/retention", headers={"Authorization": "Bearer secret-cron-de-test"}).status_code == 200


def test_weak_superadmin_password_creates_no_account(monkeypatch):
    import main
    monkeypatch.setattr(settings, "superadmin_email", "faible@test.local")
    monkeypatch.setattr(settings, "superadmin_password", "court1")
    main.bootstrap_superadmin()
    with SessionLocal() as db:
        assert db.query(models.User).filter_by(email="faible@test.local").count() == 0


def test_old_sessions_are_purged(client, director):
    with SessionLocal() as db:
        old = models.UserSession(id="ancienne-session", user_id=db.query(models.User).filter_by(email=director).one().id,
                                 jti="x", expires_at=models.utcnow_naive() - datetime.timedelta(days=40))
        db.add(old)
        db.commit()
        assert sessions.purge(db) >= 1
        db.commit()
        assert db.get(models.UserSession, "ancienne-session") is None


def test_the_refresh_token_never_reaches_the_page(client, director):
    r = client.post("/api/v1/auth/login", json={"email": director, "password": PASSWORD})
    assert "refresh_token" not in r.json()
    cookie = r.headers["set-cookie"].lower()
    for flag in ("httponly", "samesite=strict", "path=/api/v1/auth"):
        assert flag in cookie, flag


def test_the_cookie_alone_renews_and_logout_removes_it(client, director):
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as browser:  # its own cookie jar, like a browser
        login = browser.post("/api/v1/auth/login", json={"email": director, "password": PASSWORD})
        renewed = browser.post("/api/v1/auth/refresh")
        assert renewed.status_code == 200
        assert browser.post("/api/v1/auth/logout", headers=auth(renewed.json()["access_token"])).status_code == 200
        assert browser.post("/api/v1/auth/refresh").status_code == 401
        assert login.status_code == 200


def test_the_cookie_is_secure_in_production(client, director, monkeypatch):
    monkeypatch.setattr(settings, "env", "production")
    r = client.post("/api/v1/auth/login", json={"email": director, "password": PASSWORD})
    assert "secure" in r.headers["set-cookie"].lower()
