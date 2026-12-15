"""Proposals: view, edit (human), approval workflow, export, audit trail."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlmodel import Session, delete, select, update

from app.api.dependencies import AnyStaff, Lecturers
from app.api.serializers import proposal_json, user_json
from app.core.audit import record_audit
from app.core.database import get_session
from app.core.time_utils import now_iso
from app.models import (
    AuditLog,
    Course,
    Inquiry,
    InquiryStatus,
    LlmCall,
    ProposalChange,
    ProposalReview,
    ProposalStatus,
    ScheduleProposal,
    SharedPlan,
    SharedPlanRecipient,
    StaffRole,
    StaffUser,
)
from app.schemas.api_inputs import DocumentPatch, ProposalActionIn, ProposalDocumentIn, SendReviewIn
from app.services.analysis.survey_insights import hard_topics
from app.services.export.syllabus_docx_writer import build_docx
from app.services.export.syllabus_pdf_writer import build_pdf
from app.services.lifecycle.inquiry_lifecycle import draft_schedule, evaluate_inquiry, inquiry_insights
from app.services.llm.claude_agent import llm_session
from app.services.llm.llm_provider import get_agent_llm
from app.services.proposal.assessment_plan import FINAL_EXAM_ID, ensure_assessment_plan, mark_changed, move_assessment
from app.services.proposal.schedule_constraint_validator import split_due
from app.services.proposal.schedule_proposer import ITEM_HOURS
from app.services.workflow.approval_workflow import (
    EDITABLE_STATUSES,
    WorkflowError,
    allowed_transitions,
    apply_transition,
    can_edit,
    can_view,
    stage_owner,
)

router = APIRouter(prefix="/api/proposals", tags=["proposals"])

EDITABLE_DOC_FIELDS = ("courseName", "location", "purpose", "objectives", "texts", "classesPerWeek", "classMinutes")
EDITABLE_WEEK_FIELDS = ("date", "topic", "hours")


def _get(session: Session, proposal_id: str, user: StaffUser) -> ScheduleProposal:
    proposal = session.get(ScheduleProposal, proposal_id)
    if not proposal or not can_view(proposal.status, user.role):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposal not found.")
    return proposal


def _claim_edit(session: Session, proposal: ScheduleProposal, expected: str) -> None:
    """A new document may only replace the one it was based on, and only while nobody is reviewing it:
    an agent revision takes minutes, and the proposal can be submitted or edited meanwhile."""
    claimed = session.exec(
        update(ScheduleProposal)
        .where(ScheduleProposal.id == proposal.id, ScheduleProposal.status.in_(EDITABLE_STATUSES),
               ScheduleProposal.updated_at == expected)
        .values(updated_at=now_iso())
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "This proposal was changed or submitted in the meantime. Reload the page and try again.")


@router.get("")
def closed_inquiry_plans(session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    """Shared Plans: every closed inquiry this role may see, with its place in the approval workflow.
    `status` is null while the plan is still being drafted. Lecturers get only plans at their own stage."""
    rows = session.exec(
        select(Inquiry, Course, ScheduleProposal)
        .join(Course, Course.code == Inquiry.course_code)
        .outerjoin(ScheduleProposal, ScheduleProposal.inquiry_id == Inquiry.id)
        .where(Inquiry.status == InquiryStatus.CLOSED)
    ).all()
    out = []
    for inquiry, course, p in rows:
        visible = can_view(p.status, user.role) if p else user.role != StaffRole.LECTURER
        if not visible:
            continue
        out.append({
            "inquiryId": inquiry.id, "courseCode": course.code, "courseName": course.name, "intake": inquiry.intake,
            "status": p.status.value if p else None, "revision": p.revision if p else 1,
            "changedWeeks": sum(1 for w in p.document.get("weeks", []) if w.get("changed")) if p else 0,
            "stageOwner": stage_owner(p.status) if p else None,
            "myTurn": bool(p and allowed_transitions(p.status, user.role)),
            "updatedAt": p.updated_at if p else inquiry.closed_at,
        })
    return sorted(out, key=lambda x: x["updatedAt"] or "", reverse=True)


@router.get("/pending-review")
def pending_lecturer_review(session: Session = Depends(get_session), _: StaffUser = Lecturers):
    """Proposals waiting for the lecturer stage: the only proposals lecturers can open."""
    rows = session.exec(
        select(ScheduleProposal).where(ScheduleProposal.status == ProposalStatus.LECTURER_REVIEW)
        .order_by(ScheduleProposal.updated_at.desc())
    ).all()
    out = []
    for p in rows:
        inquiry = session.get(Inquiry, p.inquiry_id)
        course = session.get(Course, inquiry.course_code)
        out.append({"proposalId": p.id, "inquiryId": p.inquiry_id, "courseCode": course.code, "courseName": course.name,
                    "intake": inquiry.intake, "revision": p.revision,
                    "changedWeeks": sum(1 for w in p.document.get("weeks", []) if w.get("changed")),
                    "updatedAt": p.updated_at})
    return out


@router.get("/by-inquiry/{inquiry_id}")
def by_inquiry(inquiry_id: str, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    proposal = session.exec(select(ScheduleProposal).where(ScheduleProposal.inquiry_id == inquiry_id)).first()
    if proposal and not can_view(proposal.status, user.role):
        proposal = None
    if not proposal:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No proposal available here.")
    return proposal_json(session, proposal, user)


@router.put("/{proposal_id}/document")
def edit_document(proposal_id: str, body: ProposalDocumentIn, session: Session = Depends(get_session),
                  user: StaffUser = AnyStaff):
    proposal = _get(session, proposal_id, user)
    if not can_edit(proposal.status, user.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can edit, and only before review or after a revision request.")
    course = session.get(Course, session.get(Inquiry, proposal.inquiry_id).course_code)
    document = _merge_document(ensure_assessment_plan(proposal.document, course), body.document)
    _claim_edit(session, proposal, body.updated_at or proposal.updated_at)
    proposal.document = document
    proposal.updated_at = now_iso()
    session.add(proposal)
    record_audit(session, entity="proposal", entity_id=proposal.id, action="edited", actor=user.email,
                 detail={"changedWeeks": [w["week"] for w in document["weeks"] if w["changed"]],
                         "movedAssessments": [a["name"] for a in document["assessments"] if a["week"] != a["originalWeek"]]})
    session.commit()
    return proposal_json(session, proposal, user)


@router.post("/{proposal_id}/revise-with-agent")
def revise_with_agent(proposal_id: str, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    """Feed the reviewers' revision comments back to the Claude proposer and replace the draft.
    The result is still only a draft: an admin reviews it and submits it again."""
    proposal = _get(session, proposal_id, user)
    if not can_edit(proposal.status, user.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can revise a proposal, before review or after a revision request.")
    agent = get_agent_llm()
    if agent is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The AI agent is not configured (no API key). Edit the syllabus manually.")
    expected = proposal.updated_at
    inquiry = session.get(Inquiry, proposal.inquiry_id)
    course = session.get(Course, inquiry.course_code)
    decisions, answers = evaluate_inquiry(session, inquiry, course)
    insights = inquiry_insights(session, inquiry, course, decisions, answers)
    if not any(d.fired for d in decisions) and not hard_topics(insights):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No week was rated overloaded and no topic hard, so there is nothing for the agent to rebalance.")
    reviews = session.exec(
        select(ProposalReview).where(ProposalReview.proposal_id == proposal.id, ProposalReview.comment != "")
        .order_by(ProposalReview.id.desc())
    ).all()
    comments = [{"role": r.actor_role, "comment": r.comment} for r in reviews if r.action in ("request_revision", "reject")][:5]
    with llm_session(session, "proposal", proposal.id):
        draft, method = draft_schedule(course, inquiry.intake, decisions, agent, comments, insights)
    if method != "llm":
        session.commit()  # keep the audit record of the failed attempt
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The agent could not produce a revision this time. Try again or edit manually.")
    _claim_edit(session, proposal, expected)
    proposal.document = draft.document
    proposal.summary = draft.summary
    proposal.analysis = proposal.analysis | {"validatorWarnings": draft.warnings, "proposalMethod": method, "survey": insights}
    proposal.updated_at = now_iso()
    session.exec(delete(ProposalChange).where(ProposalChange.proposal_id == proposal.id))
    for m in draft.moves:
        session.add(ProposalChange(proposal_id=proposal.id, item=m["item"], from_week=m["fromWeek"],
                                   to_week=m["toWeek"], hours=m["hours"], rationale=m["rationale"]))
    session.add(proposal)
    record_audit(session, entity="proposal", entity_id=proposal.id, action="agent_revised", actor=user.email,
                 detail={"comments": len(comments), "moves": len(draft.moves)})
    session.commit()
    return proposal_json(session, proposal, user)


@router.get("/{proposal_id}/llm-calls")
def llm_calls(proposal_id: str, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    """Audit trail of every Claude request behind this proposal (admins only): prompts, outputs, outcome."""
    if user.role != StaffRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can read the agent's prompt log.")
    proposal = _get(session, proposal_id, user)
    rows = session.exec(
        select(LlmCall).where(
            ((LlmCall.entity == "proposal") & (LlmCall.entity_id == proposal.id))
            | ((LlmCall.entity == "inquiry") & (LlmCall.entity_id == proposal.inquiry_id))
        ).order_by(LlmCall.id)
    ).all()
    return [{"task": c.task, "model": c.model, "status": c.status, "error": c.error, "request": c.request,
             "response": c.response, "inputTokens": c.input_tokens, "outputTokens": c.output_tokens,
             "durationMs": c.duration_ms, "createdAt": c.created_at} for c in rows]


@router.post("/{proposal_id}/actions")
def act(proposal_id: str, body: ProposalActionIn, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    proposal = _get(session, proposal_id, user)
    _transition(session, proposal, user, body.action, body.comment)
    session.commit()
    return proposal_json(session, proposal, user)


def _transition(session: Session, proposal: ScheduleProposal, user: StaffUser, action: str, comment: str) -> None:
    """One human step of the approval workflow. Caller commits."""
    before = proposal.status
    try:
        after = apply_transition(before, user.role, action, comment)
    except WorkflowError as e:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(e)) from e
    # Atomic claim: of two simultaneous actions, only the one that still sees `before` wins.
    claimed = session.exec(
        update(ScheduleProposal)
        .where(ScheduleProposal.id == proposal.id, ScheduleProposal.status == before)
        .values(status=after)
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Someone else just acted on this proposal. Reload and try again.")
    proposal.status = after
    if action == "submit" and before == ProposalStatus.REVISION_REQUESTED:
        proposal.revision += 1
    proposal.updated_at = now_iso()
    session.add(proposal)
    session.add(ProposalReview(proposal_id=proposal.id, from_status=before.value, to_status=after.value,
                               action=action, actor_email=user.email, actor_role=user.role.value,
                               comment=comment.strip(), created_at=now_iso()))
    record_audit(session, entity="proposal", entity_id=proposal.id, action=action, actor=user.email,
                 detail={"from": before.value, "to": after.value})


@router.get("/{proposal_id}/participants")
def participants(proposal_id: str, session: Session = Depends(get_session), user: StaffUser = Lecturers):
    """Staff a lecturer can send the reviewed plan to: everyone with an account except themselves."""
    _get(session, proposal_id, user)
    staff = session.exec(select(StaffUser).where(StaffUser.email != user.email).order_by(StaffUser.name)).all()
    return [user_json(u) for u in staff]


@router.post("/{proposal_id}/send-review", status_code=201)
def send_review(proposal_id: str, body: SendReviewIn, session: Session = Depends(get_session), user: StaffUser = Lecturers):
    """Record the lecturer's decision and send the reviewed plan to the chosen participants, in one transaction."""
    proposal = _get(session, proposal_id, user)
    wanted = {e.strip().lower() for e in body.recipients}
    people = [u for u in session.exec(select(StaffUser).order_by(StaffUser.name)) if u.email.lower() in wanted and u.email != user.email]
    if len(people) != len(wanted):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose recipients from the list of participants.")
    course = session.get(Course, session.get(Inquiry, proposal.inquiry_id).course_code)
    document, revision = ensure_assessment_plan(proposal.document, course), proposal.revision
    _transition(session, proposal, user, body.action, body.comment)
    plan = SharedPlan(id=uuid.uuid4().hex[:10], proposal_id=proposal.id, revision=revision, sender_email=user.email,
                      sender_name=user.name, decision=body.action, comment=body.comment.strip(), document=document,
                      created_at=now_iso())
    session.add(plan)
    session.flush()  # parent row first (foreign keys)
    for person in people:
        session.add(SharedPlanRecipient(shared_plan_id=plan.id, email=person.email, name=person.name))
    record_audit(session, entity="proposal", entity_id=proposal.id, action="plan_sent", actor=user.email,
                 detail={"recipients": [p.email for p in people], "decision": body.action})
    session.commit()
    return {"id": plan.id, "recipients": len(people)}


