"""
Rights over personal data (Senegal law 2008-12, data of minors): export, deletion, retention.

Exports are built from explicit lists of fields: a new column is not exported until someone
decides it should be, and secrets (password hashes, activation codes) can never slip in.

Deleting a student removes what identifies them. The money stays in the school's accounts:
a confirmed payment keeps its amount, date and receipt number, attached to nobody.
"""
import datetime
import json
from collections import defaultdict
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from config import settings
import models_educsn as models
from services import audit, sessions
from services.payments import TX_PENDING, TX_REJECTED

STUDENT_FIELDS = ("id", "first_name", "last_name", "student_number", "birth_date", "class_id", "photo_url",
                  "has_disciplinary_history", "previous_term_avg")
PARENT_FIELDS = ("id", "name", "phone", "email", "sms_opt_out")
GRADE_FIELDS = ("subject", "score", "coefficient", "date", "term", "kind", "comment")
ATTENDANCE_FIELDS = ("date", "status", "reason", "term", "is_justified", "justification_text", "justification_status")
PAYMENT_FIELDS = ("date", "amount", "status", "method", "reference", "receipt_number", "note")
NOTIFICATION_FIELDS = ("created_at", "kind", "text", "sms_status")
USER_FIELDS = ("full_name", "role", "email", "phone", "is_active", "created_at")
CLASS_FIELDS = ("id", "name", "level", "room")
SCHOOL_FIELDS = ("id", "name", "slug", "phone", "address", "academy", "ief", "motto", "subscription_plan",
                 "subscription_status", "created_at", "payment_wave_phone", "payment_om_phone")

# Kept when old audit entries are purged: proof of the acceptance of the policy and of the deletions
AUDIT_KEPT_ACTIONS = ("school.register", "student.delete", "retention.purge")


def _pick(row, fields: Iterable[str]) -> dict:
    return {f: getattr(row, f) for f in fields}


def _report_out(card: models.ReportCard) -> dict:
    return {"term": card.term, "school_year": card.school_year, "version": card.version,
            "created_at": card.created_at, "checksum": card.checksum, "data": json.loads(card.data)}


def _student_out(student, grades, attendances, payments, reports, notifications) -> dict:
    return {
        **_pick(student, STUDENT_FIELDS),
        "grades": [_pick(x, GRADE_FIELDS) for x in grades],
        "attendances": [_pick(x, ATTENDANCE_FIELDS) for x in attendances],
        "payments": [_pick(x, PAYMENT_FIELDS) for x in payments],
        "report_cards": [_report_out(x) for x in reports],
        "notifications": [_pick(x, NOTIFICATION_FIELDS) for x in notifications],
    }


def _meta() -> dict:
    return {"generated_at": datetime.datetime.now(datetime.timezone.utc), "source": "EducSN"}


def export_student(db: Session, student: models.Student) -> dict:
    def rows(model):
        return db.query(model).filter(model.student_id == student.id).order_by(model.id.asc()).all()

    return {
        "export": _meta(),
        "school": {"name": student.school.name if student.school else None},
        "class": student.school_class.name if student.school_class else None,
        "parent": _pick(student.parent, PARENT_FIELDS) if student.parent else None,
        "student": _student_out(student, rows(models.Grade), rows(models.Attendance), rows(models.Payment),
                                rows(models.ReportCard), rows(models.Notification)),
    }


def export_school(db: Session, school: models.School) -> dict:
    """Everything a school entrusted to EducSN, read table by table rather than student by student."""
    def by_student(model) -> dict:
        grouped = defaultdict(list)
        for row in db.query(model).filter(model.school_id == school.id).order_by(model.id.asc()):
            grouped[row.student_id].append(row)
        return grouped

    grades, attendances, payments = by_student(models.Grade), by_student(models.Attendance), by_student(models.Payment)
    reports, notifications = by_student(models.ReportCard), by_student(models.Notification)
    students = db.query(models.Student).filter(models.Student.school_id == school.id).order_by(models.Student.id.asc()).all()
    return {
        "export": _meta(),
        "school": _pick(school, SCHOOL_FIELDS),
        "classes": [_pick(c, CLASS_FIELDS) for c in db.query(models.Class).filter(models.Class.school_id == school.id)],
        "staff": [_pick(u, USER_FIELDS) for u in db.query(models.User).filter(
            models.User.school_id == school.id, models.User.role.notin_(("parent", "student")))],
        "parents": [_pick(p, PARENT_FIELDS) for p in db.query(models.Parent).filter(models.Parent.school_id == school.id)],
        "students": [{**_student_out(s, grades[s.id], attendances[s.id], payments[s.id], reports[s.id], notifications[s.id]),
                      "parent_id": s.parent_id} for s in students],
        # Confirmed payments of deleted students: accounting only, attached to nobody
        "payments_without_student": [_pick(p, PAYMENT_FIELDS) for p in payments[None]],
    }


