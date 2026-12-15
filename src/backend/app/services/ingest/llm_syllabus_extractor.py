"""Step 1 with Claude: extracted document text -> structured syllabus.

The result has the same shape as the rule-based parser (`ParsedSyllabus`), is checked by code,
and is always shown to an admin for review before anything is saved. Any failure falls back to
the rule-based parser.
"""

import re

from pydantic import BaseModel, Field

from app.services.ingest.document_text_extractor import ExtractedDocument
from app.services.ingest.syllabus_structure_parser import FINAL_EXAM, ParsedSyllabus, estimate_week_hours, parse_syllabus
from app.services.llm.claude_agent import ClaudeAgent, LLMFailed
from app.services.llm.prompt_guard import UNTRUSTED_DATA_RULE, clean_output, neutralize, redact

# Long documents are not truncated silently: past this size the rule-based parser is used.
MAX_DOCUMENT_CHARS = 150_000
CODE = re.compile(r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")

SYSTEM = """You extract the structure of a university course syllabus for a workload-balancing tool.
Copy wording from the document; do not invent content. Leave a field empty when the document does not contain it.

Rules:
- code: the course code without spaces, e.g. "CSC201". name: the course title without the code.
- weeks: one entry per teaching week in order, numbered from 1. For each week give the topic, the
  homework/reading (if any) and the items due that week. Join several due items with " + "
  (e.g. "Assignment 2 + Lab 4"). Keep exams held in a teaching week (quizzes, midterms) as due items in that week.
- A row that only holds the final exam (no topic of its own and no homework, usually in the exam period after
  the last teaching week) is NOT a teaching week: leave it out of weeks and put its date or label in final_exam.
- A proposed syllabus may list items as "Quiz: Quiz 1 (7 Oct 2026)": the item is "Quiz 1", without the type and the
  date. Its separate assessment schedule repeats the same items; its rows are not weeks.
- hours: the estimated student workload for that week in hours, only if the document states it; otherwise null.
- classes_per_week / class_minutes: how many class meetings a week and how long each is in minutes, only if the
  document states it (e.g. "two 90-minute lectures a week" -> 2 and 90); otherwise null.
- final_exam: the final exam date (as written, e.g. "21 Dec 2026") or label if given.
- notes: short warnings for the reviewer about anything ambiguous (e.g. a week you could not place)."""
SYSTEM += UNTRUSTED_DATA_RULE


class ExtractedWeek(BaseModel):
    week: int
    topic: str
    homework: str = ""
    due: str = ""
    hours: float | None = None


class SyllabusExtraction(BaseModel):
    code: str
    name: str
    location: str = ""
    semester_line: str = ""
    credits: int | None = None
    classes_per_week: int | None = None
    class_minutes: int | None = None
    purpose: str = ""
    objectives: list[str] = Field(default_factory=list)
    texts: list[str] = Field(default_factory=list)
    weeks: list[ExtractedWeek] = Field(default_factory=list)
    final_exam: str = ""
    notes: list[str] = Field(default_factory=list)


def render_document(doc: ExtractedDocument) -> str:
    """Document text for the prompt. Every paragraph and cell is untrusted (indirect injection) and is
    neutralized; the rule-based parser still reads the original document."""
    parts = ["## Paragraphs", *(neutralize(p) for p in doc.paragraphs)]
    for i, table in enumerate(doc.tables, 1):
        parts.append(f"## Table {i}")
        parts += [" | ".join(neutralize(cell.replace("\n", " / ")) for cell in row) for row in table]
    return "\n".join(parts)


def _text(value: str, max_len: int = 2000) -> str:
    """Strings copied from Claude's answer into the saved course: injected phrasing is removed, the wording is
    otherwise kept. The prompt showed angle brackets as ‹ ›, so put them back."""
    text = " ".join(redact(value).replace("‹", "<").replace("›", ">").split())
    return text[:max_len]


def to_parsed(x: SyllabusExtraction) -> ParsedSyllabus:
    """Code-side checks on Claude's answer; raises LLMFailed if it is not usable."""
    weeks = sorted(x.weeks, key=lambda w: w.week)
    if not weeks or [w.week for w in weeks] != list(range(1, len(weeks) + 1)):
        raise LLMFailed("Weeks are missing or not numbered 1..N.")
    if any(not w.topic.strip() for w in weeks) or len(weeks) > 30:
        raise LLMFailed("Implausible week list.")
    out = ParsedSyllabus()
    final_exam = x.final_exam.strip()
    # The exam-period row is not a teaching week, even if the model listed it as one.
    last = weeks[-1]
    if len(weeks) > 1 and FINAL_EXAM.search(last.topic) and len(last.topic) <= 40 and not last.homework.strip() \
            and not last.due.strip():
        weeks = weeks[:-1]
        final_exam = final_exam or last.topic.strip()
    code = re.sub(r"\s+", "", x.code).upper()
    out.code = code if CODE.match(code) else ""
    out.name, out.location, out.semester_line = _text(x.name, 200), _text(x.location, 200), _text(x.semester_line, 200)
    out.credits = x.credits if x.credits and 1 <= x.credits <= 20 else 3
    out.classes_per_week = x.classes_per_week if x.classes_per_week and 1 <= x.classes_per_week <= 7 else None
    out.class_minutes = x.class_minutes if x.class_minutes and 15 <= x.class_minutes <= 480 else None
    out.purpose = _text(x.purpose)
    out.objectives = [_text(o, 500) for o in x.objectives if o.strip()][:20]
    out.texts = [_text(t, 500) for t in x.texts if t.strip()][:20]
    out.final_exam_label = _text(final_exam, 100)
    estimated = False
    for w in weeks:
        hours = w.hours if w.hours is not None and 0 <= w.hours <= 80 else None
        if hours is None:
            estimated = True
            hours = estimate_week_hours(w.homework, w.due)
        out.plan.append({"week": w.week, "label": f"Week {w.week}", "topic": _text(w.topic, 300),
                         "homework": _text(w.homework, 500), "due": _text(w.due, 300), "hours": float(hours)})
    out.warnings = [clean_output(n, 300) for n in x.notes if n.strip()][:5]
    if not out.code:
        out.warnings.append("No valid course code found. Enter it before saving.")
    if estimated:
        out.warnings.append("Some weekly workload hours were estimated from homework and due items. Review them.")
    return out


def extract_syllabus(doc: ExtractedDocument, filename: str, agent: ClaudeAgent | None) -> tuple[ParsedSyllabus, str]:
    """Returns (parsed syllabus, method) where method is "llm" or "rule-based"."""
    text = render_document(doc)
    if agent is not None and len(text) <= MAX_DOCUMENT_CHARS:
        try:
            answer = agent.structured(
                "ingest", system=SYSTEM, output=SyllabusExtraction, effort="medium",
                prompt=f"File name: {neutralize(filename, max_len=120)}\n\n<document>\n{text}\n</document>",
            )
            return to_parsed(answer), "llm"
        except LLMFailed:
            pass
    parsed = parse_syllabus(doc, filename)
    if agent is not None and len(text) > MAX_DOCUMENT_CHARS:
        parsed.warnings.append("The document is too long for the AI extractor; the rule-based parser was used.")
    return parsed, "rule-based"
