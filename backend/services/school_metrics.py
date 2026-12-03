"""
The figures of many students at once, without one query per student.

The rows of a school are read in a few queries, then each student goes through the SAME functions
as the single-student screens (services.payments.account_from, services.risk.metrics_from): there
is only one way to compute a balance or a risk score, whichever screen shows it.
"""
import datetime
from collections import defaultdict
from typing import Iterable, Optional

from sqlalchemy.orm import Session, joinedload

import models_educsn as models
from services.payments import account_from, pick_plan, plans_of_school
from services.risk import metrics_from
from services.school_year import school_year

STUDENT_LINKS = (joinedload(models.Student.school_class), joinedload(models.Student.parent))


class SchoolMetrics:
    def __init__(self, db: Session, school_id: str, student_ids: Optional[Iterable[int]] = None):
        """student_ids: only these students (a page of the list); all the school's otherwise."""
        self.today = datetime.date.today()
        self.year = school_year(self.today)
        self.school = db.get(models.School, school_id)
        self.plans = plans_of_school(db, school_id, self.year)

        ids = list(student_ids) if student_ids is not None else None

        def rows(*columns, model, order=None):
            q = db.query(*columns).filter(model.school_id == school_id)
            if ids is not None:
                q = q.filter(model.student_id.in_(ids))
            if order is not None:
                q = q.order_by(order)
            grouped = defaultdict(list)
            for row in q:
                grouped[row.student_id].append(row)
            return grouped

        g = models.Grade
        self.grades = rows(g.student_id, g.id, g.term, g.subject, g.score, g.coefficient, g.kind, g.date, model=g)
        a = models.Attendance
        self.attendances = rows(a.student_id, a.status, a.is_justified, model=a)
        p = models.Payment
        self.payments = rows(p.student_id, p.id, p.date, p.amount, p.method, p.status, p.reference, p.receipt_number,
                             p.note, p.operator_ref, model=p, order=p.id.asc())

    def account(self, student: models.Student) -> dict:
        plan = pick_plan(self.plans, student.class_id)
        return account_from(plan, self.payments[student.id], self.school, self.today, self.year)

    def metrics(self, student: models.Student) -> dict:
        return metrics_from(student, self.grades[student.id], self.attendances[student.id], self.account(student))
