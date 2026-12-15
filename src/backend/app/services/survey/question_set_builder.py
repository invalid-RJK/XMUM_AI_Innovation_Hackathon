"""Step 2: build the two-part survey for each respondent group.

Part 1 ("timetable"): weekly workload, the timetable and managing time around the assessments.
Part 2 ("difficulty"): how hard the course itself is, topic by topic.

`build_question_set` is the rule-based version; `design_question_set` lets Claude write the context
questions of both parts (see below), and `normalize_question_set` validates admin edits. Every set has
the fixed items the code reads (the 1-5 workload rating per week and overall for the trigger; the 1-5
difficulty rating per topic and overall for the topic plan) and one optional free-text comment.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel

from app.models import Course, RespondentGroup
from app.services.llm.prompt_guard import UNTRUSTED_DATA_RULE, clean_output, neutralize

LIKERT_LABELS = ["Very light", "Light", "Manageable", "Heavy", "Overwhelming"]
AGREE_LABELS = ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"]

DIFFICULTY_LABELS = ["Very easy", "Easy", "Moderate", "Hard", "Very hard"]

PART_TIMETABLE = "timetable"
PART_DIFFICULTY = "difficulty"
PARTS = (PART_TIMETABLE, PART_DIFFICULTY)

# The two scored keys the trigger engine reads.
WEEK_GRID_KEY = "week_load"
OVERALL_KEY = "overall_load"
# The difficulty ratings the topic plan is based on.
TOPIC_GRID_KEY = "topic_difficulty"
COURSE_DIFFICULTY_KEY = "course_difficulty"
COMMENT_KEY = "comment"


def build_question_set(course: Course, group: RespondentGroup) -> list[dict[str, Any]]:
    is_student = group == RespondentGroup.STUDENT
    if is_student:
        timetable = [
            _number("independent_hours", "On average, how many hours per week do you spend on this course outside class?", 0, 60),
            _agree("timetable_fit", "The class timetable leaves me enough time to prepare for this course's assessments."),
            _agree("time_management", "I can plan my time well around this course's quizzes, assignments and exams."),
            _agree("deadline_clustering", "Deadlines from this course often fall in the same weeks as deadlines from my other courses."),
            _agree("burnout", "The workload in this course leaves me exhausted."),
        ]
        difficulty = [
            _agree("difficulty", "The difficulty of the material matches the time available.", PART_DIFFICULTY),
            _agree("prior_knowledge", "My earlier courses prepared me well for this one.", PART_DIFFICULTY),
            _agree("assessment_difficulty", "The assessments are harder than what is taught in class.", PART_DIFFICULTY),
        ]
    else:
        timetable = [
            _number("grading_hours", "On average, how many hours per week do you spend grading for this course?", 0, 60),
            _number("prep_hours", "On average, how many hours per week do you spend preparing teaching material?", 0, 60),
            _number("contact_hours", "How many contact hours (lectures, labs, consultations) do you teach per week?", 0, 40),
            _agree("timetable_fit", "The class timetable gives students enough time to prepare for the assessments."),
            _agree("grading_pileup", "Grading for several assessments piles up in the same weeks."),
        ]
        difficulty = [
            _agree("difficulty", "The teaching time is enough for the difficulty of the material.", PART_DIFFICULTY),
            _agree("prior_knowledge", "Students arrive with the knowledge this course builds on.", PART_DIFFICULTY),
        ]
    return _arrange(_core(course, group), timetable + difficulty)


def _core(course: Course, group: RespondentGroup) -> dict[str, dict[str, Any]]:
    """The fixed questions. Their wording may be edited, never their kind, part or options."""
    is_student = group == RespondentGroup.STUDENT
    questions = [
        {
            "key": WEEK_GRID_KEY, "part": PART_TIMETABLE, "kind": "week_grid",
            "prompt": (
                "How heavy was (or will be) your workload in each week of this course?"
                if is_student
                else "How heavy is your teaching and grading workload in each week of this course?"
            ),
            "options": {
                "weeks": [{"week": w["week"], "topic": w["topic"], "due": w.get("due", "")} for w in course.plan],
                "scale": LIKERT_LABELS,
            },
            "required": True,
        },
        {
            "key": OVERALL_KEY, "part": PART_TIMETABLE, "kind": "likert",
            "prompt": f"Overall, how heavy is the workload of {course.code} for you?",
            "options": {"scale": LIKERT_LABELS}, "required": True,
        },
        {
            "key": TOPIC_GRID_KEY, "part": PART_DIFFICULTY, "kind": "week_grid",
            "prompt": (
                "How hard is each topic of this course for you?"
                if is_student
                else "How hard is each topic of this course for your students?"
            ),
            "options": {
                "weeks": [{"week": w["week"], "topic": w["topic"], "due": ""} for w in course.plan],
                "scale": DIFFICULTY_LABELS,
            },
            "required": True,
        },
        {
            "key": COURSE_DIFFICULTY_KEY, "part": PART_DIFFICULTY, "kind": "likert",
            "prompt": f"Overall, how hard is {course.code} itself, apart from its workload?",
            "options": {"scale": DIFFICULTY_LABELS}, "required": True,
        },
        {
            "key": COMMENT_KEY, "part": PART_DIFFICULTY, "kind": "text",
            "prompt": "Anything else about the workload or the difficulty? Mention specific weeks, topics or assessments if you can. (Optional, anonymous)",
            "options": {"maxLength": 1000}, "required": False,
        },
    ]
    return {q["key"]: q for q in questions}


def _arrange(core: dict[str, dict[str, Any]], extras: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Part 1 then part 2, each starting with its scored items; the comment always closes the survey."""
    def part(name: str) -> list[dict[str, Any]]:
        return [q for q in extras if q["part"] == name]

    return [core[WEEK_GRID_KEY], core[OVERALL_KEY], *part(PART_TIMETABLE),
            core[TOPIC_GRID_KEY], core[COURSE_DIFFICULTY_KEY], *part(PART_DIFFICULTY), core[COMMENT_KEY]]


