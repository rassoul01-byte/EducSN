"""Account management: staff / family accounts, activation codes, phone login, password change."""
from conftest import auth, register_school, PASSWORD


def _team_school(client, suffix):
    d = register_school(client, f"Ecole Comptes {suffix}", f"dir.comptes.{suffix}@test.sn", "freemium", None)
    token = d["access_token"]
    r = client.post("/api/students/import", headers=auth(token), json={"students": [
        {"first_name": "Fatou", "last_name": "Sow", "class_name": "5ème A", "parent_name": "Aminata Sow", "parent_phone": "+221 76 555 44 33"},
        {"first_name": "Ibou", "last_name": "Sow", "class_name": "3ème A", "parent_name": "Aminata Sow", "parent_phone": "765554433"},
    ]})
    assert r.status_code == 200, r.text
    team = client.get("/api/team", headers=auth(token)).json()
    return token, team


def _activate(client, identifier, code, password="NouveauMdp1"):
    return client.post("/api/v1/auth/activate", json={"identifier": identifier, "code": code, "password": password})


def test_team_screen_reserved_to_director(client, world):
    assert client.get("/api/team").status_code == 401
    r = client.post("/api/team/staff", headers=auth(world["tA"]),
                    json={"full_name": "Prof Test", "role": "teacher", "email": "prof.reserve@test.sn"})
    assert r.status_code == 200
    code = r.json()["activation_code"]
    teacher_token = _activate(client, "prof.reserve@test.sn", code).json()["access_token"]
    assert client.get("/api/team", headers=auth(teacher_token)).status_code == 403
    assert client.post("/api/team/staff", headers=auth(teacher_token),
                       json={"full_name": "X", "role": "accountant", "email": "x@test.sn"}).status_code == 403


def test_parent_phone_normalized_on_import_and_shared_by_siblings(client):
    token, team = _team_school(client, "import")
    fams = team["families"]
    assert len(fams) == 2
    assert {f["parent_phone"] for f in fams} == {"765554433"}
    assert all(f["parent_account_status"] == "none" for f in fams)


def test_staff_account_lifecycle(client):
    token, _ = _team_school(client, "staff")
    r = client.post("/api/team/staff", headers=auth(token),
                    json={"full_name": "Moussa Comptable", "role": "accountant", "phone": "77 900 11 22"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["identifier"] == "779001122"
    assert data["user"]["status"] == "pending"
    assert data["whatsapp_url"].startswith("https://wa.me/221779001122")
    code = data["activation_code"]

    # Not usable before activation
    assert client.post("/api/v1/auth/login", json={"email": "779001122", "password": "NouveauMdp1"}).status_code == 401
    # Wrong code refused
    assert _activate(client, "779001122", "AAAA-BBBB").status_code == 400
    # Weak password refused
    assert _activate(client, "779001122", code, "123").status_code == 422
    # Correct activation, then login by phone in any format
    r = _activate(client, "779001122", code)
    assert r.status_code == 200 and r.json()["user"]["role"] == "accountant"
    assert _activate(client, "779001122", code).status_code == 400  # one-time code
    r = client.post("/api/v1/auth/login", json={"email": "+221 77 900 11 22", "password": "NouveauMdp1"})
    assert r.status_code == 200
    acc_token = r.json()["access_token"]
    assert client.get("/api/summary", headers=auth(acc_token)).status_code == 200

    # Director disables then re-enables the account
    uid = data["user"]["id"]
    assert client.post(f"/api/team/users/{uid}/status", headers=auth(token), json={"active": False}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(acc_token)).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "779001122", "password": "NouveauMdp1"}).status_code == 403
    assert client.post(f"/api/team/users/{uid}/status", headers=auth(token), json={"active": True}).status_code == 200

    # Forgotten password: new code from the director
    new_code = client.post(f"/api/team/users/{uid}/activation-code", headers=auth(token)).json()["activation_code"]
    assert _activate(client, "779001122", new_code, "EncoreNouveau2").status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "779001122", "password": "EncoreNouveau2"}).status_code == 200


def test_staff_requires_identifier_and_unique_identifiers(client, world):
    r = client.post("/api/team/staff", headers=auth(world["tA"]), json={"full_name": "Sans Id", "role": "teacher"})
    assert r.status_code == 400
    r = client.post("/api/team/staff", headers=auth(world["tA"]),
                    json={"full_name": "Doublon", "role": "teacher", "email": "dir.b@test.sn"})
    assert r.status_code == 400
    r = client.post("/api/team/staff", headers=auth(world["tA"]),
                    json={"full_name": "Mauvais role", "role": "director", "email": "role@test.sn"})
    assert r.status_code == 422


