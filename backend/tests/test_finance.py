"""Finances: fee plans, schedule, real amounts, arrears, receipts, exports."""
import datetime

import pytest

from conftest import auth, register_school, tx_id
from database import SessionLocal
import models_educsn as models
from services import payments
from services.school_year import school_year

TODAY = datetime.date(2026, 11, 20)  # fixed date: results do not depend on when the CI runs


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole Finances", "dir.finances@test.sn", "freemium", "770000080")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Khady", "last_name": "Ba", "class_name": "5ème A", "parent_name": "Mme Ba", "parent_phone": "781230010"},
        {"first_name": "=HYPERLINK(\"http://x\")", "last_name": "Pirate", "class_name": "5ème A"},
        {"first_name": "Omar", "last_name": "Sy", "class_name": "3ème A"},
    ]})
    students = {s["last_name"]: s for s in client.get("/api/students", headers=auth(tok)).json()}
    return {"tok": tok, "school_id": d["school"]["id"], "students": students}


def _student(db, sid):
    return db.get(models.Student, sid)


# --------------------------------------------------------------------------- #
# Schedule and account (fixed date)
# --------------------------------------------------------------------------- #
def test_schedule_from_plan():
    plan = models.FeePlan(registration_fee=20000, monthly_fee=15000, months=9, first_month=10, due_day=5)
    items = payments.schedule(plan, "2026 - 2027")
    assert len(items) == 10 and sum(i["amount"] for i in items) == 155000
    assert items[0] == {"label": "Inscription", "amount": 20000, "due_date": "2026-10-05"}
    assert items[1]["label"] == "Mensualité Octobre 2026"
    assert items[3] == {"label": "Mensualité Décembre 2026", "amount": 15000, "due_date": "2026-12-05"}
    assert items[-1] == {"label": "Mensualité Juin 2027", "amount": 15000, "due_date": "2027-06-05"}


def test_no_plan_falls_back_to_annual_fee():
    items = payments.schedule(None, "2026 - 2027")
    assert items == [{"label": "Scolarité annuelle", "amount": 90000, "due_date": "2026-10-05"}]


def test_account_allocation_and_arrears(client, school):
    tok = school["tok"]
    khady = school["students"]["Ba"]
    db = SessionLocal()
    try:
        db.add(models.FeePlan(school_id=school["school_id"], class_id=khady["class_id"], school_year=school_year(TODAY),
                              registration_fee=20000, monthly_fee=15000, months=9, first_month=10, due_day=5))
        db.commit()
    finally:
        db.close()

    r = client.post("/api/payments/cash", headers=auth(tok), json={"student_id": khady["id"], "amount": 30000, "note": "Inscription + acompte"})
    assert r.status_code == 200 and r.json()["receipt_number"].startswith("REC-")

    db = SessionLocal()
    try:
        acc = payments.student_account(db, _student(db, khady["id"]), today=TODAY)
    finally:
        db.close()
    # Due by 20/11: registration 20 000 + October 15 000 + November 15 000 = 50 000 ; paid 30 000
    assert acc["total_due"] == 155000 and acc["due_to_date"] == 50000 and acc["paid"] == 30000
    assert acc["overdue_amount"] == 20000 and acc["balance"] == 125000 and acc["status"] == "Partiel"
    assert [i["status"] for i in acc["schedule"][:3]] == ["Payé", "Partiel", "À payer"]
    assert acc["schedule"][1]["remaining"] == 5000 and acc["schedule"][1]["overdue"] is True
    assert acc["next_due"] == {"label": "Mensualité Octobre 2026", "amount": 5000, "due_date": "2026-10-05"}
    assert payments.risk_payment_status(acc) == "Partiel"


def test_cash_records_the_real_amount(client, school):
    sy = school["students"]["Sy"]
    before = client.get(f"/api/students/{sy['id']}/account", headers=auth(school["tok"])).json()["paid"]
    client.post("/api/payments/cash", headers=auth(school["tok"]), json={"student_id": sy["id"], "amount": 1})
    after = client.get(f"/api/students/{sy['id']}/account", headers=auth(school["tok"])).json()
    assert after["paid"] == before + 1 and after["status"] == "Partiel"  # 1 FCFA no longer pays a whole instalment


