"""Tuition request without duplicates, school's receiving numbers, attendance sheets sent late or twice."""
import datetime

import pytest

from config import settings
from conftest import auth, register_school, tx_id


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


def _pay(client, school, sid, amount=20000, method="Wave", operator_ref=None, expect=200):
    r = client.post(f"/api/payments/{sid}/pay", headers=auth(school["tok"]),
                    json={"amount": amount, "method": method, "phone": "770000702", "operator_ref": operator_ref or tx_id()})
    assert r.status_code == expect, r.text
    return r.json()


def _pending(client, school, sid):
    return [t for t in client.get(f"/api/students/{sid}/account", headers=auth(school["tok"])).json()["transactions"]
            if t["status"] == "En attente"]


def test_same_request_twice_creates_one_transaction(client, school):
    first = _pay(client, school, school["bara"], operator_ref="MP231203.1010.A12345")
    # The same SMS declared twice (double tap, parent coming back): one request
    assert _pay(client, school, school["bara"], operator_ref="mp231203.1010.a12345")["reference"] == first["reference"]
    assert len(_pending(client, school, school["bara"])) == 1
    assert _pending(client, school, school["bara"])[0]["operator_ref"] == "MP231203.1010.A12345"
    # Another payment is another SMS, so another transaction ID
    assert _pay(client, school, school["bara"], amount=5000)["reference"] != first["reference"]
    assert len(_pending(client, school, school["bara"])) == 2


def test_a_transaction_id_pays_only_once(client, school):
    _pay(client, school, school["bara"], operator_ref="T_UNIQUE_000123")
    # Not for another pupil, even of the same family
    r = _pay(client, school, school["aby"], operator_ref="T_UNIQUE_000123", expect=409)
    assert "déjà été utilisé" in r["detail"]
    # Once the school has rejected it (money never arrived), the ID is free again
    ref = _pending(client, school, school["bara"])[0]["reference"]
    assert client.post(f"/api/v1/payments/{ref}/confirm", headers=auth(school["tok"]),
                       json={"approved": False}).status_code == 200
    _pay(client, school, school["aby"], operator_ref="T_UNIQUE_000123")


def test_the_transaction_id_is_required_without_a_gateway(client, school):
    before = len(_pending(client, school, school["bara"]))
    for bad in ("", "12", "ID avec espaces!"):
        r = client.post(f"/api/payments/{school['bara']}/pay", headers=auth(school["tok"]),
                        json={"amount": 1000, "method": "Wave", "phone": "770000702", "operator_ref": bad})
        assert r.status_code == 422 and "ID de transaction" in r.json()["detail"], bad
    assert len(_pending(client, school, school["bara"])) == before


def test_the_school_sees_who_paid_and_the_transaction_id(client, school):
    _pay(client, school, school["bara"], amount=3000, operator_ref="T_VISIBLE_42")
    row = next(p for p in client.get("/api/v1/payments/pending", headers=auth(school["tok"])).json()
               if p["operator_ref"] == "T_VISIBLE_42")
    assert row["payer_phone"] == "770000702" and row["amount"] == 3000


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
    assert "sur le 771112233" in message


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
