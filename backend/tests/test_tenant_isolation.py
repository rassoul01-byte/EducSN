"""
Multi-tenant isolation, checked route by route.

School A is filled with every kind of object. Then users of school B (every role), and users of
school A without the right (another family, a teacher of another class), call EVERY route of the
API with A's identifiers. Nothing may succeed, nothing of A may appear in any answer, and A's data
must be unchanged. Each attack is replayed by A's legitimate user afterwards: the request was
valid, so a refusal really is the access control at work.

A new route with an identifier in its path fails this test until it is added to ATTACKS (or to
PUBLIC_BY_DESIGN with the reason).
"""
import datetime

import pytest
from fastapi.routing import APIRoute

from conftest import PASSWORD, auth, register_school, tx_id
from database import SessionLocal
from main import app
import models_educsn as models

MARK = "Zxalpha"                 # appears in every name of school A
PHONE_A = "770000611"            # parent of the first child of A
PHONE_A2 = "770000612"           # parent of the second child of A
TODAY = datetime.date.today().isoformat()

# Routes whose path identifier is not a tenant object, with the reason
PUBLIC_BY_DESIGN = {
    "/api/v1/payments/simulator/{token}": "development simulator, the token is the secret",
    "/api/v1/payments/simulator/{token}/{action}": "development simulator, the token is the secret",
}


