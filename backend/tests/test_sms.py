"""Notifications stored in the database, SMS outbox, consent, Orange SMS adapter."""
import base64
import json

import pytest

from config import settings
from conftest import auth, register_school
from database import SessionLocal
import models_educsn as models
from services.sms import OrangeSmsProvider, SimulatorSmsProvider, sms_text, to_msisdn


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def test_phone_and_text_formatting():
    assert to_msisdn("77 123 45 67") == "+221771234567"
    assert to_msisdn("+221 77 123 45 67") == "+221771234567"
    assert to_msisdn("12") is None
    assert sms_text("⚠️ ALERTE   ABSENCE 🎉 élève") == "ALERTE ABSENCE élève"
    assert len(sms_text("x" * 1000)) == 459


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole SMS", "dir.sms@test.sn", "freemium", "770000100")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Binta", "last_name": "Kane", "class_name": "6ème A", "parent_name": "Mme Kane", "parent_phone": "781230030"}]})
    sid = client.get("/api/students", headers=auth(tok)).json()[0]["id"]
    fam = client.get("/api/team", headers=auth(tok)).json()["families"][0]
    code = client.post(f"/api/team/students/{fam['student_id']}/parent-account", headers=auth(tok), json={}).json()["activation_code"]
    parent = client.post("/api/v1/auth/activate", json={"identifier": "781230030", "code": code, "password": "Parent123"}).json()
    return {"tok": tok, "sid": sid, "school_id": d["school"]["id"], "parent": parent["access_token"]}


def _absent(client, school, date):
    r = client.post("/api/attendance", headers=auth(school["tok"]), json={"student_id": school["sid"], "status": "Absent", "date": date})
    assert r.status_code == 200


def _last(school):
    db = SessionLocal()
    try:
        return db.query(models.Notification).filter(models.Notification.school_id == school["school_id"]) \
            .order_by(models.Notification.id.desc()).first()
    finally:
        db.close()


@pytest.fixture
def sms_on(client, school, monkeypatch):
    monkeypatch.setattr(settings, "sms_provider", "simulator")
    SimulatorSmsProvider.sent.clear()
    SimulatorSmsProvider.fail_next = 0
    assert client.post("/api/sms/settings", headers=auth(school["tok"]), json={"sms_enabled": True}).status_code == 200
    yield
    client.post("/api/sms/settings", headers=auth(school["tok"]), json={"sms_enabled": False})


# --------------------------------------------------------------------------- #
# Inbox in the database
# --------------------------------------------------------------------------- #
def test_inbox_is_persisted_and_clearable(client, school):
    _absent(client, school, "2026-09-07")
    n = _last(school)
    assert n.kind == "absence" and n.phone == "781230030" and n.sms_status == "none"  # SMS off by default
    inbox = client.post("/api/notifications/inbox", json={"phone": "781230030"}, headers=auth(school["parent"])).json()
    assert any("absent le 2026-09-07" in m["text"] for m in inbox)
    assert client.post("/api/notifications/clear", json={"phone": "781230030"}, headers=auth(school["parent"])).status_code == 200
    assert client.post("/api/notifications/inbox", json={"phone": "781230030"}, headers=auth(school["parent"])).json() == []


# --------------------------------------------------------------------------- #
# SMS outbox
# --------------------------------------------------------------------------- #
def test_absence_sms_sent_when_enabled(client, school, sms_on):
    _absent(client, school, "2026-09-08")
    n = _last(school)
    assert n.sms_status == "sent" and n.sms_attempts == 1
    assert SimulatorSmsProvider.sent[-1]["to"] == "+221781230030"
    assert "absent le 2026-09-08" in SimulatorSmsProvider.sent[-1]["text"]


def test_grades_stay_in_app(client, school, sms_on):
    client.post("/api/grades", headers=auth(school["tok"]), json={"student_id": school["sid"], "subject": "Maths", "score": 12})
    assert _last(school).sms_status == "none" and SimulatorSmsProvider.sent == []


def test_parent_can_refuse_sms(client, school, sms_on):
    assert client.post("/api/me/sms-preference", headers=auth(school["parent"]), json={"sms_opt_out": True}).status_code == 200
    assert client.get("/api/me/sms-preference", headers=auth(school["parent"])).json() == {"sms_opt_out": True}
    _absent(client, school, "2026-09-09")
    assert _last(school).sms_status == "opted_out" and SimulatorSmsProvider.sent == []
    # ...but the message is still in the inbox
    assert any("2026-09-09" in m["text"] for m in client.post("/api/notifications/inbox", json={"phone": "781230030"}, headers=auth(school["parent"])).json())
    client.post("/api/me/sms-preference", headers=auth(school["parent"]), json={"sms_opt_out": False})


