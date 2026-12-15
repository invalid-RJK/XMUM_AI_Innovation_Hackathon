"""Course assessments as a Word file: a paper for students (no answers), or the marking guide for staff."""

import io
from typing import Any

from docx import Document
from docx.shared import Pt, RGBColor

from app.services.export.syllabus_docx_writer import _heading, _run


def build_assessment_docx(course_code: str, course_name: str, items: list[dict[str, Any]], *, answers: bool, approved: bool) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(11)
    for n, item in enumerate(items):
        if n:
            doc.add_page_break()
        if not approved:
            _run(doc.add_paragraph(), "DRAFT: not yet approved by the head of department", bold=True, color=RGBColor(0xC2, 0x41, 0x0C))
        if answers:
            _run(doc.add_paragraph(), "MARKING GUIDE: contains answers, do not give to students", bold=True, color=RGBColor(0xC2, 0x41, 0x0C))
        _run(doc.add_paragraph(), f"{course_code} {course_name}", size=12)
        _run(doc.add_paragraph(), item["name"], size=18, bold=True)
        facts = [f"Week {item['week']}" if item["week"] else "Exam period", item["date"],
                 f"{item['minutes']} minutes" if item["minutes"] else "", f"{item['marks']} marks", f"{item['weight']:g}% of the grade"]
        doc.add_paragraph(" | ".join(f for f in facts if f))
        if item["instructions"]:
            _heading(doc, "Instructions")
            doc.add_paragraph(item["instructions"])
        # Projects and presentations: examiners ask these afterwards, so students must not get them in advance.
        oral = item["kind"] in ("final_project", "presentation")
        if answers or not oral:
            _heading(doc, "Questions asked afterwards" if oral else "Questions")
            for i, q in enumerate(item["questions"], 1):
                p = doc.add_paragraph(f"{i}. {q['question']}")
                if not oral:
                    _run(p, f"  [{q['marks']} marks]", bold=True)
                if answers:
                    a = doc.add_paragraph()
                    a.paragraph_format.left_indent = Pt(18)
                    _run(a, "Answer: ", bold=True)
                    a.add_run(q["answer"])
        _heading(doc, "Marking criteria")
        for c in item["criteria"]:
            p = doc.add_paragraph()
            _run(p, f"{c['name']} ({c['marks']} marks): ", bold=True)
            p.add_run(c["description"])
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
