"""School logos stored with the school, old password hashes retired, director recovery by the console."""
import base64
import hashlib

import pytest

from conftest import PASSWORD, auth, register_school
from database import SessionLocal
import models_educsn as models
from services.logos import MAX_LOGO_BYTES, validate_logo

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 20
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 10


def data_url(kind, data):
    return f"data:image/{kind};base64," + base64.b64encode(data).decode()


@pytest.mark.parametrize("value", [data_url("png", PNG), data_url("jpeg", JPEG), data_url("webp", WEBP)])
def test_stored_images_are_accepted(value):
    assert validate_logo(value) == value


REFUSED = {
    "outside address": "https://exemple.com/logo.png",
    "svg can run scripts": "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode(),
    "declared type is not the real one": data_url("png", JPEG),
    "too large": data_url("png", b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_LOGO_BYTES),
    "not base64": "data:image/png;base64,@@@",
    "script url": "javascript:alert(1)",
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_anything_else_is_refused(case):
    with pytest.raises(ValueError):
        validate_logo(REFUSED[case])


def test_registration_and_settings_keep_only_stored_images(client):
    bad = client.post("/api/v1/auth/register-school", json={
        "school_name": "Ecole Logo Externe", "director_name": "Dir", "email": "dir.logoext@test.sn",
        "password": PASSWORD, "subscription_plan": "freemium", "logo_url": "https://pisteur.example/pixel.png"})
    assert bad.status_code == 422

    d = register_school(client, "Ecole Logo", "dir.logo@test.sn", "freemium", None)
    tok = auth(d["access_token"])
    assert client.post("/api/school/logo", headers=tok, json={"logo": "https://pisteur.example/pixel.png"}).status_code == 422
    r = client.post("/api/school/logo", headers=tok, json={"logo": data_url("png", PNG)})
    assert r.status_code == 200 and r.json()["logo_url"].startswith("data:image/png;base64,")
    assert client.get("/api/v1/auth/me", headers=tok).json()["school"]["logo_url"] == data_url("png", PNG)
    assert client.post("/api/school/logo", headers=tok, json={"logo": None}).json()["logo_url"] is None

    staff = client.post("/api/team/staff", headers=tok, json={"full_name": "Compta", "role": "accountant", "email": "compta.logo@test.sn"}).json()
    compta = client.post("/api/v1/auth/activate", json={"identifier": "compta.logo@test.sn", "code": staff["activation_code"],
                                                       "password": PASSWORD}).json()["access_token"]
    assert client.post("/api/school/logo", headers=auth(compta), json={"logo": data_url("png", PNG)}).status_code == 403


def test_an_old_password_hash_no_longer_opens_the_account(client):
    register_school(client, "Ecole Ancienne Empreinte", "dir.ancienne@test.sn", "freemium", None)
    weak = hashlib.sha256(("educsn_salt_2026_" + PASSWORD).encode()).hexdigest()  # the retired scheme
    with SessionLocal() as db:
        db.query(models.User).filter_by(email="dir.ancienne@test.sn").update({"password_hash": weak})
        db.commit()
    r = client.post("/api/v1/auth/login", json={"email": "dir.ancienne@test.sn", "password": PASSWORD})
    assert r.status_code == 401


def test_the_console_gives_a_director_a_new_code(client):
    d = register_school(client, "Ecole Code Directeur", "dir.code@test.sn", "freemium", None)
    school_id = d["school"]["id"]
    url = f"/api/saas/schools/{school_id}/director-code"
    assert client.post(url, headers=auth(d["access_token"])).status_code == 403  # a director cannot do it

    superadmin = client.post("/api/v1/auth/login", json={"email": "sa@test.local", "password": "SuperAdmin123"}).json()["access_token"]
    r = client.post(url, headers=auth(superadmin))
    assert r.status_code == 200 and r.json()["identifier"] == "dir.code@test.sn"
    activated = client.post("/api/v1/auth/activate", json={"identifier": "dir.code@test.sn", "code": r.json()["activation_code"],
                                                          "password": "NouveauDir123"})
    assert activated.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "dir.code@test.sn", "password": "NouveauDir123"}).status_code == 200
    # The old sessions of the director ended with the new password
    assert client.get("/api/v1/auth/me", headers=auth(d["access_token"])).status_code == 401
    assert client.post("/api/saas/schools/inconnue/director-code", headers=auth(superadmin)).status_code == 404


def test_the_migration_cleans_existing_rows():
    """Migration 0013, replayed on rows as they were before it."""
    import importlib.util
    import pathlib
    from sqlalchemy import text
    path = next(pathlib.Path(__file__).parent.parent.joinpath("migrations", "versions").glob("*_0013_*.py"))
    spec = importlib.util.spec_from_file_location("m0013", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class Op:
        def __init__(self, db):
            self.db = db

        def execute(self, sql):
            self.db.execute(text(sql))

    with SessionLocal() as db:
        school = db.query(models.School).filter_by(name="Ecole Logo").one()
        user = db.query(models.User).filter_by(email="dir.ancienne@test.sn").one()
        school.logo_url, user.password_hash = "https://pisteur.example/x.png", "a" * 64
        good_user = db.query(models.User).filter_by(email="dir.logo@test.sn").one()
        db.commit()
        module.op = Op(db)
        module.upgrade()
        db.commit()
        db.refresh(school)
        db.refresh(user)
        db.refresh(good_user)
        assert school.logo_url is None and user.password_hash is None
        assert good_user.password_hash.startswith("$2")
