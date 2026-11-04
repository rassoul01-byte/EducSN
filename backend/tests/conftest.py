"""
Test configuration: isolated SQLite database and fixed test secrets.
Environment variables must be set BEFORE the application modules are imported.
"""
import os
import sys
import tempfile

import pytest

_DB_PATH = os.path.join(tempfile.gettempdir(), "educsn_pytest.db")
if os.path.exists(_DB_PATH):
    os.remove(_DB_PATH)

os.environ["DATABASE_URL"] = f"sqlite:///{_DB_PATH}"
os.environ["EDUCSN_ENV"] = "test"
os.environ["EDUCSN_SECRET_KEY"] = "pytest-secret-key-not-used-anywhere-else-0123456789"
os.environ["SUPERADMIN_EMAIL"] = "sa@test.local"
os.environ["SUPERADMIN_PASSWORD"] = "SuperAdmin123"
os.environ["SAAS_ADMIN_PHONE"] = "782373942"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402
from main import app  # noqa: E402

PASSWORD = "Motdepasse1"


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register_school(client, name, email, plan="freemium", phone="770000001"):
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": name, "director_name": f"Dir {name}", "email": email,
        "password": PASSWORD, "phone_director": phone, "subscription_plan": plan,
    })
    assert r.status_code == 200, r.text
    return r.json()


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
