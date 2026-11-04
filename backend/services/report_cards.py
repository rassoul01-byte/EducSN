"""
Report cards (bulletins): data snapshot, publication (archiving) and PDF rendering.

A published report card is an immutable JSON snapshot stored in `report_cards`
together with its SHA-256 checksum. The PDF is always rebuilt from that snapshot,
so an archived bulletin stays identical even if marks change later; publishing
again creates a new version. The PDF is generated with fpdf2 (pure Python,
works on Vercel without system libraries).
"""
import datetime
import hashlib
import json
from typing import List, Optional

from fpdf import FPDF
from sqlalchemy import func
from sqlalchemy.orm import Session

import models_educsn as models
from services.grading import student_report


def school_year(today: Optional[datetime.date] = None) -> str:
    """School year counted from September: Oct 2026 -> '2026 - 2027', May 2027 -> '2026 - 2027'."""
    today = today or datetime.date.today()
    start = today.year if today.month >= 9 else today.year - 1
    return f"{start} - {start + 1}"


def build_snapshot(db: Session, student: models.Student, term: str) -> dict:
    report = student_report(db, student, term)

    # Teacher's latest comment per subject (falls back to the mention)
    comments = {}
    for g in db.query(models.Grade).filter(models.Grade.student_id == student.id, models.Grade.term == term) \
            .order_by(models.Grade.date.asc(), models.Grade.id.asc()).all():
        if g.comment:
            comments[g.subject] = g.comment
    for line in report["subjects"]:
        line["appreciation"] = comments.get(line["subject"]) or line.get("mention")

    atts = db.query(models.Attendance).filter(models.Attendance.student_id == student.id,
                                              models.Attendance.term == term).all()
    absences = [a for a in atts if a.status == "Absent"]
    school = student.school
    return {
        "school": {
            "name": school.name if school else "",
            "address": school.address if school else None,
            "phone": school.phone if school else None,
            "academy": school.academy if school else None,
            "ief": school.ief if school else None,
            "motto": school.motto if school else None,
        },
        "student": {
            "id": student.id,
            "first_name": student.first_name,
            "last_name": student.last_name,
            "student_number": student.student_number,
            "birth_date": student.birth_date,
            "class_name": student.school_class.name if student.school_class else "",
        },
        "term": term,
        "school_year": school_year(),
        "report": report,
        "attendance": {
            "absences": len(absences),
            "justified": sum(1 for a in absences if a.is_justified),
            "unjustified": sum(1 for a in absences if not a.is_justified),
            "lates": sum(1 for a in atts if a.status == "Retard"),
        },
    }


def checksum_of(snapshot: dict) -> str:
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def publish_class(db: Session, cls: models.Class, term: str, user: models.User) -> List[models.ReportCard]:
    """Archives a new version of the bulletin of every student of the class who has marks for the term."""
    students = db.query(models.Student).filter(models.Student.class_id == cls.id).all()
    with_marks = {sid for (sid,) in db.query(models.Grade.student_id).filter(
        models.Grade.term == term, models.Grade.student_id.in_([s.id for s in students])).distinct()}
    latest = dict(db.query(models.ReportCard.student_id, func.max(models.ReportCard.version)).filter(
        models.ReportCard.term == term, models.ReportCard.student_id.in_(list(with_marks))
    ).group_by(models.ReportCard.student_id).all()) if with_marks else {}

    cards = []
    for student in students:
        if student.id not in with_marks:
            continue
        snapshot = build_snapshot(db, student, term)
        card = models.ReportCard(
            school_id=student.school_id, student_id=student.id, class_id=cls.id, term=term,
            school_year=snapshot["school_year"], version=(latest.get(student.id) or 0) + 1,
            data=json.dumps(snapshot, ensure_ascii=False), checksum=checksum_of(snapshot), created_by=user.id,
        )
        db.add(card)
        cards.append(card)
    db.flush()
    return cards


def latest_cards_by_student(db: Session, student_ids: List[int], term: str) -> dict:
    if not student_ids:
        return {}
    rows = db.query(models.ReportCard).filter(models.ReportCard.term == term,
                                              models.ReportCard.student_id.in_(student_ids)).all()
    best = {}
    for card in rows:
        if card.student_id not in best or card.version > best[card.student_id].version:
            best[card.student_id] = card
    return best


def card_summary(card: models.ReportCard) -> dict:
    data = json.loads(card.data)
    return {
        "id": card.id,
        "term": card.term,
        "school_year": card.school_year,
        "version": card.version,
        "published_at": card.created_at.isoformat() + "Z",
        "average": data["report"]["average"],
        "rank_label": data["report"]["rank_label"],
        "decision": data["report"]["decision"],
        "checksum": card.checksum[:16],
    }


# --------------------------------------------------------------------------- #
# PDF rendering
# --------------------------------------------------------------------------- #
_REPLACEMENTS = {"—": "-", "–": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "œ": "oe", "Œ": "OE", "€": "EUR"}


def _t(value) -> str:
    """Text for the PDF core fonts (Latin-1)."""
    text = "" if value is None else str(value)
    for a, b in _REPLACEMENTS.items():
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


def _num(value) -> str:
    return "-" if value is None else f"{value:.2f}"


