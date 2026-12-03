"""Rights over personal data: phones out of URLs, export, deletion, retention."""
import datetime

import pytest

from config import settings
from conftest import PASSWORD, auth, register_school, tx_id
from database import SessionLocal
import models_educsn as models


def _school(client, suffix, phones):
    d = register_school(client, f"Ecole Donnees {suffix}", f"dir.donnees.{suffix}@test.sn", "freemium", None)
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": first, "last_name": "Sow", "class_name": "5ème A", "parent_name": "Aminata Sow", "parent_phone": phone}
        for first, phone in phones
    ]})
    students = {s["name"].split()[0]: s for s in client.get("/api/students", headers=auth(tok)).json()}
    return {"tok": tok, "id": d["school"]["id"], "students": students}


def _parent_account(client, school, student):
    r = client.post(f"/api/team/students/{student['id']}/parent-account", headers=auth(school["tok"]), json={})
    assert r.status_code == 200, r.text
    data = r.json()
    token = client.post("/api/v1/auth/activate", json={"identifier": data["identifier"], "code": data["activation_code"],
                                                       "password": "NouveauMdp1"}).json()["access_token"]
    return token, data["user"]["id"] if "user" in data else None


def _fill(client, school, sid):
    tok = auth(school["tok"])
    assert client.post("/api/grades", headers=tok, json={"student_id": sid, "subject": "Maths", "score": 12}).status_code == 200
    assert client.post("/api/attendance", headers=tok, json={"student_id": sid, "status": "Absent", "reason": "Maladie",
                                                             "date": "2026-10-05"}).status_code == 200
    cash = client.post("/api/payments/cash", headers=tok, json={"student_id": sid, "amount": 20000, "note": "Remis par sa tante Awa"})
    assert cash.status_code == 200, cash.text
    pending = client.post(f"/api/payments/{sid}/pay", headers=tok, json={"amount": 5000, "method": "Wave", "phone": "770000000", "operator_ref": tx_id()})
    assert pending.status_code == 200
    return cash.json()["receipt_number"], pending.json()["reference"]


# --------------------------------------------------------------------------- #
# Phone numbers out of URLs
# --------------------------------------------------------------------------- #
def test_inbox_is_read_with_the_phone_in_the_body(client):
    school = _school(client, "url", [("Awa", "770000801")])
    tok = auth(school["tok"])
    client.post("/api/attendance", headers=tok, json={"student_id": school["students"]["Awa"]["id"], "status": "Absent"})

    assert client.get("/api/notifications/770000801", headers=tok).status_code in (404, 405)
    assert client.post("/api/notifications/770000801/clear", headers=tok).status_code in (404, 405)

    inbox = client.post("/api/notifications/inbox", headers=tok, json={"phone": "770000801"})
    assert inbox.status_code == 200 and len(inbox.json()) == 1
    assert client.post("/api/notifications/inbox", json={"phone": "770000801"}).status_code == 401
    assert client.post("/api/notifications/clear", headers=tok, json={"phone": "770000801"}).status_code == 200
    assert client.post("/api/notifications/inbox", headers=tok, json={"phone": "770000801"}).json() == []


def test_no_route_has_a_phone_in_its_path():
    from main import app
    assert not [r.path for r in app.routes if "phone" in getattr(r, "path", "")]


# --------------------------------------------------------------------------- #
# Export
# --------------------------------------------------------------------------- #
def test_student_export_holds_everything_and_no_secret(client):
    school = _school(client, "export", [("Awa", "770000811"), ("Ali", "770000812")])
    awa, ali = school["students"]["Awa"], school["students"]["Ali"]
    _fill(client, school, awa["id"])

    r = client.get(f"/api/students/{awa['id']}/export", headers=auth(school["tok"]))
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    data = r.json()
    assert data["student"]["first_name"] == "Awa" and data["parent"]["phone"] == "770000811"
    assert data["student"]["grades"][0]["score"] == 12
    assert data["student"]["attendances"][0]["reason"] == "Maladie"
    assert {p["amount"] for p in data["student"]["payments"]} == {20000, 5000}
    assert any("absent" in n["text"] for n in data["student"]["notifications"])
    for secret in ("password_hash", "activation_code_hash", "token_version", "provider_token", "checkout_url"):
        assert secret not in r.text

    # A parent gets their own child only; other roles and other schools get nothing
    parent, _ = _parent_account(client, school, awa)
    assert client.get(f"/api/students/{awa['id']}/export", headers=auth(parent)).status_code == 200
    assert client.get(f"/api/students/{ali['id']}/export", headers=auth(parent)).status_code in (403, 404)
    assert client.get(f"/api/students/{awa['id']}/export").status_code == 401
    other = _school(client, "export2", [("Ibou", "770000813")])
    assert client.get(f"/api/students/{awa['id']}/export", headers=auth(other["tok"])).status_code == 404


