"""Step 8 (PDF): render the syllabus in the template layout with fpdf2.

LibreOffice is not required. Core PDF fonts are Latin-1, so text is
transliterated (e.g. en dashes and arrows) before drawing.
"""

from typing import Any

from fpdf import FPDF

from app.services.export.syllabus_content import assessment_rows, class_line, week_lines

BLUE = (74, 111, 165)
HEADING = (79, 97, 145)
DATE_FILL = (239, 239, 239)
_REPLACEMENTS = {"–": "-", "—": "-", "→": "->", "·": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "■": "-"}


def _latin1(text: str) -> str:
    for k, v in _REPLACEMENTS.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


def build_pdf(document: dict[str, Any], *, approved: bool, status: str) -> bytes:
    pdf = FPDF(unit="pt", format="A4")
    pdf.set_auto_page_break(auto=True, margin=48)
    pdf.set_margins(48, 48, 48)
    pdf.add_page()
    width = pdf.w - 96

    if not approved:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(194, 65, 12)
        pdf.cell(width, 14, _latin1(f"DRAFT: proposal status {status}, not yet approved"), align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_draw_color(*BLUE)
    pdf.set_line_width(1.5)
    y = pdf.get_y() + 4
    pdf.line(48, y, 48 + width, y)
    pdf.set_y(y + 8)
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_text_color(*BLUE)
    pdf.multi_cell(width, 26, _latin1(document["courseName"]), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_line_width(2.5)
    y = pdf.get_y() + 6
    pdf.line(48, y, 48 + width, y)
    pdf.set_y(y + 16)

    pdf.set_font("Helvetica", "B", 13)
    for line in (document.get("location", ""), f"Intake {document['intake']}", class_line(document)):
        if line:
            pdf.cell(width, 20, _latin1(line), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)

    def heading(text: str) -> None:
        pdf.ln(6)
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(*HEADING)
        pdf.cell(width, 18, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    def body(text: str, indent: float = 0) -> None:
        pdf.set_font("Times", "", 11)
        pdf.set_text_color(20, 20, 20)
        pdf.set_x(48 + indent)
        pdf.multi_cell(width - indent, 14, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    heading("Purpose of the Course")
    body(document.get("purpose", ""))
    heading("Specific Objectives")
    for o in document.get("objectives", []):
        pdf.set_fill_color(*BLUE)
        pdf.rect(60, pdf.get_y() + 4, 5, 5, style="F")
        body(o, indent=28)
    heading("Text")
    for t in document.get("texts", []):
        body(t)
    heading("Schedule of Topics")
    pdf.ln(4)
    rows = [(w["date"], week_lines(w, document)) for w in document["weeks"]]
    if document.get("finalExam"):
        rows.append((document["finalExam"], ["Final Exam"]))
    _table(pdf, rows, width)
    if document.get("assessments"):
        heading("Assessment Schedule")
        pdf.ln(4)
        _table(pdf, assessment_rows(document), width)
    return bytes(pdf.output())


def _table(pdf: FPDF, rows: list[tuple[str, list[str]]], width: float) -> None:
    left_w = 110
    pdf.set_line_width(0.6)
    for label, lines in rows:
        text = _latin1("\n".join(lines))
        pdf.set_font("Times", "", 10.5)
        height = max(pdf.multi_cell(width - left_w - 12, 13, text, align="L", dry_run=True, output="HEIGHT"), 20) + 12
        if pdf.get_y() + height > pdf.h - 48:
            pdf.add_page()
        x, y = 48, pdf.get_y()
        pdf.set_fill_color(*DATE_FILL)
        pdf.rect(x, y, left_w, height, style="F")
        pdf.set_xy(x + 6, y + 6)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(20, 20, 20)
        pdf.cell(left_w - 12, 13, _latin1(label))
        pdf.set_xy(x + left_w + 6, y + 6)
        pdf.set_font("Times", "", 10.5)
        pdf.multi_cell(width - left_w - 12, 13, text, align="L")
        pdf.line(x, y + height, x + width, y + height)
        pdf.line(x + left_w, y, x + left_w, y + height)
        pdf.set_y(y + height)
