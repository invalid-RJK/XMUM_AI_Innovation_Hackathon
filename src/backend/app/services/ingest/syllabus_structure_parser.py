"""Step 1b: turn extracted syllabus text into structured fields.

Rule-based stand-in for the LLM extractor (see services/llm/llm_provider.py).
It understands documents shaped like references/syllabus-document-template.png:
title, location, semester line, "Purpose", "Objectives", "Text", and a
"Schedule of Topics" table (date | topic / homework / due lines). Everything it
returns is shown to an admin for review before it is saved.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.ingest.document_text_extractor import ExtractedDocument

SECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "purpose": re.compile(r"^(purpose|course description|description|overview|about)\b", re.I),
    "objectives": re.compile(r"^(specific objectives|objectives|learning outcomes|outcomes)\b", re.I),
    "texts": re.compile(r"^(text|texts|textbooks?|required reading|reading list|references|books)\b", re.I),
    "assessments": re.compile(r"^assessment schedule\b", re.I),  # end of the weekly schedule in exported syllabi
    "schedule": re.compile(r"^(schedule|schedule of topics|weekly schedule|course schedule|topics|calendar)\b", re.I),
}
COURSE_CODE = re.compile(r"\b([A-Z]{2,4}\s?\d{3,4}[A-Z]?)\b")
CREDITS = re.compile(r"(\d+(?:\.\d+)?)\s*(?:credit|credits|cr\.?)\b", re.I)
LOCATION_HINT = re.compile(r"\b(block|room|hall|building|campus|lab|location)\b", re.I)
SEMESTER_HINT = re.compile(r"\b(semester|term|intake|session|fall|spring|autumn|summer|20\d\d)\b", re.I)
HOMEWORK_PREFIX = re.compile(r"^(homework|reading|exercise|practice|lab work)s?\b[\s:–-]*", re.I)
DUE_PREFIX = re.compile(r"^(due|deliverables?|assignments?|expectations?/assignments? due[^:]*|submit|assessment)s?\b[\s:–-]*", re.I)
ASSESSMENT_WORDS = re.compile(r"\b(quiz|exam|test|midterm|assignment|project|report|presentation|essay|lab \d|ps\d)\b", re.I)
WEEK_LINE = re.compile(
    r"^(week\s*\d{1,2}|\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}|\[date\])\b[\s:.–-]*(.*)$",
    re.I,
)
# A syllabus exported by this portal (services/export/syllabus_content.py): "Quiz: Quiz 1 (7 Oct 2026)" in the week
# rows, and a second table whose rows start with "Quiz 1 (Quiz, week 5)".
_KINDS = r"(?:Quiz|Midterm|Assignment|Final project|Other)"
EXPORTED_ITEM = re.compile(rf"^{_KINDS}: (.+) \((\d{{1,2}} [A-Z][a-z]{{2}} \d{{4}})\)$", re.M)
EXPORTED_PREFIX = re.compile(rf"^{_KINDS}: ")
EXPORTED_DETAIL = re.compile(rf"\({_KINDS}, week \d+\)", re.I)
FINAL_EXAM = re.compile(r"\bfinal\s+exam", re.I)
_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "once": 1, "twice": 2}
CLASSES_PER_WEEK = re.compile(
    r"\b(\d|one|two|three|four|five)\s+(?:[\w-]+\s+)?(?:classes|lectures|sessions|meetings|lessons)\s+(?:per|a|each|every|/)\s*week"
    r"|\b(once|twice)\s+(?:a|per|each)\s+week", re.I)
CLASS_MINUTES = re.compile(r"\b(\d{2,3})\s*(?:-\s*)?(?:minutes|minute|mins|min)\b", re.I)
CLASS_HOURS = re.compile(
    r"\b(\d(?:\.\d+)?)\s*(?:-\s*)?(?:h|hr|hrs|hour|hours)\s+(?:per|each|every|/)\s*(?:class|lecture|session|meeting|lesson)", re.I)


@dataclass
class ParsedSyllabus:
    code: str = ""
    name: str = ""
    location: str = ""
    semester_line: str = ""
    credits: int = 3
    purpose: str = ""
    objectives: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    plan: list[dict[str, Any]] = field(default_factory=list)
    final_exam_label: str = ""
    classes_per_week: int | None = None  # None: not stated in the document
    class_minutes: int | None = None
    warnings: list[str] = field(default_factory=list)


def estimate_week_hours(homework: str, due: str) -> float:
    """Rough student workload estimate (hours) when the document gives none."""
    items = [d for d in re.split(r"\s*\+\s*|\s*,\s*|\s*;\s*", due) if d.strip()] if due else []
    return 3 + (2 if homework else 0) + 3 * len(items)


def parse_syllabus(doc: ExtractedDocument, filename: str = "") -> ParsedSyllabus:
    result = ParsedSyllabus()
    lines = [_clean(p) for p in doc.paragraphs if _clean(p)]

    _parse_header(lines, filename, result)
    sections = _split_sections(lines)
    result.purpose = " ".join(sections.get("purpose", []))
    result.objectives = [_strip_bullet(x) for x in sections.get("objectives", []) if not _is_intro(x)]
    result.texts = [_strip_bullet(x) for x in sections.get("texts", []) if not _is_intro(x)]

    table = _pick_schedule_table(doc.tables)
    if table:
        _parse_schedule_table(table, result)
    if not result.plan:  # PDFs often have no detectable table: fall back to text lines
        result.final_exam_label = ""
        _parse_schedule_lines(sections.get("schedule", []), result)

    full = "\n".join(lines)
    if m := CREDITS.search(full):
        result.credits = max(1, round(float(m.group(1))))
    result.classes_per_week, result.class_minutes = parse_class_timing(full)

    if not result.code:
        result.warnings.append("No course code found. Enter it before saving.")
    if not result.plan:
        result.warnings.append("No week-by-week schedule found. Add the weeks manually.")
    if not result.purpose:
        result.warnings.append("No 'Purpose' section found.")
    if result.plan:
        result.warnings.append("Weekly workload hours were estimated from homework and due items. Review them.")
    return result


def assessment_dates(doc: ExtractedDocument) -> dict[str, str]:
    """{item name: date} from a syllabus exported by this portal; empty for other documents."""
    return {m.group(1): m.group(2) for m in EXPORTED_ITEM.finditer("\n".join(
        [*doc.paragraphs, *(cell for table in doc.tables for row in table for cell in row)]))}


def parse_class_timing(text: str) -> tuple[int | None, int | None]:
    """("2 lectures per week", "90 minutes each") -> (2, 90). None where the text says nothing usable."""
    classes = minutes = None
    if m := CLASSES_PER_WEEK.search(text):
        word = (m.group(1) or m.group(2)).lower()
        n = int(word) if word.isdigit() else _NUMBER_WORDS[word]
        classes = n if 1 <= n <= 7 else None
    if m := CLASS_HOURS.search(text):
        minutes = round(float(m.group(1)) * 60)
    elif m := CLASS_MINUTES.search(text):
        minutes = int(m.group(1))
    if minutes is not None and not 15 <= minutes <= 480:
        minutes = None
    return classes, minutes


# ---------------- helpers ----------------
def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().strip("[]").strip()


def _strip_bullet(text: str) -> str:
    return re.sub(r"^[\-•■▪\*\d\.\)\s]+", "", text).strip()


def _is_intro(text: str) -> bool:
    return bool(re.match(r"^(list here|list books|state for the students)", text, re.I))


def _section_of(line: str) -> str | None:
    for name, pattern in SECTION_PATTERNS.items():
        if pattern.match(line) and len(line) < 60:
            return name
    return None


def _parse_header(lines: list[str], filename: str, out: ParsedSyllabus) -> None:
    header: list[str] = []
    for line in lines:
        if _section_of(line):
            break
        header.append(line)
    for line in header + [filename]:
        if m := COURSE_CODE.search((line or "").replace("_", " ")):
            out.code = m.group(1).replace(" ", "")
            break
    for line in header:
        stripped = COURSE_CODE.sub("", line).strip(" -–:·|")
        if not out.name and stripped and not LOCATION_HINT.search(line) and not SEMESTER_HINT.search(line):
            out.name = stripped
        elif not out.location and LOCATION_HINT.search(line):
            out.location = line
        elif not out.semester_line and SEMESTER_HINT.search(line):
            out.semester_line = line
    if not out.name and header:
        out.name = header[0]


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines:
        if current == "assessments":
            break  # only details of items already listed in the weeks; its "Topics:" lines are not a new section
        name = _section_of(line)
        if name:
            current = name
            sections.setdefault(name, [])
            # "Purpose: text..." carries content inline; "Purpose of the Course" is just a heading.
            if ":" in line:
                rest = line.split(":", 1)[1].strip()
                if rest:
                    sections[name].append(rest)
        elif current:
            sections[current].append(line)
    return sections


def _pick_schedule_table(tables: list[list[list[str]]]) -> list[list[str]] | None:
    candidates = [t for t in tables if len(t) >= 3 and max(len(r) for r in t) >= 2
                  and not any(EXPORTED_DETAIL.search(cell) for r in t for cell in r)]
    return max(candidates, key=len) if candidates else None


def _split_cell(lines: list[str]) -> tuple[str, str, str]:
    topic, homework, due = "", "", ""
    exported: list[str] = []
    if any(EXPORTED_PREFIX.match(_clean(x)) for x in lines):  # these weeks hold a topic and items only: rejoin wrapped lines
        joined: list[str] = []
        for x in lines:
            if joined and not EXPORTED_PREFIX.match(_clean(x)):
                joined[-1] += f" {_clean(x)}"
            else:
                joined.append(_clean(x))
        lines = joined
    for raw in lines:
        line = _clean(raw)
        if not line:
            continue
        if m := EXPORTED_ITEM.match(line):
            exported.append(m.group(1))
            continue
        if HOMEWORK_PREFIX.match(line):
            homework = HOMEWORK_PREFIX.sub("", line) or line
        elif DUE_PREFIX.match(line):
            due = DUE_PREFIX.sub("", line) or line
        elif not topic:
            topic = line
        elif ASSESSMENT_WORDS.search(line) and not due:
            due = line
        elif not homework:
            homework = line
    return topic, homework, " + ".join(exported) or due


def _parse_schedule_table(table: list[list[str]], out: ParsedSyllabus) -> None:
    for row in table:
        cells = [c for c in row if c is not None]
        if len(cells) < 2:
            continue
        label, body = cells[0].strip(), "\n".join(cells[1:])
        if re.search(r"\b(topic|content)\b", body, re.I) and re.search(r"\b(week|date)\b", label, re.I):
            continue  # header row
        body_lines = body.splitlines()
        if FINAL_EXAM.search(body) and len(body_lines) <= 2:
            out.final_exam_label = label
            continue
        topic, homework, due = _split_cell(body_lines)
        if not topic:
            continue
        out.plan.append(_week(len(out.plan) + 1, label, topic, homework, due))


def _parse_schedule_lines(lines: list[str], out: ParsedSyllabus) -> None:
    current: list[str] | None = None
    label = ""
    blocks: list[tuple[str, list[str]]] = []
    for line in lines:
        if m := WEEK_LINE.match(line):
            current = [m.group(2)] if m.group(2) else []
            label = m.group(1)
            blocks.append((label, current))
        elif current is not None:
            current.append(line)
    for label, body in blocks:
        if FINAL_EXAM.search(" ".join(body)) and len(body) <= 1:
            out.final_exam_label = label
            continue
        topic, homework, due = _split_cell(body)
        if topic:
            out.plan.append(_week(len(out.plan) + 1, label, topic, homework, due))


def _week(n: int, label: str, topic: str, homework: str, due: str) -> dict[str, Any]:
    return {
        "week": n,
        "label": label,
        "topic": topic,
        "homework": homework,
        "due": due,
        "hours": estimate_week_hours(homework, due),
    }
