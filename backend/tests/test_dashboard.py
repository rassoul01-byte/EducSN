"""Director summary: "no data yet" is null (shown as "—"), never a misleading 0."""
from conftest import auth, register_school


def test_new_school_summary_has_no_fake_zeros(client):
    tok = auth(register_school(client, "Ecole Vide", "dir.vide@test.sn", "freemium", "770000600")["access_token"])
    s = client.get("/api/summary", headers=tok).json()
    assert s["total_students"] == 0
    assert s["general_average"] is None and s["attendance_rate"] is None and s["recovery_rate"] is None

    client.post("/api/students/import", headers=tok, json={"students": [
        {"first_name": "Un", "last_name": "Eleve", "class_name": "6ème A"}]})
    sid = client.get("/api/students", headers=tok).json()[0]["id"]
    client.post("/api/attendance", headers=tok, json={"student_id": sid, "status": "Absent", "date": "2026-10-01"})
    s = client.get("/api/summary", headers=tok).json()
    assert s["attendance_rate"] == 0.0  # a real 0 % stays 0
    assert s["general_average"] is None  # still no grade
