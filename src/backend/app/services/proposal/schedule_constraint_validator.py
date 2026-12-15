"""Hard scheduling constraints, enforced by code for agent moves and human edits."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

EXAM = re.compile(r"\bexam", re.I)
TEST = re.compile(r"\b(quiz|test|exam|mid[\s-]?term|mid[\s-]?semester)\b", re.I)
MAX_SHIFT_WEEKS = 2


def split_due(due: str) -> list[str]:
    return [x.strip() for x in re.split(r"\s*\+\s*|\s*,\s*|\s*;\s*", due or "") if x.strip()]


def is_fixed_item(item: str) -> bool:
    """Exams have fixed dates and are never moved."""
    return bool(EXAM.search(item))


def tests_in(week: dict[str, Any]) -> list[str]:
    """Quizzes, midterms and exams of a week. They are held in the same class, so a week should have one."""
    return [i for i in split_due(week.get("due", "")) if TEST.search(i)]


@dataclass
class Move:
    item: str
    from_week: int
    to_week: int
    hours: float


def validate_move(move: Move, weeks: list[dict[str, Any]], *, cap: float, holiday_weeks: list[int]) -> list[str]:
    """Check one candidate move against the CURRENT (post-move) week list."""
    last = len(weeks)
    errors = []
    if is_fixed_item(move.item):
        errors.append(f"'{move.item}' is an exam; exam dates are fixed.")
    if last in (move.from_week, move.to_week):
        errors.append("Final-week deliverables are fixed.")
    if move.to_week == 1:
        errors.append("Nothing may be moved into week 1.")
    if abs(move.to_week - move.from_week) > MAX_SHIFT_WEEKS:
        errors.append(f"Items may move at most {MAX_SHIFT_WEEKS} weeks.")
    if move.to_week in holiday_weeks:
        errors.append(f"Week {move.to_week} is a holiday week.")
    target = weeks[move.to_week - 1]
    if TEST.search(move.item) and len(tests := tests_in(target)) > 1:
        errors.append(f"Week {move.to_week} would have {len(tests)} tests on the same day ({', '.join(tests)}).")
    if target["hours"] > cap:
        errors.append(f"Week {move.to_week} would exceed the workload cap ({target['hours']}h > {cap}h).")
    return errors


def check_document(original_plan: list[dict[str, Any]], weeks: list[dict[str, Any]], holiday_weeks: list[int]) -> list[str]:
    """Whole-schedule checks; used after the proposer runs and after human edits."""
    warnings = []
    if len(weeks) != len(original_plan):
        warnings.append(f"Week count changed ({len(original_plan)} -> {len(weeks)}).")
    before = Counter(i.lower() for w in original_plan for i in split_due(w.get("due", "")))
    after = Counter(i.lower() for w in weeks for i in split_due(w.get("due", "")))
    if missing := before - after:
        warnings.append("Missing deliverables: " + ", ".join(sorted(missing)) + ".")
    if added := after - before:
        warnings.append("New deliverables not in the original syllabus: " + ", ".join(sorted(added)) + ".")
    for orig, new in zip(original_plan, weeks):
        for item in split_due(orig.get("due", "")):
            if is_fixed_item(item) and item.lower() not in [x.lower() for x in split_due(new.get("due", ""))]:
                warnings.append(f"Exam '{item}' was moved from week {orig['week']}; exam dates are fixed.")
        if len(tests := tests_in(new)) > max(1, len(tests_in(orig))):
            warnings.append(f"Week {new['week']} has {len(tests)} tests on the same day ({', '.join(tests)}).")
        if new.get("week") in holiday_weeks and split_due(new.get("due", "")):
            warnings.append(f"Week {new['week']} is a holiday but has deliverables.")
    total_before = round(sum(float(w.get("hours", 0)) for w in original_plan), 1)
    total_after = round(sum(float(w.get("hours", 0)) for w in weeks), 1)
    if total_before != total_after:
        warnings.append(f"Total workload changed from {total_before}h to {total_after}h.")
    return warnings
