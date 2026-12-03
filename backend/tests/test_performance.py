"""The number of SQL queries of a screen must not grow with the number of students, and the fast
computation must give exactly the same figures as the single-student one."""
import datetime

import pytest
from sqlalchemy import event

from conftest import auth, register_school, tx_id
from database import engine

SCREENS = ["/api/summary", "/api/students", "/api/risk/students", "/api/classes", "/api/team",
           "/api/finance/export/balances.csv"]


class QueryCounter:
    def __enter__(self):
        self.count = 0
        event.listen(engine, "before_cursor_execute", self._on_query)
        return self

    def __exit__(self, *exc):
        event.remove(engine, "before_cursor_execute", self._on_query)

    def _on_query(self, *args):
        self.count += 1


def _school(client, name, students):
    d = register_school(client, f"Ecole Perf {name}", f"dir.perf.{name}@test.sn", "basic", None)
    tok = auth(d["access_token"])
    r = client.post("/api/students/import", headers=tok, json={"students": [
        {"first_name": f"Prenom{i:02d}", "last_name": f"Nom{i:02d}", "class_name": "5ème A" if i % 2 else "6ème A",
         "parent_name": f"Parent {name} {i}", "parent_phone": f"7{sum(map(ord, name)) % 100:02d}{i:06d}"}
        for i in range(students)
    ]})
    assert r.status_code == 200, r.text
    ids = [s["id"] for s in client.get("/api/students", headers=tok).json()]
    for index, sid in enumerate(ids):
        day = (datetime.date.today() - datetime.timedelta(days=10)).isoformat()
        assert client.post("/api/grades", headers=tok, json={"student_id": sid, "subject": "Maths", "score": 5 + index % 12, "coefficient": 3}).status_code == 200
        assert client.post("/api/attendance", headers=tok, json={"student_id": sid, "status": "Absent" if index % 3 == 0 else "Présent", "date": day}).status_code == 200
        if index % 2:
            assert client.post("/api/payments/cash", headers=tok, json={"student_id": sid, "amount": 20000 + index}).status_code == 200
        if index % 4 == 0:
            assert client.post(f"/api/payments/{sid}/pay", headers=tok, json={"amount": 5000, "method": "Wave", "phone": "770000000", "operator_ref": tx_id()}).status_code == 200
    return {"tok": tok, "ids": ids}


@pytest.fixture(scope="module")
def schools(client):
    return {"small": _school(client, "petite", 3), "large": _school(client, "grande", 24)}


@pytest.mark.parametrize("path", SCREENS)
def test_queries_do_not_grow_with_the_number_of_students(client, schools, path):
    counts = {}
    for size, school in schools.items():
        with QueryCounter() as counter:
            assert client.get(path, headers=school["tok"]).status_code == 200
        counts[size] = counter.count
    assert counts["large"] == counts["small"], counts
    assert counts["large"] < 30, counts


def test_list_gives_the_same_figures_as_the_student_file(client, schools):
    tok = schools["large"]["tok"]
    for row in client.get("/api/students", headers=tok).json():
        detail = client.get(f"/api/students/{row['id']}", headers=tok).json()
        assert row["average"] == detail["average"]
        assert row["attendance_rate"] == detail["attendance_rate"]
        assert row["absences"] == detail["absences_count"]
        assert row["unjustified_absences"] == detail["unjustified_absences_count"]
        assert row["payment_status"] == detail["payment"]["status"]
        assert row["balance"] == detail["payment"]["balance"]
        assert row["overdue_amount"] == detail["payment"]["overdue_amount"]
        assert row["risk_score"] == detail["risk_score"] and row["risk_level"] == detail["risk_level"]
        account = client.get(f"/api/students/{row['id']}/account", headers=tok).json()
        assert account == detail["payment"]


