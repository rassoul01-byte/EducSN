"""Absence justifications from the family to the direction, and WhatsApp links to parents."""
from urllib.parse import unquote

import pytest

from config import settings
from conftest import auth, register_school


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole Justifs", "dir.justifs@test.sn", "freemium", None)
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Aby", "last_name": "Diallo", "class_name": "6ème A", "parent_name": "Mme Diallo", "parent_phone": "770000901"},
        {"first_name": "Bara", "last_name": "Sy", "class_name": "6ème A", "parent_name": "M. Sy", "parent_phone": ""},
    ]})
    students = {s["name"].split()[0]: s["id"] for s in client.get("/api/students", headers=auth(tok)).json()}
    account = client.post(f"/api/team/students/{students['Aby']}/parent-account", headers=auth(tok), json={}).json()
    parent = client.post("/api/v1/auth/activate", json={"identifier": account["identifier"], "code": account["activation_code"],
                                                        "password": "NouveauMdp1"}).json()["access_token"]
    other = register_school(client, "Ecole Voisine Justifs", "dir.voisine.justifs@test.sn", "freemium", None)["access_token"]
    return {"tok": tok, "parent": parent, "other": other, **students}


def _pending(client, token):
    return client.get("/api/director/justifications", headers=auth(token)).json()


def test_parent_justifies_and_director_decides(client, school):
    tok = school["tok"]
    assert client.post("/api/attendance", headers=auth(tok), json={"student_id": school["Aby"], "status": "Absent", "date": "2026-10-12"}).status_code == 200
    r = client.post(f"/api/students/{school['Aby']}/justification", headers=auth(school["parent"]),
                    json={"date": "2026-10-12", "text": "Rendez-vous médical"})
    assert r.status_code == 200

    pending = _pending(client, tok)
    assert [p["text"] for p in pending] == ["Rendez-vous médical"] and pending[0]["student_name"] == "Aby Diallo"
    # Another school sees nothing and decides nothing
    assert _pending(client, school["other"]) == []
    url = f"/api/director/justifications/{pending[0]['attendance_id']}/validate"
    assert client.post(url, headers=auth(school["other"]), json={"approved": True}).status_code == 404
    assert client.post(url, headers=auth(school["parent"]), json={"approved": True}).status_code == 403

    assert client.post(url, headers=auth(tok), json={"approved": True}).status_code == 200
    assert _pending(client, tok) == []
    attendance = [a for a in client.get(f"/api/students/{school['Aby']}", headers=auth(tok)).json()["attendances"] if a["date"] == "2026-10-12"][0]
    assert attendance["is_justified"] is True and attendance["justification_status"] == "Approved"
    inbox = client.post("/api/notifications/inbox", headers=auth(school["parent"]), json={"phone": "770000901"}).json()
    assert any("ACCEPTÉ" in n["text"] for n in inbox)


def test_refused_justification_is_not_justified(client, school):
    client.post(f"/api/students/{school['Aby']}/justification", headers=auth(school["parent"]),
                json={"date": "2026-10-13", "text": "Raison familiale"})
    attendance_id = _pending(client, school["tok"])[0]["attendance_id"]
    assert client.post(f"/api/director/justifications/{attendance_id}/validate", headers=auth(school["tok"]),
                       json={"approved": False}).status_code == 200
    attendance = [a for a in client.get(f"/api/students/{school['Aby']}", headers=auth(school["tok"])).json()["attendances"] if a["date"] == "2026-10-13"][0]
    assert attendance["is_justified"] is False and attendance["justification_status"] == "Rejected"


def test_a_parent_justifies_only_their_own_child(client, school):
    r = client.post(f"/api/students/{school['Bara']}/justification", headers=auth(school["parent"]),
                    json={"date": "2026-10-14", "text": "Pas mon enfant"})
    assert r.status_code in (403, 404)
    assert client.post(f"/api/students/{school['Aby']}/justification", headers=auth(school["tok"]),
                       json={"date": "2026-10-14", "text": "Réservé aux parents"}).status_code == 403


def test_justification_created_without_attendance_uses_the_current_term(client, school):
    assert client.post("/api/grades", headers=auth(school["tok"]), json={
        "student_id": school["Aby"], "subject": "Maths", "score": 11, "term": "Trimestre 2"}).status_code == 200
    assert client.post(f"/api/students/{school['Aby']}/justification", headers=auth(school["parent"]),
                       json={"date": "2026-10-15", "text": "Fièvre passagère"}).status_code == 200
    import models_educsn as models
    from database import SessionLocal
    with SessionLocal() as db:
        row = db.query(models.Attendance).filter_by(student_id=school["Aby"], date="2026-10-15").one()
        assert row.term == "Trimestre 2"


@pytest.mark.parametrize("kind,expected", [("absence", "absence"), ("payment_reminder", "scolarité"), ("bulletin", "ulletin")])
def test_whatsapp_message_goes_to_the_parent_with_the_real_link(client, school, kind, expected):
    r = client.post("/api/v1/whatsapp/send-notification", headers=auth(school["tok"]),
                    json={"student_id": school["Aby"], "notification_type": kind})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["whatsapp_url"].startswith("https://wa.me/221770000901?text=")
    assert expected in data["formatted_message"]
    assert settings.public_app_url in unquote(data["whatsapp_url"])
    assert "educsn.sn" not in data["whatsapp_url"]


def test_whatsapp_link_is_for_the_school_staff_only(client, school):
    url = f"/api/v1/whatsapp/link/{school['Aby']}"
    r = client.get(url, headers=auth(school["tok"]))
    assert r.status_code == 200 and r.json()["whatsapp_url"].startswith("https://wa.me/221770000901")
    assert client.get(url).status_code == 401
    assert client.get(url, headers=auth(school["parent"])).status_code == 403
    assert client.get(url, headers=auth(school["other"])).status_code == 404


def test_whatsapp_without_a_parent_number_says_so(client, school):
    r = client.get(f"/api/v1/whatsapp/link/{school['Bara']}", headers=auth(school["tok"]))
    assert r.status_code == 404 and "non trouvé" in r.json()["detail"]
