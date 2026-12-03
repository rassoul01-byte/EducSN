"""SaaS plans catalogue, trial, payments confirmed by the super-admin, expiry, read-only mode and reminders."""
import datetime

import pytest

from config import settings
from conftest import auth, register_school, PASSWORD, tx_id
from database import SessionLocal
import models_educsn as models
from services import subscriptions
from services.subscriptions import add_months

# Frozen date: results must not depend on when the CI runs (a run crossing midnight broke
# a version computing the date at collection time).
TODAY = datetime.date(2026, 11, 20)


@pytest.fixture(scope="module", autouse=True)
def frozen_today():
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subscriptions, "today", lambda: TODAY)
        yield


def _superadmin(client):
    r = client.post("/api/v1/auth/login", json={"email": "sa@test.local", "password": "SuperAdmin123"})
    assert r.status_code == 200
    return auth(r.json()["access_token"])


def _school(school_id):
    db = SessionLocal()
    try:
        return db.get(models.School, school_id)
    finally:
        db.close()


def _set_expiry(school_id, days_from_today, status=None):
    db = SessionLocal()
    try:
        s = db.get(models.School, school_id)
        s.subscription_expires_at = (TODAY + datetime.timedelta(days=days_from_today)).isoformat()
        if status:
            s.subscription_status = status
        db.commit()
    finally:
        db.close()


def _messages(phone):
    db = SessionLocal()
    try:
        return [n.text for n in db.query(models.Notification).filter(models.Notification.phone == phone)
                .order_by(models.Notification.id)]
    finally:
        db.close()


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole Abonnement", "dir.abo@test.sn", "basic", "770000400")
    return {"tok": auth(d["access_token"]), "id": d["school"]["id"], "phone": "770000400"}


def test_catalogue_is_public_and_drives_registration(client):
    cat = client.get("/api/plans").json()
    plans = {p["code"]: p for p in cat["plans"]}
    assert plans["basic"]["monthly_price"] == 45000 and plans["basic"]["student_limit"] == 200
    assert plans["entreprise"]["public"] is False and cat["trial_days"] == 30 and 12 in cat["durations"]

    r = client.post("/api/v1/auth/register-school", json={
        "school_name": "Ecole Ent", "director_name": "D", "email": "ent@test.sn", "password": PASSWORD,
        "subscription_plan": "entreprise"})
    assert r.status_code == 422  # not self-serve
    free = register_school(client, "Ecole Free", "dir.free@test.sn", "freemium", "770000401")["school"]
    assert free["subscription_status"] == "Active" and free["subscription_expires_at"] is None


def test_paid_plan_starts_with_30_day_trial(client, school):
    s = client.get("/api/subscription", headers=school["tok"]).json()
    assert s["status"] == "Trial" and s["plan"] == "basic" and s["student_limit"] == 200
    assert s["expires_at"] == (TODAY + datetime.timedelta(days=29)).isoformat() and s["days_left"] == 29
    assert s["invoices"] == [] and s["read_only"] is False


def test_checkout_amount_comes_from_catalogue(client, school):
    r = client.post("/api/subscription/checkout", headers=school["tok"],
                    json={"plan": "basic", "months": 3, "method": "Wave", "phone_number": "770000400", "operator_ref": tx_id(), "amount": 1})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["invoice"]["amount"] == 135000 and body["invoice"]["status"] == "En attente"
    # Paid straight to EducSN's Wave number: no fake link, the number is given instead
    assert body["checkout_url"] is None and body["pay_to"] == "782373942"
    assert body["invoice"]["operator_ref"].startswith("TXTEST")
    bad = [({"plan": "entreprise", "months": 1}, 400), ({"plan": "basic", "months": 2}, 400),
           ({"plan": "basic", "months": 1, "method": "Bitcoin"}, 400), ({"plan": "basic", "months": 24}, 422)]
    for extra, code in bad:
        payload = {"method": "Wave", "phone_number": "770000400", "operator_ref": tx_id(), **extra}
        assert client.post("/api/subscription/checkout", headers=school["tok"], json=payload).status_code == code, extra
    # Legacy endpoint: the client amount is ignored too
    r = client.post("/api/v1/payments/initiate", headers=school["tok"], json={
        "payment_type": "saas_subscription", "amount": 5, "method": "Orange Money", "phone_number": "770000400", "operator_ref": tx_id(),
        "plan_name": "premium"})
    assert r.status_code == 200 and r.json()["amount"] == 90000 and r.json()["ussd_code"] == "#144#"


