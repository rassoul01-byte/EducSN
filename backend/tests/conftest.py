"""
Test configuration: isolated database and fixed test secrets.
Environment variables must be set BEFORE the application modules are imported.

By default the suite runs on a temporary SQLite file. To run it against
PostgreSQL (same engine as Supabase), point TEST_DATABASE_URL to a THROWAWAY
database: it is wiped at the start of the run.
    TEST_DATABASE_URL=postgresql://user:pwd@host:5432/educsn_test python -m pytest
"""
import os
import sys
import tempfile

import pytest

_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL")
if _TEST_DB_URL:
    os.environ["DATABASE_URL"] = _TEST_DB_URL
else:
    _DB_PATH = os.path.join(tempfile.gettempdir(), "educsn_pytest.db")
    if os.path.exists(_DB_PATH):
        os.remove(_DB_PATH)
    os.environ["DATABASE_URL"] = f"sqlite:///{_DB_PATH}"
os.environ["EDUCSN_ENV"] = "test"
os.environ["EDUCSN_SECRET_KEY"] = "pytest-secret-key-not-used-anywhere-else-0123456789"
os.environ["SUPERADMIN_EMAIL"] = "sa@test.local"
os.environ["SUPERADMIN_PASSWORD"] = "SuperAdmin123"
os.environ["SAAS_ADMIN_PHONE"] = "782373942"
# The whole suite runs from a single client IP: per-IP limits are raised here and
# tested explicitly in test_hardening.py (per-identifier limits keep their default).
os.environ["EDUCSN_MAX_FAILURES_PER_IP"] = "1000"
os.environ["EDUCSN_MAX_REGISTRATIONS_PER_IP_HOUR"] = "1000"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402

if _TEST_DB_URL:
    import seed_educsn  # noqa: E402
    seed_educsn.reset_db()  # start from an empty, fully migrated database

PASSWORD = "Motdepasse1"


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


REFRESH_COOKIE = "educsn_refresh"


def tokens(response) -> dict:
    """The JSON of a login-like answer, with the refresh token taken from its HttpOnly cookie."""
    return {**response.json(), "refresh_token": response.cookies.get(REFRESH_COOKIE)}


def register_school(client, name, email, plan="freemium", phone="770000001"):
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": name, "director_name": f"Dir {name}", "email": email,
        "password": PASSWORD, "phone_director": phone, "subscription_plan": plan,
    })
    assert r.status_code == 200, r.text
    return tokens(r)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def world(client):
    """Two schools (A freemium with 2 students, B basic) shared by the tests."""
    a = register_school(client, "Ecole Alpha", "dir.a@test.sn", "freemium", "770000001")
    b = register_school(client, "Ecole Beta", "dir.b@test.sn", "basic", "770000002")
    r = client.post("/api/students/import", headers=auth(a["access_token"]), json={"students": [
        {"first_name": "Moussa", "last_name": "Diop", "class_name": "3ème A",
         "parent_name": "Ousmane Diop", "parent_phone": "771112233"},
        {"first_name": "Awa", "last_name": "Fall", "class_name": "4ème A"},
    ]})
    assert r.status_code == 200, r.text
    students = client.get("/api/students", headers=auth(a["access_token"])).json()
    return {
        "A": a, "B": b,
        "tA": a["access_token"], "tB": b["access_token"],
        "sid": next(s["id"] for s in students if s["first_name"] == "Moussa"),
    }


_TX_COUNTER = iter(range(1, 10_000_000))


def tx_id() -> str:
    """A fresh Wave / Orange Money transaction ID, as read on the operator's SMS."""
    return f"TXTEST{next(_TX_COUNTER):06d}"