def test_school_export_stays_in_the_school(client):
    school = _school(client, "ecole", [("Awa", "770000821")])
    other = _school(client, "ecole2", [("Ibou", "770000822")])
    _fill(client, school, school["students"]["Awa"]["id"])
    _fill(client, other, other["students"]["Ibou"]["id"])

    r = client.get("/api/school/export", headers=auth(school["tok"]))
    assert r.status_code == 200
    data = r.json()
    assert data["school"]["id"] == school["id"]
    assert [s["first_name"] for s in data["students"]] == ["Awa"]
    assert data["students"][0]["grades"] and data["staff"][0]["role"] == "director"
    assert "Ibou" not in r.text and "password_hash" not in r.text

    parent, _ = _parent_account(client, school, school["students"]["Awa"])
    assert client.get("/api/school/export", headers=auth(parent)).status_code == 403


# --------------------------------------------------------------------------- #
# Deletion
# --------------------------------------------------------------------------- #
def test_delete_requires_the_director_and_the_exact_matricule(client):
    school = _school(client, "garde", [("Awa", "770000831")])
    awa = school["students"]["Awa"]
    url = f"/api/students/{awa['id']}/delete"
    body = {"student_number": awa["student_number"]}
    assert client.post(url, json=body).status_code == 401
    parent, _ = _parent_account(client, school, awa)
    assert client.post(url, headers=auth(parent), json=body).status_code == 403
    other = _school(client, "garde2", [("Ibou", "770000832")])
    assert client.post(url, headers=auth(other["tok"]), json=body).status_code == 404
    assert client.post(url, headers=auth(school["tok"]), json={"student_number": "FAUX"}).status_code == 422
    assert client.get(f"/api/students/{awa['id']}", headers=auth(school["tok"])).status_code == 200


def test_delete_erases_the_identity_and_keeps_the_accounts(client):
    school = _school(client, "suppr", [("Awa", "770000841")])
    tok = auth(school["tok"])
    awa = school["students"]["Awa"]
    receipt, pending_ref = _fill(client, school, awa["id"])
    parent_token, _ = _parent_account(client, school, awa)
    collected = client.get("/api/summary", headers=tok).json()["total_collected"]

    r = client.post(f"/api/students/{awa['id']}/delete", headers=tok, json={"student_number": awa["student_number"]})
    assert r.status_code == 200, r.text
    assert r.json()["parent_deleted"] is True and r.json()["payments_kept"] == 2

    assert client.get(f"/api/students/{awa['id']}", headers=tok).status_code == 404
    assert client.get("/api/students", headers=tok).json() == []
    # The family's account is gone, including its current session
    assert client.get("/api/me/students", headers=auth(parent_token)).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "770000841", "password": "NouveauMdp1"}).status_code == 401

    # The school's money is unchanged and the receipt stays in the journal, without any name
    assert client.get("/api/summary", headers=tok).json()["total_collected"] == collected
    journal = client.get("/api/finance/export/transactions.csv", headers=tok).text
    assert receipt in journal and "Élève supprimé" in journal
    for private in ("Awa", "Sow", "tante"):
        assert private not in journal
    # A request whose money never arrived no longer waits for confirmation
    assert client.get("/api/v1/payments/pending", headers=tok).json() == []

    with SessionLocal() as db:
        assert db.query(models.Student).filter_by(id=awa["id"]).count() == 0
        assert db.query(models.Grade).filter_by(student_id=awa["id"]).count() == 0
        assert db.query(models.Attendance).filter_by(student_id=awa["id"]).count() == 0
        assert db.query(models.Notification).filter_by(phone="770000841").count() == 0
        assert db.query(models.Parent).filter_by(phone="770000841").count() == 0
        kept = db.query(models.Payment).filter_by(reference=pending_ref).one()
        assert kept.status == "Rejeté" and kept.student_id is None
        trace = db.query(models.AuditLog).filter_by(action="student.delete", target_id=str(awa["id"])).one()
        assert "Awa" not in (trace.details or "") and "770000841" not in (trace.details or "")

    export = client.get("/api/school/export", headers=tok)
    assert export.status_code == 200 and len(export.json()["payments_without_student"]) == 2
    assert "Awa" not in export.text


