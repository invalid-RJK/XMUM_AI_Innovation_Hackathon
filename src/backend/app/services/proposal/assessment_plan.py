"""Step 6b: the assessment plan of a proposed syllabus.

Turns the deliverables of the (possibly rebalanced) week plan into a dated assessment schedule:
quizzes, midterms, assignments, the final project and the final exam, each with its date, the scope
of topics it covers and proposed topics: assignment tasks, project ideas, or what an exam focuses on. Class timing (classes per week,
minutes per class) is carried into the document as well.

Placement (which week) is decided by the proposer and its constraint validator, never here. This step
only adds dates and details. Claude writes the details when available; `rule_based_details` is the
fallback and is always computed first, so every item has details even if Claude skips it.
"""

import logging
import re
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field

from app.models import Course
from app.services.analysis.survey_insights import SURVEY_READING_RULE, insights_for_prompt
from app.services.llm.claude_agent import ClaudeAgent, LLMFailed
from app.services.llm.prompt_guard import UNTRUSTED_DATA_RULE, clean_output, neutralize
from app.services.proposal.schedule_constraint_validator import split_due
from app.services.proposal.schedule_proposer import fmt_date, intake_start
from app.services.proposal.topic_planner import hard_by_week

log = logging.getLogger("momosaai.assessments")

FINAL_EXAM_ID = "final-exam"
KINDS = ("quiz", "midterm", "assignment", "final_project", "final_exam", "other")
KIND_LABELS = {
    "quiz": "Quiz", "midterm": "Midterm", "assignment": "Assignment", "final_project": "Final project",
    "final_exam": "Final exam", "other": "Other",
}
# Weekday offsets (Mon = 0) of the class meetings for N classes per week.
CLASS_DAYS = {1: [0], 2: [0, 2], 3: [0, 2, 4], 4: [0, 1, 2, 3], 5: [0, 1, 2, 3, 4], 6: [0, 1, 2, 3, 4, 5], 7: list(range(7))}
SUBMISSION_DAY = 4  # Friday
# Assessments that carry proposed topics (quizzes are short: their scope is enough).
WITH_TOPICS = ("midterm", "assignment", "final_project", "final_exam")

_QUIZ = re.compile(r"\b(quiz|test)\b", re.I)
_MIDTERM = re.compile(r"\b(mid[\s-]?term|mid[\s-]?semester)\b", re.I)
_FINAL_PROJECT = re.compile(
    r"\b(final|capstone|term)\s+(project|essay|report|presentation|demo)\b|\bgroup\s+project\b|\bproject\s+(presentation|demo)\b", re.I)
_ASSIGNMENT = re.compile(
    r"\b(assignment|a\d+|lab|labs|report|essay|case study|reflection|presentation|problem set|ps\d+|ex(ercise)?s?\s*\d+|"
    r"set|spec|model|proposal|project|portfolio|worksheet|tutorial)\b", re.I)
_ADMIN = re.compile(r"\b(form|registration|sign[\s-]?up)\b", re.I)
_IN_CLASS = re.compile(r"\b(quiz|test|exam|demo|presentation)\b", re.I)
_NOT_TOPIC = re.compile(r"^(overview|introduction|intro|revision|review|course review)\b", re.I)


# ---------------- classification and dates ----------------
def classify(name: str, week: int | None = None, last_week: int | None = None) -> str:
    if _MIDTERM.search(name):
        return "midterm"
    if _QUIZ.search(name):
        return "quiz"
    if _FINAL_PROJECT.search(name):
        return "final_project"
    if re.search(r"\bproject\b", name, re.I) and week and last_week and week >= last_week - 1:
        return "final_project"
    if _ADMIN.search(name):
        return "other"
    if _ASSIGNMENT.search(name):
        return "assignment"
    return "other"


def default_class_minutes(credits: int, classes_per_week: int) -> int:
    """Contact time when the syllabus does not state it: one contact hour per credit per week,
    split over the classes and rounded to 15 minutes (3 credits, 2 classes -> 90 minutes)."""
    minutes = credits * 60 / max(1, classes_per_week)
    return int(max(30, min(240, round(minutes / 15) * 15)))


def week_start(intake: str, week: int) -> date:
    return intake_start(intake) + timedelta(weeks=week - 1)


