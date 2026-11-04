"""Payment receipt (reçu) as an A5 PDF, generated with fpdf2 like the report cards."""
import datetime
from typing import Optional

from fpdf import FPDF

import models_educsn as models
from services.report_cards import _t  # Latin-1 text helper shared with the bulletins


def _fcfa(amount) -> str:
    return f"{round(amount or 0):,}".replace(",", " ") + " FCFA"


def render_receipt(student: models.Student, tx: models.Payment, account: dict,
                   recorder: Optional[models.User]) -> bytes:
    school = student.school
    pdf = FPDF(orientation="L", unit="mm", format="A5")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    w = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(w / 2, 6, _t(school.name if school else ""))
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(w / 2, 6, _t(f"{school.address or ''}  {('Tél. ' + school.phone) if school and school.phone else ''}"),
             align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(w, 9, _t(f"REÇU DE PAIEMENT N° {tx.receipt_number}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(w, 5, _t(f"Scolarité {account['school_year']}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    rows = [
        ("Élève", f"{student.first_name} {student.last_name}  ({student.student_number or '-'})"),
        ("Classe", student.school_class.name if student.school_class else "-"),
        ("Montant reçu", _fcfa(tx.amount)),
        ("Mode de paiement", "Espèces" if tx.method == "Cash" else tx.method),
        ("Date", tx.date or "-"),
        ("Référence", tx.reference or "-"),
        # The balance is the situation when the receipt is printed, not when the money was received
        (f"Reste à payer au {datetime.date.today():%d/%m/%Y}", _fcfa(max(account["balance"], 0)) + ("  -  à jour" if account["up_to_date"] else
                                                                   f"  -  dont {_fcfa(account['overdue_amount'])} en retard")),
    ]
    if tx.note:
        rows.append(("Objet", tx.note))
    pdf.set_fill_color(241, 245, 249)
    for label, value in rows:
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(55, 7.5, _t(label), border=1, fill=True)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(w - 55, 7.5, _t(value), border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(w / 2, 5, _t(f"Encaissé par : {recorder.full_name if recorder else '-'}"))
    pdf.cell(w / 2, 5, _t("Cachet et signature"), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(pdf.h - 12)
    pdf.set_font("Helvetica", "I", 7)
    pdf.set_text_color(110, 110, 110)
    pdf.cell(w, 4, _t("Reçu généré par EducSN. Conservez-le : il fait foi du paiement."), align="C")
    return bytes(pdf.output())
