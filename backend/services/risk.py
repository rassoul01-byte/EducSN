"""Dropout-risk indicator and per-student metrics (grades, attendance, tuition).

This is NOT artificial intelligence: it is a transparent weighted score (0-100) computed
from four criteria the school already records. The weights and thresholds below are the
only source of truth; the director's screen shows them (GET /api/risk/method).
"""
from sqlalchemy.orm import Session

import models_educsn as models
from services.payments import student_account, risk_payment_status
from services.grading import current_term_of, weighted_average


RISK_WEIGHTS = {"assiduite": 0.40, "performance": 0.35, "financier": 0.15, "historique": 0.10}
ALERT_THRESHOLD = 40.0  # students listed on the director's screen from this score
HIGH_THRESHOLD = 70.0   # "Élevé" from this score
CRITERIA = {
    "assiduite": ("Assiduité", "part des cours manqués sans justificatif"),
    "performance": ("Résultats", "moyenne de la période (0/20 = maximum), +30 points si elle a baissé de plus de 3 points"),
    "financier": ("Scolarité", "frais échus non réglés (tout impayé = maximum, paiement partiel = moitié)"),
    "historique": ("Discipline", "antécédent disciplinaire renseigné"),
}


def method() -> dict:
    """How the indicator is computed, for the screen that displays it."""
    return {
        "criteria": [{"code": c, "label": CRITERIA[c][0], "weight": round(w * 100), "rule": CRITERIA[c][1]}
                     for c, w in RISK_WEIGHTS.items()],
        "alert_threshold": ALERT_THRESHOLD,
        "high_threshold": HIGH_THRESHOLD,
    }


def calculate_risk_score(s, avg, unjustified_absences, payment_status, total_atts_count):
    """Weighted score: each criterion is scored 0-100, then weighted by RISK_WEIGHTS."""
    if total_atts_count > 0:
        att_rate = ((total_atts_count - unjustified_absences) / total_atts_count) * 100.0
    else:
        att_rate = 100.0
    assiduite_score = 100.0 - att_rate

    if avg is not None:
        performance_score = min(max((20.0 - avg) * 5.0, 0.0), 100.0)
        if s.previous_term_avg is not None and (s.previous_term_avg - avg) > 3.0:
            performance_score = min(performance_score + 30.0, 100.0)
    else:
        performance_score = 0.0

    if payment_status == "Impayé":
        financier_score = 100.0
    elif payment_status == "Partiel":
        financier_score = 50.0
    else:
        financier_score = 0.0

    historique_score = 100.0 if s.has_disciplinary_history else 0.0

    raw = {"assiduite": assiduite_score, "performance": performance_score,
           "financier": financier_score, "historique": historique_score}
    breakdown = {c: round(raw[c] * w, 1) for c, w in RISK_WEIGHTS.items()}  # points of the final score
    return round(sum(raw[c] * w for c, w in RISK_WEIGHTS.items()), 1), breakdown


def risk_level_of(score: float) -> str:
    if score >= HIGH_THRESHOLD:
        return "Élevé"
    if score >= ALERT_THRESHOLD:
        return "Modéré"
    return "Faible"


def student_metrics(db: Session, s: models.Student) -> dict:
    grades = db.query(models.Grade).filter(models.Grade.student_id == s.id).all()
    atts = db.query(models.Attendance).filter(models.Attendance.student_id == s.id).all()
    return metrics_from(s, grades, atts, student_account(db, s))


def metrics_from(s: models.Student, grades: list, atts: list, account: dict) -> dict:
    """The figures of a student from data already read (rows or objects)."""
    # Weighted average (coefficients) of the student's current period
    term = current_term_of(grades)
    avg = weighted_average(g for g in grades if g.term == term)
    total_absences = sum(1 for a in atts if a.status == "Absent")
    unjustified = sum(1 for a in atts if a.status == "Absent" and not a.is_justified)
    att_rate = round(((len(atts) - total_absences) / len(atts)) * 100, 1) if atts else 0.0
    payment_status = account["status"]
    # The risk indicator looks at arrears (overdue fees), not at the yearly total
    risk_payment = risk_payment_status(account)
    risk_score, breakdown = calculate_risk_score(s, avg, unjustified, risk_payment, len(atts))
    return {
        "avg": avg, "atts": atts, "total_absences": total_absences, "unjustified": unjustified,
        "att_rate": att_rate, "account": account, "payment_status": payment_status, "risk_payment": risk_payment,
        "risk_score": risk_score, "breakdown": breakdown, "risk_level": risk_level_of(risk_score),
    }