def test_parent_account_sees_only_own_children(client, world):
    # Fresh school for isolation of this test
    d = register_school(client, "Ecole Familles", "dir.familles@test.sn", "freemium", "770000011")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Awa", "last_name": "Ba", "class_name": "6ème A", "parent_name": "Oumar Ba", "parent_phone": "781112200"},
        {"first_name": "Lamine", "last_name": "Ba", "class_name": "4ème A", "parent_name": "Oumar Ba", "parent_phone": "781112200"},
        {"first_name": "Autre", "last_name": "Enfant", "class_name": "6ème A", "parent_name": "Autre Parent", "parent_phone": "781112299"},
    ]})
    fams = client.get("/api/team", headers=auth(tok)).json()["families"]
    awa = next(f for f in fams if f["student_name"] == "Awa Ba")
    other = next(f for f in fams if f["student_name"] == "Autre Enfant")

    r = client.post(f"/api/team/students/{awa['student_id']}/parent-account", headers=auth(tok), json={})
    assert r.status_code == 200, r.text
    assert r.json()["identifier"] == "781112200"
    # Same parent, second child: already has an account
    lamine = next(f for f in fams if f["student_name"] == "Lamine Ba")
    assert client.post(f"/api/team/students/{lamine['student_id']}/parent-account", headers=auth(tok), json={}).status_code == 409

    parent_token = _activate(client, "781112200", r.json()["activation_code"]).json()["access_token"]
    kids = client.get("/api/me/students", headers=auth(parent_token)).json()
    assert sorted(k["name"] for k in kids) == ["Awa Ba", "Lamine Ba"]
    assert client.get(f"/api/students/{awa['student_id']}", headers=auth(parent_token)).status_code == 200
    assert client.get(f"/api/students/{other['student_id']}", headers=auth(parent_token)).status_code == 404
    assert client.get("/api/students", headers=auth(parent_token)).status_code == 403

    # Parent can read their own SMS inbox, not someone else's
    assert client.post("/api/notifications/inbox", json={"phone": "781112200"}, headers=auth(parent_token)).status_code == 200
    assert client.post("/api/notifications/inbox", json={"phone": "781112299"}, headers=auth(parent_token)).status_code == 403

    # Status visible on the team screen
    fams = client.get("/api/team", headers=auth(tok)).json()["families"]
    assert next(f for f in fams if f["student_name"] == "Lamine Ba")["parent_account_status"] == "active"


def test_student_account(client):
    d = register_school(client, "Ecole Eleves", "dir.eleves@test.sn", "freemium", "770000012")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Cheikh", "last_name": "Ndiaye", "class_name": "3ème A"}]})
    sid = client.get("/api/team", headers=auth(tok)).json()["families"][0]["student_id"]

    assert client.post(f"/api/team/students/{sid}/student-account", headers=auth(tok), json={}).status_code == 400
    r = client.post(f"/api/team/students/{sid}/student-account", headers=auth(tok), json={"email": "cheikh@test.sn"})
    assert r.status_code == 200
    st_token = _activate(client, "cheikh@test.sn", r.json()["activation_code"]).json()["access_token"]
    me = client.get("/api/me/students", headers=auth(st_token)).json()
    assert [s["id"] for s in me] == [sid]
    assert client.get("/api/summary", headers=auth(st_token)).status_code == 403


def test_cross_school_account_management_refused(client, world):
    r = client.post("/api/team/staff", headers=auth(world["tA"]),
                    json={"full_name": "Prof A", "role": "teacher", "email": "prof.a@test.sn"})
    uid = r.json()["user"]["id"]
    assert client.post(f"/api/team/users/{uid}/activation-code", headers=auth(world["tB"])).status_code == 404
    assert client.post(f"/api/team/users/{uid}/status", headers=auth(world["tB"]), json={"active": False}).status_code == 404
    assert client.post(f"/api/team/students/{world['sid']}/parent-account", headers=auth(world["tB"]), json={}).status_code == 404


def test_activation_code_locked_after_too_many_attempts(client, world):
    r = client.post("/api/team/staff", headers=auth(world["tA"]),
                    json={"full_name": "Prof Lock", "role": "teacher", "email": "prof.lock@test.sn"})
    code = r.json()["activation_code"]
    for _ in range(5):
        assert _activate(client, "prof.lock@test.sn", "ZZZZ-ZZZZ").status_code == 400
    assert _activate(client, "prof.lock@test.sn", code).status_code == 400  # locked even with the right code


def test_change_password(client):
    d = register_school(client, "Ecole Mdp", "dir.mdp@test.sn", "freemium", "770000013")
    tok = d["access_token"]
    url = "/api/v1/auth/change-password"
    assert client.post(url, headers=auth(tok), json={"current_password": "faux", "new_password": "Nouveau123"}).status_code == 400
    assert client.post(url, headers=auth(tok), json={"current_password": PASSWORD, "new_password": "court"}).status_code == 422
    assert client.post(url, headers=auth(tok), json={"current_password": PASSWORD, "new_password": "Nouveau123"}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "dir.mdp@test.sn", "password": "Nouveau123"}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "dir.mdp@test.sn", "password": PASSWORD}).status_code == 401
