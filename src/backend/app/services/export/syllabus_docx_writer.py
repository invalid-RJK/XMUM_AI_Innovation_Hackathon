"""Step 8 (DOCX): produce the syllabus in its ORIGINAL format.

- If the course was ingested from a .docx, the original file is edited in place:
  schedule rows are rewritten in the cell's own paragraph style (topic plus the
  assessments held that week; homework and due lines are dropped), and the class
  timing and assessment schedule are added at the end. Headers and layout are kept.
- Otherwise a document in the layout of references/syllabus-document-template.png
  is generated.
Non-approved proposals get a visible "DRAFT" banner.
"""

import io
import re
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.table import Table

from app.models import Course
from app.services.export.syllabus_content import assessment_rows, class_line, week_lines
from app.services.storage.file_storage import get_storage

BLUE = RGBColor(0x4A, 0x6F, 0xA5)
HEADING = RGBColor(0x4F, 0x61, 0x91)
FINAL_EXAM = re.compile(r"\bfinal\s+exam", re.I)


def build_docx(document: dict[str, Any], course: Course, *, approved: bool, status: str) -> bytes:
    original = get_storage().get(course.source_key) if course.source_kind == "docx" and course.source_key else None
    if original:
        doc = _edit_original(original, document, course)
    else:
        doc = _render_template(document)
    if not approved:
        _insert_draft_banner(doc, status)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ---------------- in-place edit of the original ----------------
def _edit_original(original: bytes, document: dict[str, Any], course: Course):
    doc = Document(io.BytesIO(original))
    if not doc.tables:
        return _render_template(document)
    table = max(doc.tables, key=lambda t: len(t.rows))
    for row, week in zip(_week_rows(table), document["weeks"]):
        lines = week_lines(week, document)
        if [p.text.strip() for p in row.cells[-1].paragraphs if p.text.strip()] != lines:
            _rewrite_cell(row.cells[-1], lines)
    _append_assessment_section(doc, document)
    return doc


def _week_rows(table: Table) -> list:
    rows = []
    for row in table.rows:
        cells = row.cells
        if len(cells) < 2:
            continue
        label, body = cells[0].text.strip(), cells[-1].text.strip()
        if re.search(r"\b(topic|content)\b", body, re.I) and re.search(r"\b(week|date)\b", label, re.I):
            continue
        if not body or (FINAL_EXAM.search(body) and len(body.splitlines()) <= 2):
            continue
        rows.append(row)
    return rows


def _rewrite_cell(cell, lines: list[str]) -> None:
    paragraphs = cell.paragraphs
    template = paragraphs[0]
    for i, line in enumerate(lines):
        if i < len(paragraphs):
            _set_paragraph_text(paragraphs[i], line)
        else:
            p = cell.add_paragraph(style=template.style)
            p.add_run(line)
    for extra in paragraphs[len(lines):]:
        extra._element.getparent().remove(extra._element)


def _set_paragraph_text(paragraph, text: str) -> None:
    runs = paragraph.runs
    if not runs:
        paragraph.add_run(text)
        return
    runs[0].text = text
    for run in runs[1:]:
        run._element.getparent().remove(run._element)


# ---------------- template rendering ----------------
def _render_template(document: dict[str, Any]):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run(title, document["courseName"], size=20, color=BLUE, bold=True, font="Verdana")
    _border(title, "top", 12)
    _border(title, "bottom", 18)

    for line in (document.get("location", ""), f"Intake {document['intake']}", class_line(document)):
        if not line:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, line, size=14, color=BLUE, bold=True, font="Verdana")

    _heading(doc, "Purpose of the Course")
    doc.add_paragraph(document.get("purpose", ""))
    _heading(doc, "Specific Objectives")
    for o in document.get("objectives", []):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(36)
        _run(p, "■  ", color=BLUE, size=9)
        p.add_run(o)
    _heading(doc, "Text")
    for t in document.get("texts", []):
        doc.add_paragraph(t)
    _heading(doc, "Schedule of Topics")

    rows = [(w["date"], week_lines(w, document)) for w in document["weeks"]]
    if document.get("finalExam"):
        rows.append((document["finalExam"], ["Final Exam"]))
    _schedule_table(doc, rows)
    if document.get("assessments"):
        _heading(doc, "Assessment Schedule")
        _schedule_table(doc, assessment_rows(document))
    return doc


def _append_assessment_section(doc, document: dict[str, Any]) -> None:
    """Class timing and the assessment schedule, at the end of an uploaded original."""
    if line := class_line(document):
        _heading(doc, "Classes")
        doc.add_paragraph(line)
    _heading(doc, "Assessment Schedule")
    _schedule_table(doc, assessment_rows(document))


def _schedule_table(doc, rows: list[tuple[str, list[str]]]) -> None:
    if not rows:
        doc.add_paragraph("No assessments.")
        return
    table = doc.add_table(rows=len(rows), cols=2)
    for (label, lines), row in zip(rows, table.rows):
        left, right = row.cells
        left.width, right.width = Pt(110), Pt(360)
        _shade(left, "EFEFEF")
        left.paragraphs[0].text = ""
        _run(left.paragraphs[0], label, bold=True, font="Verdana", size=10)
        right.paragraphs[0].text = lines[0]
        for line in lines[1:]:
            right.add_paragraph(line)
        for cell in (left, right):
            _cell_border(cell, "bottom")
        _cell_border(left, "right")


def _run(paragraph, text: str, *, size: float | None = None, color: RGBColor | None = None, bold: bool = False, font: str | None = None):
    run = paragraph.add_run(text)
    run.bold = bold
    if size:
        run.font.size = Pt(size)
    if color:
        run.font.color.rgb = color
    if font:
        run.font.name = font
    return run


def _heading(doc, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    _run(p, text, size=13, color=HEADING, bold=True, font="Verdana")


def _border(paragraph, side: str, size: int) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = p_pr.find(qn("w:pBdr"))
    if borders is None:
        borders = OxmlElement("w:pBdr")
        p_pr.append(borders)
    el = OxmlElement(f"w:{side}")
    for k, v in {"w:val": "single", "w:sz": str(size), "w:space": "4", "w:color": "4A6FA5"}.items():
        el.set(qn(k), v)
    borders.append(el)


def _shade(cell, fill: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def _cell_border(cell, side: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    el = OxmlElement(f"w:{side}")
    for k, v in {"w:val": "single", "w:sz": "4", "w:color": "4A6FA5"}.items():
        el.set(qn(k), v)
    borders.append(el)


def _insert_draft_banner(doc, status: str) -> None:
    body = doc.element.body
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _run(p, f"DRAFT: proposal status {status}, not yet approved", bold=True, color=RGBColor(0xC2, 0x41, 0x0C), size=10)
    body.remove(p._p)
    body.insert(0, p._p)
