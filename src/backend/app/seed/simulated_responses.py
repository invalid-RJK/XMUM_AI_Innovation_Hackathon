"""Generate realistic anonymous responses for demos and tests.

Week ratings follow each week's number of deliverables to grade and its hours, plus noise. Clearly demo-only: used by the
seed and by the admin-only "simulate responses" endpoint.
"""

import random
from typing import Any

from app.models import Course
from app.services.proposal.schedule_constraint_validator import split_due
from app.services.survey.question_set_builder import (
    COMMENT_KEY,
    COURSE_DIFFICULTY_KEY,
    OVERALL_KEY,
    TOPIC_GRID_KEY,
    WEEK_GRID_KEY,
)

_COMMENTS = [
    "Grading {due} in week {w} overlaps with other marking; feedback gets rushed.",
    "Marking load peaks in week {w}; hard to give quality feedback in time.",
    "Several deadlines clash in week {w}, so grading piles up.",
    "Prep time is fine, but week {w} grading is overwhelming.",
]


def simulate_answers(course: Course, count: int, rng: random.Random | None = None,
                     questions: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """`questions`: the inquiry's own question set, so drafted and edited questions get answers too."""
    rng = rng or random.Random()
    plan = course.plan
    heavy_weeks = sorted(plan, key=lambda w: -float(w["hours"]))[:4]
    out = []
    for _ in range(count):
        grid = {}
        for w in plan:
            base = 1.4 + 1.1 * len(split_due(w.get("due", ""))) + (float(w["hours"]) - 7) / 5
            grid[str(w["week"])] = max(1, min(5, round(base + rng.gauss(0, 0.75))))
        # How hard a topic is has little to do with its deadlines: a stable made-up level per topic.
        difficulty = {str(w["week"]): max(1, min(5, round(1.6 + sum(map(ord, w["topic"])) % 5 * 0.5 + rng.gauss(0, 0.7))))
                      for w in plan}
        top = sorted(grid.values(), reverse=True)[:3]
        answer: dict[str, Any] = {
            WEEK_GRID_KEY: grid,
            OVERALL_KEY: max(1, min(5, round(sum(top) / 3 - 0.4 + rng.gauss(0, 0.6)))),
            TOPIC_GRID_KEY: difficulty,
            COURSE_DIFFICULTY_KEY: max(1, min(5, round(sum(difficulty.values()) / len(difficulty) + rng.gauss(0.4, 0.6)))),
        }
        answer |= {
            "grading_hours": round(max(0, rng.gauss(6, 2)), 1),
            "prep_hours": round(max(0, rng.gauss(5, 2)), 1),
            "contact_hours": round(max(1, rng.gauss(6, 1.5)), 1),
            "grading_pileup": rng.randint(2, 5),
            "timetable_fit": rng.randint(1, 4),
            "difficulty": rng.randint(1, 5),
            "prior_knowledge": rng.randint(1, 4),
        }
        if rng.random() < 0.45:
            w = rng.choice(heavy_weeks)
            due = w.get("due") or "the assignments"
            answer[COMMENT_KEY] = rng.choice(_COMMENTS).format(w=w["week"], due=due)
        if questions is not None:
            for q in questions:
                if q["key"] not in answer and q["kind"] == "likert":
                    answer[q["key"]] = rng.randint(2, 5)
                elif q["key"] not in answer and q["kind"] == "number":
                    lo, hi = q["options"]["min"], q["options"]["max"]
                    answer[q["key"]] = round(rng.uniform(lo, lo + (hi - lo) / 3), 1)
            asked = {q["key"] for q in questions}
            answer = {k: v for k, v in answer.items() if k in asked}
        out.append(answer)
    return out
