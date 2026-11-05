"""Tuition request without duplicates, school's receiving numbers, attendance sheets sent late or twice."""
import datetime

import pytest

from config import settings
from conftest import auth, register_school


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole Appel Paiement", "dir.appelpaiement@test.sn", "freemium", "770000701")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Aby", "last_name": "Ka", "class_name": "6ème A", "parent_name": "M. Ka", "parent_phone": "770000702"},
        {"first_name": "Bara", "last_name": "Ly", "class_name": "6ème A", "parent_name": "M. Ly", "parent_phone": "770000703"},
    ]})
    students = {s["name"]: s["id"] for s in client.get("/api/students", headers=auth(tok)).json()}
    return {"tok": tok, "aby": students["Aby Ka"], "bara": students["Bara Ly"]}


def _pay(client, school, sid, amount=20000, method="Wave"):
    r = client.post(f"/api/payments/{sid}/pay", headers=auth(school["tok"]),
                    json={"amount": amount, "method": method, "phone": "770000702"})
    assert r.status_code == 200, r.text
    return r.json()


def _pending(client, school, sid):
    return [t for t in client.get(f"/api/students/{sid}/account", headers=auth(school["tok"])).json()["transactions"]
            if t["status"] == "En attente"]


def test_same_request_twice_creates_one_transaction(client, school):
    first = _pay(client, school, school["bara"])
    assert _pay(client, school, school["bara"])["reference"] == first["reference"]
    assert len(_pending(client, school, school["bara"])) == 1
    # Changing network keeps the single request
    again = _pay(client, school, school["bara"], method="Orange Money")
    assert again["reference"] == first["reference"]
    assert _pending(client, school, school["bara"])[0]["method"] == "Orange Money"
    # Another amount is another request; once treated, the same amount can be asked again
    assert _pay(client, school, school["bara"], amount=5000)["reference"] != first["reference"]
    assert client.post(f"/api/v1/payments/{first['reference']}/confirm", headers=auth(school["tok"]),
                       json={"approved": False}).status_code == 200
    assert _pay(client, school, school["bara"])["reference"] != first["reference"]


def test_gateway_request_resumes_the_same_checkout(client, school, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "simulator")
    first = _pay(client, school, school["bara"], amount=7000)
    assert first["checkout_url"]
    assert _pay(client, school, school["bara"], amount=7000)["checkout_url"] == first["checkout_url"]


def test_school_numbers_reach_the_parent(client, school):
    url = "/api/finance/payment-accounts"
    tok = auth(school["tok"])
    assert client.post(url, headers=tok, json={"wave_phone": "abc"}).status_code == 422
    r = client.post(url, headers=tok, json={"wave_phone": "+221 77 111 22 33", "orange_money_phone": ""})
    assert r.status_code == 200
    assert r.json() == {"wave_phone": "771112233", "orange_money_phone": None}
    assert client.get(url, headers=tok).json()["wave_phone"] == "771112233"

    acc = client.get(f"/api/students/{school['aby']}/account", headers=tok).json()
    assert acc["payment_options"]["wave_phone"] == "771112233"
    assert acc["payment_options"]["online"] is False
    message = _pay(client, school, school["aby"])["message"]
    assert "au 771112233 (Wave)" in message


def test_only_the_director_changes_the_numbers(client, school):
    assert client.post("/api/finance/payment-accounts", json={"wave_phone": "771112233"}).status_code == 401
    staff = client.post("/api/team/staff", headers=auth(school["tok"]),
                        json={"full_name": "Compta", "role": "accountant", "email": "compta.appel@test.sn"}).json()
    token = client.post("/api/v1/auth/activate", json={"identifier": "compta.appel@test.sn", "code": staff["activation_code"],
                                                       "password": "NouveauMdp1"}).json()["access_token"]
    assert client.get("/api/finance/payment-accounts", headers=auth(token)).status_code == 200
    assert client.post("/api/finance/payment-accounts", headers=auth(token), json={"wave_phone": "770000000"}).status_code == 403


def _sheet(client, school, date, status="Absent", sid=None):
    return client.post("/api/attendance/sheet", headers=auth(school["tok"]), json={
        "date": date, "entries": [{"student_id": sid or school["aby"], "status": status, "reason": "Maladie"}]})


def _absence_alerts(client, school, date):
    return [n for n in client.post("/api/notifications/inbox", json={"phone": "770000702"}, headers=auth(school["tok"])).json() if date in n["text"]]


def test_sheet_sent_twice_alerts_the_parent_once(client, school):
    date = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
    assert _sheet(client, school, date).json()["newly_absent"] == 1
    assert _sheet(client, school, date).json()["newly_absent"] == 0
    assert len(_absence_alerts(client, school, date)) == 1

    detail = client.get(f"/api/students/{school['aby']}", headers=auth(school["tok"])).json()
    assert [a for a in detail["attendances"] if a["date"] == date][0]["status"] == "Absent"

    # A correction overwrites the day
    assert _sheet(client, school, date, "Présent").status_code == 200
    detail = client.get(f"/api/students/{school['aby']}", headers=auth(school["tok"])).json()
    assert [a for a in detail["attendances"] if a["date"] == date][0]["status"] == "Présent"


def test_sheet_dates_are_bounded(client, school):
    today = datetime.date.today()
    assert _sheet(client, school, "2026-13-45").status_code == 422
    assert _sheet(client, school, (today + datetime.timedelta(days=2)).isoformat()).status_code == 422
    assert _sheet(client, school, (today - datetime.timedelta(days=31)).isoformat()).status_code == 422


def test_sheet_is_all_or_nothing_and_stays_in_the_school(client, school, world):
    date = (datetime.date.today() - datetime.timedelta(days=5)).isoformat()
    r = client.post("/api/attendance/sheet", headers=auth(school["tok"]), json={"date": date, "entries": [
        {"student_id": school["bara"], "status": "Absent"}, {"student_id": world["sid"], "status": "Absent"}]})
    assert r.status_code == 404
    detail = client.get(f"/api/students/{school['bara']}", headers=auth(school["tok"])).json()
    assert not [a for a in detail["attendances"] if a["date"] == date]


def test_sheet_uses_the_term_of_the_latest_mark(client, school):
    import models_educsn as models
    from database import SessionLocal

    tok = auth(school["tok"])
    assert client.post("/api/grades", headers=tok, json={"student_id": school["bara"], "subject": "Maths", "score": 12,
                                                         "term": "Trimestre 2"}).status_code == 200
    date = (datetime.date.today() - datetime.timedelta(days=6)).isoformat()
    assert _sheet(client, school, date, sid=school["bara"]).status_code == 200
    with SessionLocal() as db:
        row = db.query(models.Attendance).filter_by(student_id=school["bara"], date=date).one()
        assert row.term == "Trimestre 2"
