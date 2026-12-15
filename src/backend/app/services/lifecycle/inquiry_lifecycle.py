"""Inquiry lifecycle: planned -> ongoing -> closed, and the closing pipeline.

Closing runs: Trigger Engine (step 4) -> Analyzer (step 5) -> Proposer (step 6: deadlines,
weekly topics, assessment plan) and stores a ScheduleProposal in status PROPOSED. Nothing is ever applied
automatically; the approval workflow (step 7) is entirely human.
"""

import logging
import threading
import time
import uuid
from typing import Any

from sqlmodel import Session, select, update

from app.core.audit import record_audit
from app.core.security import new_public_token
from app.core.time_utils import now_iso, parse_iso, to_iso, utc_now
from app.models import (
    Course,
    Inquiry,
    InquiryStatus,
    ProposalChange,
    RespondentGroup,
    ScheduleProposal,
    SurveyQuestion,
    SurveyResponse,
    TriggerEvent,
)
from app.services.analysis.feedback_analyzer import analyze_feedback
from app.services.analysis.survey_insights import survey_insights
from app.services.llm.claude_agent import LLMFailed, llm_session
from app.services.llm.llm_provider import get_agent_llm
from app.services.proposal.assessment_plan import add_assessment_plan
from app.services.proposal.claude_proposer import propose_with_claude
from app.services.proposal.schedule_proposer import ProposalDraft, propose_schedule
from app.services.proposal.topic_planner import plan_topics, topic_summary
from app.services.survey.question_set_builder import design_question_set, normalize_question_set
from app.services.trigger.overload_trigger_engine import (
    TriggerConfig,
    TriggerDecision,
    aggregate_group,
    evaluate_trigger,
)

SYSTEM_ACTOR = "system:deadline-watcher"
log = logging.getLogger("momosaai.lifecycle")


class LifecycleError(Exception):
    pass


def create_inquiry(session: Session, course: Course, intake: str, audiences: list[str], actor: str,
                   agent: Any | None = None) -> Inquiry:
    """Create a planned inquiry with a drafted question set per group (Claude if available).
    The questions must be reviewed and approved by an admin before the inquiry can launch."""
    drafts, source = _design_questions(course, audiences, agent)
    inquiry = Inquiry(
        id=uuid.uuid4().hex[:10],
        course_code=course.code,
        intake=intake,
        audiences=[g for g in ("student", "lecturer") if g in audiences],
        created_at=now_iso(),
        created_by=actor,
        invited_students=course.enrolled_students,
        invited_lecturers=course.teaching_staff,
        student_token=new_public_token(),
        lecturer_token=new_public_token(),
    )
    session.add(inquiry)
    session.flush()  # parent row first: Postgres enforces foreign keys (SQLite does not by default)
    inquiry.questions_source = source
    for group, questions in drafts.items():
        _replace_questions(session, inquiry, group, questions)
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action="created", actor=actor,
                 detail={"course": course.code, "intake": intake, "audiences": inquiry.audiences})
    return inquiry


def _design_questions(course: Course, audiences: list[str], agent: Any | None) -> tuple[dict[RespondentGroup, list[dict[str, Any]]], str]:
    """(questions per group, source). Can take a minute with Claude, so callers write nothing before it returns."""
    sources, drafts = set(), {}
    for group in (RespondentGroup.STUDENT, RespondentGroup.LECTURER):
        surveyed = group.value in audiences
        drafts[group], source = design_question_set(course, group, agent if surveyed else None)  # no Claude call for nobody
        if surveyed:
            sources.add(source)
    return drafts, "llm" if sources == {"llm"} else "rule-based" if sources == {"rule-based"} else "mixed"


def _replace_questions(session: Session, inquiry: Inquiry, group: RespondentGroup, questions: list[dict[str, Any]]) -> None:
    for old in session.exec(select(SurveyQuestion).where(SurveyQuestion.inquiry_id == inquiry.id, SurveyQuestion.group == group)):
        session.delete(old)
    session.flush()
    for pos, q in enumerate(questions):
        session.add(SurveyQuestion(inquiry_id=inquiry.id, group=group, position=pos, **q))