def test_summary_adds_up_the_student_accounts(client, schools):
    tok = schools["large"]["tok"]
    summary = client.get("/api/summary", headers=tok).json()
    rows = client.get("/api/students", headers=tok).json()
    accounts = [client.get(f"/api/students/{r['id']}/account", headers=tok).json() for r in rows]
    assert summary["total_collected"] == sum(a["paid"] for a in accounts)
    assert summary["total_expected"] == sum(a["total_due"] for a in accounts)
    assert summary["total_overdue"] == sum(a["overdue_amount"] for a in accounts)
    assert summary["students_overdue"] == sum(1 for a in accounts if a["overdue_amount"] > 0)
    assert summary["payments_by_method"]["Espèces"] == sum(1 for a in accounts for t in a["transactions"] if t["status"] == "Confirmé")
    assert summary["attendance_rate"] == pytest.approx(round(100 * 16 / 24, 1))
    averages = [r["average"] for r in rows]
    assert summary["general_average"] == round(sum(averages) / len(averages), 2)
    assert len(summary["attendance_history"]) == 7


def test_classes_give_the_same_figures_as_their_students(client, schools):
    tok = schools["large"]["tok"]
    rows = client.get("/api/students", headers=tok).json()
    classes = {c["name"]: c for c in client.get("/api/classes", headers=tok).json()}
    for name in ("5ème A", "6ème A"):
        mine = [r for r in rows if r["class_name"] == name]
        assert classes[name]["headcount"] == len(mine) == 12
        assert classes[name]["average"] == round(sum(r["average"] for r in mine) / len(mine), 2)
        assert classes[name]["attendance_rate"] == round(100 * sum(1 for r in mine if not r["absences"]) / len(mine), 1)
    assert classes["3ème A"]["headcount"] == 0 and classes["3ème A"]["average"] is None
    assert classes["3ème A"]["attendance_rate"] == 0.0


def test_risk_list_matches_the_student_files(client, schools):
    tok = schools["large"]["tok"]
    risky = client.get("/api/risk/students", headers=tok).json()
    assert risky == sorted(risky, key=lambda r: -r["risk_score"])
    for row in client.get("/api/students", headers=tok).json():
        listed = next((r for r in risky if r["student_id"] == row["id"]), None)
        assert (listed is not None) == (row["risk_score"] >= 40)
        if listed:
            assert listed["risk_score"] == row["risk_score"]


def test_pages_cover_every_student_once_in_a_stable_order(client, schools):
    tok = schools["large"]["tok"]
    everyone = client.get("/api/students", headers=tok).json()
    seen = []
    for offset in range(0, 30, 10):
        r = client.get(f"/api/students?limit=10&offset={offset}", headers=tok)
        assert r.status_code == 200 and r.headers["X-Total-Count"] == "24"
        seen.extend(r.json())
    assert [s["id"] for s in seen] == [s["id"] for s in everyone]
    assert seen == everyone  # same figures, page by page


def test_a_page_costs_the_same_as_a_few_students(client, schools):
    with QueryCounter() as page:
        client.get("/api/students?limit=10", headers=schools["large"]["tok"])
    assert page.count < 20


def test_page_limits(client, schools):
    tok = schools["large"]["tok"]
    assert client.get("/api/students?limit=0", headers=tok).status_code == 422
    assert client.get("/api/students?limit=201", headers=tok).status_code == 422
    assert client.get("/api/students?offset=-1", headers=tok).status_code == 422
    assert client.get("/api/students?limit=10&offset=500", headers=tok).json() == []


def test_search_ignores_case_and_finds_the_full_name(client, schools):
    tok = schools["large"]["tok"]
    for query, expected in (("prenom03", 1), ("NOM03", 1), ("Prenom03 Nom03", 1), ("zzz", 0)):
        r = client.get("/api/students", params={"query": query, "limit": 10}, headers=tok)
        assert len(r.json()) == expected, query
        assert r.headers["X-Total-Count"] == str(expected)
    # % and _ typed by the user are ordinary characters, not wildcards
    assert client.get("/api/students", params={"query": "%"}, headers=tok).json() == []
    assert client.get("/api/students", params={"query": "_"}, headers=tok).json() == []


def test_filter_by_class_is_counted(client, schools):
    tok = schools["large"]["tok"]
    class_id = next(c["id"] for c in client.get("/api/classes", headers=tok).json() if c["name"] == "5ème A")
    r = client.get(f"/api/students?class_id={class_id}&limit=5", headers=tok)
    assert len(r.json()) == 5 and r.headers["X-Total-Count"] == "12"
    assert {s["class_name"] for s in r.json()} == {"5ème A"}
