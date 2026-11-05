"""Bulletins: devoirs/composition rule, school information, publication (archiving), PDFs, access."""
import datetime

import pytest

from conftest import auth, register_school
import models_educsn as models
from services import grading, report_cards


def _g(subject, score, coef=1, kind="devoir"):
    return models.Grade(subject=subject, score=score, coefficient=coef, kind=kind)


# --------------------------------------------------------------------------- #
# Rules
# --------------------------------------------------------------------------- #
def test_subject_average_with_composition():
    line = grading.subject_lines([_g("Maths", 10, 4), _g("Maths", 12, 4), _g("Maths", 14, 4, "composition")])[0]
    assert line["devoirs_average"] == 11.0 and line["composition"] == 14.0
    assert line["average"] == 12.5 and line["points"] == 50.0  # (11 + 14) / 2


def test_subject_average_with_composition_only():
    line = grading.subject_lines([_g("SVT", 9, 2, "composition")])[0]
    assert line["devoirs_average"] is None and line["average"] == 9.0


def test_school_year():
    assert report_cards.school_year(datetime.date(2026, 10, 15)) == "2026 - 2027"
    assert report_cards.school_year(datetime.date(2027, 5, 2)) == "2026 - 2027"


def test_pdf_renders_with_any_text():
    snapshot = {
        "school": {"name": "Lycée « Cheikh » — Test", "address": None, "phone": None, "academy": "Thiès", "ief": "Mbour", "motto": None},
        "student": {"id": 1, "first_name": "Ndèye", "last_name": "Ñiang", "student_number": "SC-1", "birth_date": None, "class_name": "3ème A"},
        "term": "Trimestre 1", "school_year": "2026 - 2027",
        "report": {"subjects": [{"subject": "Français", "coefficient": 4, "devoirs_average": 12.0, "composition": None,
                                 "average": 12.0, "points": 48.0, "appreciation": "Très bon travail — continuez…"}],
                   "total_points": 48.0, "total_coefficients": 4, "average": 12.0, "mention": "Bien",
                   "decision": "ENCOURAGEMENTS DU CONSEIL", "rank": 1, "rank_label": "1er", "ranked_students": 1,
                   "class_size": 1, "class_average": 12.0, "class_max": 12.0, "class_min": 12.0},
        "attendance": {"absences": 0, "justified": 0, "unjustified": 0, "lates": 0},
    }
    pdf = report_cards.render_pdf(snapshot, provisional=True)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


# --------------------------------------------------------------------------- #
# Through the API
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def school(client):
    d = register_school(client, "Ecole Bulletins", "dir.bulletins@test.sn", "freemium", "770000070")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": "Fatou", "last_name": "Ndiaye", "class_name": "4ème A", "parent_name": "Mère Ndiaye", "parent_phone": "781230001"},
        {"first_name": "Modou", "last_name": "Gueye", "class_name": "4ème A", "parent_name": "Père Gueye", "parent_phone": "781230002"},
        {"first_name": "Sans", "last_name": "Note", "class_name": "4ème A"},
    ]})
    students = {s["first_name"]: s for s in client.get("/api/students", headers=auth(tok)).json()}

    def note(name, subject, score, coef, kind="devoir"):
        r = client.post("/api/grades", headers=auth(tok), json={"student_id": students[name]["id"], "subject": subject,
                                                               "score": score, "coefficient": coef, "kind": kind,
                                                               "comment": "Bon trimestre" if name == "Fatou" else None})
        assert r.status_code == 200, r.text

    note("Fatou", "Maths", 14, 4)
    note("Fatou", "Maths", 16, 4, "composition")    # Maths (14 + 16) / 2 = 15
    note("Fatou", "Français", 12, 3)                # (60 + 36) / 7 = 13.71
    note("Modou", "Maths", 10, 4)

    # Parent account for Fatou
    fams = client.get("/api/team", headers=auth(tok)).json()["families"]
    fatou_fam = next(f for f in fams if f["student_name"] == "Fatou Ndiaye")
    code = client.post(f"/api/team/students/{fatou_fam['student_id']}/parent-account", headers=auth(tok), json={}).json()["activation_code"]
    parent = client.post("/api/v1/auth/activate", json={"identifier": "781230001", "code": code, "password": "Parent123"}).json()
    return {"tok": tok, "students": students, "class_id": students["Fatou"]["class_id"], "parent": parent["access_token"]}


def test_invalid_grade_kind_refused(client, school):
    r = client.post("/api/grades", headers=auth(school["tok"]), json={
        "student_id": school["students"]["Modou"]["id"], "subject": "Maths", "score": 10, "kind": "examen"})
    assert r.status_code == 422


