"""Step 2: build the survey for each respondent group.

`build_question_set` is the rule-based version; `design_question_set` lets Claude write the context
questions (see below), and `normalize_question_set` validates admin edits. Every set contains the scored
items the trigger relies on (a 1-5 rating per week + an overall 1-5 rating),
group-specific context questions, and one optional free-text comment.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel

from app.models import Course, RespondentGroup
from app.services.llm.prompt_guard import UNTRUSTED_DATA_RULE, clean_output, neutralize

LIKERT_LABELS = ["Very light", "Light", "Manageable", "Heavy", "Overwhelming"]
AGREE_LABELS = ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"]

# The two scored keys the trigger engine reads.
WEEK_GRID_KEY = "week_load"
OVERALL_KEY = "overall_load"
COMMENT_KEY = "comment"


def build_question_set(course: Course, group: RespondentGroup) -> list[dict[str, Any]]:
    weeks = [{"week": w["week"], "topic": w["topic"], "due": w.get("due", "")} for w in course.plan]
    is_student = group == RespondentGroup.STUDENT

    questions: list[dict[str, Any]] = [
        {
            "key": WEEK_GRID_KEY,
            "kind": "week_grid",
            "prompt": (
                "How heavy was (or will be) your workload in each week of this course?"
                if is_student
                else "How heavy is your teaching and grading workload in each week of this course?"
            ),
            "options": {"weeks": weeks, "scale": LIKERT_LABELS},
            "required": True,
        },
        {
            "key": OVERALL_KEY,
            "kind": "likert",
            "prompt": f"Overall, how heavy is the workload of {course.code} for you?",
            "options": {"scale": LIKERT_LABELS},
            "required": True,
        },
    ]

    if is_student:
        questions += [
            _number("independent_hours", "On average, how many hours per week do you spend on this course outside class?", 0, 60),
            _agree("deadline_clustering", "Deadlines from this course often fall in the same weeks as deadlines from my other courses."),
            _agree("difficulty", "The difficulty of the material matches the time available."),
            _agree("burnout", "The workload in this course leaves me exhausted."),
        ]
    else:
        questions += [
            _number("grading_hours", "On average, how many hours per week do you spend grading for this course?", 0, 60),
            _number("prep_hours", "On average, how many hours per week do you spend preparing teaching material?", 0, 60),
            _number("contact_hours", "How many contact hours (lectures, labs, consultations) do you teach per week?", 0, 40),
            _agree("grading_pileup", "Grading for several assessments piles up in the same weeks."),
        ]

    questions.append(
        {
            "key": COMMENT_KEY,
            "kind": "text",
            "prompt": "Anything else about the workload? Mention specific weeks or assessments if you can. (Optional, anonymous)",
            "options": {"maxLength": 1000},
            "required": False,
        }
    )
    return questions


def _number(key: str, prompt: str, lo: int, hi: int) -> dict[str, Any]:
    return {"key": key, "kind": "number", "prompt": prompt, "options": {"min": lo, "max": hi}, "required": True}


def _agree(key: str, prompt: str) -> dict[str, Any]:
    return {"key": key, "kind": "likert", "prompt": prompt, "options": {"scale": AGREE_LABELS}, "required": True}


def validate_answers(questions: list[dict[str, Any]], answers: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Return (clean answers, errors). Unknown keys are dropped."""
    clean: dict[str, Any] = {}
    errors: list[str] = []
    for q in questions:
        key, kind, value = q["key"], q["kind"], answers.get(q["key"])
        if value in (None, "", {}):
            if q["required"]:
                errors.append(f"'{q['prompt']}' is required.")
            continue
        if kind == "week_grid":
            weeks = {str(w["week"]) for w in q["options"]["weeks"]}
            if not isinstance(value, dict):
                errors.append("Week ratings must be an object of week -> 1..5.")
                continue
            grid = {}
            for wk, score in value.items():
                if str(wk) in weeks and isinstance(score, int | float) and 1 <= int(score) <= 5:
                    grid[str(wk)] = int(score)
            if q["required"] and len(grid) < len(weeks):
                errors.append("Rate every week (1-5).")
            clean[key] = grid
        elif kind == "likert":
            if not isinstance(value, int | float) or not 1 <= int(value) <= 5:
                errors.append(f"'{q['prompt']}' needs a rating from 1 to 5.")
            else:
                clean[key] = int(value)
        elif kind == "number":
            lo, hi = q["options"]["min"], q["options"]["max"]
            if not isinstance(value, int | float) or not lo <= float(value) <= hi:
                errors.append(f"'{q['prompt']}' must be a number between {lo} and {hi}.")
            else:
                clean[key] = float(value)
        elif kind == "text":
            clean[key] = str(value)[: q["options"].get("maxLength", 1000)]
    return clean, errors


# ---------------- Claude survey design + admin edits ----------------
CORE_KEYS = (WEEK_GRID_KEY, OVERALL_KEY, COMMENT_KEY)
EXTRA_KINDS = ("likert", "number", "text")
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
MAX_QUESTIONS = 15
MAX_PROMPT = 300


class QuestionSetError(ValueError):
    pass


class DesignedQuestion(BaseModel):
    key: str
    kind: Literal["likert", "number"]
    prompt: str
    min: int | None = None  # number questions only
    max: int | None = None


class DesignedQuestionSet(BaseModel):
    questions: list[DesignedQuestion]