def _number(key: str, prompt: str, lo: int, hi: int, part: str = PART_TIMETABLE) -> dict[str, Any]:
    return {"key": key, "part": part, "kind": "number", "prompt": prompt, "options": {"min": lo, "max": hi}, "required": True}


def _agree(key: str, prompt: str, part: str = PART_TIMETABLE) -> dict[str, Any]:
    return {"key": key, "part": part, "kind": "likert", "prompt": prompt, "options": {"scale": AGREE_LABELS}, "required": True}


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
CORE_KEYS = (WEEK_GRID_KEY, OVERALL_KEY, TOPIC_GRID_KEY, COURSE_DIFFICULTY_KEY, COMMENT_KEY)
# Question sets written before the survey had two parts lack these; they are added instead of refused.
RESTORED_KEYS = (TOPIC_GRID_KEY, COURSE_DIFFICULTY_KEY)
EXTRA_KINDS = ("likert", "number", "text")
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
MAX_QUESTIONS = 18
MAX_PROMPT = 300


class QuestionSetError(ValueError):
    pass


class DesignedQuestion(BaseModel):
    key: str
    part: Literal["timetable", "difficulty"]
    kind: Literal["likert", "number"]
    prompt: str
    min: int | None = None  # number questions only
    max: int | None = None


class DesignedQuestionSet(BaseModel):
    questions: list[DesignedQuestion]