def _require_planned(inquiry: Inquiry) -> None:
    if inquiry.status != InquiryStatus.PLANNED:
        raise LifecycleError("Questions can only be changed before the inquiry is launched.")


def edit_questions(session: Session, inquiry: Inquiry, group: RespondentGroup, questions: list[dict[str, Any]], actor: str) -> None:
    """Admin edit of one group's questions. Validated by code; resets the approval."""
    _require_planned(inquiry)
    course = session.get(Course, inquiry.course_code)
    clean = normalize_question_set(course, group, questions)  # raises QuestionSetError
    _replace_questions(session, inquiry, group, clean)
    inquiry.questions_source = "edited"
    inquiry.questions_approved_at = inquiry.questions_approved_by = None
    session.add(inquiry)
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action="questions_edited", actor=actor,
                 detail={"group": group.value, "questions": len(clean)})


def regenerate_questions(session: Session, inquiry: Inquiry, actor: str, agent: Any | None) -> None:
    _require_planned(inquiry)
    course = session.get(Course, inquiry.course_code)
    drafts, source = _design_questions(course, inquiry.audiences, agent)
    session.refresh(inquiry)  # it may have been launched while Claude was writing: its questions are fixed then
    _require_planned(inquiry)
    for group, questions in drafts.items():
        _replace_questions(session, inquiry, group, questions)
    inquiry.questions_source = source
    inquiry.questions_approved_at = inquiry.questions_approved_by = None
    session.add(inquiry)
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action="questions_regenerated", actor=actor,
                 detail={"source": inquiry.questions_source})


def approve_questions(session: Session, inquiry: Inquiry, actor: str) -> None:
    _require_planned(inquiry)
    inquiry.questions_approved_at, inquiry.questions_approved_by = now_iso(), actor
    session.add(inquiry)
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action="questions_approved", actor=actor,
                 detail={"source": inquiry.questions_source})


def set_deadline(session: Session, inquiry: Inquiry, deadline_iso: str, actor: str) -> Inquiry:
    if inquiry.status == InquiryStatus.CLOSED:
        raise LifecycleError("This inquiry is closed.")
    if inquiry.status == InquiryStatus.PLANNED and not inquiry.questions_approved_at:
        raise LifecycleError("Review and approve the survey questions before launching this inquiry.")
    try:
        deadline = parse_iso(deadline_iso)
        deadline_iso = to_iso(deadline)
    except (ValueError, OverflowError):
        raise LifecycleError("Enter a valid deadline date and time.") from None
    if deadline <= utc_now():
        raise LifecycleError("The deadline must be in the future.")
    action = "launched" if inquiry.status == InquiryStatus.PLANNED else "deadline_changed"
    if inquiry.status == InquiryStatus.PLANNED:
        inquiry.status = InquiryStatus.ONGOING
        inquiry.launched_at = now_iso()
    inquiry.deadline = deadline_iso
    session.add(inquiry)
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action=action, actor=actor, detail={"deadline": deadline_iso})
    return inquiry


