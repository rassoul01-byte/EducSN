"""Dropout-risk indicator and per-student metrics (grades, attendance, tuition)."""
from sqlalchemy.orm import Session

import models_educsn as models
from services.payments import get_dossier
from services.grading import current_term, term_average


def calculate_risk_score(s, avg, unjustified_absences, payment_status, total_atts_count):
    """Weighted heuristic (assiduité 40 %, performance 35 %, financier 15 %, historique 10 %)."""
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

    risk_score = round(assiduite_score * 0.40 + performance_score * 0.35 + financier_score * 0.15 + historique_score * 0.10, 1)
    return risk_score, {
        "assiduite": round(assiduite_score * 0.40, 1),
        "performance": round(performance_score * 0.35, 1),
        "financier": round(financier_score * 0.15, 1),
        "historique": round(historique_score * 0.10, 1),
    }


def risk_level_of(score: float) -> str:
    if score >= 70.0:
        return "Élevé"
    if score >= 40.0:
        return "Modéré"
    return "Faible"


def student_metrics(db: Session, s: models.Student) -> dict:
    # Weighted average (coefficients) of the student's current period
    avg = term_average(db, s.id, current_term(db, s.id))
    atts = db.query(models.Attendance).filter(models.Attendance.student_id == s.id).all()
    total_absences = sum(1 for a in atts if a.status == "Absent")
    unjustified = sum(1 for a in atts if a.status == "Absent" and not a.is_justified)
    att_rate = round(((len(atts) - total_absences) / len(atts)) * 100, 1) if atts else 0.0
    dossier = get_dossier(db, s, create=False)
    payment_status = dossier.status if dossier else "Impayé"
    risk_score, breakdown = calculate_risk_score(s, avg, unjustified, payment_status, len(atts))
    return {
        "avg": avg, "atts": atts, "total_absences": total_absences, "unjustified": unjustified,
        "att_rate": att_rate, "dossier": dossier, "payment_status": payment_status,
        "risk_score": risk_score, "breakdown": breakdown, "risk_level": risk_level_of(risk_score),
    }
