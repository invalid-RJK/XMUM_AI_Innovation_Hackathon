"""Inquiry management. Admins set up and run inquiries; heads of department and registrars can view them.
Lecturers and students never see this API (see public_survey_routes)."""

import random

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, delete, select

from app.api.dependencies import InquiryManagers, InquiryViewers
from app.api.serializers import inquiry_json
from app.core.audit import record_audit
from app.core.database import get_session
from app.core.time_utils import now_iso
from app.models import (
    Course,
    Inquiry,
    InquiryStatus,
    LecturerParticipation,
    RespondentGroup,
    StaffRole,
    StaffUser,
    SurveyQuestion,
    SurveyResponse,
)
from app.schemas.api_inputs import DeadlineIn, InquiryCreateIn, QuestionsIn, SimulateIn
from app.seed.simulated_responses import simulate_answers
from app.services.analysis.feedback_analyzer import analyze_feedback
from app.services.lifecycle.inquiry_lifecycle import (
    LifecycleError,
    approve_questions,
    close_inquiry,
    create_inquiry,
    edit_questions,
    evaluate_inquiry,
    regenerate_questions,
    set_deadline,
)
from app.services.llm.claude_agent import llm_session
from app.services.llm.llm_provider import get_agent_llm
from app.services.survey.question_set_builder import QuestionSetError

router = APIRouter(prefix="/api/inquiries", tags=["inquiries"])


def _get(session: Session, inquiry_id: str) -> Inquiry:
    inquiry = session.get(Inquiry, inquiry_id)
    if not inquiry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Inquiry not found.")
    return inquiry


@router.get("")
def list_inquiries(session: Session = Depends(get_session), _: StaffUser = InquiryViewers):
    courses = {c.code: c for c in session.exec(select(Course))}
    rows = session.exec(select(Inquiry).order_by(Inquiry.created_at.desc())).all()
    return [inquiry_json(session, i, courses.get(i.course_code)) for i in rows]


