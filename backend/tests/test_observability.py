"""Logs and error tracking: useful to the team, and nothing personal in them."""
import json
import logging

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

from config import settings
from services import observability
from services.observability import JsonFormatter, install_request_logging, scrub_event

PHONE = "771234567"


def _small_app() -> FastAPI:
    app = FastAPI()
    install_request_logging(app)

    @app.get("/notifications/{phone}")
    def ok(phone: str):
        return {"phone": phone}

    @app.get("/boom/{phone}")
    def boom(phone: str):
        raise ValueError(f"INSERT INTO parents VALUES ('{phone}', 'Aminata Sow')")

    return app


def test_request_line_has_the_route_template_not_the_url(caplog):
    with caplog.at_level(logging.INFO, logger="educsn.request"):
        r = TestClient(_small_app()).get(f"/notifications/{PHONE}?token=secret")
    assert r.status_code == 200 and len(r.headers["X-Request-ID"]) == 16

    line = json.loads(JsonFormatter().format(caplog.records[-1]))
    assert line["route"] == "/notifications/{phone}" and line["status"] == 200 and line["method"] == "GET"
    assert line["level"] == "INFO" and line["duration_ms"] >= 0
    assert line["request_id"] == r.headers["X-Request-ID"]
    assert PHONE not in json.dumps(line) and "secret" not in json.dumps(line)


def test_unknown_url_is_not_copied_and_client_cannot_choose_the_id(caplog):
    with caplog.at_level(logging.INFO, logger="educsn.request"):
        r = TestClient(_small_app()).get(f"/inconnu/{PHONE}", headers={"X-Request-ID": 'x"\nfaux journal'})
    assert r.status_code == 404
    line = JsonFormatter().format(caplog.records[-1])
    assert PHONE not in line and "faux journal" not in line and "(inconnue)" in line


def test_crash_is_logged_with_its_location_but_not_its_message(caplog):
    client = TestClient(_small_app(), raise_server_exceptions=False)
    with caplog.at_level(logging.INFO, logger="educsn.request"):
        assert client.get(f"/boom/{PHONE}").status_code == 500
    line = json.loads(JsonFormatter().format(caplog.records[-1]))
    assert line["level"] == "ERROR" and line["error_type"] == "ValueError" and line["status"] == 500
    assert "boom" in line["stack"] and line["route"] == "/boom/{phone}"
    text = json.dumps(line)
    assert PHONE not in text and "Aminata" not in text and "INSERT" not in text


def test_scrub_keeps_only_the_listed_fields():
    event = {
        "event_id": "abc", "level": "error", "transaction": "routers.x.fn",
        "request": {"url": f"/x/{PHONE}", "headers": {"Authorization": "Bearer s"}, "data": {"phone": PHONE}},
        "user": {"email": "parent@test.sn"}, "extra": {"phone": PHONE}, "tags": {"phone": PHONE},
        "breadcrumbs": {"values": [{"message": PHONE}]}, "un_futur_champ": PHONE,
        "exception": {"values": [{"type": "ValueError", "value": PHONE, "stacktrace": {"frames": [
            {"filename": "a.py", "function": "f", "lineno": 3, "vars": {"phone": PHONE}, "context_line": PHONE},
        ]}}]},
    }
    clean = scrub_event(event)
    assert PHONE not in json.dumps(clean) and "parent@" not in json.dumps(clean)
    assert clean["transaction"] == "routers.x.fn"
    frame = clean["exception"]["values"][0]["stacktrace"]["frames"][0]
    assert clean["exception"]["values"][0]["type"] == "ValueError"
    assert frame == {"filename": "a.py", "function": "f", "lineno": 3}


def test_without_dsn_nothing_is_initialised(monkeypatch):
    monkeypatch.setattr(settings, "sentry_dsn", None)
    assert observability.setup_sentry() is False


@pytest.fixture
def sentry_capture(monkeypatch):
    """The real SDK, with everything it would send caught here instead of going out."""
    sent = []

    class CatchAll(Transport):
        def capture_envelope(self, envelope):
            sent.append(envelope.serialize().decode("utf-8", "replace"))

    real_init = sentry_sdk.init
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: real_init(**{**kw, "transport": CatchAll}))
    monkeypatch.setattr(settings, "sentry_dsn", "https://cle@sentry.invalid/1")
    yield sent
    real_init(dsn=None)


def test_what_really_leaves_for_sentry(sentry_capture):
    assert observability.setup_sentry() is True
    client = TestClient(_small_app(), raise_server_exceptions=False)
    r = client.get(f"/boom/{PHONE}?parent=Aminata", headers={"Authorization": "Bearer jeton-secret"})
    assert r.status_code == 500
    sentry_sdk.flush()

    assert sentry_capture, "the crash must reach the error tracker"
    sent = "\n".join(sentry_capture)
    assert "ValueError" in sent and "boom" in sent  # enough to find the bug
    for private in (PHONE, "Aminata", "jeton-secret", "INSERT INTO", "Authorization"):
        assert private not in sent, private


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["database"] == "ok"
    assert r.json()["isolation"] in ("active", "n/a")
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["X-Request-ID"]


def test_health_reports_a_database_failure_without_details(client, monkeypatch):
    from routers import health

    def fail(db):
        raise RuntimeError("postgresql://utilisateur:motdepasse@serveur/base")

    monkeypatch.setattr(health, "_check_database", fail)
    r = client.get("/api/health")
    assert r.status_code == 503 and r.json() == {"status": "error", "database": "error"}
