"""Draft the full assessments of a course from its (proposed) syllabus: for every quiz, assignment, midterm,
presentation, final project and final exam its questions with model answers, marking criteria and marks.

Code decides which assessments exist, their week, scope, weight and total marks, and makes every set of marks add
up. Claude writes the questions, answers and criteria, one request per assessment; `template_content` is the
fallback. An admin edits the draft and the head of department approves it.
"""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from typing import Any

from pydantic import BaseModel, Field

from app.models import Course
from app.services.llm.claude_agent import ClaudeAgent, LLMFailed
from app.services.llm.prompt_guard import UNTRUSTED_DATA_RULE, neutralize, plain_text
from app.services.proposal.assessment_plan import _MIDTERM, _NOT_TOPIC, classify
from app.services.proposal.schedule_constraint_validator import split_due

log = logging.getLogger("momosaai.assessments")

KIND_NAMES = {"quiz": "Quiz", "assignment": "Assignment", "midterm": "Midterm exam", "presentation": "Presentation",
              "final_project": "Final project", "final_exam": "Final exam"}
# kind: (share of the course grade, total marks, minutes, number of questions)
DEFAULTS: dict[str, tuple[int, int, int | None, int]] = {
    "quiz": (10, 20, 20, 4),
    "assignment": (25, 100, None, 3),
    "midterm": (20, 50, 90, 5),
    "presentation": (10, 50, 15, 3),
    "final_project": (20, 100, None, 3),
    "final_exam": (35, 100, 120, 8),
}
# The marks of these are earned question by question. Projects and presentations are marked by their criteria;
# their questions are what the examiners ask afterwards.
MARKED_BY_QUESTION = ("quiz", "assignment", "midterm", "final_exam")
PARALLEL_REQUESTS = 8
_PRESENTATION = re.compile(r"\b(presentation|demo|viva|pitch)\b", re.I)


# ---------------- which assessments, when, and what they are worth (code only) ----------------
def assessment_kind(name: str, week: int, last_week: int) -> str | None:
    """None for items that are handed in but not marked, e.g. a team formation form."""
    kind = classify(name, week, last_week)
    # "Midterm project demo" is a demo, not a written exam; "Midterm exam" and "Quiz on the demo" stay tests.
    if kind != "quiz" and _PRESENTATION.search(name) and not re.search(r"\b(exam|test)\b", name, re.I):
        return "presentation"
    return None if kind == "other" else kind


def share_out(total: int, parts: list[float]) -> list[int]:
    """Split `total` into whole numbers in proportion to `parts`, each at least 1 when there is enough."""
    if not parts:
        return []
    weights = [max(0.0, float(p)) for p in parts]
    if not sum(weights):
        weights = [1.0] * len(parts)
    exact = [total * w / sum(weights) for w in weights]
    out = [int(x) for x in exact]
    for i in sorted(range(len(parts)), key=lambda i: out[i] - exact[i])[: total - sum(out)]:
        out[i] += 1
    while 0 in out and max(out) > 1:
        out[out.index(max(out))] -= 1
        out[out.index(0)] += 1
    return out


def scope_of(kind: str, week: int | None, weeks: list[dict[str, Any]], items: list[dict[str, Any]]) -> list[str]:
    """Quizzes cover the weeks since the last test, assignments those since the last assignment, the rest
    everything taught so far."""
    until = week or len(weeks)
    since = 1
    related = {"quiz": ("quiz", "midterm"), "assignment": ("assignment",)}.get(kind, ())
    for other in items:
        midterm_demo = kind == "quiz" and _MIDTERM.search(other["name"])  # it closes the first half as an exam does
        if (other["kind"] in related or midterm_demo) and other["week"] and other["week"] < until:
            since = max(since, other["week"] if kind == "quiz" else other["week"] + 1)
    if kind in ("quiz", "midterm"):  # held in class: that week's topic is not covered yet
        until = max(since, until - 1)
    return [f"Week {w['week']}: {w['topic']}" for w in weeks if since <= w["week"] <= until]