@router.get("/{proposal_id}/export")
def export(proposal_id: str, format: Literal["docx", "pdf"] = Query(...), session: Session = Depends(get_session),
           user: StaffUser = AnyStaff):
    proposal = _get(session, proposal_id, user)
    inquiry = session.get(Inquiry, proposal.inquiry_id)
    course = session.get(Course, inquiry.course_code)
    approved = proposal.status == ProposalStatus.APPROVED
    base = f"{course.code}_{inquiry.intake.replace('/', '-')}_syllabus{'' if approved else '_DRAFT'}"
    document = ensure_assessment_plan(proposal.document, course)
    if format == "docx":
        content = build_docx(document, course, approved=approved, status=proposal.status.value)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        content = build_pdf(document, approved=approved, status=proposal.status.value)
        media = "application/pdf"
    record_audit(session, entity="proposal", entity_id=proposal.id, action=f"exported_{format}", actor=user.email)
    session.commit()
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{base}.{format}"'})


@router.get("/{proposal_id}/audit")
def audit_trail(proposal_id: str, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    proposal = _get(session, proposal_id, user)
    wanted = (AuditLog.entity == "proposal") & (AuditLog.entity_id == proposal.id)
    if user.role != StaffRole.LECTURER:  # lecturers never see inquiries
        wanted |= (AuditLog.entity == "inquiry") & (AuditLog.entity_id == proposal.inquiry_id)
    rows = session.exec(
        select(AuditLog)
        .where(wanted)
        .order_by(AuditLog.id)
    ).all()
    return [{"entity": r.entity, "action": r.action, "actor": r.actor, "detail": r.detail, "createdAt": r.created_at} for r in rows]


def _week_changed(w: dict[str, Any]) -> bool:
    if w["topic"] != w.get("originalTopic", w["topic"]):
        return True
    due = sorted(x.lower() for x in split_due(w.get("due", "")))
    return due != sorted(x.lower() for x in split_due(w.get("originalDue", ""))) or w["hours"] != w["originalHours"]


def _clean_lines(values: list[str], max_len: int) -> list[str]:
    return [v.strip()[:max_len] for v in values if v.strip()]


def _merge_document(current: dict[str, Any], patch: DocumentPatch) -> dict[str, Any]:
    """Accept only editable fields; recompute `changed` per week and per assessment against the original.
    Moving an assessment to another week moves it in the week plan too (with up to ITEM_HOURS of workload),
    so the constraint check and the workload chart follow the edit."""
    incoming = patch.model_dump(by_alias=True, exclude_none=True, exclude={"weeks", "assessments"})
    doc = dict(current)
    for key in EDITABLE_DOC_FIELDS:
        if key in incoming:
            value = incoming[key]
            if key in ("objectives", "texts"):
                value = [x.strip() for x in value if x.strip()]
            if key == "courseName" and not value.strip():
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "The course needs a name.")
            doc[key] = value
    incoming_weeks = {w.id: w.model_dump(exclude_none=True) for w in patch.weeks}
    weeks = []
    for week in current["weeks"]:
        w = dict(week)
        w.pop("homework", None)
        changes = incoming_weeks.get(w["id"], {})
        for key in EDITABLE_WEEK_FIELDS:
            if key in changes:
                w[key] = changes[key] if key == "hours" else changes[key].strip()
        if "topic" in changes and not w["topic"]:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Week {w['week']} needs a topic.")
        weeks.append(w)

    assessments = [dict(a) for a in current["assessments"]]
    by_id = {a["id"]: a for a in assessments}
    for change in patch.assessments:
        a = by_id.get(change.id)
        if not a:
            continue
        old_date = a["date"]
        if change.week is not None and a["kind"] != "final_exam" and change.week != a["week"]:
            if not 1 <= change.week <= len(weeks):
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Week {change.week} is not in this syllabus.")
            _move_in_plan(weeks, a["name"], a["week"], change.week)
            move_assessment(a, change.week, doc["intake"], int(doc.get("classesPerWeek") or 2))
        if change.date is not None and change.date.strip() and change.date.strip() != old_date:
            a["date"] = change.date.strip()  # an explicit date wins over the recomputed one
        if change.scope is not None:
            a["scope"] = _clean_lines(change.scope, 300)
        if change.topics is not None:
            a["topics"] = _clean_lines(change.topics, 300)
        if change.details is not None:
            a["details"] = change.details.strip()
        mark_changed(a)
    legacy_date = incoming.get("finalExam", "").strip()
    if legacy_date and legacy_date != current.get("finalExam") and FINAL_EXAM_ID in by_id:
        by_id[FINAL_EXAM_ID]["date"] = legacy_date  # older clients edit the date here
        mark_changed(by_id[FINAL_EXAM_ID])
    if FINAL_EXAM_ID in by_id:
        doc["finalExam"] = by_id[FINAL_EXAM_ID]["date"]
    for w in weeks:
        w["changed"] = _week_changed(w)
    doc["weeks"], doc["assessments"] = weeks, assessments
    return doc


def _move_in_plan(weeks: list[dict[str, Any]], name: str, from_week: int, to_week: int) -> None:
    src, dst = weeks[from_week - 1], weeks[to_week - 1]
    items = split_due(src.get("due", ""))
    match = next((i for i in items if i.lower() == name.lower()), None)
    if match is None:
        return
    items.remove(match)
    src["due"] = " + ".join(items)
    dst["due"] = f"{dst['due']} + {match}" if dst.get("due") else match
    hours = min(ITEM_HOURS, max(0.0, float(src["hours"]) - 1))
    src["hours"] = round(float(src["hours"]) - hours, 1)
    dst["hours"] = round(float(dst["hours"]) + hours, 1)
