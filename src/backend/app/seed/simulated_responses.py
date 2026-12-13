"""Generate realistic anonymous responses for demos and tests.

Week ratings follow each week's estimated hours (students) or number of
deliverables to grade (lecturers), plus noise. Clearly demo-only: used by the
seed and by the admin-only "simulate responses" endpoint.
"""

import random
from typing import Any

from app.models import Course
from app.services.proposal.schedule_constraint_validator import split_due
from app.services.survey.question_set_builder import COMMENT_KEY, OVERALL_KEY, WEEK_GRID_KEY

_STUDENT_COMMENTS = [
    "Week {w} was brutal: {due} landed together with deadlines from other courses.",
    "Too many assessments around week {w}, I barely slept.",
    "The project and report deadlines pile up in week {w}. Please spread them out.",
    "Lab reports every week plus {due} in week {w} is too much time pressure.",
    "Pace is too fast before the midterm, the material is difficult.",
    "Feeling stressed and burned out by week {w}.",
    "Workload is fine overall, just week {w} is overwhelming.",
]
_LECTURER_COMMENTS = [
    "Grading {due} in week {w} overlaps with other marking; feedback gets rushed.",
    "Marking load peaks in week {w}; hard to give quality feedback in time.",
    "Several deadlines clash in week {w}, so grading piles up.",
    "Prep time is fine, but week {w} grading is overwhelming.",
]


def simulate_answers(course: Course, group: str, count: int, rng: random.Random | None = None) -> list[dict[str, Any]]:
    rng = rng or random.Random()
    plan = course.plan
    heavy_weeks = sorted(plan, key=lambda w: -float(w["hours"]))[:4]
    out = []
    for _ in range(count):
        grid = {}
        for w in plan:
            if group == "student":
                base = 1 + (float(w["hours"]) - 3) / 2.2
            else:
                base = 1.4 + 1.1 * len(split_due(w.get("due", ""))) + (float(w["hours"]) - 7) / 5
            grid[str(w["week"])] = max(1, min(5, round(base + rng.gauss(0, 0.75))))
        top = sorted(grid.values(), reverse=True)[:3]
        answer: dict[str, Any] = {
            WEEK_GRID_KEY: grid,
            OVERALL_KEY: max(1, min(5, round(sum(top) / 3 - 0.4 + rng.gauss(0, 0.6)))),
        }
        if group == "student":
            answer |= {
                "independent_hours": round(max(0, rng.gauss(7, 3)), 1),
                "deadline_clustering": rng.randint(2, 5),
                "difficulty": rng.randint(1, 5),
                "burnout": rng.randint(1, 5),
            }
        else:
            answer |= {
                "grading_hours": round(max(0, rng.gauss(6, 2)), 1),
                "prep_hours": round(max(0, rng.gauss(5, 2)), 1),
                "contact_hours": round(max(1, rng.gauss(6, 1.5)), 1),
                "grading_pileup": rng.randint(2, 5),
            }
        if rng.random() < 0.45:
            w = rng.choice(heavy_weeks)
            due = w.get("due") or "the assignments"
            bank = _STUDENT_COMMENTS if group == "student" else _LECTURER_COMMENTS
            answer[COMMENT_KEY] = rng.choice(bank).format(w=w["week"], due=due)
        out.append(answer)
    return out