def new_item(item_id: str, kind: str, name: str, week: int | None, date: str = "") -> dict[str, Any]:
    _, marks, minutes, _ = DEFAULTS[kind]
    return {"id": item_id, "name": name, "kind": kind, "week": week, "date": date, "weight": 0, "marks": marks,
            "minutes": minutes, "instructions": "", "scope": [], "questions": [], "criteria": [], "method": "template"}


def outline(plan: list[dict[str, Any]], dates: dict[str, str]) -> list[dict[str, Any]]:
    """The assessments of a syllabus, without questions yet. `dates` maps a lower-case item name to its date."""
    items: list[dict[str, Any]] = []
    for w in plan:
        for name in split_due(w.get("due", "")):
            if kind := assessment_kind(name, w["week"], len(plan)):
                items.append(new_item(f"a{len(items) + 1}", kind, name, w["week"], dates.get(name.lower(), "")))
    if not any(i["kind"] == "final_exam" for i in items):
        items.append(new_item(f"a{len(items) + 1}", "final_exam", "Final exam", None, dates.get("final exam", "")))
    per_kind = {k: sum(i["kind"] == k for i in items) for k in DEFAULTS}
    for item, weight in zip(items, share_out(100, [DEFAULTS[i["kind"]][0] / per_kind[i["kind"]] for i in items])):
        item["weight"] = weight
        item["scope"] = scope_of(item["kind"], item["week"], plan, items)
    return items


def problems(items: list[dict[str, Any]]) -> list[str]:
    """What is missing before the assessments can go to the head of department (empty = ready)."""
    out = []
    if not items:
        return ["There are no assessments."]
    for i in items:
        name = i["name"] or "Unnamed assessment"
        if not i["questions"] or any(not q["question"].strip() or not q["answer"].strip() for q in i["questions"]):
            out.append(f"{name}: every assessment needs questions, each with an answer.")
        elif i["kind"] in MARKED_BY_QUESTION and (got := sum(q["marks"] for q in i["questions"])) != i["marks"]:
            out.append(f"{name}: the question marks add up to {got}, not {i['marks']}.")
        if not i["criteria"] or any(not c["name"].strip() for c in i["criteria"]):
            out.append(f"{name}: add marking criteria.")
        elif (got := sum(c["marks"] for c in i["criteria"])) != i["marks"]:
            out.append(f"{name}: the criteria marks add up to {got}, not {i['marks']}.")
        if i["weight"] <= 0:
            out.append(f"{name}: set its share of the course grade.")
    if (total := round(sum(i["weight"] for i in items), 2)) != 100:
        out.append(f"The shares of the course grade add up to {total:g}%, not 100%.")
    return out


# ---------------- template content (no Claude) ----------------
_QUESTIONS = [
    ("Explain the main ideas of {t} in your own words and give one example.",
     "Defines {t} correctly, names its main ideas, and gives an example that fits and is explained."),
    ("Describe a situation where you would apply {t}. Why does it fit, and what are its limits?",
     "Describes a realistic situation, links it to the main ideas of {t}, and names at least one limit."),
    ("What is the most common mistake when working with {t}, and how can it be avoided?",
     "Names a real mistake, explains why it happens, and gives a correct way to avoid it."),
    ("How does {t} build on the topics taught before it in {c}?",
     "Links {t} to at least two earlier topics and explains what each contributes."),
]
_DEFENCE = [
    ("Why did you choose this approach, and which alternative did you reject?",
     "Names a real alternative and compares both using ideas from {t}."),
    ("Which part of your work relies most on {t}? Walk us through it.",
     "Points to a concrete part of the work and explains it correctly in terms of {t}."),
    ("What would you change if you had two more weeks?",
     "Names a real weakness of the work and a feasible improvement."),
]
_CRITERIA = {
    "test": [("Correctness", "Answers are right and complete.", 60), ("Reasoning", "Steps and explanations are shown.", 30),
             ("Clarity", "Answers are well organised and use the right terms.", 10)],
    "assignment": [("Correctness", "The tasks are solved correctly.", 50), ("Analysis", "Choices are explained and justified.", 30),
                   ("Presentation", "Clear structure, sources cited.", 20)],
    "final_project": [("Use of course topics", "Applies several course topics correctly.", 30),
                      ("Quality of the result", "The deliverable works and is complete.", 40),
                      ("Report", "Clear structure, decisions justified.", 20), ("Teamwork", "Work is shared and documented.", 10)],
    "presentation": [("Content", "Accurate, relevant and complete.", 40), ("Structure", "Clear storyline, within the time limit.", 20),
                     ("Delivery", "Clear speech and helpful slides.", 20), ("Answers to questions", "Questions are answered correctly.", 20)],
}
_INSTRUCTIONS = {
    "quiz": "Individual, closed book, in class. Answer every question.",
    "midterm": "Individual, closed book, in class. Answer every question and show your reasoning.",
    "final_exam": "Individual, closed book, in the exam period. Answer every question and show your reasoning.",
    "assignment": "Individual written work. Answer every task, explain your choices and cite your sources.",
    "final_project": "Team project. Hand in the deliverable and a short report; the team answers questions about its work.",
    "presentation": "Present your work with slides, then answer the examiners' questions.",
}