# --------------------------------------------------------------------------- #
# Fee plans through the API
# --------------------------------------------------------------------------- #
def test_fee_plans_default_class_override_and_reset(client, school):
    tok = school["tok"]
    omar = school["students"]["Sy"]
    r = client.post("/api/fees/plans", headers=auth(tok), json={
        "class_id": None, "registration_fee": 10000, "monthly_fee": 10000, "months": 9, "first_month": 10, "due_day": 5})
    assert r.status_code == 200 and r.json()["plan"]["total"] == 100000
    plans = client.get("/api/fees/plans", headers=auth(tok)).json()
    row = next(c for c in plans["classes"] if c["class_id"] == omar["class_id"])
    assert row["uses_default"] is True and row["total"] == 100000
    assert client.get(f"/api/students/{omar['id']}/account", headers=auth(tok)).json()["total_due"] == 100000

    client.post("/api/fees/plans", headers=auth(tok), json={
        "class_id": omar["class_id"], "registration_fee": 25000, "monthly_fee": 20000, "months": 9, "first_month": 10, "due_day": 5})
    assert client.get(f"/api/students/{omar['id']}/account", headers=auth(tok)).json()["total_due"] == 205000

    client.post(f"/api/fees/plans/{omar['class_id']}/reset", headers=auth(tok))
    assert client.get(f"/api/students/{omar['id']}/account", headers=auth(tok)).json()["total_due"] == 100000


def test_fee_plan_validation_and_permissions(client, school, world):
    bad = {"class_id": None, "registration_fee": -5, "monthly_fee": 10000, "months": 9, "first_month": 10, "due_day": 5}
    assert client.post("/api/fees/plans", headers=auth(school["tok"]), json=bad).status_code == 422
    other_class = {"class_id": school["students"]["Ba"]["class_id"], "registration_fee": 0,
                   "monthly_fee": 1, "months": 1, "first_month": 10, "due_day": 5}
    assert client.post("/api/fees/plans", headers=auth(world["tA"]), json=other_class).status_code == 404

    staff = client.post("/api/team/staff", headers=auth(school["tok"]),
                        json={"full_name": "Compta Finances", "role": "accountant", "email": "compta.fin@test.sn"}).json()
    acc = client.post("/api/v1/auth/activate", json={"identifier": "compta.fin@test.sn", "code": staff["activation_code"],
                                                      "password": "Compta123"}).json()["access_token"]
    assert client.get("/api/fees/plans", headers=auth(acc)).status_code == 200
    ok = {"class_id": None, "registration_fee": 0, "monthly_fee": 1, "months": 1, "first_month": 10, "due_day": 5}
    assert client.post("/api/fees/plans", headers=auth(acc), json=ok).status_code == 403


# --------------------------------------------------------------------------- #
# Receipts and exports
# --------------------------------------------------------------------------- #
def test_receipts(client, school, world):
    tok, khady = school["tok"], school["students"]["Ba"]
    tx = client.post("/api/payments/cash", headers=auth(tok), json={"student_id": khady["id"], "amount": 5000}).json()
    pdf = client.get(f"/api/payments/{tx['payment_id']}/receipt.pdf", headers=auth(tok))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get(f"/api/payments/{tx['payment_id']}/receipt.pdf", headers=auth(world["tA"])).status_code == 404

    # A pending Mobile Money request has no receipt until it is confirmed
    ref = client.post(f"/api/payments/{khady['id']}/pay", headers=auth(tok),
                      json={"amount": 15000, "method": "Wave", "phone": "781230010", "operator_ref": tx_id()}).json()["reference"]
    account = client.get(f"/api/students/{khady['id']}/account", headers=auth(tok)).json()
    pending_tx = next(t for t in account["transactions"] if t["reference"] == ref)
    assert pending_tx["receipt_number"] is None and account["pending"] == 15000
    assert client.get(f"/api/payments/{pending_tx['id']}/receipt.pdf", headers=auth(tok)).status_code == 404
    confirmed = client.post(f"/api/v1/payments/{ref}/confirm", headers=auth(tok), json={"approved": True}).json()
    assert confirmed["receipt_number"].startswith("REC-")


def test_exports_are_excel_friendly_and_safe(client, school):
    r = client.get("/api/finance/export/balances.csv", headers=auth(school["tok"]))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8")
    assert text.startswith("﻿Matricule;Nom;Prénom;Classe")
    assert "'=HYPERLINK" in text and ";=HYPERLINK" not in text  # formula neutralised (CSV injection)

    journal = client.get("/api/finance/export/transactions.csv", headers=auth(school["tok"])).content.decode("utf-8")
    assert "Inscription + acompte" in journal and "REC-" in journal
