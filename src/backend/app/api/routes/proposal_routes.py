"""Proposals: view, edit (human), approval workflow, export, audit trail."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlmodel import Session, delete, select, update

from app.api.dependencies import AnyStaff, Lecturers
from app.api.serializers import proposal_json
from app.core.audit import record_audit
from app.core.database import get_session
from app.core.time_utils import now_iso
from app.models import (
    AuditLog,
    Course,
    Inquiry,
    LlmCall,
    ProposalChange,
    ProposalReview,
    ProposalStatus,
    ScheduleProposal,
    StaffRole,
    StaffUser,
)
from app.schemas.api_inputs import DocumentPatch, ProposalActionIn, ProposalDocumentIn
from app.services.export.syllabus_docx_writer import build_docx
from app.services.export.syllabus_pdf_writer import build_pdf
from app.services.lifecycle.inquiry_lifecycle import draft_schedule, evaluate_inquiry
from app.services.llm.claude_agent import llm_session
from app.services.llm.llm_provider import get_agent_llm
from app.services.workflow.approval_workflow import WorkflowError, apply_transition, can_edit, can_view

router = APIRouter(prefix="/api/proposals", tags=["proposals"])

EDITABLE_DOC_FIELDS = ("courseName", "location", "purpose", "objectives", "texts", "finalExam")
EDITABLE_WEEK_FIELDS = ("date", "topic", "homework", "due", "hours")


def _get(session: Session, proposal_id: str, user: StaffUser) -> ScheduleProposal:
    proposal = session.get(ScheduleProposal, proposal_id)
    if not proposal or not can_view(proposal.status, user.role):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Proposal not found.")
    return proposal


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
    document = _merge_document(proposal.document, body.document)
    proposal.document = document
    proposal.updated_at = now_iso()
    session.add(proposal)
    record_audit(session, entity="proposal", entity_id=proposal.id, action="edited", actor=user.email,
                 detail={"changedWeeks": [w["week"] for w in document["weeks"] if w["changed"]]})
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
    inquiry = session.get(Inquiry, proposal.inquiry_id)
    course = session.get(Course, inquiry.course_code)
    decisions, _ = evaluate_inquiry(session, inquiry, course)
    if not any(d.fired for d in decisions):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The overload threshold was not reached, so there is nothing for the agent to rebalance.")
    reviews = session.exec(
        select(ProposalReview).where(ProposalReview.proposal_id == proposal.id, ProposalReview.comment != "")
        .order_by(ProposalReview.id.desc())
    ).all()
    comments = [{"role": r.actor_role, "comment": r.comment} for r in reviews if r.action in ("request_revision", "reject")][:5]
    with llm_session(session, "proposal", proposal.id):
        draft, method = draft_schedule(course, inquiry.intake, decisions, agent, comments)
    if method != "llm":
        session.commit()  # keep the audit record of the failed attempt
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The agent could not produce a revision this time. Try again or edit manually.")
    proposal.document = draft.document
    proposal.summary = draft.summary
    proposal.analysis = proposal.analysis | {"validatorWarnings": draft.warnings, "proposalMethod": method}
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
    before = proposal.status
    try:
        after = apply_transition(before, user.role, body.action, body.comment)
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
    if body.action == "submit" and before == ProposalStatus.REVISION_REQUESTED:
        proposal.revision += 1
    proposal.updated_at = now_iso()
    session.add(proposal)
    session.add(ProposalReview(proposal_id=proposal.id, from_status=before.value, to_status=after.value,
                               action=body.action, actor_email=user.email, actor_role=user.role.value,
                               comment=body.comment.strip(), created_at=now_iso()))
    record_audit(session, entity="proposal", entity_id=proposal.id, action=body.action, actor=user.email,
                 detail={"from": before.value, "to": after.value})
    session.commit()
    return proposal_json(session, proposal, user)


@router.get("/{proposal_id}/export")
def export(proposal_id: str, format: Literal["docx", "pdf"] = Query(...), session: Session = Depends(get_session),
           user: StaffUser = AnyStaff):
    proposal = _get(session, proposal_id, user)
    inquiry = session.get(Inquiry, proposal.inquiry_id)
    course = session.get(Course, inquiry.course_code)
    approved = proposal.status == ProposalStatus.APPROVED
    base = f"{course.code}_{inquiry.intake.replace('/', '-')}_syllabus{'' if approved else '_DRAFT'}"
    if format == "docx":
        content = build_docx(proposal.document, course, approved=approved, status=proposal.status.value)
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        content = build_pdf(proposal.document, approved=approved, status=proposal.status.value)
        media = "application/pdf"
    record_audit(session, entity="proposal", entity_id=proposal.id, action=f"exported_{format}", actor=user.email)
    session.commit()
    return Response(content, media_type=media, headers={"Content-Disposition": f'attachment; filename="{base}.{format}"'})


@router.get("/{proposal_id}/audit")
def audit_trail(proposal_id: str, session: Session = Depends(get_session), user: StaffUser = AnyStaff):
    proposal = _get(session, proposal_id, user)
    rows = session.exec(
        select(AuditLog)
        .where(
            ((AuditLog.entity == "proposal") & (AuditLog.entity_id == proposal.id))
            | ((AuditLog.entity == "inquiry") & (AuditLog.entity_id == proposal.inquiry_id))
        )
        .order_by(AuditLog.id)
    ).all()
    return [{"entity": r.entity, "action": r.action, "actor": r.actor, "detail": r.detail, "createdAt": r.created_at} for r in rows]


def _merge_document(current: dict[str, Any], patch: DocumentPatch) -> dict[str, Any]:
    """Accept only editable fields; recompute `changed` per week against the original."""
    incoming = patch.model_dump(by_alias=True, exclude_none=True, exclude={"weeks"})
    doc = dict(current)
    for key in EDITABLE_DOC_FIELDS:
        if key in incoming:
            value = incoming[key]
            if key in ("objectives", "texts"):
                value = [x.strip() for x in value if x.strip()]
            doc[key] = value
    incoming_weeks = {w.id: w.model_dump(exclude_none=True) for w in patch.weeks}
    weeks = []
    for week in current["weeks"]:
        w = dict(week)
        changes = incoming_weeks.get(w["id"], {})
        for key in EDITABLE_WEEK_FIELDS:
            if key in changes:
                w[key] = changes[key] if key == "hours" else changes[key].strip()
        w["changed"] = w["due"] != w["originalDue"] or w["hours"] != w["originalHours"]
        weeks.append(w)
    doc["weeks"] = weeks
    return doc
