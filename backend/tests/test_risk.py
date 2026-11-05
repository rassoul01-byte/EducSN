"""Dropout-risk indicator: transparent weighted score, reasons consistent with the score, access."""
from types import SimpleNamespace

from conftest import auth, register_school
from services.risk import RISK_WEIGHTS, calculate_risk_score, risk_level_of


def _student(previous=None, discipline=False):
    return SimpleNamespace(previous_term_avg=previous, has_disciplinary_history=discipline)


def test_weights_and_levels():
    assert round(sum(RISK_WEIGHTS.values()), 6) == 1.0
    # All absences unjustified (40) + average 5/20 (75 % of 35 = 26.25) + nothing else
    score, parts = calculate_risk_score(_student(), 5.0, 4, "Payé", 4)
    assert parts == {"assiduite": 40.0, "performance": 26.2, "financier": 0.0, "historique": 0.0}
    assert score == 66.2 and risk_level_of(score) == "Modéré"
    # Sharp drop (+30 on performance), arrears, discipline
    score, _ = calculate_risk_score(_student(previous=15.0, discipline=True), 9.0, 0, "Impayé", 10)
    assert 54.7 <= score <= 54.8  # (55 + 30) x 0.35 + 100 x 0.15 + 100 x 0.10 = 54.75
    assert risk_level_of(70) == "Élevé" and risk_level_of(39.9) == "Faible"


def test_method_is_published(client, world):
    m = client.get("/api/risk/method", headers=auth(world["tA"])).json()
    assert [c["weight"] for c in m["criteria"]] == [40, 35, 15, 10]
    assert m["alert_threshold"] == 40 and m["high_threshold"] == 70


def test_students_at_risk_with_reasons(client):
    d = register_school(client, "Ecole Risque", "dir.risque@test.sn", "freemium", "770000500")
    tok = auth(d["access_token"])
    client.post("/api/students/import", headers=tok, json={"students": [
        {"first_name": "Absent", "last_name": "Souvent", "class_name": "6ème A"},
        {"first_name": "Present", "last_name": "Toujours", "class_name": "6ème A"}]})
    students = {s["first_name"]: s["id"] for s in client.get("/api/students", headers=tok).json()}
    client.post("/api/attendance", headers=tok, json={"student_id": students["Absent"], "status": "Absent", "date": "2026-10-01"})
    client.post("/api/attendance", headers=tok, json={"student_id": students["Present"], "status": "Présent", "date": "2026-10-01"})

    rows = client.get("/api/risk/students", headers=tok).json()
    assert [r["name"] for r in rows] == ["Absent Souvent"]
    # Absences (40 points) + fees already due and unpaid (15 points): the reasons list both
    assert rows[0]["breakdown"]["assiduite"] == 40.0
    assert rows[0]["risk_score"] == 40.0 + rows[0]["breakdown"]["financier"]
    assert rows[0]["factors"].startswith("1 absence(s) non justifiée(s)")
    if rows[0]["breakdown"]["financier"]:
        assert "Frais échus" in rows[0]["factors"]

    # Old "AI" routes are gone
    assert client.get("/api/ai/dropout-risk", headers=tok).status_code == 404
    # Director only
    staff = client.post("/api/team/staff", headers=tok, json={"full_name": "Compta", "role": "accountant",
                                                               "email": "compta.risque@test.sn"}).json()
    acc = client.post("/api/v1/auth/activate", json={"identifier": "compta.risque@test.sn",
                                                     "code": staff["activation_code"], "password": "Compta123"}).json()
    assert client.get("/api/risk/students", headers=auth(acc["access_token"])).status_code == 403
