
from app.services.proposal.schedule_constraint_validator import check_document, is_fixed_item, split_due
from app.services.proposal.schedule_proposer import intake_start, propose_schedule
from app.services.trigger.overload_trigger_engine import (
    TriggerConfig,
    aggregate_group,
    evaluate_trigger,
    required_responses,
)

CONFIG = TriggerConfig(baseline=4, fraction=0.3, min_responses=10)


def grid(weeks, heavy):
    return {str(w): (5 if w in heavy else 2) for w in weeks}


def test_trigger_needs_minimum_responses():
    weeks = list(range(1, 15))
    answers = [{"week_load": grid(weeks, {8}), "overall_load": 5}] * 5
    d = evaluate_trigger(aggregate_group("student", answers, weeks, invited=90, config=CONFIG), CONFIG)
    assert not d.fired and "Not enough responses" in d.reason


def test_small_groups_need_everyone_not_ten():
    assert required_responses(CONFIG, invited=4) == 4
    assert required_responses(CONFIG, invited=90) == 10


def test_trigger_flags_weeks_at_or_above_fraction():
    weeks = list(range(1, 15))
    answers = [{"week_load": grid(weeks, {8}), "overall_load": 4}] * 3 + [{"week_load": grid(weeks, set()), "overall_load": 2}] * 7
    d = evaluate_trigger(aggregate_group("student", answers, weeks, invited=90, config=CONFIG), CONFIG)
    assert d.fired and d.flagged_weeks == [8]  # exactly 30% counts
    assert d.aggregate.overall_share == 0.3


def test_trigger_not_fired_below_fraction():
    weeks = list(range(1, 15))
    answers = [{"week_load": grid(weeks, {8}), "overall_load": 4}] * 2 + [{"week_load": grid(weeks, set()), "overall_load": 2}] * 8
    d = evaluate_trigger(aggregate_group("student", answers, weeks, invited=90, config=CONFIG), CONFIG)
    assert not d.fired and d.flagged_weeks == []


def _decisions(course, lecturers=4):
    """Four lecturers who all rate the weeks with the most hours as overwhelming."""
    weeks = [w["week"] for w in course.plan]
    heavy = {w["week"] for w in sorted(course.plan, key=lambda w: -w["hours"])[:4]}
    answer = {"week_load": {str(w): 5 if w in heavy else 2 for w in weeks}, "overall_load": 4}
    return [evaluate_trigger(aggregate_group("lecturer", [answer] * lecturers, weeks, 4, CONFIG), CONFIG)]


def test_proposer_moves_coursework_and_respects_constraints(catalog_course):
    course = catalog_course("SOF106")
    draft = propose_schedule(course, "2026/09", _decisions(course))
    weeks = draft.document["weeks"]
    assert draft.triggered and draft.moves
    assert check_document(course.plan, weeks, course.holiday_weeks) == []  # hours + items conserved
    for m in draft.moves:
        assert not is_fixed_item(m["item"])
        assert abs(m["toWeek"] - m["fromWeek"]) <= 2
        assert m["toWeek"] not in (1, len(weeks))
    assert max(w["hours"] for w in weeks) <= max(w["originalHours"] for w in weeks)
    # exams stay in their original weeks
    for w in weeks:
        exams = [i for i in split_due(w["originalDue"]) if is_fixed_item(i)]
        assert all(e in split_due(w["due"]) for e in exams)


def test_proposer_skips_holiday_weeks(catalog_course):
    course = catalog_course("SOF106")
    course.holiday_weeks = [7, 9, 10]
    draft = propose_schedule(course, "2026/09", _decisions(course))
    assert all(m["toWeek"] not in course.holiday_weeks for m in draft.moves)


def test_no_trigger_means_no_changes(catalog_course):
    course = catalog_course("SOF106")
    draft = propose_schedule(course, "2026/09", _decisions(course, lecturers=1))
    assert not draft.triggered and not draft.moves
    assert all(not w["changed"] for w in draft.document["weeks"])


def test_intake_start_is_first_monday():
    d = intake_start("2026/09")
    assert d.weekday() == 0 and d.day == 7