def assessment_day(start: date, name: str, kind: str, classes_per_week: int) -> date:
    """Tests and presentations happen in the last class of the week; written work is due on Friday."""
    days = CLASS_DAYS.get(max(1, min(7, classes_per_week)), CLASS_DAYS[2])
    if kind in ("quiz", "midterm") or _IN_CLASS.search(name):
        return start + timedelta(days=days[-1])
    return start + timedelta(days=SUBMISSION_DAY)


def _fmt(d: date) -> str:
    return fmt_date(d)


# ---------------- building the plan ----------------
def build_assessments(original_plan: list[dict[str, Any]], intake: str, classes_per_week: int,
                      final_exam_date: str) -> list[dict[str, Any]]:
    """One entry per deliverable of the ORIGINAL plan (in order), plus the final exam."""
    last = len(original_plan)
    items: list[dict[str, Any]] = []
    for w in original_plan:
        for name in split_due(w.get("due", "")):
            kind = classify(name, w["week"], last)
            when = _fmt(assessment_day(week_start(intake, w["week"]), name, kind, classes_per_week))
            items.append({
                "id": f"a{len(items) + 1}", "name": name, "kind": kind, "week": w["week"], "originalWeek": w["week"],
                "date": when, "originalDate": when, "scope": [], "topics": [], "details": "", "changed": False,
            })
    if final_exam_date:
        items.append({
            "id": FINAL_EXAM_ID, "name": "Final Exam", "kind": "final_exam", "week": None, "originalWeek": None,
            "date": final_exam_date, "originalDate": final_exam_date, "scope": [], "topics": [], "details": "",
            "changed": False,
        })
    return items


def place_moved_items(assessments: list[dict[str, Any]], moves: list[dict[str, Any]], intake: str,
                      classes_per_week: int) -> None:
    """Follow the proposer's moves (item, fromWeek, toWeek) and re-date the moved items."""
    for m in moves:
        item = next((a for a in assessments if a["week"] == m["fromWeek"] and a["name"].lower() == m["item"].lower()), None)
        if item:
            move_assessment(item, m["toWeek"], intake, classes_per_week)


def move_assessment(item: dict[str, Any], to_week: int, intake: str, classes_per_week: int) -> None:
    item["week"] = to_week
    item["date"] = _fmt(assessment_day(week_start(intake, to_week), item["name"], item["kind"], classes_per_week))
    mark_changed(item)


def mark_changed(item: dict[str, Any]) -> None:
    item["changed"] = item["week"] != item["originalWeek"] or item["date"] != item["originalDate"]


def _scope_line(w: dict[str, Any]) -> str:
    return f"Week {w['week']}: {w['topic']}"


def _teaching_weeks(weeks: list[dict[str, Any]], first: int, last: int) -> list[dict[str, Any]]:
    return [w for w in weeks if first <= w["week"] <= last]


def _exam_topics(covered: list[dict[str, Any]], hard: dict[int, float]) -> list[str]:
    """Up to three topics an exam focuses on: those respondents find hardest, then the latest ones."""
    core = [w for w in covered if not _NOT_TOPIC.match(w["topic"])] or covered
    ranked = sorted(core, key=lambda w: (-hard.get(w["week"], 0.0), -w["week"]))
    # A topic taught over two weeks counts once.
    names = dict.fromkeys(re.sub(r" \(part \d\)", "", w["topic"]) for w in ranked)
    return [f"{name}: key concepts and applied problems" for name in list(names)[:3]]


