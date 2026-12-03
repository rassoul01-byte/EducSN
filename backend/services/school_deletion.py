"""
Deleting a whole school from the EducSN console (a demo or test school, a school that left).

Everything the school owns goes, in an order that respects the foreign keys: sessions of its
accounts, its history, messages, timetable, report cards, grades, attendance, payments,
subscriptions, pupils, parents, teachers, classes, accounts, then the school. Only one trace is
kept: a platform audit entry with the school's name and what was removed (no personal data).
Irreversible: the console asks for the school's exact name first.
"""
from sqlalchemy.orm import Session

import models_educsn as models
from database import platform_scope
from services import audit

# Tables holding a school_id, children before parents
_OWNED = [
    models.Notification, models.Homework, models.TimetableSlot, models.TeachingAssignment,
    models.ReportCard, models.Grade, models.Attendance, models.Payment, models.FeePlan,
    models.SubscriptionInvoice, models.Student, models.Parent, models.Teacher, models.Class,
]


def delete_school(db: Session, school: models.School, admin: models.User) -> dict:
    """Removes the school and all its data. Caller commits."""
    removed = {}
    with platform_scope(db):
        sid, name = school.id, school.name
        user_ids = [u for (u,) in db.query(models.User.id).filter(models.User.school_id == sid)]
        if user_ids:
            removed["sessions"] = db.query(models.UserSession).filter(
                models.UserSession.user_id.in_(user_ids)).delete(synchronize_session=False)
        audit_q = db.query(models.AuditLog).filter(models.AuditLog.school_id == sid)
        if user_ids:
            audit_q = db.query(models.AuditLog).filter(
                (models.AuditLog.school_id == sid) | (models.AuditLog.user_id.in_(user_ids)))
        removed["history"] = audit_q.delete(synchronize_session=False)
        for model in _OWNED:
            removed[model.__tablename__] = db.query(model).filter(model.school_id == sid).delete(synchronize_session=False)
        removed["users"] = db.query(models.User).filter(models.User.school_id == sid).delete(synchronize_session=False)
        db.query(models.School).filter(models.School.id == sid).delete(synchronize_session=False)
        db.expunge_all()  # objects of the deleted school must not be flushed again
        audit.log(db, "saas.school_delete", admin, school_id=None, target_type="school", target_id=sid,
                  details={"name": name, "removed": {k: v for k, v in removed.items() if v}})
    return {"name": name, "removed": removed}