DESIGN_SYSTEM = """You design short, anonymous workload survey questions for one university course.
The survey already contains, and you must NOT repeat: a 1-5 workload rating for every week, an overall 1-5
workload rating, and an optional free-text comment. Write 3 to 5 additional context questions for the
given respondent group that help explain WHY weeks feel heavy for THIS course (its assessments, labs,
projects, deadline clustering, preparation or grading time).

- kind "likert": a statement answered on a 5-point agree/disagree scale. Write it as a statement.
- kind "number": a question answered with a number of hours per week; give min (0) and a sensible max (<= 80).
- key: short snake_case identifier, unique.
- Never ask for names, IDs, contact details, demographics or anything that could identify a respondent.
- Plain, neutral language; one idea per question; at most 200 characters."""
DESIGN_SYSTEM += UNTRUSTED_DATA_RULE


def _course_outline(course: Course) -> str:
    lines = [f"{neutralize(course.code, max_len=20)} {neutralize(course.name, max_len=200)} ({course.credits} credits)"]
    for w in course.plan:
        due = neutralize(w.get("due") or "", max_len=300)
        lines.append(f"Week {w['week']}: {neutralize(w['topic'], max_len=300)}" + (f" | due: {due}" if due else ""))
    return "\n".join(lines)


def _core(course: Course, group: RespondentGroup) -> dict[str, dict[str, Any]]:
    rule_based = {q["key"]: q for q in build_question_set(course, group)}
    return {k: rule_based[k] for k in CORE_KEYS}


def design_question_set(course: Course, group: RespondentGroup, agent: Any | None) -> tuple[list[dict[str, Any]], str]:
    """(questions, source). Claude writes only the context questions; the scored items the trigger
    reads are always the fixed ones. Falls back to the rule-based set on any failure."""
    if agent is not None:
        from app.services.llm.claude_agent import LLMFailed

        try:
            answer = agent.structured(
                "survey_design", system=DESIGN_SYSTEM, output=DesignedQuestionSet, effort="low",
                prompt=f"Respondent group: {group.value}s\n\n<course>\n{_course_outline(course)}\n</course>",
            )
            extras = []
            for q in answer.questions[:6]:
                # Respondents see these questions: plain wording only, no links or injected text.
                prompt = clean_output(q.prompt, MAX_PROMPT)
                if not prompt or "[removed]" in prompt or "[link removed]" in prompt or "[email removed]" in prompt:
                    continue
                if q.kind == "number":
                    lo, hi = max(0, q.min or 0), min(80, q.max or 40)
                    extras.append(_number(q.key, prompt, lo, hi if hi > lo else lo + 40))
                else:
                    extras.append(_agree(q.key, prompt))
            core = _core(course, group)
            questions = normalize_question_set(course, group, [core[WEEK_GRID_KEY], core[OVERALL_KEY], *extras, core[COMMENT_KEY]])
            if len(questions) >= 5:  # at least 2 usable context questions
                return questions, "llm"
        except (LLMFailed, QuestionSetError):
            pass
    return build_question_set(course, group), "rule-based"


def normalize_question_set(course: Course, group: RespondentGroup, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate an edited (or designed) question set. The three core questions must stay, keep their kind
    and options (only their wording may change); extra questions may be likert, number or text."""
    if not isinstance(incoming, list) or len(incoming) > MAX_QUESTIONS:
        raise QuestionSetError(f"A survey has at most {MAX_QUESTIONS} questions.")
    core = _core(course, group)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for raw in incoming:
        key = str(raw.get("key", "")).strip()
        prompt = " ".join(str(raw.get("prompt", "")).split())
        if not prompt or len(prompt) > MAX_PROMPT:
            raise QuestionSetError(f"Question '{key or '?'}' needs wording of 1-{MAX_PROMPT} characters.")
        if key in seen:
            raise QuestionSetError(f"Duplicate question key '{key}'.")
        seen.add(key)
        if key in core:
            out.append(core[key] | {"prompt": prompt})
            continue
        if not KEY_PATTERN.match(key):
            raise QuestionSetError(f"Invalid question key '{key}' (use lower_snake_case).")
        kind = raw.get("kind")
        options = raw.get("options") or {}
        required = bool(raw.get("required", True))
        if kind == "likert":
            scale = options.get("scale")
            if not (isinstance(scale, list) and len(scale) == 5 and all(isinstance(s, str) and s.strip() for s in scale)):
                scale = AGREE_LABELS
            out.append({"key": key, "kind": "likert", "prompt": prompt, "options": {"scale": [s.strip()[:40] for s in scale]}, "required": required})
        elif kind == "number":
            try:
                lo, hi = int(options.get("min", 0)), int(options.get("max", 40))
            except (TypeError, ValueError) as e:
                raise QuestionSetError(f"Question '{key}' needs whole-number min and max.") from e
            if not 0 <= lo < hi <= 200:
                raise QuestionSetError(f"Question '{key}' needs 0 <= min < max <= 200.")
            out.append({"key": key, "kind": "number", "prompt": prompt, "options": {"min": lo, "max": hi}, "required": required})
        elif kind == "text":
            out.append({"key": key, "kind": "text", "prompt": prompt, "options": {"maxLength": 1000}, "required": False})
        else:
            raise QuestionSetError(f"Question '{key}' has an unsupported kind (use likert, number or text).")
    missing = [k for k in CORE_KEYS if k not in seen]
    if missing:
        raise QuestionSetError("These questions are required for the workload analysis and cannot be removed: " + ", ".join(missing) + ".")
    # Scored items first, comment last, so every survey reads the same way.
    by_key = {q["key"]: q for q in out}
    extras = [q for q in out if q["key"] not in core]
    return [by_key[WEEK_GRID_KEY], by_key[OVERALL_KEY], *extras, by_key[COMMENT_KEY]]