def rule_based_details(assessments: list[dict[str, Any]], weeks: list[dict[str, Any]], course: Course,
                       hard: dict[int, float] | None = None) -> None:
    """Scope, topics and details from the course's own week topics; exams focus on the topics the survey
    shows as hard (`hard`). Used as is when Claude is off or fails."""
    n = len(weeks)
    tests_so_far: list[int] = []
    for a in sorted((x for x in assessments if x["week"]), key=lambda x: x["week"]):
        wk, kind, name = a["week"], a["kind"], a["name"]
        if kind in ("quiz", "midterm"):
            since = 1 if kind == "midterm" else (max(tests_so_far) + 1 if tests_so_far else 1)
            covered = _teaching_weeks(weeks, since, max(since, wk - 1)) or _teaching_weeks(weeks, wk, wk)
            a["scope"] = [_scope_line(w) for w in covered]
            fmt = ("A short in-class quiz" if kind == "quiz" else "A closed-book written test"
                   if re.search(r"\b(exam|test)\b", name, re.I) else "An in-class assessment")
            a["details"] = (f"{fmt} on weeks {covered[0]['week']}-{covered[-1]['week']}"
                            if len(covered) > 1 else f"{fmt} on week {covered[0]['week']}")
            a["details"] += f", held in the last class of week {wk}."
            if kind == "midterm":
                a["topics"] = _exam_topics(covered, hard or {})
            tests_so_far.append(wk)
        elif kind == "assignment":
            earlier = [x["week"] for x in assessments if x["kind"] == "assignment" and x["week"] and x["week"] < wk]
            since = max(earlier) + 1 if earlier else 1
            covered = _teaching_weeks(weeks, min(since, wk), wk)
            main = [w for w in covered if not _NOT_TOPIC.match(w["topic"])] or covered
            a["scope"] = [_scope_line(w) for w in covered]
            a["topics"] = [f"{w['topic']}: worked problems and a short written explanation" for w in main[-2:]]
            a["details"] = (f"Individual written work on {', '.join(w['topic'] for w in main[-2:])}. "
                            f"Submit by {a['date']} (end of week {wk}).")
        elif kind == "final_project":
            core = [w for w in weeks if not _NOT_TOPIC.match(w["topic"])] or weeks
            picks = [core[i] for i in sorted({round(i * (len(core) - 1) / 2) for i in range(3)})] if core else []
            a["scope"] = [f"Weeks 1-{wk}: the whole course"]
            a["topics"] = [f"A {course.name} project built around {w['topic']}" for w in picks]
            a["details"] = (f"Team project for {course.name}. Choose one of the proposed topics (or agree another with "
                            f"the lecturer), apply at least three course topics, and hand in the deliverable by {a['date']}.")
        else:
            a["details"] = f"Due {a['date']}."
    for a in assessments:
        if a["kind"] == "final_exam":
            mids = [x["week"] for x in assessments if x["kind"] == "midterm" and x["week"]]
            a["scope"] = [_scope_line(w) for w in weeks if not _NOT_TOPIC.match(w["topic"])] or [_scope_line(w) for w in weeks]
            a["topics"] = _exam_topics(weeks, hard or {})
            a["details"] = (f"Comprehensive written exam on weeks 1-{n}"
                            + (f", with emphasis on weeks {max(mids) + 1}-{n} (after the midterm)." if mids and max(mids) < n else ".")
                            + " Held in the exam period.")


# ---------------- Claude ----------------
SYSTEM = """You write the assessment details of a university course syllabus that a workload-balancing tool proposes.
The weeks and dates of every assessment are already fixed by the tool: do not change them.

For each assessment give:
- scope_weeks: the teaching weeks whose topics it covers. Quizzes and midterms are held in class during their week,
  so they cover topics up to the week before. A quiz covers the weeks since the previous quiz or
  midterm; a midterm the first half of the course up to its week; the final exam the whole course; an assignment
  the weeks it practises. Never include weeks after the assessment's own week (except for the final exam).
- topics: for assignments, 1-2 concrete tasks or questions specific to this course; for a final project,
  3 distinct proposed project topics that fit this course; for a midterm and the final exam, 2-4 topics the exam
  focuses on, taken from its scope; empty for quizzes and other items.
- details: 1-2 plain sentences for students: format, what is expected, and how it is handed in or held.

Use the <survey> averages: where respondents report little time or a hard topic, propose smaller, well-guided tasks,
and make exam topics match what is taught in the weeks listed.
Use the course's own topics and wording. Keep it specific to this course; no generic filler."""
SYSTEM += SURVEY_READING_RULE + UNTRUSTED_DATA_RULE


class AssessmentDetail(BaseModel):
    id: str
    scope_weeks: list[int] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    details: str = ""


class AssessmentDetails(BaseModel):
    items: list[AssessmentDetail] = Field(default_factory=list)


def _apply_claude(answer: AssessmentDetails, assessments: list[dict[str, Any]], weeks: list[dict[str, Any]]) -> int:
    """Code-side checks on Claude's answer. Returns how many items were accepted."""
    by_id = {a["id"]: a for a in assessments}
    by_week = {w["week"]: w for w in weeks}
    accepted = 0
    for d in answer.items:
        a = by_id.get(d.id)
        if not a:
            continue
        limit = len(weeks) if a["kind"] == "final_exam" or not a["week"] else a["week"]
        if a["kind"] in ("quiz", "midterm"):
            limit = max(1, limit - 1)  # that week's topic is not finished yet when the test is held
        scope = sorted({w for w in d.scope_weeks if 1 <= w <= limit})
        details = clean_output(d.details, 600)
        topics = [t for t in (clean_output(t, 200) for t in d.topics[:4 if a["kind"] in ("midterm", "final_exam") else 3]) if t]
        if a["kind"] not in WITH_TOPICS:
            topics = []
        if not details or (a["kind"] != "other" and not scope):
            continue
        a["scope"] = [_scope_line(by_week[w]) for w in scope]
        a["details"] = details
        if topics or a["kind"] not in WITH_TOPICS:
            a["topics"] = topics
        accepted += 1
    return accepted


