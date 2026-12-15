"""Mistakes real Claude answers contained, now prevented by code."""

from app.services.analysis.survey_insights import insights_for_prompt
from app.services.assessments.assessment_drafter import _clean_marks_notes
from app.services.proposal.assessment_plan import AssessmentDetails, _apply_claude
from app.services.proposal.claude_proposer import _Workspace
from app.services.proposal.schedule_constraint_validator import Move, check_document, validate_move
from app.services.proposal.topic_planner import _without_due_items
from app.services.trigger.overload_trigger_engine import GroupAggregate, TriggerDecision


def week(n, due="", hours=5.0):
    return {"week": n, "topic": f"Topic {n}", "due": due, "hours": hours}


def test_two_tests_never_share_a_week():
    weeks = [week(1), week(2), week(3, "Quiz 2 + Midterm project demo"), week(4, "Lab 1 + Quiz 3"), week(5)]
    errors = validate_move(Move("Midterm project demo", 2, 3, 3), weeks, cap=20, holiday_weeks=[])
    assert len(errors) == 1 and "2 tests" in errors[0]
    assert validate_move(Move("Lab 1", 3, 4, 3), weeks, cap=20, holiday_weeks=[]) == []  # written work may join a quiz
    original = [week(1), week(2, "Midterm project demo"), week(3, "Quiz 2"), week(4, "Lab 1 + Quiz 3"), week(5)]
    assert [w for w in check_document(original, weeks, []) if "tests" in w] == [
        "Week 3 has 2 tests on the same day (Quiz 2, Midterm project demo)."]
    assert check_document(weeks, weeks, []) == []  # the course already had it: nothing new to warn about


def test_due_items_are_removed_from_topic_titles():
    weeks = [week(5, "Quiz 1 + Requirements spec (A1)"), week(6, "Lab 1")]
    for written, clean in (("Architecture part 2: design decisions, with Quiz 1", "Architecture part 2: design decisions"),
                           ("UML basics (Quiz 1)", "UML basics"), ("Modelling and the Requirements spec (A1)", "Modelling"),
                           ("Lab 10 techniques", "Lab 10 techniques"), ("Testing + CI", "Testing + CI")):
        assert _without_due_items(written, weeks) == clean


def test_tests_cover_only_finished_weeks():
    weeks = [week(n) for n in range(1, 6)]
    quiz = {"id": "a1", "kind": "quiz", "week": 4, "scope": [], "topics": [], "details": ""}
    answer = AssessmentDetails(items=[{"id": "a1", "scope_weeks": [2, 3, 4], "details": "A short quiz."}])
    assert _apply_claude(answer, [quiz], weeks) == 1
    assert quiz["scope"] == ["Week 2: Topic 2", "Week 3: Topic 3"]


def test_means_are_not_presented_as_headcounts():
    block = insights_for_prompt({"student": {"courseDifficulty": 3, "topicShares": {}, "answers": [
        {"key": "k", "part": "timetable", "prompt": "Too close?", "kind": "likert", "mean": 3.6}]}})
    assert "mean answer 3.6 on a scale" in block and "3.6/5" not in block


def test_moves_citing_wrong_survey_figures_are_sent_back(catalog_course):
    course = catalog_course("SOF106")
    shares = {w["week"]: 0.0 for w in course.plan} | {8: 1.0, 9: 0.022}
    aggregate = GroupAggregate("student", 45, 10, 60, week_shares=shares)
    ws = _Workspace(course, "2029/02", [TriggerDecision("student", True, [8], "", aggregate)],
                    {"student": {"topicShares": {"8": 0.667}}})
    move = {"item": "Midterm project demo", "from_week": 8, "to_week": 9, "hours": 3}
    wrong = move | {"rationale": "100% rated week 8 heavy and 31% rated week 9 heavy."}
    text, error = ws.move_item(wrong)
    assert error and "31%" in text and "students rating week 9 heavy: 2%" in text and not ws.moves
    _, error = ws.move_item(wrong)  # wrong again: the move is fine, so it is kept with a plain sentence
    assert not error and "%" not in ws.moves[0]["rationale"]
    ws.undo_last_move({})
    _, error = ws.move_item(move | {"rationale": "100% rated week 8 heavy, 67% find its topic hard, only 2% for week 9."})
    assert not error and "67%" in ws.moves[0]["rationale"]


def test_marks_in_question_text_never_contradict_the_marks():
    def questions():
        return [{"question": "Testing (35 marks). (a) List. (10 marks) (b) Explain. (25 marks)", "answer": "(a) x (10 marks)", "marks": 35},
                {"question": "Define CI. (5 marks)", "answer": "y", "marks": 5}]
    kept = questions()
    _clean_marks_notes(kept, 40)
    assert [q["question"] for q in kept] == ["Testing. (a) List. (10 marks) (b) Explain. (25 marks)", "Define CI."]
    rescaled = questions()
    _clean_marks_notes(rescaled, 100)
    assert not any("marks" in q["question"] + q["answer"] for q in rescaled)
