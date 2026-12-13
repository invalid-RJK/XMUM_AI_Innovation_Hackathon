"""Step 6: draft a rebalanced schedule. Output is only ever a PROPOSAL.

Rule-based stand-in for the LLM tool-use Proposer: moves movable deliverables
out of flagged (overloaded) weeks into the lightest nearby week. Every move is
checked by `schedule_constraint_validator`; violating moves are discarded and
the next candidate is tried (the "retry loop on violation").
"""

import math
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from app.models import Course
from app.services.proposal.schedule_constraint_validator import (
    Move,
    check_document,
    is_fixed_item,
    split_due,
    validate_move,
)
from app.services.trigger.overload_trigger_engine import TriggerDecision

ITEM_HOURS = 3.0
CAP_FACTOR = 1.25
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass
class ProposalDraft:
    document: dict[str, Any]
    moves: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""
    triggered: bool = False
    warnings: list[str] = field(default_factory=list)


def intake_start(intake: str) -> date:
    """First Monday of the intake month, e.g. "2026/09" -> 2026-09-07."""
    year, month = (int(x) for x in intake.split("/"))
    d = date(year, month, 1)
    return d + timedelta(days=(7 - d.weekday()) % 7)


def fmt_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def base_document(course: Course, intake: str) -> dict[str, Any]:
    start = intake_start(intake)
    weeks = []
    for w in course.plan:
        weeks.append(
            {
                "id": f"w{w['week']}",
                "week": w["week"],
                "date": fmt_date(start + timedelta(weeks=w["week"] - 1)),
                "topic": w["topic"],
                "homework": w.get("homework", ""),
                "due": w.get("due", ""),
                "originalDue": w.get("due", ""),
                "originalHours": float(w["hours"]),
                "hours": float(w["hours"]),
                "changed": False,
                "rationale": None,
            }
        )
    return {
        "courseCode": course.code,
        "courseName": course.name,
        "location": course.location,
        "intake": intake,
        "purpose": course.purpose,
        "objectives": list(course.objectives),
        "texts": list(course.texts),
        "weeks": weeks,
        "finalExam": fmt_date(start + timedelta(weeks=len(weeks) + 1)),
    }


def propose_schedule(course: Course, intake: str, decisions: list[TriggerDecision]) -> ProposalDraft:
    doc = base_document(course, intake)
    weeks = doc["weeks"]
    fired = [d for d in decisions if d.fired]
    if not fired or not weeks:
        reasons = "; ".join(f"{d.group}: {d.reason}" for d in decisions) or "no responses"
        return ProposalDraft(
            document=doc,
            summary=f"The overload threshold was not reached ({reasons}), so no schedule changes are proposed.",
        )

    last = len(weeks)
    flagged = sorted({w for d in fired for w in d.flagged_weeks})
    share = {w: max(d.aggregate.week_shares.get(w, 0.0) for d in fired) for w in flagged}
    cap = math.ceil(sum(w["hours"] for w in weeks) / last * CAP_FACTOR)
    who = " and ".join("students" if d.group == "student" else "lecturers" for d in fired)

    moves: list[dict[str, Any]] = []
    for wk in sorted(flagged, key=lambda n: -weeks[n - 1]["hours"]):
        src = weeks[wk - 1]
        if wk == last:
            continue
        given_up: set[str] = set()
        while src["hours"] > cap:
            items = split_due(src["due"])
            movable = [i for i in items if not is_fixed_item(i) and i not in given_up]
            if not movable:
                break
            item = movable[-1]
            hours = min(ITEM_HOURS, src["hours"] - 1)
            candidates = sorted(
                (j for j in (wk - 1, wk + 1, wk - 2, wk + 2) if 2 <= j <= last - 1),
                key=lambda j: (j in share, weeks[j - 1]["hours"], abs(j - wk)),
            )
            placed = False
            for j in candidates:
                dst = weeks[j - 1]
                snapshot = deepcopy((src, dst))
                _apply(src, dst, item, hours)
                if validate_move(Move(item, wk, j, hours), weeks, cap=cap, holiday_weeks=course.holiday_weeks):
                    src.update(snapshot[0])
                    dst.update(snapshot[1])
                    continue
                rationale_src = (
                    f'"{item}" moved to week {j}: {round(share[wk] * 100)}% of {who} rated week {wk} '
                    f"as heavy or overwhelming."
                )
                rationale_dst = f'Receives "{item}" from week {wk}; this week had spare capacity ({dst["hours"] - hours:g}h before the move).'
                src["rationale"] = _append(src["rationale"], rationale_src)
                dst["rationale"] = _append(dst["rationale"], rationale_dst)
                moves.append({"item": item, "fromWeek": wk, "toWeek": j, "hours": hours, "rationale": rationale_src})
                placed = True
                break
            if not placed:
                given_up.add(item)

    for w in weeks:
        w["changed"] = w["due"] != w["originalDue"] or w["hours"] != w["originalHours"]

    groups = ", ".join(d.group for d in fired)
    if moves:
        summary = (
            f"The overload threshold was reached for {groups}. The agent proposes {len(moves)} deadline "
            f"move{'s' if len(moves) != 1 else ''} to flatten weekly workload (cap {cap}h/week)."
        )
    else:
        summary = (
            f"The overload threshold was reached for {groups}, but no move satisfied the scheduling "
            f"constraints. Manual review is recommended."
        )
    return ProposalDraft(
        document=doc,
        moves=moves,
        summary=summary,
        triggered=True,
        warnings=check_document(course.plan, weeks, course.holiday_weeks),
    )


def _apply(src: dict[str, Any], dst: dict[str, Any], item: str, hours: float) -> None:
    items = split_due(src["due"])
    items.remove(item)
    src["due"] = " + ".join(items)
    src["hours"] -= hours
    dst["due"] = f"{dst['due']} + {item}" if dst["due"] else item
    dst["hours"] += hours


def _append(prev: str | None, note: str) -> str:
    return f"{prev} {note}" if prev else note