def claude_details(agent: ClaudeAgent, assessments: list[dict[str, Any]], weeks: list[dict[str, Any]],
                   course: Course, reviewer_comments: list[dict[str, str]] | None = None,
                   insights: dict[str, Any] | None = None) -> None:
    """Raises LLMFailed when nothing usable came back; the rule-based details then stay in place."""
    listing = [{"id": a["id"], "name": neutralize(a["name"], max_len=120), "kind": a["kind"],
                "week": a["week"] or "exam period", "date": a["date"]} for a in assessments]
    parts = [
        f"Course {neutralize(course.code, max_len=20)} {neutralize(course.name, max_len=200)}.",
        f"Purpose: {neutralize(course.purpose, max_len=1000)}",
        "Objectives: " + "; ".join(neutralize(o, max_len=300) for o in course.objectives[:10]),
        "<weeks>", *(f"Week {w['week']}: {neutralize(w['topic'], max_len=300)}" for w in weeks), "</weeks>",
        "<assessments>", *(str(x) for x in listing), "</assessments>",
        insights_for_prompt(insights),
    ]
    for c in reviewer_comments or []:
        parts.append(f'<reviewer_comment role="{c["role"]}">{neutralize(c["comment"], max_len=1000)}</reviewer_comment>')
    parts.append("Write the details for every assessment now.")
    answer = agent.structured("assessments", system=SYSTEM, prompt="\n".join(parts), output=AssessmentDetails, effort="low")
    if _apply_claude(answer, assessments, weeks) == 0:
        raise LLMFailed("No usable assessment details.")


# ---------------- whole document ----------------
def add_assessment_plan(document: dict[str, Any], course: Course, moves: list[dict[str, Any]],
                        agent: ClaudeAgent | None = None,
                        reviewer_comments: list[dict[str, str]] | None = None,
                        insights: dict[str, Any] | None = None) -> str:
    """Add classes per week, class length and the dated assessment plan to a proposal document.
    Returns "llm" or "rule-based" (how the details were written)."""
    document["classesPerWeek"] = int(course.classes_per_week or 2)
    document["classMinutes"] = int(course.class_minutes or default_class_minutes(course.credits, document["classesPerWeek"]))
    for w in document["weeks"]:
        w.pop("homework", None)  # the proposed syllabus has no homework lines
    assessments = build_assessments(course.plan, document["intake"], document["classesPerWeek"], document.get("finalExam", ""))
    place_moved_items(assessments, moves, document["intake"], document["classesPerWeek"])
    rule_based_details(assessments, document["weeks"], course, hard_by_week(document["weeks"], insights))
    method = "rule-based"
    if agent is not None:
        try:
            claude_details(agent, assessments, document["weeks"], course, reviewer_comments, insights)
            method = "llm"
        except LLMFailed as e:
            log.warning("Assessment details from Claude failed (%s); rule-based used.", e)
    document["assessments"] = assessments
    document["assessmentMethod"] = method
    return method


def ensure_assessment_plan(document: dict[str, Any], course: Course) -> dict[str, Any]:
    """Proposals saved before the assessment plan existed: add it (rule-based), following the current weeks."""
    if "assessments" in document:
        return document
    doc = {**document, "weeks": [dict(w) for w in document.get("weeks", [])]}
    moves = []
    for orig, now in zip(course.plan, doc["weeks"]):
        for item in split_due(orig.get("due", "")):
            if item.lower() not in [x.lower() for x in split_due(now.get("due", ""))]:
                to = next((w["week"] for w in doc["weeks"] if item.lower() in [x.lower() for x in split_due(w.get("due", ""))]), None)
                if to:
                    moves.append({"item": item, "fromWeek": orig["week"], "toWeek": to})
    add_assessment_plan(doc, course, moves)
    return doc