def test_parent_stays_while_another_child_remains(client):
    school = _school(client, "fratrie", [("Awa", "770000851"), ("Ali", "770000851")])
    tok = auth(school["tok"])
    awa, ali = school["students"]["Awa"], school["students"]["Ali"]
    parent_token, _ = _parent_account(client, school, awa)

    r = client.post(f"/api/students/{awa['id']}/delete", headers=tok, json={"student_number": awa["student_number"]})
    assert r.status_code == 200 and r.json()["parent_deleted"] is False
    mine = client.get("/api/me/students", headers=auth(parent_token))
    assert mine.status_code == 200 and [s["id"] for s in mine.json()] == [ali["id"]]


# --------------------------------------------------------------------------- #
# Retention
# --------------------------------------------------------------------------- #
@pytest.fixture
def cron(monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", "secret-de-test")
    return {"Authorization": "Bearer secret-de-test"}


def test_retention_purges_only_what_is_expired(client, cron):
    school = _school(client, "conservation", [("Awa", "770000861")])
    now = models.utcnow_naive()
    old = now - datetime.timedelta(days=settings.notification_retention_days + 1)
    very_old = now - datetime.timedelta(days=settings.audit_retention_days + 1)
    with SessionLocal() as db:
        db.add(models.Notification(school_id=school["id"], phone="770000861", text="ANCIEN", created_at=old))
        db.add(models.Notification(school_id=school["id"], phone="770000861", text="RECENT", created_at=now))
        db.add(models.AuditLog(school_id=school["id"], action="grade.add", details="ANCIEN", created_at=very_old))
        db.add(models.AuditLog(school_id=school["id"], action="grade.add", details="RECENT", created_at=old))
        db.add(models.AuditLog(school_id=school["id"], action="student.delete", details="PREUVE", created_at=very_old))
        db.commit()

    assert client.get("/api/cron/retention").status_code == 401
    assert client.get("/api/cron/retention", headers={"Authorization": "Bearer faux"}).status_code == 401
    r = client.get("/api/cron/retention", headers=cron)
    assert r.status_code == 200 and r.json()["notifications_deleted"] >= 1 and r.json()["audit_entries_deleted"] >= 1

    with SessionLocal() as db:
        texts = {n.text for n in db.query(models.Notification).filter_by(phone="770000861")}
        assert "ANCIEN" not in texts and "RECENT" in texts
        details = {a.details for a in db.query(models.AuditLog).filter_by(school_id=school["id"])}
        assert "ANCIEN" not in details and "RECENT" in details and "PREUVE" in details
    assert client.get(f"/api/students/{school['students']['Awa']['id']}", headers=auth(school["tok"])).status_code == 200


def test_retention_is_refused_without_a_configured_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "cron_secret", None)
    assert client.get("/api/cron/retention", headers={"Authorization": "Bearer None"}).status_code == 401


# --------------------------------------------------------------------------- #
# Acceptance of the policy
# --------------------------------------------------------------------------- #
def test_registration_records_the_accepted_policy_version(client):
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": "Ecole Politique", "director_name": "Dir Politique", "email": "dir.politique@test.sn",
        "password": PASSWORD, "subscription_plan": "freemium", "privacy_version": "projet-2026-11",
    })
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        entry = db.query(models.AuditLog).filter_by(action="school.register", school_id=r.json()["school"]["id"]).one()
        assert "projet-2026-11" in entry.details
