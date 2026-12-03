"""Online payments: gateway checkout, provider notifications, idempotency, amount checks, reconciliation."""
import hashlib
import urllib.parse

import pytest

from config import settings
from conftest import auth, register_school, tx_id
from services import gateway as gw
from services.gateway import GatewayError, PayDunyaGateway, SimulatorGateway


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole En Ligne", "dir.enligne@test.sn", "freemium", "770000090")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Lamine", "last_name": "Faye", "class_name": "4ème A", "parent_name": "M. Faye", "parent_phone": "781230020"}]})
    sid = client.get("/api/students", headers=auth(tok)).json()[0]["id"]
    return {"tok": tok, "sid": sid}


def _pay(client, school, amount=15000):
    r = client.post(f"/api/payments/{school['sid']}/pay", headers=auth(school["tok"]),
                    json={"amount": amount, "method": "Wave", "phone": "781230020", "operator_ref": tx_id()})
    assert r.status_code == 200, r.text
    return r.json()


def _account(client, school):
    return client.get(f"/api/students/{school['sid']}/account", headers=auth(school["tok"])).json()


# --------------------------------------------------------------------------- #
# Simulator: full redirect flow
# --------------------------------------------------------------------------- #
def test_without_gateway_payment_stays_manual(client, school):
    assert settings.payment_provider == "manual"
    assert _pay(client, school)["checkout_url"] is None


def test_simulator_checkout_completed(client, school, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "simulator")
    paid_before = _account(client, school)["paid"]
    res = _pay(client, school, 15000)
    assert res["checkout_url"].endswith("/api/v1/payments/simulator/" + res["checkout_url"].rsplit("/", 1)[1])
    token = res["checkout_url"].rsplit("/", 1)[1]

    assert client.get(f"/api/v1/payments/simulator/{token}").status_code == 200
    r = client.post(f"/api/v1/payments/simulator/{token}/pay", follow_redirects=False)
    assert r.status_code == 303 and f"payment_ref={res['reference']}" in r.headers["location"]

    acc = _account(client, school)
    assert acc["paid"] == paid_before + 15000
    tx = next(t for t in acc["transactions"] if t["reference"] == res["reference"])
    assert tx["status"] == "Confirmé" and tx["receipt_number"].startswith("REC-")

    # Coming back to the site syncs again: idempotent, no second receipt / no double count
    s = client.post(f"/api/v1/payments/{res['reference']}/sync", headers=auth(school["tok"])).json()
    assert s["status"] == "Confirmé" and s["receipt_number"] == tx["receipt_number"]
    assert _account(client, school)["paid"] == paid_before + 15000


def test_simulator_checkout_cancelled(client, school, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "simulator")
    res = _pay(client, school, 5000)
    token = res["checkout_url"].rsplit("/", 1)[1]
    r = client.post(f"/api/v1/payments/simulator/{token}/cancel", follow_redirects=False)
    assert "cancelled=1" in r.headers["location"]
    tx = next(t for t in _account(client, school)["transactions"] if t["reference"] == res["reference"])
    assert tx["status"] == "Rejeté" and tx["receipt_number"] is None


def test_amount_mismatch_is_not_counted(client, school, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "simulator")
    paid_before = _account(client, school)["paid"]
    res = _pay(client, school, 20000)
    token = res["checkout_url"].rsplit("/", 1)[1]
    SimulatorGateway.set_status(token, "completed", amount=200)  # the provider reports another amount
    s = client.post(f"/api/v1/payments/{res['reference']}/sync", headers=auth(school["tok"])).json()
    assert s["status"] == "En attente"
    acc = _account(client, school)
    assert acc["paid"] == paid_before
    tx = next(t for t in acc["transactions"] if t["reference"] == res["reference"])
    assert tx["note"].startswith("A VÉRIFIER")
    actions = [e["action"] for e in client.get("/api/audit", headers=auth(school["tok"])).json()]
    assert "payment.amount_mismatch" in actions


def test_simulator_unavailable_otherwise(client, monkeypatch):
    assert client.get("/api/v1/payments/simulator/SIM-x").status_code == 404
    monkeypatch.setattr(settings, "payment_provider", "simulator")
    monkeypatch.setattr(settings, "env", "production")
    with pytest.raises(GatewayError):
        SimulatorGateway()


# --------------------------------------------------------------------------- #
# PayDunya adapter (HTTP calls replaced: no network in tests)
# --------------------------------------------------------------------------- #
@pytest.fixture
def paydunya(monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "paydunya")
    monkeypatch.setattr(settings, "paydunya_mode", "test")
    monkeypatch.setattr(settings, "paydunya_master_key", "test-master-key")
    monkeypatch.setattr(settings, "paydunya_private_key", "test-private-key")
    monkeypatch.setattr(settings, "paydunya_token", "test-token")
    calls = []
    invoices = {}  # token -> {"status", "amount"} (PayDunya issues a unique token per invoice)

    def fake_request(self, method, path, body=None):
        calls.append((method, self.base, path, body, self._headers()))
        if path == "checkout-invoice/create":
            token = f"tok_{len(invoices) + 1}_{id(invoices)}"
            invoices[token] = {"status": "pending", "amount": body["invoice"]["total_amount"]}
            return {"response_code": "00", "response_text": f"https://paydunya.com/sandbox-checkout/invoice/{token}",
                    "description": "Checkout Invoice Created", "token": token}
        if path.startswith("checkout-invoice/confirm/"):
            token = path.rsplit("/", 1)[1]
            inv = invoices[token]
            return {"response_code": "00", "status": inv["status"], "invoice": {"token": token, "total_amount": inv["amount"]}}
        raise AssertionError(path)

    monkeypatch.setattr(PayDunyaGateway, "_request", fake_request)
    return {"calls": calls, "invoices": invoices}