def test_failures_are_retried_then_marked_failed(client, school, sms_on):
    SimulatorSmsProvider.fail_next = 3
    _absent(client, school, "2026-09-10")                       # attempt 1 fails
    assert _last(school).sms_status == "queued"
    client.post("/api/sms/dispatch", headers=auth(school["tok"]))  # attempt 2
    client.post("/api/sms/dispatch", headers=auth(school["tok"]))  # attempt 3 -> failed
    n = _last(school)
    assert n.sms_status == "failed" and n.sms_attempts == 3 and "simulé" in n.sms_error

    r = client.post(f"/api/sms/{n.id}/retry", headers=auth(school["tok"]))
    assert r.status_code == 200 and r.json()["sent"] == 1
    assert _last(school).sms_status == "sent"


def test_overview_and_permissions(client, school, sms_on, world):
    ov = client.get("/api/sms/overview", headers=auth(school["tok"])).json()
    assert ov["sms_enabled"] is True and ov["provider"] == "simulator" and ov["stats_30_days"]["sent"] >= 1
    assert all(r["status"] != "none" for r in ov["recent"])
    assert client.get("/api/sms/overview", headers=auth(school["parent"])).status_code == 403
    assert client.post("/api/sms/settings", headers=auth(school["parent"]), json={"sms_enabled": False}).status_code == 403
    # Another school cannot retry this school's SMS
    nid = _last(school).id
    assert client.post(f"/api/sms/{nid}/retry", headers=auth(world["tA"])).status_code == 404


def test_cron_requires_secret(client, monkeypatch):
    assert client.get("/api/cron/send-sms").status_code == 401
    monkeypatch.setattr(settings, "cron_secret", "cron-sms-secret")
    assert client.get("/api/cron/send-sms", headers={"Authorization": "Bearer cron-sms-secret"}).status_code == 200


# --------------------------------------------------------------------------- #
# Orange SMS adapter (HTTP replaced: no network)
# --------------------------------------------------------------------------- #
def test_orange_provider_requests(monkeypatch):
    monkeypatch.setattr(settings, "orange_sms_authorization", None)
    monkeypatch.setattr(settings, "orange_sms_client_id", "cid")
    monkeypatch.setattr(settings, "orange_sms_client_secret", "csecret")
    monkeypatch.setattr(settings, "orange_sms_sender_name", "EDUCSN")
    monkeypatch.setattr(OrangeSmsProvider, "_token", None)
    calls = []

    def fake_http(self, url, data, headers):
        calls.append((url, data, headers))
        if url == OrangeSmsProvider.TOKEN_URL:
            return 200, json.dumps({"access_token": "tok-abc", "expires_in": "3600", "token_type": "Bearer"}), {}
        return 201, "{}", {"Location": "https://api.orange.com/smsmessaging/v1/outbound/tel%3A%2B2210000/requests/r1"}

    monkeypatch.setattr(OrangeSmsProvider, "_http", fake_http)
    provider = OrangeSmsProvider()
    assert provider.send("77 123 45 67", "Bonjour ⚠️ test").endswith("/requests/r1")
    provider.send("781112233", "Deuxième")

    token_calls = [c for c in calls if c[0] == OrangeSmsProvider.TOKEN_URL]
    assert len(token_calls) == 1  # token cached between messages
    assert token_calls[0][2]["Authorization"] == "Basic " + base64.b64encode(b"cid:csecret").decode()
    assert token_calls[0][1] == b"grant_type=client_credentials"

    url, data, headers = calls[1]
    assert url == "https://api.orange.com/smsmessaging/v1/outbound/tel%3A%2B2210000/requests"
    assert headers["Authorization"] == "Bearer tok-abc"
    body = json.loads(data)["outboundSMSMessageRequest"]
    assert body == {"address": "tel:+221771234567", "senderAddress": "tel:+2210000", "senderName": "EDUCSN",
                    "outboundSMSTextMessage": {"message": "Bonjour test"}}


def test_orange_provider_errors(monkeypatch):
    from services.sms import SmsError
    monkeypatch.setattr(settings, "orange_sms_authorization", "Basic xyz")
    monkeypatch.setattr(OrangeSmsProvider, "_token", None)
    monkeypatch.setattr(OrangeSmsProvider, "_http", lambda self, u, d, h: (401, "Invalid credentials", {}))
    with pytest.raises(SmsError):
        OrangeSmsProvider().send("771234567", "x")
    monkeypatch.setattr(settings, "orange_sms_authorization", None)
    monkeypatch.setattr(settings, "orange_sms_client_id", None)
    with pytest.raises(SmsError):
        OrangeSmsProvider()
