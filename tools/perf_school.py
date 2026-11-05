"""Measures the API on a realistic school: SQL queries and time per screen. Never on production.

    cd backend && DATABASE_URL=postgresql://.../base_jetable python ../tools/perf_school.py [students]

SQL queries matter more than the time shown here: this database is next to the API, whereas on
Vercel + Supabase each query crosses the network (the last column estimates it at 5 ms a query).
"""
import datetime
import os
import random
import sys
import time

sys.path.insert(0, os.getcwd())
os.environ.setdefault("EDUCSN_MAX_REGISTRATIONS_PER_IP_HOUR", "1000")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import event  # noqa: E402

from database import SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402
import models_educsn as models  # noqa: E402

STUDENTS = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
PER_CLASS = 40
SUBJECTS = ["Mathématiques", "Français", "Anglais", "Histoire", "SVT", "Physique"]
TERM = "Trimestre 1"

random.seed(42)


def fill(school_id: str) -> tuple:
    today = datetime.date.today()
    db = SessionLocal()
    classes = []
    for i in range(STUDENTS // PER_CLASS + 1):
        c = models.Class(school_id=school_id, name=f"Classe {i:02d}", level="6ème", room="Salle")
        db.add(c)
        classes.append(c)
    db.flush()
    parents = [models.Parent(school_id=school_id, name=f"Parent {i}", phone=f"78{i:07d}") for i in range(STUDENTS)]
    db.add_all(parents)
    db.flush()
    students = [models.Student(school_id=school_id, first_name=f"Prenom{i}", last_name=f"Nom{i}", student_number=f"M-{i}",
                               class_id=classes[i // PER_CLASS].id, parent_id=parents[i].id) for i in range(STUDENTS)]
    db.add_all(students)
    db.flush()
    grades, attendances, payments = [], [], []
    for s in students:
        for subject in SUBJECTS:
            for n in range(2):
                grades.append(dict(school_id=school_id, student_id=s.id, subject=subject, score=random.randint(4, 19),
                                   coefficient=2, term=TERM, kind="devoir",
                                   date=(today - datetime.timedelta(days=n)).isoformat()))
        for d in range(20):
            attendances.append(dict(school_id=school_id, student_id=s.id, status="Présent" if random.random() > .08 else "Absent",
                                    date=(today - datetime.timedelta(days=d + 1)).isoformat(), term=TERM, is_justified=False,
                                    justification_status="None"))
        for n in range(3):
            payments.append(dict(school_id=school_id, student_id=s.id, amount=10000, status="Confirmé", method="Cash",
                                 date=today.isoformat(), reference=f"R-{s.id}-{n}", receipt_number=f"REC-{s.id}-{n}"))
    db.bulk_insert_mappings(models.Grade, grades)
    db.bulk_insert_mappings(models.Attendance, attendances)
    db.bulk_insert_mappings(models.Payment, payments)
    db.commit()
    ids = (classes[0].id, students[0].id)
    db.close()
    return ids


class Counter:
    count = 0


@event.listens_for(engine, "before_cursor_execute")
def _count(conn, cursor, statement, parameters, context, executemany):
    Counter.count += 1


def main() -> None:
    client = TestClient(app)
    client.__enter__()  # runs the startup: migrations
    stamp = int(time.time())
    r = client.post("/api/v1/auth/register-school", json={
        "school_name": f"Perf {stamp}", "director_name": "Directeur Perf", "email": f"perf{stamp}@test.sn",
        "password": "MotDePasse-Perf-1", "subscription_plan": "freemium",
    })
    r.raise_for_status()
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    class_id, student_id = fill(r.json()["school"]["id"])
    print(f"{STUDENTS} élèves, 12 notes, 20 présences et 3 paiements par élève\n")
    print(f"{'Écran / appel':44} {'SQL':>7} {'ici':>9} {'en ligne*':>10} {'Ko':>8}")
    for path in ("/api/summary", "/api/classes", "/api/students?limit=50", "/api/students", f"/api/students?class_id={class_id}",
                 f"/api/students/{student_id}", "/api/risk/students", f"/api/classes/{class_id}/report-cards?term={TERM}",
                 "/api/fees/plans", "/api/finance/export/balances.csv", "/api/finance/export/transactions.csv",
                 "/api/v1/payments/pending", "/api/team", "/api/school/export"):
        Counter.count = 0
        started = time.perf_counter()
        response = client.get(path, headers=headers)
        elapsed = time.perf_counter() - started
        online = elapsed + Counter.count * 0.005
        status = "" if response.status_code == 200 else f" [{response.status_code}]"
        print(f"{path[:40] + status:44} {Counter.count:7} {elapsed:8.2f}s {online:9.1f}s {len(response.content) / 1024:8.0f}")
    print("\n* estimation avec 5 ms de réseau par requête SQL ; une fonction Vercel peut être coupée après 10 à 60 s")


if __name__ == "__main__":
    main()