def render_pdf(snapshot: dict, *, provisional: bool = False, reference: Optional[str] = None) -> bytes:
    school, student, report = snapshot["school"], snapshot["student"], snapshot["report"]
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_title(_t(f"Bulletin {student['first_name']} {student['last_name']} - {snapshot['term']}"))
    pdf.add_page()
    w = pdf.w - pdf.l_margin - pdf.r_margin

    if provisional:
        # Drawn first so that the content stays readable on top of it
        pdf.set_text_color(228, 228, 228)
        pdf.set_font("Helvetica", "B", 60)
        with pdf.rotation(45, x=pdf.w / 2, y=pdf.h / 2):
            pdf.text(pdf.w / 2 - 75, pdf.h / 2 + 10, "PROVISOIRE")
        pdf.set_text_color(0, 0, 0)

    # Header: Republic / IA / IEF on the left, school on the right
    pdf.set_font("Helvetica", "B", 10)
    top = pdf.get_y()
    pdf.multi_cell(w / 2, 5, _t("RÉPUBLIQUE DU SÉNÉGAL\nUn Peuple - Un But - Une Foi\n"
                                 f"IA : {school.get('academy') or '-'}\nIEF : {school.get('ief') or '-'}"))
    pdf.set_xy(pdf.l_margin + w / 2, top)
    pdf.multi_cell(w / 2, 5, _t(f"{school['name']}\n{school.get('address') or ''}\n"
                                 f"{('Tél. : ' + school['phone']) if school.get('phone') else ''}\n"
                                 f"{school.get('motto') or ''}"), align="R")
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(w, 9, _t(f"BULLETIN DE NOTES - {snapshot['term'].upper()}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(w, 6, _t(f"Année scolaire : {snapshot['school_year']}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Student block
    pdf.set_font("Helvetica", "", 10)
    pdf.set_fill_color(241, 245, 249)
    rows = [
        (f"Prénom(s) : {student['first_name']}", f"Nom : {student['last_name']}"),
        (f"Matricule : {student.get('student_number') or '-'}", f"Né(e) le : {student.get('birth_date') or '-'}"),
        (f"Classe : {student['class_name']}", f"Effectif : {report['class_size']}"),
    ]
    for left, right in rows:
        pdf.cell(w / 2, 6, _t(left), border=1, fill=True)
        pdf.cell(w / 2, 6, _t(right), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Marks table
    cols = [("DISCIPLINES", 50), ("COEF", 12), ("MOY. DEV.", 20), ("COMPO.", 18), ("MOYENNE", 20), ("POINTS", 20), ("APPRÉCIATION", w - 140)]
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(255, 255, 255)
    for title, width in cols:
        pdf.cell(width, 7, _t(title), border=1, align="C", fill=True)
    pdf.ln()
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 9)
    for line in report["subjects"]:
        values = [line["subject"].upper(), str(line["coefficient"]), _num(line.get("devoirs_average")),
                  _num(line.get("composition")), _num(line["average"]), _num(line["points"]),
                  (line.get("appreciation") or "")[:60]]
        for (_, width), value in zip(cols, values, strict=True):
            pdf.cell(width, 6.5, _t(value), border=1, align="L" if width in (50, w - 140) else "C")
        pdf.ln()
    if not report["subjects"]:
        pdf.cell(w, 7, _t("Aucune note pour cette période."), border=1, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(50 + 12 + 20 + 18 + 20, 7, _t("TOTAL"), border=1, align="R")
    pdf.cell(20, 7, _t(f"{report['total_points']:.2f}"), border=1, align="C")
    pdf.cell(w - 140, 7, _t(f"sur {report['total_coefficients'] * 20}"), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # Results and attendance
    att = snapshot["attendance"]
    results = [
        ("Moyenne générale", f"{_num(report['average'])} / 20"),
        ("Rang", f"{report['rank_label']} sur {report['ranked_students']}" if report.get("rank_label") else "Non classé"),
        ("Moyenne de la classe", f"{_num(report['class_average'])}  (min {_num(report['class_min'])} - max {_num(report['class_max'])})"),
        ("Mention", report.get("mention") or "-"),
        ("Absences", f"{att['absences']} (justifiées : {att['justified']}, non justifiées : {att['unjustified']}) - Retards : {att['lates']}"),
    ]
    pdf.set_font("Helvetica", "", 10)
    pdf.set_fill_color(241, 245, 249)  # light background (the table header left a dark fill colour)
    for label, value in results:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(55, 7, _t(label), border=1, fill=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(w - 55, 7, _t(value), border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(w, 9, _t(f"DÉCISION DU CONSEIL : {report.get('decision') or '-'}"), border=1, align="C",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    # Signatures
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(w / 2, 6, _t("Le Professeur Principal"), align="C")
    pdf.cell(w / 2, 6, _t("Le Chef d'Établissement"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(22)

    # Footer: archive reference + checksum (lets anyone check the document is the archived one)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.set_text_color(90, 90, 90)
    footer = reference or "Document provisoire - non archivé"
    pdf.multi_cell(w, 4, _t(f"{footer}\nEmpreinte des données : {checksum_of(snapshot)[:32]}"), align="C")


    return bytes(pdf.output())