def test_school_settings(client, school, world):
    body = {"name": "Ecole Bulletins", "address": "Thiès", "phone": "339510000", "academy": "THIÈS", "ief": "THIÈS VILLE", "motto": "Travail"}
    assert client.post("/api/school/settings", headers=auth(school["tok"]), json=body).status_code == 200
    assert client.get("/api/school/settings", headers=auth(school["tok"])).json()["academy"] == "THIÈS"
    # Another school is not affected
    assert client.get("/api/school/settings", headers=auth(world["tA"])).json()["academy"] is None


def test_provisional_pdf_staff_only(client, school):
    sid = school["students"]["Fatou"]["id"]
    r = client.get(f"/api/students/{sid}/report.pdf?term=Trimestre 1", headers=auth(school["tok"]))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert client.get(f"/api/students/{sid}/report.pdf", headers=auth(school["parent"])).status_code == 403


def test_publication_snapshot_versions_and_access(client, school, world):
    tok, cid = school["tok"], school["class_id"]
    fatou, modou = school["students"]["Fatou"]["id"], school["students"]["Modou"]["id"]

    # Nothing published yet: parent sees no bulletin
    assert client.get(f"/api/students/{fatou}/report-cards", headers=auth(school["parent"])).json() == []
    assert client.post(f"/api/classes/{cid}/report-cards/publish", headers=auth(tok), json={"term": "Trimestre 3"}).status_code == 400

    r = client.post(f"/api/classes/{cid}/report-cards/publish", headers=auth(tok), json={"term": "Trimestre 1"})
    assert r.status_code == 200 and r.json()["published"] == 2  # the student without marks is skipped

    overview = {row["name"]: row for row in client.get(f"/api/classes/{cid}/report-cards?term=Trimestre 1", headers=auth(tok)).json()["students"]}
    assert overview["Fatou Ndiaye"]["published"]["average"] == 13.71
    assert overview["Fatou Ndiaye"]["published"]["rank_label"] == "1er"
    assert overview["Sans Note"]["published"] is None

    cards = client.get(f"/api/students/{fatou}/report-cards", headers=auth(school["parent"])).json()
    assert len(cards) == 1 and cards[0]["version"] == 1 and cards[0]["term"] == "Trimestre 1"
    pdf = client.get(f"/api/report-cards/{cards[0]['id']}/pdf", headers=auth(school["parent"]))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    # The archived bulletin does not change when marks change afterwards...
    client.post("/api/grades", headers=auth(tok), json={"student_id": fatou, "subject": "Anglais", "score": 4, "coefficient": 2})
    again = client.get(f"/api/students/{fatou}/report-cards", headers=auth(school["parent"])).json()[0]
    assert again["average"] == 13.71 and again["checksum"] == cards[0]["checksum"]
    # ...until it is published again (new version)
    client.post(f"/api/classes/{cid}/report-cards/publish", headers=auth(tok), json={"term": "Trimestre 1"})
    v2 = client.get(f"/api/students/{fatou}/report-cards", headers=auth(school["parent"])).json()
    assert len(v2) == 1 and v2[0]["version"] == 2 and v2[0]["average"] != 13.71

    # Access control
    modou_card = client.get(f"/api/students/{modou}/report-cards", headers=auth(tok)).json()[0]
    assert client.get(f"/api/report-cards/{modou_card['id']}/pdf", headers=auth(school["parent"])).status_code == 404
    assert client.get(f"/api/students/{modou}/report-cards", headers=auth(school["parent"])).status_code == 404
    assert client.get(f"/api/report-cards/{modou_card['id']}/pdf", headers=auth(world["tA"])).status_code == 404
    assert client.post(f"/api/classes/{cid}/report-cards/publish", headers=auth(world["tA"]), json={"term": "Trimestre 1"}).status_code == 404

    # Parents are notified, publication is audited
    inbox = client.post("/api/notifications/inbox", json={"phone": "781230001"}, headers=auth(school["parent"])).json()
    assert any("bulletin Trimestre 1" in n["text"] for n in inbox)
    assert any(e["action"] == "report_cards.publish" for e in client.get("/api/audit", headers=auth(tok)).json())


def test_publication_reserved_to_director(client, school):
    staff = client.post("/api/team/staff", headers=auth(school["tok"]),
                        json={"full_name": "Prof Bulletin", "role": "teacher", "email": "prof.bulletin@test.sn"}).json()
    teacher = client.post("/api/v1/auth/activate", json={"identifier": "prof.bulletin@test.sn", "code": staff["activation_code"],
                                                          "password": "Prof12345"}).json()["access_token"]
    r = client.post(f"/api/classes/{school['class_id']}/report-cards/publish", headers=auth(teacher), json={"term": "Trimestre 1"})
    assert r.status_code == 403
    assert client.post("/api/school/settings", headers=auth(teacher), json={"name": "Hack"}).status_code == 403
