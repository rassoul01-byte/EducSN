"""
Grade calculations (single source of truth for every average shown in EducSN).

Rules (Senegalese middle/high school practice):
  * subject average  = (mean of the "devoirs" + "composition" mark) / 2 when the
                       period has a composition, otherwise the mean of the devoirs
                       (or the composition alone when there is no devoir)
  * subject points   = subject average x subject coefficient
  * general average  = sum(points) / sum(coefficients)        (weighted, out of 20)
  * rank             = position in the class for the same period, ties share the
                       rank ("2e ex æquo") and the next rank is skipped (1, 2, 2, 4)
  * mention/decision = from the scale below (same scale as the printed bulletin)

The coefficient of a subject is the one entered with its marks; if a teacher
entered different coefficients for the same subject in a period, the most
frequent one is used (the highest on a tie).
"""
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

import models_educsn as models

TERMS = ["Trimestre 1", "Trimestre 2", "Trimestre 3", "Semestre 1", "Semestre 2"]
DEFAULT_TERM = "Trimestre 1"
GRADE_KINDS = ["devoir", "composition"]

# (minimum average, mention, council decision) — highest threshold first
SCALE = [
    (16.0, "Excellent", "TABLEAU D'HONNEUR & FÉLICITATIONS"),
    (14.0, "Très Bien", "TABLEAU D'HONNEUR"),
    (12.0, "Bien", "ENCOURAGEMENTS DU CONSEIL"),
    (10.0, "Assez Bien", "SATISFAISANT - ADMIS"),
    (9.0, "Passable", "AVERTISSEMENT TRAVAIL"),
    (0.0, "Insuffisant", "BLÂME TRAVAIL"),
]


def _round(value: float) -> float:
    return round(value + 1e-9, 2)  # stable rounding for x.xx5 values


def subject_lines(grades: Iterable[models.Grade]) -> List[dict]:
    """One line per subject: average, coefficient, points, number of marks."""
    by_subject: Dict[str, List[models.Grade]] = defaultdict(list)
    for g in grades:
        if g.score is not None:
            by_subject[g.subject].append(g)

    lines = []
    for subject, marks in sorted(by_subject.items(), key=lambda kv: kv[0].lower()):
        counts = Counter(m.coefficient or 1 for m in marks)
        coefficient = max(counts, key=lambda c: (counts[c], c))
        devoirs = [m.score for m in marks if (m.kind or "devoir") != "composition"]
        compositions = [m.score for m in marks if m.kind == "composition"]
        devoirs_avg = sum(devoirs) / len(devoirs) if devoirs else None
        composition = sum(compositions) / len(compositions) if compositions else None
        if devoirs_avg is not None and composition is not None:
            average = (devoirs_avg + composition) / 2
        else:
            average = devoirs_avg if devoirs_avg is not None else composition
        lines.append({
            "subject": subject,
            "coefficient": coefficient,
            "devoirs_average": _round(devoirs_avg) if devoirs_avg is not None else None,
            "composition": _round(composition) if composition is not None else None,
            "average": _round(average),
            "points": _round(average * coefficient),
            "marks_count": len(marks),
        })
    return lines


def weighted_average(grades: Iterable[models.Grade]) -> Optional[float]:
    lines = subject_lines(grades)
    total_coef = sum(line["coefficient"] for line in lines)
    if not total_coef:
        return None
    return _round(sum(line["average"] * line["coefficient"] for line in lines) / total_coef)


def mention_for(average: Optional[float]) -> Tuple[Optional[str], Optional[str]]:
    if average is None:
        return None, None
    for minimum, mention, decision in SCALE:
        if average >= minimum:
            return mention, decision
    return SCALE[-1][1], SCALE[-1][2]


def rank_label(rank: int, ex_aequo: bool) -> str:
    label = "1er" if rank == 1 else f"{rank}e"
    return f"{label} ex æquo" if ex_aequo else label


def current_term(db: Session, student_id: int) -> str:
    """Period of the student's most recent mark (default: first term)."""
    last = db.query(models.Grade.term).filter(models.Grade.student_id == student_id) \
        .order_by(models.Grade.date.desc(), models.Grade.id.desc()).first()
    return last[0] if last and last[0] else DEFAULT_TERM


def current_term_of(grades: Iterable) -> str:
    """Same rule as current_term(), on marks already read."""
    latest = max(grades, key=lambda g: (g.date or "", g.id), default=None)
    return latest.term if latest is not None and latest.term else DEFAULT_TERM


def term_average(db: Session, student_id: int, term: str) -> Optional[float]:
    grades = db.query(models.Grade).filter(models.Grade.student_id == student_id, models.Grade.term == term).all()
    return weighted_average(grades)


def class_ranking(db: Session, class_id: int, term: str) -> List[dict]:
    """Every student of the class with an average for the period, ranked (competition ranking)."""
    rows = db.query(models.Grade, models.Student).join(models.Student, models.Grade.student_id == models.Student.id) \
        .filter(models.Student.class_id == class_id, models.Grade.term == term).all()
    grades_by_student: Dict[int, List[models.Grade]] = defaultdict(list)
    students: Dict[int, models.Student] = {}
    for grade, student in rows:
        grades_by_student[student.id].append(grade)
        students[student.id] = student

    ranked = []
    for sid, grades in grades_by_student.items():
        avg = weighted_average(grades)
        if avg is not None:
            s = students[sid]
            ranked.append({"student_id": sid, "name": f"{s.first_name} {s.last_name}", "average": avg})
    ranked.sort(key=lambda r: (-r["average"], r["name"].lower()))

    averages = Counter(r["average"] for r in ranked)
    previous_avg, previous_rank = None, 0
    for position, r in enumerate(ranked, start=1):
        rank = previous_rank if r["average"] == previous_avg else position
        r["rank"] = rank
        r["rank_label"] = rank_label(rank, averages[r["average"]] > 1)
        r["mention"], r["decision"] = mention_for(r["average"])
        previous_avg, previous_rank = r["average"], rank
    return ranked


def student_report(db: Session, student: models.Student, term: Optional[str] = None) -> dict:
    """Report card data for one student and one period (subjects, average, rank, mention)."""
    term = term or current_term(db, student.id)
    grades = db.query(models.Grade).filter(models.Grade.student_id == student.id, models.Grade.term == term).all()
    lines = subject_lines(grades)
    for line in lines:
        line["mention"] = mention_for(line["average"])[0]
    total_coef = sum(line["coefficient"] for line in lines)
    average = _round(sum(line["average"] * line["coefficient"] for line in lines) / total_coef) if total_coef else None
    mention, decision = mention_for(average)

    ranking = class_ranking(db, student.class_id, term) if student.class_id else []
    me = next((r for r in ranking if r["student_id"] == student.id), None)
    class_size = db.query(models.Student).filter(models.Student.class_id == student.class_id).count() if student.class_id else 0
    class_averages = [r["average"] for r in ranking]

    return {
        "term": term,
        "subjects": lines,
        "total_points": _round(sum(line["points"] for line in lines)),
        "total_coefficients": total_coef,
        "average": average,
        "mention": mention,
        "decision": decision,
        "rank": me["rank"] if me else None,
        "rank_label": me["rank_label"] if me else None,
        "ranked_students": len(ranking),
        "class_size": class_size,
        "class_average": _round(sum(class_averages) / len(class_averages)) if class_averages else None,
        "class_max": max(class_averages) if class_averages else None,
        "class_min": min(class_averages) if class_averages else None,
    }
