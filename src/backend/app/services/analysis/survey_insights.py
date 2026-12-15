"""What both parts of the survey say, as aggregates the proposal steps can use (pure code, never an LLM).

- Part 1 (timetable and assessments): the average answer to every context question.
- Part 2 (difficulty): the share of respondents who rate each topic hard, and which topics count as hard.

Groups below the response minimum are left out entirely, and a question is left out when fewer people than
that minimum answered it, so nothing here can be traced to a few respondents.
"""

from typing import Any

from app.services.llm.prompt_guard import neutralize
from app.services.survey.question_set_builder import (
    COURSE_DIFFICULTY_KEY,
    OVERALL_KEY,
    PART_TIMETABLE,
    TOPIC_GRID_KEY,
)
from app.services.trigger.overload_trigger_engine import TriggerConfig, TriggerDecision


def survey_insights(decisions: list[TriggerDecision], answers_by_group: dict[str, list[dict[str, Any]]],
                    questions_by_group: dict[str, list[dict[str, Any]]], weeks: list[int],
                    config: TriggerConfig) -> dict[str, dict[str, Any]]:
    """{group: {courseDifficulty, topicShares, hardWeeks, answers[]}} for groups with enough responses."""
    out: dict[str, dict[str, Any]] = {}
    for d in decisions:
        if not d.aggregate.enough_responses:
            continue
        minimum = d.aggregate.required_responses
        answers = answers_by_group.get(d.group, [])
        grids = [a[TOPIC_GRID_KEY] for a in answers if a.get(TOPIC_GRID_KEY)]
        shares = {}
        if len(grids) >= minimum:
            shares = {w: sum(1 for g in grids if int(g.get(str(w), 0)) >= config.baseline) / len(grids) for w in weeks}
        out[d.group] = {
            "courseDifficulty": _mean(answers, COURSE_DIFFICULTY_KEY, minimum),
            "topicShares": {str(w): round(s, 3) for w, s in shares.items()},
            "hardWeeks": [w for w, s in shares.items() if s >= config.fraction],
            "answers": [
                {"key": q["key"], "part": q.get("part") or PART_TIMETABLE, "prompt": q["prompt"], "kind": q["kind"],
                 "mean": mean}
                for q in questions_by_group.get(d.group, [])
                if q["kind"] in ("likert", "number") and q["key"] not in (OVERALL_KEY, COURSE_DIFFICULTY_KEY)
                and (mean := _mean(answers, q["key"], minimum)) is not None
            ],
        }
    return out


def _mean(answers: list[dict[str, Any]], key: str, minimum: int) -> float | None:
    values = [float(a[key]) for a in answers if isinstance(a.get(key), int | float)]
    return round(sum(values) / len(values), 1) if values and len(values) >= minimum else None


def hard_topics(insights: dict[str, dict[str, Any]] | None) -> dict[int, tuple[float, str]]:
    """{week of the topic: (share who find it hard, group)}, taking the group with the highest share."""
    out: dict[int, tuple[float, str]] = {}
    for group, g in (insights or {}).items():
        for w in g["hardWeeks"]:
            share = g["topicShares"][str(w)]
            if share > out.get(w, (0.0, ""))[0]:
                out[w] = (share, group)
    return out


# For every system prompt that gets the <survey> block.
SURVEY_READING_RULE = """
Reading the <survey>: a mean answer is an average rating, never a number or share of people. Write "average agreement
3.6 out of 5", never "3.6/5 students said". A mean between 2.5 and 3.5 is neutral: it supports no claim.
Only the percentages are shares of respondents. Cite only figures that are in the data."""


def insights_for_prompt(insights: dict[str, dict[str, Any]] | None) -> str:
    """The <survey> block given to Claude. Aggregates only; question wording is neutralized like any saved text."""
    lines = ["<survey>"]
    for group, g in (insights or {}).items():
        if g["courseDifficulty"] is not None:
            lines.append(f"{group}s rate the course's difficulty {g['courseDifficulty']:g}/5 on average.")
        if g["topicShares"]:
            lines.append(f"Share of {group}s who find each week's original topic hard or very hard: "
                         + ", ".join(f"wk{w}: {round(s * 100)}%" for w, s in g["topicShares"].items()))
        for a in g["answers"]:
            unit = " (a number, usually hours)" if a["kind"] == "number" else " on a scale from 1 = strongly disagree to 5 = strongly agree"
            lines.append(f'{group}s, {a["part"]} question "{neutralize(a["prompt"], max_len=300)}": mean answer {a["mean"]:g}{unit}')
    if len(lines) == 1:
        lines.append("No group had enough responses.")
    lines.append("</survey>")
    return "\n".join(lines)