def test_paydunya_create_checkout_request(client, school, paydunya):
    res = _pay(client, school, 12000)
    assert res["checkout_url"].startswith("https://paydunya.com/sandbox-checkout/invoice/tok_")
    method, base, path, body, headers = paydunya["calls"][0]
    assert (method, base, path) == ("POST", "https://app.paydunya.com/sandbox-api/v1", "checkout-invoice/create")
    assert headers["PAYDUNYA-MASTER-KEY"] == "test-master-key" and headers["PAYDUNYA-TOKEN"] == "test-token"
    assert body["invoice"]["total_amount"] == 12000
    assert body["actions"]["callback_url"].endswith("/api/v1/payments/webhooks/paydunya")
    assert f"payment_ref={res['reference']}" in body["actions"]["return_url"]
    assert body["custom_data"]["reference"] == res["reference"]


def test_paydunya_status_mapping():
    assert gw._normalize_status("completed") == "completed"
    assert gw._normalize_status("CANCELLED") == "failed" and gw._normalize_status("canceled") == "failed"
    assert gw._normalize_status("failed") == "failed" and gw._normalize_status("pending") == "pending"


def test_paydunya_refusal_is_reported(client, school, paydunya, monkeypatch, caplog):
    monkeypatch.setattr(PayDunyaGateway, "_request", lambda self, m, p, b=None: {"response_code": "1001", "response_text": "Invalid keys"})
    r = client.post(f"/api/payments/{school['sid']}/pay", headers=auth(school["tok"]),
                    json={"amount": 1000, "method": "Wave", "phone": "781230020", "operator_ref": tx_id()})
    # The parent gets a plain message; the provider's own wording stays in the logs
    assert r.status_code == 502 and "indisponible" in r.json()["detail"]
    assert "Invalid keys" not in r.text and "Invalid keys" in caplog.text
    # Nothing was recorded for the failed attempt
    assert all(t["amount"] != 1000 for t in _account(client, school)["transactions"])


def test_paydunya_missing_keys(client, school, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "paydunya")
    monkeypatch.setattr(settings, "paydunya_master_key", None)
    r = client.post(f"/api/payments/{school['sid']}/pay", headers=auth(school["tok"]),
                    json={"amount": 1000, "method": "Wave", "phone": "781230020", "operator_ref": tx_id()})
    assert r.status_code == 502 and "indisponible" in r.json()["detail"]
    assert "PAYDUNYA_MASTER_KEY" not in r.text  # configuration details are not shown to parents


def _ipn(client, token, master_key="test-master-key", status="completed"):
    body = urllib.parse.urlencode({
        "data[hash]": hashlib.sha512(master_key.encode()).hexdigest(),
        "data[invoice][token]": token,
        "data[status]": status,
        "data[response_code]": "00",
    })
    return client.post("/api/v1/payments/webhooks/paydunya", content=body,
                       headers={"Content-Type": "application/x-www-form-urlencoded"})


def test_paydunya_webhook_confirms_after_checking_the_api(client, school, paydunya):
    paid_before = _account(client, school)["paid"]
    res = _pay(client, school, 9000)
    token = res["checkout_url"].rsplit("/", 1)[1]

    # A notification claiming "completed" is not enough: the API still says pending
    assert _ipn(client, token).json()["transaction_status"] == "En attente"
    assert _account(client, school)["paid"] == paid_before

    paydunya["invoices"][token]["status"] = "completed"
    r = _ipn(client, token)
    assert r.status_code == 200 and r.json()["transaction_status"] == "Confirmé"
    acc = _account(client, school)
    assert acc["paid"] == paid_before + 9000
    receipt = next(t for t in acc["transactions"] if t["reference"] == res["reference"])["receipt_number"]

    # Replayed notification: no double count, same receipt
    assert _ipn(client, token).status_code == 200
    acc = _account(client, school)
    assert acc["paid"] == paid_before + 9000
    assert next(t for t in acc["transactions"] if t["reference"] == res["reference"])["receipt_number"] == receipt


def test_paydunya_webhook_rejects_forged_or_unknown(client, school, paydunya):
    token = _pay(client, school, 3000)["checkout_url"].rsplit("/", 1)[1]
    assert _ipn(client, token, master_key="wrong").status_code == 403
    assert _ipn(client, "unknown-token").json() == {"status": "ignored"}


def test_webhook_disabled_without_paydunya(client):
    assert _ipn(client, "tok_123").status_code == 404


# --------------------------------------------------------------------------- #
# Reconciliation
# --------------------------------------------------------------------------- #
def test_reconciliation_endpoint_and_cron(client, school, monkeypatch):
    monkeypatch.setattr(settings, "payment_provider", "simulator")
    res = _pay(client, school, 4000)
    SimulatorGateway.set_status(res["checkout_url"].rsplit("/", 1)[1], "completed")  # notification "lost"

    result = client.post("/api/v1/payments/reconcile", headers=auth(school["tok"])).json()
    assert result["confirmed"] >= 1

    assert client.get("/api/cron/reconcile").status_code == 401
    monkeypatch.setattr(settings, "cron_secret", "cron-test-secret")
    assert client.get("/api/cron/reconcile", headers={"Authorization": "Bearer wrong"}).status_code == 401
    r = client.get("/api/cron/reconcile", headers={"Authorization": "Bearer cron-test-secret"})
    assert r.status_code == 200 and "checked" in r.json()


def test_sync_access_is_scoped(client, school, world):
    res = _pay(client, school, 1000)
    assert client.post(f"/api/v1/payments/{res['reference']}/sync", headers=auth(world["tA"])).status_code == 404