def template_content(item: dict[str, Any], course_name: str) -> None:
    """General questions on the item's own topics. Usable as a starting point; the page asks staff to adapt them."""
    topics = [s.split(": ", 1)[-1] for s in item["scope"]]
    topics = [t for t in topics if not _NOT_TOPIC.match(t)] or [course_name]  # no questions about "Overview" or "Revision"
    bank = _QUESTIONS if item["kind"] in MARKED_BY_QUESTION else _DEFENCE
    count = DEFAULTS[item["kind"]][3]
    questions = []
    for n in range(count):
        topic = topics[round(n * (len(topics) - 1) / max(1, count - 1))]
        # A different wording each time, also when one topic gets several questions.
        question, answer = bank[n % len(bank)]
        questions.append({"question": question.format(t=topic, c=course_name), "answer": answer.format(t=topic, c=course_name), "marks": 1})
    criteria = _CRITERIA.get(item["kind"], _CRITERIA["test"])
    item["instructions"] = _INSTRUCTIONS[item["kind"]]
    item["questions"] = questions
    item["criteria"] = [{"name": n, "description": d, "marks": m} for n, d, m in criteria]
    item["method"] = "template"
    _fit_marks(item)


_MARKS_NOTE = re.compile(r"\s*[(\[]\s*(\d+)\s*marks?\s*[)\]]", re.I)


def _clean_marks_notes(questions: list[dict[str, Any]], total: int) -> None:
    """The page and the papers print each question's marks, so the text must not repeat the total. When code has to
    rescale the marks, the notes for the parts would be wrong as well, so they go too."""
    rescaled = sum(q["marks"] for q in questions) != total
    for q in questions:
        def keep(m: re.Match[str], marks: int = q["marks"]) -> str:
            return "" if rescaled or int(m.group(1)) == marks else m.group(0)
        q["question"] = _MARKS_NOTE.sub(keep, q["question"]).strip()
        if rescaled:
            q["answer"] = _MARKS_NOTE.sub("", q["answer"]).strip()


def _fit_marks(item: dict[str, Any]) -> None:
    by_question = item["kind"] in MARKED_BY_QUESTION
    for q, marks in zip(item["questions"], share_out(item["marks"], [q["marks"] for q in item["questions"]])):
        q["marks"] = marks if by_question else 0
    for c, marks in zip(item["criteria"], share_out(item["marks"], [c["marks"] for c in item["criteria"]])):
        c["marks"] = marks


# ---------------- Claude ----------------
SYSTEM = """You write one assessment of a university course for the lecturers who will run it. The tool has already fixed
its type, week, topics in scope, total marks and duration.

Give:
- instructions: 1-3 sentences for students: format, what is allowed, how it is held or handed in.
- questions: the requested number of questions, each with a complete model answer a marker can use, and its marks.
  - quiz, midterm, final_exam, assignment: the question marks add up to the total marks. Mix recall, application and
    analysis; larger questions for exams and assignments. Do not write a question's total marks in its text. Marks
    given for its parts, in the question or the model answer, must add up to exactly that total. Work out every calculation and check it before answering.
  - final_project, presentation: the questions examiners ask the students about their work, with what a good answer
    contains; set marks to 0.
- criteria: 3-5 marking criteria, each with a short name, what earns full marks, and its marks. They add up to the total marks.

Ask only about the topics in scope. Every question must be self-contained: include any data, code or table it needs, and never
refer to a figure or file that is not there. Use the course's own terms and level. Do not repeat questions from <other_assessments>."""
SYSTEM += UNTRUSTED_DATA_RULE