def group_answers(session: Session, inquiry_id: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {"student": [], "lecturer": []}
    for r in session.exec(select(SurveyResponse).where(SurveyResponse.inquiry_id == inquiry_id)):
        out[r.group.value].append(r.answers)
    return out


def evaluate_inquiry(session: Session, inquiry: Inquiry, course: Course) -> tuple[list[TriggerDecision], dict[str, list]]:
    """Aggregate responses and run the deterministic trigger for each surveyed group."""
    config = TriggerConfig(inquiry.baseline, inquiry.fraction, inquiry.min_responses)
    answers = group_answers(session, inquiry.id)
    weeks = [w["week"] for w in course.plan]
    invited = {"student": inquiry.invited_students, "lecturer": inquiry.invited_lecturers}
    decisions = [
        evaluate_trigger(aggregate_group(g, answers[g], weeks, invited[g], config), config) for g in inquiry.audiences
    ]
    return decisions, answers


def inquiry_insights(session: Session, inquiry: Inquiry, course: Course, decisions: list[TriggerDecision],
                     answers: dict[str, list]) -> dict[str, dict[str, Any]]:
    """Aggregates of both survey parts (timetable and difficulty) for the proposal steps."""
    questions: dict[str, list[dict[str, Any]]] = {"student": [], "lecturer": []}
    for q in session.exec(select(SurveyQuestion).where(SurveyQuestion.inquiry_id == inquiry.id).order_by(SurveyQuestion.position)):
        questions[q.group.value].append({"key": q.key, "part": q.part, "kind": q.kind, "prompt": q.prompt})
    config = TriggerConfig(inquiry.baseline, inquiry.fraction, inquiry.min_responses)
    return survey_insights(decisions, answers, questions, [w["week"] for w in course.plan], config)


def close_inquiry(session: Session, inquiry: Inquiry, actor: str, agent: Any | None = None) -> ScheduleProposal:
    """Close an ongoing inquiry and draft its proposal. Two phases:
    1. Atomic claim, committed at once: several serverless instances (cron, page loads, the close
       button) may try to close the same inquiry; only the UPDATE that still matches the ongoing row
       wins. Committing here means slow Claude calls in phase 2 never hold a database lock.
    2. Trigger -> analysis -> proposal (see `generate_proposal`). If the process dies in between,
       `recover_missing_proposals` drafts the proposal later.
    """
    if inquiry.status != InquiryStatus.ONGOING:
        raise LifecycleError("Only ongoing inquiries can be closed.")
    claimed = session.exec(
        update(Inquiry)
        .where(Inquiry.id == inquiry.id, Inquiry.status == InquiryStatus.ONGOING)
        .values(status=InquiryStatus.CLOSED, closed_at=now_iso())
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        session.rollback()
        raise LifecycleError("This inquiry was already closed.")
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action="closed", actor=actor)
    session.commit()
    session.refresh(inquiry)
    return generate_proposal(session, inquiry, agent)


def draft_schedule(course: Course, intake: str, decisions: list[TriggerDecision], agent: Any | None,
                   reviewer_comments: list[dict[str, str]] | None = None,
                   insights: dict[str, Any] | None = None) -> tuple[ProposalDraft, str]:
    """(draft, method). The semester timetable first: Claude's tool-use proposer when available and the
    trigger fired; otherwise (or if Claude fails) the rule-based proposer. Then the weekly topics, from the
    survey's difficulty part, and the dated assessment plan (scopes, topics, class timing).
    `method` is the deadline step's, or the topic step's when only the topics had a reason to change."""
    draft, method = None, "rule-based"
    fired = any(d.fired for d in decisions)
    if agent is not None and fired:
        try:
            draft, method = propose_with_claude(agent, course, intake, decisions, reviewer_comments, insights), "llm"
        except LLMFailed as e:
            log.warning("Claude proposer failed (%s); using the rule-based proposer.", e)
    draft = draft or propose_schedule(course, intake, decisions)
    overloaded = sorted({w for d in decisions if d.fired for w in d.flagged_weeks})
    topic_method = plan_topics(draft.document, course, overloaded, insights, agent, reviewer_comments)
    if topic_method:
        draft.summary = f"{draft.summary} {topic_summary(draft.document, insights)}".strip()
        draft.triggered = True
        if not fired:
            method = topic_method
    add_assessment_plan(draft.document, course, draft.moves, agent, reviewer_comments, insights)
    return draft, method


def generate_proposal(session: Session, inquiry: Inquiry, agent: Any | None = None) -> ScheduleProposal:
    """Phase 2 of closing: deterministic trigger, analysis, proposal (status PROPOSED). Caller commits."""
    course = session.get(Course, inquiry.course_code)
    decisions, answers = evaluate_inquiry(session, inquiry, course)
    insights = inquiry_insights(session, inquiry, course, decisions, answers)
    with llm_session(session, "inquiry", inquiry.id):
        analysis = analyze_feedback(decisions, answers, len(course.plan), agent, course.plan)
        draft, method = draft_schedule(course, inquiry.intake, decisions, agent, insights=insights)
    # Nothing is written before this point: an open write would lock the database during the Claude calls.
    for d in decisions:
        session.add(
            TriggerEvent(
                inquiry_id=inquiry.id,
                group=d.group,
                responses=d.aggregate.responses,
                required_responses=d.aggregate.required_responses,
                overall_share=d.aggregate.overall_share,
                peak_share=d.aggregate.peak_share,
                flagged_weeks=d.flagged_weeks,
                fired=d.fired,
                reason=d.reason,
                created_at=now_iso(),
            )
        )
    analysis["validatorWarnings"] = draft.warnings
    analysis["proposalMethod"] = method
    analysis["survey"] = insights

    proposal = ScheduleProposal(
        id=uuid.uuid4().hex[:10],
        inquiry_id=inquiry.id,
        document=draft.document,
        summary=draft.summary,
        triggered=draft.triggered,
        analysis=analysis,
        created_at=now_iso(),
        updated_at=now_iso(),
    )
    session.add(proposal)
    session.flush()  # parent row first (foreign keys); the unique inquiry_id also stops duplicates
    for m in draft.moves:
        session.add(ProposalChange(proposal_id=proposal.id, item=m["item"], from_week=m["fromWeek"],
                                   to_week=m["toWeek"], hours=m["hours"], rationale=m["rationale"]))
    record_audit(session, entity="proposal", entity_id=proposal.id, action="proposed",
                 actor="agent:claude" if method == "llm" else "agent:rule-based",
                 detail={"inquiry": inquiry.id, "moves": len(draft.moves), "triggered": draft.triggered,
                         "analysis": analysis.get("method"), "proposer": method})
    return proposal


def recover_missing_proposals(session: Session, agent: Any | None, older_than_seconds: float = 600) -> list[str]:
    """Closed inquiries whose proposal was never written (process died after the claim)."""
    cutoff = utc_now().timestamp() - older_than_seconds
    have = set(session.exec(select(ScheduleProposal.inquiry_id)))
    recovered = []
    for inquiry in session.exec(select(Inquiry).where(Inquiry.status == InquiryStatus.CLOSED)).all():
        if inquiry.id in have or not inquiry.closed_at or parse_iso(inquiry.closed_at).timestamp() > cutoff:
            continue
        try:
            generate_proposal(session, inquiry, agent)
            session.commit()
            recovered.append(inquiry.id)
        except Exception:  # e.g. another instance wrote it first (unique inquiry_id)
            session.rollback()
            log.exception("Recovering the proposal for inquiry %s failed", inquiry.id)
    return recovered


def close_expired_inquiries(session: Session, actor: str = SYSTEM_ACTOR) -> list[str]:
    """Close every ongoing inquiry past its deadline, one transaction each. Safe to run concurrently."""
    now = utc_now()
    expired_ids = [
        i.id
        for i in session.exec(select(Inquiry).where(Inquiry.status == InquiryStatus.ONGOING))
        if i.deadline and parse_iso(i.deadline) <= now
    ]
    closed = []
    agent = get_agent_llm() if expired_ids else None
    for inquiry_id in expired_ids:
        inquiry = session.get(Inquiry, inquiry_id)
        try:
            close_inquiry(session, inquiry, actor, agent)
            session.commit()
            closed.append(inquiry_id)
        except LifecycleError:
            session.rollback()  # another instance closed it first
        except Exception:
            session.rollback()
            log.exception("Closing expired inquiry %s failed", inquiry_id)
    closed += recover_missing_proposals(session, agent if expired_ids else get_agent_llm())
    return closed


_sweep_lock = threading.Lock()
_last_sweep = 0.0


def sweep_expired_if_due(min_interval: float) -> list[str]:
    """On-request deadline check for serverless hosts (no background loop there).
    Runs at most once per `min_interval` seconds per process and never blocks a request on another sweep."""
    global _last_sweep
    if time.monotonic() - _last_sweep < min_interval or not _sweep_lock.acquire(blocking=False):
        return []
    try:
        _last_sweep = time.monotonic()
        from app.core.database import engine

        with Session(engine) as session:
            return close_expired_inquiries(session)
    finally:
        _sweep_lock.release()
