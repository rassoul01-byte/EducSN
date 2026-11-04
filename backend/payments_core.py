"""
Tuition payment model.

Each student has ONE "dossier" row (status Impayé / Partiel / Payé) that tracks the
instalments. Mobile Money requests are stored as separate transaction rows whose
status is 'En attente' until a staff member confirms that the money was really
received ('Confirmé') or rejects it ('Rejeté'). Only dossier rows are counted in
financial statistics, so a pending request never inflates the recovery rate.
"""
import os
import datetime
import secrets
from typing import Optional

from sqlalchemy.orm import Session

import models_educsn as models

TUITION_AMOUNT = float(os.getenv("EDUCSN_TUITION_AMOUNT", "90000"))

DOSSIER_STATUSES = ("Impayé", "Partiel", "Payé")
TX_PENDING = "En attente"
TX_CONFIRMED = "Confirmé"
TX_REJECTED = "Rejeté"

_PREFIX = {"Wave": "WAVE", "Orange Money": "OM", "Cash": "CS", "Carte Bancaire": "CB"}


def new_reference(method: str) -> str:
    prefix = _PREFIX.get(method, "PAY")
    return f"TXN-{prefix}-{datetime.date.today():%Y%m%d}-{secrets.token_hex(4).upper()}"


def get_dossier(db: Session, student: models.Student, create: bool = False) -> Optional[models.Payment]:
    dossier = (
        db.query(models.Payment)
        .filter(models.Payment.student_id == student.id, models.Payment.status.in_(DOSSIER_STATUSES))
        .order_by(models.Payment.id.asc())
        .first()
    )
    if not dossier and create:
        dossier = models.Payment(
            school_id=student.school_id,
            student_id=student.id,
            amount=TUITION_AMOUNT,
            status="Impayé",
            total_installments=1,
            paid_installments=0,
        )
        db.add(dossier)
        db.flush()
    return dossier


def apply_installment(dossier: models.Payment, method: str, reference: str) -> None:
    """Registers one received instalment on the dossier."""
    total = dossier.total_installments or 1
    if total > 1:
        dossier.paid_installments = min((dossier.paid_installments or 0) + 1, total)
        dossier.status = "Payé" if dossier.paid_installments == total else "Partiel"
    else:
        dossier.status = "Payé"
        dossier.paid_installments = 1
        dossier.total_installments = 1
    dossier.date = datetime.date.today().isoformat()
    dossier.method = method
    dossier.reference = reference