DESIGN_SYSTEM = """You design a short, anonymous two-part survey about one university course. Its answers are used to
propose a better semester timetable and a better topic plan for the course.

Part "timetable": the class timetable, and managing time around this course's assessments (quizzes, assignments,
  midterm, final exam or project): preparation time, deadline clustering, study or grading hours.
Part "difficulty": how hard the course itself is: its topics, pace, required prior knowledge, and how demanding
  its assessments are compared with what is taught.

The survey already contains, and you must NOT repeat: a 1-5 workload rating for every week, an overall 1-5
workload rating, a 1-5 difficulty rating for every topic, an overall 1-5 difficulty rating, and an optional
free-text comment. For the given respondent group write 2 to 4 additional questions for EACH part that help
explain WHY weeks feel heavy or topics feel hard in THIS course. Name its real assessments and topics.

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


def design_question_set(course: Course, group: RespondentGroup, agent: Any | None) -> tuple[list[dict[str, Any]], str]:
    """(questions, source). Claude writes only the context questions of each part; the scored items the
    code reads are always the fixed ones. A part Claude leaves empty gets its rule-based questions.
    Falls back to the rule-based set on any failure."""
    if agent is not None:
        from app.services.llm.claude_agent import LLMFailed

        try:
            answer = agent.structured(
                "survey_design", system=DESIGN_SYSTEM, output=DesignedQuestionSet, effort="low",
                prompt=f"Respondent group: {group.value}s\n\n<course>\n{_course_outline(course)}\n</course>",
            )
            extras = []
            for q in answer.questions[:8]:
                # Respondents see these questions: plain wording only, no links or injected text.
                prompt = clean_output(q.prompt, MAX_PROMPT)
                if not prompt or "[removed]" in prompt or "[link removed]" in prompt or "[email removed]" in prompt:
                    continue
                if q.kind == "number":
                    lo, hi = max(0, q.min or 0), min(80, q.max or 40)
                    extras.append(_number(q.key, prompt, lo, hi if hi > lo else lo + 40, q.part))
                else:
                    extras.append(_agree(q.key, prompt, q.part))
            if len(extras) >= 2:
                used = {q["key"] for q in extras}
                for part in PARTS:
                    if not any(q["part"] == part for q in extras):
                        extras += [q for q in build_question_set(course, group)
                                   if q["part"] == part and q["key"] not in CORE_KEYS and q["key"] not in used]
                core = list(_core(course, group).values())
                return normalize_question_set(course, group, [*core, *extras]), "llm"
        except (LLMFailed, QuestionSetError):
            pass
    return build_question_set(course, group), "rule-based"


def normalize_question_set(course: Course, group: RespondentGroup, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate an edited (or designed) question set. The core questions must stay, keep their
    part, kind and options (only their wording may change); extra questions may be likert, number or text."""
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
        part = raw.get("part") or PART_TIMETABLE
        if part not in PARTS:
            raise QuestionSetError(f"Question '{key}' has an unknown survey part (use {' or '.join(PARTS)}).")
        if kind == "likert":
            scale = options.get("scale")
            if not (isinstance(scale, list) and len(scale) == 5 and all(isinstance(s, str) and s.strip() for s in scale)):
                scale = AGREE_LABELS
            out.append({"key": key, "part": part, "kind": "likert", "prompt": prompt, "options": {"scale": [s.strip()[:40] for s in scale]}, "required": required})
        elif kind == "number":
            try:
                lo, hi = int(options.get("min", 0)), int(options.get("max", 40))
            except (TypeError, ValueError) as e:
                raise QuestionSetError(f"Question '{key}' needs whole-number min and max.") from e
            if not 0 <= lo < hi <= 200:
                raise QuestionSetError(f"Question '{key}' needs 0 <= min < max <= 200.")
            out.append({"key": key, "part": part, "kind": "number", "prompt": prompt, "options": {"min": lo, "max": hi}, "required": required})
        elif kind == "text":
            out.append({"key": key, "part": part, "kind": "text", "prompt": prompt, "options": {"maxLength": 1000}, "required": False})
        else:
            raise QuestionSetError(f"Question '{key}' has an unsupported kind (use likert, number or text).")
    missing = [k for k in CORE_KEYS if k not in seen and k not in RESTORED_KEYS]
    if missing:
        raise QuestionSetError("These questions are required for the analysis and cannot be removed: " + ", ".join(missing) + ".")
    by_key = core | {q["key"]: q for q in out if q["key"] in core}
    return _arrange(by_key, [q for q in out if q["key"] not in core])