class DraftedQuestion(BaseModel):
    question: str
    answer: str
    marks: int


class DraftedCriterion(BaseModel):
    name: str
    description: str
    marks: int


class DraftedAssessment(BaseModel):
    instructions: str
    questions: list[DraftedQuestion] = Field(default_factory=list)
    criteria: list[DraftedCriterion] = Field(default_factory=list)


def claude_content(agent: ClaudeAgent, item: dict[str, Any], course: Course, others: list[dict[str, Any]],
                   comments: list[str]) -> None:
    """Fill `item` from Claude's answer, or raise LLMFailed and leave it as it was."""
    parts = [
        "<course>", f"{neutralize(course.code, max_len=20)} {neutralize(course.name, max_len=200)}",
        f"Purpose: {neutralize(course.purpose, max_len=1000)}",
        "Objectives: " + "; ".join(neutralize(o, max_len=300) for o in course.objectives[:10]), "</course>",
        "<assessment>", f"Name: {neutralize(item['name'], max_len=200)}", f"Type: {item['kind']}",
        f"Total marks: {item['marks']}", f"Duration: {item['minutes']} minutes" if item["minutes"] else "Take-home work",
        f"Number of questions: {DEFAULTS[item['kind']][3]}", "Topics in scope:",
        *(neutralize(s, max_len=300) for s in item["scope"]), "</assessment>",
        "<other_assessments>",
        *(f"{neutralize(o['name'], max_len=200)} ({o['kind']}): {neutralize('; '.join(o['scope']), max_len=600)}" for o in others),
        "</other_assessments>",
        *(f'<reviewer_comment role="dept_head">{neutralize(c, max_len=1000)}</reviewer_comment>' for c in comments),
        "Write this assessment now.",
    ]
    answer = agent.structured("assessment_questions", system=SYSTEM, prompt="\n".join(parts), output=DraftedAssessment, effort="low")
    questions = [{"question": plain_text(q.question, 4000), "answer": plain_text(q.answer, 8000), "marks": q.marks}
                 for q in answer.questions[:20]]
    questions = [q for q in questions if q["question"] and q["answer"]]
    criteria = [{"name": plain_text(c.name, 200), "description": plain_text(c.description, 1000), "marks": c.marks}
                for c in answer.criteria[:8]]
    criteria = [c for c in criteria if c["name"]]
    if item["kind"] in MARKED_BY_QUESTION:
        _clean_marks_notes(questions, item["marks"])
    questions = [q for q in questions if q["question"] and q["answer"]]
    if len(questions) < 2 or len(criteria) < 2:
        raise LLMFailed("Too few usable questions or criteria.")
    item |= {"instructions": plain_text(answer.instructions, 2000), "questions": questions, "criteria": criteria, "method": "llm"}
    _fit_marks(item)


def write_contents(items: list[dict[str, Any]], all_items: list[dict[str, Any]], course: Course, agent: ClaudeAgent | None,
                   comments: list[str] | None = None) -> None:
    """Write questions, answers and criteria for `items`. Each starts from the template, so one failed request
    never costs the others their content. Requests run a few at a time inside the caller's `llm_session`."""
    for item in items:
        template_content(item, course.name)
    if agent is None:
        return

    def draft(item: dict[str, Any]) -> None:
        try:
            claude_content(agent, item, course, [o for o in all_items if o["id"] != item["id"]], comments or [])
        except LLMFailed as e:
            log.warning("Claude could not draft %s (%s); the template is used.", item["id"], e)

    # The longest papers first, so that the whole draft does not end up waiting for the final exam alone.
    ordered = sorted(items, key=lambda i: DEFAULTS[i["kind"]][3], reverse=True)
    with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
        # Each task gets its own copy of the context: the time budget and the audit list live there.
        for future in [pool.submit(copy_context().run, draft, item) for item in ordered]:
            future.result()