@router.post("", status_code=201)
def create_inquiries(body: InquiryCreateIn, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    created = []
    agent = get_agent_llm()
    codes = list(dict.fromkeys(body.course_codes))
    if unknown := [c for c in codes if not session.get(Course, c)]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown course {', '.join(unknown)}.")
    for code in codes:
        course = session.get(Course, code)
        with llm_session(session, "course", code):  # Claude drafts the questions; an admin approves them
            created.append(create_inquiry(session, course, body.intake, list(body.audiences), user.email, agent))
        session.commit()  # one course at a time: the next draft must not hold this one's write lock
    return [inquiry_json(session, i) for i in created]


@router.get("/{inquiry_id}")
def get_inquiry(inquiry_id: str, session: Session = Depends(get_session), _: StaffUser = InquiryViewers):
    return inquiry_json(session, _get(session, inquiry_id))


@router.put("/{inquiry_id}/deadline")
def update_deadline(inquiry_id: str, body: DeadlineIn, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    inquiry = _get(session, inquiry_id)
    try:
        set_deadline(session, inquiry, body.deadline, user.email)
    except (LifecycleError, ValueError) as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    session.commit()
    return inquiry_json(session, inquiry)


@router.put("/{inquiry_id}/questions")
def update_questions(inquiry_id: str, body: QuestionsIn, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    """Replace one group's questions (admin edit). Resets the approval."""
    inquiry = _get(session, inquiry_id)
    try:
        edit_questions(session, inquiry, RespondentGroup(body.group), body.questions, user.email)
    except (LifecycleError, QuestionSetError) as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    session.commit()
    return inquiry_json(session, inquiry)


@router.post("/{inquiry_id}/questions/regenerate")
def redraft_questions(inquiry_id: str, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    """Draft the questions again (with Claude when configured). Resets the approval."""
    inquiry = _get(session, inquiry_id)
    try:
        with llm_session(session, "inquiry", inquiry.id):
            regenerate_questions(session, inquiry, user.email, get_agent_llm())
    except LifecycleError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    session.commit()
    return inquiry_json(session, inquiry)


@router.post("/{inquiry_id}/questions/approve")
def approve(inquiry_id: str, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    inquiry = _get(session, inquiry_id)
    try:
        approve_questions(session, inquiry, user.email)
    except LifecycleError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    session.commit()
    return inquiry_json(session, inquiry)


@router.post("/{inquiry_id}/close")
def close_now(inquiry_id: str, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    inquiry = _get(session, inquiry_id)
    try:
        proposal = close_inquiry(session, inquiry, user.email, get_agent_llm())
    except LifecycleError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    session.commit()
    return {"inquiry": inquiry_json(session, inquiry), "proposalId": proposal.id}


@router.delete("/{inquiry_id}", status_code=204)
def delete_inquiry(inquiry_id: str, session: Session = Depends(get_session), user: StaffUser = InquiryManagers):
    inquiry = _get(session, inquiry_id)
    if inquiry.status == InquiryStatus.CLOSED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Closed inquiries are kept for the audit trail.")
    session.exec(delete(SurveyResponse).where(SurveyResponse.inquiry_id == inquiry_id))
    session.exec(delete(LecturerParticipation).where(LecturerParticipation.inquiry_id == inquiry_id))
    session.exec(delete(SurveyQuestion).where(SurveyQuestion.inquiry_id == inquiry_id))
    session.delete(inquiry)
    record_audit(session, entity="inquiry", entity_id=inquiry_id, action="deleted", actor=user.email)
    session.commit()


@router.get("/{inquiry_id}/results")
def results(inquiry_id: str, session: Session = Depends(get_session), _: StaffUser = InquiryViewers):
    """Live aggregates + trigger preview. Groups under the response minimum are suppressed."""
    inquiry = _get(session, inquiry_id)
    course = session.get(Course, inquiry.course_code)
    decisions, answers = evaluate_inquiry(session, inquiry, course)
    analysis = analyze_feedback(decisions, answers, len(course.plan))
    return {"inquiryId": inquiry.id, **analysis}


@router.get("/{inquiry_id}/questions")
def questions(inquiry_id: str, session: Session = Depends(get_session), _: StaffUser = InquiryViewers):
    rows = session.exec(
        select(SurveyQuestion).where(SurveyQuestion.inquiry_id == inquiry_id).order_by(SurveyQuestion.group, SurveyQuestion.position)
    ).all()
    out: dict[str, list] = {"student": [], "lecturer": []}
    for q in rows:
        out[q.group.value].append({"key": q.key, "part": q.part, "kind": q.kind, "prompt": q.prompt, "options": q.options, "required": q.required})
    return out


@router.post("/{inquiry_id}/simulate-responses")
def simulate_responses(inquiry_id: str, body: SimulateIn, session: Session = Depends(get_session),
                       user: StaffUser = InquiryManagers):
    """Demo helper: add simulated anonymous responses to an ongoing inquiry."""
    if user.role != StaffRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can add simulated responses.")
    inquiry = _get(session, inquiry_id)
    if inquiry.status != InquiryStatus.ONGOING:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only ongoing inquiries accept responses.")
    if body.group not in inquiry.audiences:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"This inquiry does not survey {body.group}s.")
    course = session.get(Course, inquiry.course_code)
    asked = questions(inquiry_id, session)[body.group]
    for answers in simulate_answers(course, body.group, body.count, random.Random(), asked):
        session.add(SurveyResponse(inquiry_id=inquiry.id, group=RespondentGroup(body.group), answers=answers, submitted_at=now_iso()))
    record_audit(session, entity="inquiry", entity_id=inquiry.id, action="simulated_responses", actor=user.email,
                 detail={"group": body.group, "count": body.count})
    session.commit()
    return inquiry_json(session, inquiry)