def _forget_user(db: Session, user_id: Optional[str]) -> None:
    """Removes a family account. What it did stays in the audit trail, without saying who."""
    if not user_id:
        return
    db.query(models.AuditLog).filter(models.AuditLog.user_id == user_id).update({"user_id": None}, synchronize_session=False)
    db.query(models.Payment).filter(models.Payment.recorded_by == user_id).update({"recorded_by": None}, synchronize_session=False)
    db.query(models.UserSession).filter(models.UserSession.user_id == user_id).delete(synchronize_session=False)
    user = db.get(models.User, user_id)
    if user:
        db.delete(user)


def delete_student(db: Session, student: models.Student, actor: models.User) -> dict:
    """Erases a student, and their parent when no other child remains. Caller commits."""
    student_id, school_id = student.id, student.school_id
    parent, student_user_id = student.parent, student.user_id

    # Money received stays in the books, without identity; a request not yet received is cancelled
    db.query(models.Payment).filter(models.Payment.student_id == student_id, models.Payment.status == TX_PENDING) \
        .update({"status": TX_REJECTED}, synchronize_session=False)
    kept_payments = db.query(models.Payment).filter(models.Payment.student_id == student_id) \
        .update({"student_id": None, "note": None}, synchronize_session=False)
    db.expire(student, ["payments"])

    notifications = db.query(models.Notification).filter(models.Notification.student_id == student_id) \
        .delete(synchronize_session=False)
    reports = db.query(models.ReportCard).filter(models.ReportCard.student_id == student_id).delete(synchronize_session=False)

    db.delete(student)  # grades and attendance follow (relationship cascade)
    db.flush()
    _forget_user(db, student_user_id)

    parent_deleted = False
    if parent and db.query(models.Student).filter(models.Student.parent_id == parent.id).count() == 0:
        parent_user_id = parent.user_id
        if parent.phone:
            notifications += db.query(models.Notification).filter(
                models.Notification.phone == parent.phone, models.Notification.school_id == school_id,
            ).delete(synchronize_session=False)
        db.delete(parent)
        db.flush()
        _forget_user(db, parent_user_id)
        parent_deleted = True

    # Counts only: this entry outlives the student and must not identify them
    result = {"payments_kept": kept_payments, "report_cards_deleted": reports,
              "notifications_deleted": notifications, "parent_deleted": parent_deleted}
    audit.log(db, "student.delete", actor, target_type="student", target_id=student_id, details=result)
    return result


def purge_expired(db: Session, now: Optional[datetime.datetime] = None) -> dict:
    """Removes what has outlived its retention period. Student records are not touched here:
    the application does not yet record when a student leaves a school. Caller commits."""
    now = now or models.utcnow_naive()
    notifications = db.query(models.Notification).filter(
        models.Notification.created_at < now - datetime.timedelta(days=settings.notification_retention_days),
    ).delete(synchronize_session=False)
    audit_entries = db.query(models.AuditLog).filter(
        models.AuditLog.created_at < now - datetime.timedelta(days=settings.audit_retention_days),
        models.AuditLog.action.notin_(AUDIT_KEPT_ACTIONS),
    ).delete(synchronize_session=False)
    result = {"notifications_deleted": notifications, "audit_entries_deleted": audit_entries,
              "sessions_deleted": sessions.purge(db)}
    audit.log(db, "retention.purge", None, details=result)
    return result
