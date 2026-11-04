"""Teaching assignments, timetable, homework, and teachers restricted to their classes and subjects."""
import datetime

import pytest

from conftest import auth, register_school


def _teacher(client, tok, name, email):
    staff = client.post("/api/team/staff", headers=auth(tok), json={"full_name": name, "role": "teacher", "email": email}).json()
    r = client.post("/api/v1/auth/activate", json={"identifier": email, "code": staff["activation_code"], "password": "Prof12345"})
    assert r.status_code == 200, r.text
    return staff["user_id"] if "user_id" in staff else staff["user"]["id"], r.json()["access_token"]


@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole Peda", "dir.peda@test.sn", "freemium", "770000300")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Ali", "last_name": "Ba", "class_name": "5ème A", "parent_name": "M. Ba", "parent_phone": "781230300"},
        {"first_name": "Fatou", "last_name": "Sy", "class_name": "5ème B"},
    ]})
    students = client.get("/api/students", headers=auth(tok)).json()
    ali = next(s for s in students if s["first_name"] == "Ali")
    fatou = next(s for s in students if s["first_name"] == "Fatou")
    t1_id, t1 = _teacher(client, tok, "Prof Maths", "prof.maths@peda.sn")
    t2_id, t2 = _teacher(client, tok, "Prof Lettres", "prof.lettres@peda.sn")
    return {"tok": tok, "ali": ali, "fatou": fatou, "cA": ali["class_id"], "cB": fatou["class_id"],
            "t1_id": t1_id, "t1": t1, "t2_id": t2_id, "t2": t2}


def _assign(client, s, teacher_id, class_id, subject):
    return client.post("/api/pedagogy/assignments", headers=auth(s["tok"]),
                       json={"teacher_user_id": teacher_id, "class_id": class_id, "subject": subject})


def test_teacher_without_assignment_sees_nothing(client, school):
    assert client.get("/api/classes", headers=auth(school["t1"])).json() == []
    assert client.get("/api/students", headers=auth(school["t1"])).json() == []
    assert client.get(f"/api/students/{school['ali']['id']}", headers=auth(school["t1"])).status_code == 404


def test_assignments(client, school, world):
    r = _assign(client, school, school["t1_id"], school["cA"], "Mathématiques")
    assert r.status_code == 200 and r.json()["teacher_name"] == "Prof Maths"
    # One teacher per subject and class (case and spaces ignored)
    r = _assign(client, school, school["t2_id"], school["cA"], "  mathématiques ")
    assert r.status_code == 409 and "Prof Maths" in r.json()["detail"]
    assert _assign(client, school, school["t2_id"], school["cA"], "Français").status_code == 200
    assert _assign(client, school, school["t2_id"], school["cB"], "Français").status_code == 200

    lst = client.get("/api/pedagogy/assignments", headers=auth(school["tok"])).json()
    assert len(lst["assignments"]) == 3 and {t["name"] for t in lst["teachers"]} == {"Prof Maths", "Prof Lettres"}
    mine = client.get("/api/pedagogy/assignments", headers=auth(school["t1"])).json()
    assert [a["subject"] for a in mine["assignments"]] == ["Mathématiques"] and "teachers" not in mine

    # Only the director; never another school's teacher or class
    assert _assign(client, school, school["t1_id"], school["cB"], "SVT").status_code == 200
    assert client.post("/api/pedagogy/assignments", headers=auth(school["t1"]),
                       json={"teacher_user_id": school["t1_id"], "class_id": school["cB"], "subject": "EPS"}).status_code == 403
    assert client.post("/api/pedagogy/assignments", headers=auth(world["tA"]),
                       json={"teacher_user_id": school["t1_id"], "class_id": school["cA"], "subject": "EPS"}).status_code == 404
    sid = next(a["id"] for a in client.get("/api/pedagogy/assignments", headers=auth(school["tok"])).json()["assignments"]
               if a["subject"] == "SVT")
    assert client.post(f"/api/pedagogy/assignments/{sid}/delete", headers=auth(world["tA"])).status_code == 404
    assert client.post(f"/api/pedagogy/assignments/{sid}/delete", headers=auth(school["tok"])).status_code == 200


def test_teacher_restricted_to_assigned_classes(client, school):
    t1 = auth(school["t1"])  # Maths in 5ème A only
    assert [c["id"] for c in client.get("/api/classes", headers=t1).json()] == [school["cA"]]
    assert [s["first_name"] for s in client.get("/api/students", headers=t1).json()] == ["Ali"]
    assert client.get(f"/api/students/{school['fatou']['id']}", headers=t1).status_code == 404
    assert client.get(f"/api/classes/{school['cB']}/ranking", headers=t1).status_code == 404
    assert client.get(f"/api/classes/{school['cA']}/ranking", headers=t1).status_code == 200
    assert client.get(f"/api/classes/{school['cB']}/report-cards?term=Trimestre 1", headers=t1).status_code == 404
    assert client.post("/api/attendance", headers=t1, json={"student_id": school["fatou"]["id"], "status": "Absent"}).status_code == 404
    assert client.post("/api/attendance", headers=t1, json={"student_id": school["ali"]["id"], "status": "Présent"}).status_code == 200


def test_teacher_grades_only_their_subjects(client, school):
    t1 = auth(school["t1"])
    ok = client.post("/api/grades", headers=t1, json={"student_id": school["ali"]["id"], "subject": "mathématiques", "score": 14})
    assert ok.status_code == 200
    r = client.post("/api/grades", headers=t1, json={"student_id": school["ali"]["id"], "subject": "Français", "score": 14})
    assert r.status_code == 403
    r = client.post("/api/grades", headers=t1, json={"student_id": school["fatou"]["id"], "subject": "Mathématiques", "score": 14})
    assert r.status_code == 404
    # The director is not restricted
    r = client.post("/api/grades", headers=auth(school["tok"]), json={"student_id": school["fatou"]["id"], "subject": "EPS", "score": 15})
    assert r.status_code == 200


