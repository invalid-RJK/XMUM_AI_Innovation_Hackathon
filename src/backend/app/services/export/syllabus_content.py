"""Text of the exported syllabus, shared by the DOCX and PDF writers.

The proposed syllabus has no homework or due lines: each week shows its topic and the assessments held
in it, and a separate assessment schedule gives every assessment's date, scope and details.
"""

from typing import Any

from app.services.proposal.assessment_plan import KIND_LABELS


def class_line(document: dict[str, Any]) -> str:
    n, minutes = document.get("classesPerWeek"), document.get("classMinutes")
    if not n or not minutes:
        return ""
    return f"{n} class{'es' if n != 1 else ''} per week, {minutes} minutes each"


def week_lines(week: dict[str, Any], document: dict[str, Any]) -> list[str]:
    lines = [week["topic"]]
    for a in document.get("assessments", []):
        if a.get("week") == week["week"]:
            lines.append(f"{KIND_LABELS.get(a['kind'], 'Assessment')}: {a['name']} ({a['date']})")
    return lines


def assessment_rows(document: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """(date, lines) per assessment, in date order of the weeks (final exam last)."""
    items = sorted(document.get("assessments", []), key=lambda a: (a.get("week") is None, a.get("week") or 0))
    rows = []
    for a in items:
        kind = KIND_LABELS.get(a["kind"], "Assessment")
        title = a["name"] if a["kind"] == "final_exam" else f"{a['name']} ({kind}, week {a['week']})"
        lines = [title]
        if a.get("scope"):
            lines.append("Scope: " + "; ".join(a["scope"]))
        if a.get("topics"):
            label = {"final_project": "Proposed project topics", "midterm": "Exam topics",
                     "final_exam": "Exam topics"}.get(a["kind"], "Topics")
            lines.append(f"{label}:")
            lines += [f"{i}. {t}" for i, t in enumerate(a["topics"], 1)]
        if a.get("details"):
            lines.append(a["details"])
        rows.append((a["date"], lines))
    return rows