def test_superadmin_confirms_payment(client, school, world):
    sa = _superadmin(client)
    pending = client.get("/api/saas/invoices?status=En attente", headers=sa).json()
    inv = next(i for i in pending if i["school_id"] == school["id"] and i["months"] == 3)
    assert client.get("/api/saas/invoices", headers=school["tok"]).status_code == 403
    assert client.post(f"/api/saas/invoices/{inv['id']}/confirm", headers=school["tok"], json={"approved": True}).status_code == 403

    r = client.post(f"/api/saas/invoices/{inv['id']}/confirm", headers=sa, json={"approved": True})
    assert r.status_code == 200
    # Paid months start after the trial
    start = TODAY + datetime.timedelta(days=30)
    end = add_months(start, 3) - datetime.timedelta(days=1)
    assert r.json()["period_start"] == start.isoformat() and r.json()["period_end"] == end.isoformat()
    s = client.get("/api/subscription", headers=school["tok"]).json()
    assert s["status"] == "Active" and s["expires_at"] == end.isoformat()
    assert any("paiement reçu" in m for m in _messages(school["phone"]))
    assert client.post(f"/api/saas/invoices/{inv['id']}/confirm", headers=sa, json={"approved": True}).status_code == 409

    other = next(i for i in client.get("/api/saas/invoices?status=En attente", headers=sa).json()
                 if i["school_id"] == school["id"])
    assert client.post(f"/api/saas/invoices/{other['id']}/confirm", headers=sa, json={"approved": False}).json()["status"] == "Rejeté"
    assert _school(school["id"]).subscription_plan == "basic"  # rejected premium request changed nothing

    schools = {s["id"]: s for s in client.get("/api/saas/schools", headers=sa).json()}
    assert schools[school["id"]]["monthly_value"] == 45000 and schools[school["id"]]["status"] == "Active"


def test_expiry_grace_then_read_only(client, school):
    tok = school["tok"]
    _set_expiry(school["id"], -3)
    assert client.get("/api/subscription", headers=tok).json()["status"] == "Past_Due"
    assert client.post("/api/students/import", headers=tok, json={"students": [
        {"first_name": "Ok", "last_name": "Grace", "class_name": "6ème A"}]}).status_code == 200  # still allowed

    _set_expiry(school["id"], -10)
    s = client.get("/api/subscription", headers=tok).json()
    assert s["status"] == "Expired" and s["read_only"] is True
    assert client.get("/api/students", headers=tok).status_code == 200            # reading is fine
    r = client.post("/api/students/import", headers=tok, json={"students": [
        {"first_name": "No", "last_name": "Write", "class_name": "6ème A"}]})
    assert r.status_code == 402 and "lecture seule" in r.json()["detail"]
    # ...but the director can still renew
    r = client.post("/api/subscription/checkout", headers=tok,
                    json={"plan": "basic", "months": 1, "method": "Wave", "phone_number": "770000400", "operator_ref": tx_id()})
    assert r.status_code == 200

    sa = _superadmin(client)
    client.post(f"/api/saas/invoices/{r.json()['invoice']['id']}/confirm", headers=sa, json={"approved": True})
    s = client.get("/api/subscription", headers=tok).json()
    # Expired: the new month starts today
    assert s["status"] == "Active" and s["expires_at"] == (add_months(TODAY, 1) - datetime.timedelta(days=1)).isoformat()
    assert client.post("/api/students/import", headers=tok, json={"students": [
        {"first_name": "Back", "last_name": "Again", "class_name": "6ème A"}]}).status_code == 200


def test_daily_job_sends_each_reminder_once(client, school, monkeypatch):
    assert client.get("/api/cron/subscriptions").status_code == 401
    monkeypatch.setattr(settings, "cron_secret", "cron-abo")
    cron = {"Authorization": "Bearer cron-abo"}

    _set_expiry(school["id"], 7)
    before = len(_messages(school["phone"]))
    assert client.get("/api/cron/subscriptions", headers=cron).status_code == 200
    client.get("/api/cron/subscriptions", headers=cron)
    new = _messages(school["phone"])[before:]
    assert len(new) == 1 and "dans 7 jour(s)" in new[0]

    _set_expiry(school["id"], -9)
    client.get("/api/cron/subscriptions", headers=cron)
    assert "lecture seule" in _messages(school["phone"])[-1]
    assert _school(school["id"]).subscription_status == "Expired"
    assert any("ABONNEMENT EXPIRÉ : Ecole Abonnement" in m for m in _messages(settings.saas_admin_phone))


def test_superadmin_suspends_and_sets_custom_plan(client, school):
    sa = _superadmin(client)
    url = f"/api/saas/schools/{school['id']}/update-status"
    assert client.post(url, headers=sa, json={"status": "Suspended"}).status_code == 200
    assert client.get("/api/subscription", headers=school["tok"]).status_code == 403
    until = (TODAY + datetime.timedelta(days=365)).isoformat()
    r = client.post(url, headers=sa, json={"status": "Active", "plan": "entreprise", "expires_at": until})
    assert r.status_code == 200 and r.json()["subscription_status"] == "Active"
    s = client.get("/api/subscription", headers=school["tok"]).json()
    assert s["plan"] == "entreprise" and s["student_limit"] == 10000 and s["expires_at"] == until
    assert client.post(url, headers=sa, json={"status": "Expired"}).status_code == 422