def _activate(client, identifier, code):
    r = client.post("/api/v1/auth/activate", json={"identifier": identifier, "code": code, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _staff(client, tok, name, role, email):
    r = client.post("/api/team/staff", headers=auth(tok), json={"full_name": name, "role": role, "email": email})
    assert r.status_code == 200, r.text
    return r.json()["user"]["id"], _activate(client, email, r.json()["activation_code"])


def _parent(client, tok, student_id):
    r = client.post(f"/api/team/students/{student_id}/parent-account", headers=auth(tok), json={})
    assert r.status_code == 200, r.text
    return _activate(client, r.json()["identifier"], r.json()["activation_code"])


@pytest.fixture(scope="module")
def tenants(client):
    # ---------------- School A: one object of every kind
    a = register_school(client, f"Ecole {MARK}", f"dir.{MARK.lower()}@test.sn", "basic", "770000610")
    ta, school_a = a["access_token"], a["school"]["id"]
    h = auth(ta)
    assert client.post("/api/students/import", headers=h, json={"students": [
        {"first_name": f"{MARK}enfant", "last_name": f"{MARK}nom", "class_name": "5ème A",
         "parent_name": f"{MARK} Parent", "parent_phone": PHONE_A},
        {"first_name": f"{MARK}autre", "last_name": f"{MARK}nom", "class_name": "6ème A",
         "parent_name": f"{MARK} Parent2", "parent_phone": PHONE_A2},
    ]}).status_code == 200
    students = {s["first_name"]: s for s in client.get("/api/students", headers=h).json()}
    child, other = students[f"{MARK}enfant"], students[f"{MARK}autre"]
    class_id = next(c["id"] for c in client.get("/api/classes", headers=h).json() if c["name"] == "5ème A")
    other_class = next(c["id"] for c in client.get("/api/classes", headers=h).json() if c["name"] == "6ème A")

    teacher_id, ta_teacher = _staff(client, ta, f"{MARK} Prof", "teacher", f"prof.{MARK.lower()}@test.sn")
    _, ta_teacher_other = _staff(client, ta, f"{MARK} Prof2", "teacher", f"prof2.{MARK.lower()}@test.sn")
    _, ta_accountant = _staff(client, ta, f"{MARK} Compta", "accountant", f"compta.{MARK.lower()}@test.sn")
    assert client.post("/api/pedagogy/assignments", headers=h, json={
        "teacher_user_id": teacher_id, "class_id": class_id, "subject": "Mathématiques"}).status_code == 200
    assignment_id = client.get("/api/pedagogy/assignments", headers=h).json()["assignments"][0]["id"]
    assert client.post(f"/api/timetable/{class_id}/slots", headers=h, json={
        "day": 1, "start_time": "08:00", "end_time": "09:00", "subject": "Mathématiques"}).status_code == 200
    slot_id = client.get(f"/api/timetable/{class_id}", headers=h).json()[0]["id"]
    assert client.post("/api/homework", headers=h, json={
        "class_id": class_id, "subject": "Mathématiques", "description": f"{MARK} devoir", "due_date": TODAY}).status_code == 200
    homework_id = client.get(f"/api/homework/{class_id}", headers=h).json()[0]["id"]

    assert client.post("/api/grades", headers=h, json={"student_id": child["id"], "subject": "Mathématiques", "score": 13}).status_code == 200
    assert client.post("/api/attendance", headers=h, json={"student_id": child["id"], "status": "Absent", "date": TODAY}).status_code == 200
    cash = client.post("/api/payments/cash", headers=h, json={"student_id": child["id"], "amount": 20000, "note": f"{MARK} note"}).json()
    pending_ref = client.post(f"/api/payments/{child['id']}/pay", headers=h,
                              json={"amount": 5000, "method": "Wave", "phone": PHONE_A, "operator_ref": tx_id()}).json()["reference"]
    tp_a = _parent(client, ta, child["id"])
    tp_a2 = _parent(client, ta, other["id"])
    assert client.post(f"/api/students/{child['id']}/justification", headers=auth(tp_a),
                       json={"date": TODAY, "text": f"{MARK} justificatif"}).status_code == 200
    attendance_id = client.get("/api/director/justifications", headers=h).json()[0]["attendance_id"]
    assert client.post(f"/api/classes/{class_id}/report-cards/publish", headers=h, json={"term": "Trimestre 1"}).status_code == 200
    card_id = next(r["published"]["id"] for r in client.get(
        f"/api/classes/{class_id}/report-cards?term=Trimestre%201", headers=h).json()["students"] if r["published"])
    assert client.post("/api/subscription/checkout", headers=h, json={
        "plan": "basic", "months": 1, "method": "Wave", "phone_number": PHONE_A, "operator_ref": tx_id()}).status_code == 200
    superadmin = client.post("/api/v1/auth/login", json={"email": "sa@test.local", "password": "SuperAdmin123"}).json()["access_token"]
    invoice_id = next(i["id"] for i in client.get("/api/saas/invoices", headers=auth(superadmin)).json()
                      if i["school_id"] == school_a)
    with SessionLocal() as db:
        notification_id = db.query(models.Notification.id).filter_by(school_id=school_a).first()[0]

    # ---------------- School B: every role
    b = register_school(client, "Ecole Beta Isolation", "dir.beta.isolation@test.sn", "basic", "770000620")
    tb = b["access_token"]
    assert client.post("/api/students/import", headers=auth(tb), json={"students": [
        {"first_name": "Bob", "last_name": "Beta", "class_name": "5ème A", "parent_name": "P Beta", "parent_phone": "770000621"},
    ]}).status_code == 200
    b_student = client.get("/api/students", headers=auth(tb)).json()[0]
    b_class = b_student["class_id"]
    b_teacher_id, tb_teacher = _staff(client, tb, "Prof Beta", "teacher", "prof.beta.isolation@test.sn")
    client.post("/api/pedagogy/assignments", headers=auth(tb), json={"teacher_user_id": b_teacher_id, "class_id": b_class, "subject": "Mathématiques"})
    _, tb_accountant = _staff(client, tb, "Compta Beta", "accountant", "compta.beta.isolation@test.sn")
    tb_parent = _parent(client, tb, b_student["id"])

    return {
        "school_a": school_a, "class_id": class_id, "other_class": other_class,
        "student_id": child["id"], "matricule": child["student_number"], "other_student": other["id"],
        "teacher_id": teacher_id, "assignment_id": assignment_id, "slot_id": slot_id, "homework_id": homework_id,
        "payment_id": cash["payment_id"], "reference": pending_ref, "attendance_id": attendance_id, "card_id": card_id,
        "invoice_id": invoice_id, "notification_id": notification_id,
        "owners": {"director": ta, "accountant": ta_accountant, "teacher": ta_teacher, "parent": tp_a, "superadmin": superadmin},
        "attackers": {
            "B director": tb, "B accountant": tb_accountant, "B teacher": tb_teacher, "B parent": tb_parent,
            "A other parent": tp_a2, "A teacher of another class": ta_teacher_other,
        },
    }


def _path(template, ids):
    values = {
        "student_id": ids["student_id"], "class_id": ids["class_id"], "payment_id": ids["payment_id"],
        "reference": ids["reference"], "card_id": ids["card_id"], "attendance_id": ids["attendance_id"],
        "assignment_id": ids["assignment_id"], "slot_id": ids["slot_id"], "homework_id": ids["homework_id"],
        "user_id": ids["teacher_id"], "invoice_id": ids["invoice_id"], "notification_id": ids["notification_id"],
        "school_id": ids["school_a"],
    }
    return template.format(**values)


def attacks(ids):
    """(method, route template, body, owner role, roles of A allowed to do it)."""
    sid, cid = ids["student_id"], ids["class_id"]
    return [
        ("GET", "/api/students/{student_id}", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/students/{student_id}/account", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/students/{student_id}/report", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/students/{student_id}/report.pdf", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/students/{student_id}/report-cards", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/students/{student_id}/export", None, "director", {"director", "parent"}),
        ("GET", "/api/v1/whatsapp/link/{student_id}", None, "director", {"director", "accountant", "teacher"}),
        ("GET", "/api/classes/{class_id}/ranking", None, "director", {"director", "accountant", "teacher"}),
        ("GET", "/api/classes/{class_id}/report-cards?term=Trimestre%201", None, "director", {"director", "accountant", "teacher"}),
        ("GET", "/api/homework/{class_id}", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/timetable/{class_id}", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/payments/{payment_id}/receipt.pdf", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/report-cards/{card_id}/pdf", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("GET", "/api/v1/payments/verify/{reference}", None, "director", {"director", "accountant", "teacher", "parent"}),
        ("POST", "/api/notifications/inbox", {"phone": PHONE_A}, "parent", {"director", "accountant", "parent"}),
        ("POST", "/api/attendance", {"student_id": sid, "status": "Retard", "date": TODAY}, "director", {"director", "teacher"}),
        ("POST", "/api/attendance/sheet", {"date": TODAY, "entries": [{"student_id": sid, "status": "Retard"}]}, "director", {"director", "teacher"}),
        ("POST", "/api/grades", {"student_id": sid, "subject": "Mathématiques", "score": 1}, "director", {"director", "teacher"}),
        ("POST", "/api/risk/alert", {"student_id": sid, "message": "alerte"}, "director", {"director"}),
        ("POST", "/api/v1/whatsapp/send-notification", {"student_id": sid}, "director", {"director", "accountant", "teacher"}),
        ("POST", "/api/students/{student_id}/justification", {"date": TODAY, "text": "pirate"}, "parent", {"parent"}),
        ("POST", "/api/payments/{student_id}/pay", {"amount": 1000, "method": "Wave", "phone": PHONE_A, "operator_ref": tx_id()}, "parent", {"director", "accountant", "parent"}),
        ("POST", "/api/v1/payments/initiate", {"payment_type": "tuition", "student_id": sid, "amount": 1500, "method": "Wave",
                                               "phone_number": PHONE_A, "operator_ref": tx_id()}, "parent", {"director", "accountant", "parent"}),
        ("POST", "/api/payments/cash", {"student_id": sid, "amount": 1000}, "accountant", {"director", "accountant"}),
        ("POST", "/api/v1/payments/{reference}/sync", None, "director", {"director", "accountant", "parent"}),
        ("POST", "/api/timetable/{class_id}/slots", {"day": 2, "start_time": "10:00", "end_time": "11:00", "subject": "Anglais"}, "director", {"director"}),
        ("POST", "/api/homework", {"class_id": cid, "subject": "Mathématiques", "description": "pirate", "due_date": TODAY}, "teacher", {"director", "teacher"}),
        ("POST", "/api/pedagogy/assignments", {"teacher_user_id": ids["teacher_id"], "class_id": cid, "subject": "Anglais"}, "director", {"director"}),
        ("POST", "/api/fees/plans", {"class_id": cid, "registration_fee": 0, "monthly_fee": 1, "months": 9, "first_month": 10, "due_day": 5}, "director", {"director"}),
        ("POST", "/api/fees/plans/{class_id}/reset", None, "director", {"director"}),
        ("POST", "/api/classes/{class_id}/report-cards/publish", {"term": "Trimestre 1"}, "director", {"director"}),
        ("POST", "/api/team/students/{student_id}/student-account", {"email": f"eleve.{MARK.lower()}@test.sn"}, "director", {"director"}),
        ("POST", "/api/team/users/{user_id}/activation-code", None, "director", {"director"}),
        ("POST", "/api/team/users/{user_id}/status", {"active": True}, "director", {"director"}),
        ("POST", "/api/director/justifications/{attendance_id}/validate", {"approved": True}, "director", {"director"}),
        ("POST", "/api/v1/payments/{reference}/confirm", {"approved": True}, "accountant", {"director", "accountant"}),
        ("POST", "/api/sms/{notification_id}/retry", None, None, {"director"}),  # 404 unless failed: no control
        ("POST", "/api/saas/invoices/{invoice_id}/confirm", {"approved": False}, "superadmin", set()),
        ("POST", "/api/saas/schools/{school_id}/update-status", {"status": "Active"}, "superadmin", set()),
        ("POST", "/api/saas/schools/{school_id}/director-code", None, "superadmin", set()),
        # Destructive: last
        ("POST", "/api/timetable/slots/{slot_id}/delete", None, "director", {"director"}),
        ("POST", "/api/homework/{homework_id}/delete", None, "director", {"director", "teacher"}),
        ("POST", "/api/pedagogy/assignments/{assignment_id}/delete", None, "director", {"director"}),
        ("POST", "/api/notifications/clear", {"phone": PHONE_A}, "parent", {"director", "accountant", "parent"}),
        ("POST", "/api/students/{student_id}/delete", {"student_number": ids["matricule"]}, "director", {"director"}),
    ]


def _snapshot(school_id):
    """What an attack could change in school A (counts, statuses, activity)."""
    with SessionLocal() as db:
        def rows(model, *cols):
            return sorted(tuple(r) for r in db.query(*cols).filter(model.school_id == school_id))
        m = models
        return {
            "grades": rows(m.Grade, m.Grade.id, m.Grade.score),
            "attendance": rows(m.Attendance, m.Attendance.id, m.Attendance.status, m.Attendance.justification_status),
            "payments": rows(m.Payment, m.Payment.id, m.Payment.status, m.Payment.amount),
            "users": rows(m.User, m.User.id, m.User.is_active, m.User.token_version),
            "students": rows(m.Student, m.Student.id, m.Student.user_id),
            "notifications": rows(m.Notification, m.Notification.id, m.Notification.cleared_at),
            "assignments": rows(m.TeachingAssignment, m.TeachingAssignment.id, m.TeachingAssignment.subject),
            "slots": rows(m.TimetableSlot, m.TimetableSlot.id),
            "homework": rows(m.Homework, m.Homework.id),
            "plans": rows(m.FeePlan, m.FeePlan.id, m.FeePlan.monthly_fee),
            "cards": rows(m.ReportCard, m.ReportCard.id),
            "invoices": rows(m.SubscriptionInvoice, m.SubscriptionInvoice.id, m.SubscriptionInvoice.status),
            "school": [(s.is_active, s.subscription_status, s.subscription_plan) for s in db.query(m.School).filter_by(id=school_id)],
        }


def test_every_route_with_an_identifier_is_attacked(tenants):
    covered = {template.split("?")[0] for _, template, *_ in attacks(tenants)}
    routes = {r.path for r in app.routes if isinstance(r, APIRoute) and "{" in r.path}
    assert routes - covered - set(PUBLIC_BY_DESIGN) == set()


def test_no_one_else_can_touch_school_a(client, tenants):
    before = _snapshot(tenants["school_a"])
    breaches = []
    for method, template, body, _owner, allowed_in_a in attacks(tenants):
        path = _path(template, tenants)
        for who, token in tenants["attackers"].items():
            role = who.split()[-1] if who.startswith("B") else None
            if who == "A other parent" and "parent" in allowed_in_a:
                pass  # a parent of school A, but not of this child: must be refused too
            elif who == "A teacher of another class" and "teacher" in allowed_in_a:
                pass  # a teacher of school A, but not of this class: must be refused too
            elif who.startswith("A"):
                continue
            r = client.request(method, path, headers=auth(token), json=body)
            if r.status_code < 300 or MARK in r.text or PHONE_A in r.text:
                breaches.append(f"{who}: {method} {path} -> {r.status_code} {r.text[:120]}")
            del role
    assert breaches == [], "\n".join(breaches)
    assert _snapshot(tenants["school_a"]) == before, "an attack changed school A"


def test_lists_never_show_another_school(client, tenants):
    leaks = []
    for route in app.routes:
        if not isinstance(route, APIRoute) or "GET" not in route.methods or "{" in route.path:
            continue
        if route.path.startswith(("/api/cron", "/api/health", "/api/plans", "/docs", "/openapi", "/redoc")):
            continue
        for who, token in tenants["attackers"].items():
            if not who.startswith("B"):
                continue
            r = client.get(route.path, headers=auth(token))
            if MARK in r.text or PHONE_A in r.text:
                leaks.append(f"{who}: GET {route.path} -> {r.status_code}")
    assert leaks == [], "\n".join(leaks)


def test_another_school_cannot_read_messages_by_reusing_a_phone_number(client, tenants):
    """School B enters the phone number of a parent of school A for one of its own pupils."""
    tb = tenants["attackers"]["B director"]
    assert client.post("/api/students/import", headers=auth(tb), json={"students": [
        {"first_name": "Faux", "last_name": "Eleve", "class_name": "6ème A", "parent_name": "Faux", "parent_phone": PHONE_A},
    ]}).status_code == 200
    r = client.post("/api/notifications/inbox", headers=auth(tb), json={"phone": PHONE_A})
    assert r.status_code == 200 and MARK not in r.text, f"messages of school A read by school B: {r.text[:200]}"

    # Nor erase them: the parent of school A still has every message
    before = client.post("/api/notifications/inbox", headers=auth(tenants["owners"]["parent"]), json={"phone": PHONE_A}).json()
    assert client.post("/api/notifications/clear", headers=auth(tb), json={"phone": PHONE_A}).status_code == 200
    after = client.post("/api/notifications/inbox", headers=auth(tenants["owners"]["parent"]), json={"phone": PHONE_A}).json()
    assert after == before and any(MARK in n["text"] for n in after)

    # The platform's own messages are not shown to schools
    platform = client.get("/api/notifications/me", headers=auth(tenants["owners"]["superadmin"])).json()
    assert any("PAIEMENT À VÉRIFIER" in n["text"] for n in platform)
    assert not any("PAIEMENT À VÉRIFIER" in n["text"] for n in after)


def test_the_attacks_were_valid_requests(client, tenants):
    """The same requests by A's own users succeed: the refusals above came from access control."""
    failures = []
    for method, template, body, owner, _allowed in attacks(tenants):
        if owner is None:
            continue
        r = client.request(method, _path(template, tenants), headers=auth(tenants["owners"][owner]), json=body)
        if r.status_code >= 300:
            failures.append(f"{owner}: {method} {template} -> {r.status_code} {r.text[:120]}")
    assert failures == [], "\n".join(failures)