def test_timetable(client, school, world):
    d = auth(school["tok"])
    url = f"/api/timetable/{school['cA']}/slots"
    r = client.post(url, headers=d, json={"day": 1, "start_time": "08:00", "end_time": "10:00", "subject": "Mathématiques", "room": "B1"})
    assert r.status_code == 200 and r.json()["teacher_name"] == "Prof Maths"  # filled from the assignment
    # Class overlap, bad times
    assert client.post(url, headers=d, json={"day": 1, "start_time": "09:00", "end_time": "11:00", "subject": "Français"}).status_code == 409
    assert client.post(url, headers=d, json={"day": 1, "start_time": "11:00", "end_time": "10:00", "subject": "Français"}).status_code == 422
    assert client.post(url, headers=d, json={"day": 1, "start_time": "8h", "end_time": "10:00", "subject": "Français"}).status_code == 422
    assert client.post(url, headers=d, json={"day": 7, "start_time": "08:00", "end_time": "10:00", "subject": "Français"}).status_code == 422
    # Back-to-back is fine
    assert client.post(url, headers=d, json={"day": 1, "start_time": "10:00", "end_time": "12:00", "subject": "Français"}).status_code == 200
    # Teacher overlap across classes: Prof Lettres already teaches 5ème A on Monday 10-12
    r = client.post(f"/api/timetable/{school['cB']}/slots", headers=d,
                    json={"day": 1, "start_time": "11:00", "end_time": "12:00", "subject": "Français"})
    assert r.status_code == 409 and "5ème A" in r.json()["detail"]

    tt = client.get(f"/api/timetable/{school['cA']}", headers=d).json()
    assert [(s["day"], s["hours"], s["subject"]) for s in tt] == [("Lundi", "08:00 - 10:00", "Mathématiques"),
                                                                  ("Lundi", "10:00 - 12:00", "Français")]
    me = client.get("/api/timetable/teacher/me", headers=auth(school["t2"])).json()
    assert [(s["class_name"], s["subject"]) for s in me] == [("5ème A", "Français")]

    # Teachers read, only the director writes; other schools see nothing
    assert client.post(url, headers=auth(school["t1"]), json={"day": 2, "start_time": "08:00", "end_time": "09:00", "subject": "Mathématiques"}).status_code == 403
    assert client.get(f"/api/timetable/{school['cA']}", headers=auth(world["tA"])).status_code == 404
    assert client.get(f"/api/timetable/{school['cB']}", headers=auth(school["t1"])).status_code == 404
    slot_id = tt[1]["id"]
    assert client.post(f"/api/timetable/slots/{slot_id}/delete", headers=auth(world["tA"])).status_code == 404
    assert client.post(f"/api/timetable/slots/{slot_id}/delete", headers=d).status_code == 200
    assert len(client.get(f"/api/timetable/{school['cA']}", headers=d).json()) == 1


def test_homework(client, school):
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    t1, t2 = auth(school["t1"]), auth(school["t2"])
    r = client.post("/api/homework", headers=t1, json={"class_id": school["cA"], "subject": "Mathématiques",
                                                       "description": "Exercices 4 et 5 page 120", "due_date": tomorrow})
    assert r.status_code == 200 and r.json()["status"] == "À faire" and r.json()["author"] == "Prof Maths"
    hid = r.json()["id"]
    # Not their subject / not their class / invalid date
    assert client.post("/api/homework", headers=t1, json={"class_id": school["cA"], "subject": "Français",
                                                          "description": "Lecture", "due_date": tomorrow}).status_code == 403
    assert client.post("/api/homework", headers=t1, json={"class_id": school["cB"], "subject": "Mathématiques",
                                                          "description": "Lecture", "due_date": tomorrow}).status_code == 404
    assert client.post("/api/homework", headers=t1, json={"class_id": school["cA"], "subject": "Mathématiques",
                                                          "description": "Lecture", "due_date": "demain"}).status_code == 422

    hw = client.get(f"/api/homework/{school['cA']}", headers=t2).json()
    assert [h["description"] for h in hw] == ["Exercices 4 et 5 page 120"] and hw[0]["can_delete"] is False
    # Only the author (or the director) deletes
    assert client.post(f"/api/homework/{hid}/delete", headers=t2).status_code == 404
    assert client.post(f"/api/homework/{hid}/delete", headers=t1).status_code == 200
    assert client.get(f"/api/homework/{school['cA']}", headers=t1).json() == []


def test_family_reads_their_class_only(client, school):
    d = auth(school["tok"])
    fam = next(f for f in client.get("/api/team", headers=d).json()["families"] if f["student_id"] == school["ali"]["id"])
    code = client.post(f"/api/team/students/{fam['student_id']}/parent-account", headers=d, json={}).json()["activation_code"]
    parent = auth(client.post("/api/v1/auth/activate", json={"identifier": "781230300", "code": code, "password": "Parent123"})
                  .json()["access_token"])
    assert client.get(f"/api/timetable/{school['cA']}", headers=parent).status_code == 200
    assert client.get(f"/api/homework/{school['cA']}", headers=parent).status_code == 200
    assert client.get(f"/api/timetable/{school['cB']}", headers=parent).status_code == 404
    assert client.get(f"/api/homework/{school['cB']}", headers=parent).status_code == 404
    assert client.post("/api/homework", headers=parent, json={"class_id": school["cA"], "subject": "Maths",
                                                              "description": "Hack", "due_date": "2026-12-01"}).status_code == 403
