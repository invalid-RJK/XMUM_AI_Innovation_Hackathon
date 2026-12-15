"""Turn DB rows into camelCase JSON for the frontend."""

from typing import Any

from sqlmodel import Session, func, select

from app.core.config import settings
from app.models import (
    Course,
    Inquiry,
    ProposalChange,
    ProposalReview,
    ProposalStatus,
    RespondentGroup,
    ScheduleProposal,
    StaffUser,
    SurveyResponse,
)
from app.services.llm.llm_provider import get_agent_llm
from app.services.proposal.assessment_plan import ensure_assessment_plan
from app.services.proposal.schedule_constraint_validator import check_document
from app.services.trigger.overload_trigger_engine import EVALUATED_GROUP
from app.services.workflow.approval_workflow import allowed_transitions, can_edit, stage_owner


def user_json(u: StaffUser) -> dict[str, Any]:
    return {"email": u.email, "name": u.name, "role": u.role.value}


def course_json(c: Course, detail: bool = False) -> dict[str, Any]:
    out = {
        "code": c.code,
        "name": c.name,
        "location": c.location,
        "credits": c.credits,
        "totalHours": c.total_hours,
        "classesPerWeek": c.classes_per_week,
        "classMinutes": c.class_minutes,
        "enrolledStudents": c.enrolled_students,
        "teachingStaff": c.teaching_staff,
        "weeks": len(c.plan),
        "sourceFilename": c.source_filename,
        "sourceKind": c.source_kind,
    }
    if detail:
        out |= {
            "purpose": c.purpose,
            "objectives": c.objectives,
            "texts": c.texts,
            "plan": c.plan,
            "holidayWeeks": c.holiday_weeks,
        }
    return out


def response_count(session: Session, inquiry_id: str) -> int:
    return session.exec(select(func.count()).select_from(SurveyResponse).where(
        SurveyResponse.inquiry_id == inquiry_id, SurveyResponse.group == RespondentGroup.LECTURER)).one()


def survey_link(token: str) -> str:
    return f"{settings.public_app_url}/s/{token}"


def inquiry_json(session: Session, i: Inquiry, course: Course | None = None) -> dict[str, Any]:
    course = course or session.get(Course, i.course_code)
    proposal = session.exec(select(ScheduleProposal).where(ScheduleProposal.inquiry_id == i.id)).first()
    return {
        "id": i.id,
        "courseCode": i.course_code,
        "courseName": course.name if course else i.course_code,
        "intake": i.intake,
        "status": i.status.value,
        "createdAt": i.created_at,
        "createdBy": i.created_by,
        "launchedAt": i.launched_at,
        "deadline": i.deadline,
        "closedAt": i.closed_at,
        "threshold": {"baseline": i.baseline, "fraction": i.fraction, "minResponses": i.min_responses},
        "invited": i.invited_lecturers,
        "responses": response_count(session, i.id),
        "surveyLink": survey_link(i.lecturer_token),
        "questions": {
            "source": i.questions_source,
            "approvedAt": i.questions_approved_at,
            "approvedBy": i.questions_approved_by,
        },
        "proposalId": proposal.id if proposal else None,
        "proposalStatus": proposal.status.value if proposal else None,
    }


def evaluated_analysis(analysis: dict[str, Any]) -> dict[str, Any]:
    """Plans drafted while there was a student survey keep its results in the database; leave them out."""
    if set(analysis.get("groups", {})) <= {EVALUATED_GROUP}:
        return analysis
    out = {k: v for k, v in analysis.items() if k not in ("overview", "weekMentions")}  # written about both groups
    out["groups"] = {g: v for g, v in analysis["groups"].items() if g == EVALUATED_GROUP}
    out["survey"] = {g: v for g, v in (analysis.get("survey") or {}).items() if g == EVALUATED_GROUP}
    out["themes"] = [t for t in analysis.get("themes", []) if t.get("groups") == [EVALUATED_GROUP]]
    return out


def proposal_json(session: Session, p: ScheduleProposal, user: StaffUser) -> dict[str, Any]:
    inquiry = session.get(Inquiry, p.inquiry_id)
    course = session.get(Course, inquiry.course_code)
    changes = session.exec(select(ProposalChange).where(ProposalChange.proposal_id == p.id)).all()
    reviews = session.exec(
        select(ProposalReview).where(ProposalReview.proposal_id == p.id).order_by(ProposalReview.id)
    ).all()
    return {
        "id": p.id,
        "inquiryId": p.inquiry_id,
        "status": p.status.value,
        "approved": p.status == ProposalStatus.APPROVED,
        "revision": p.revision,
        "document": ensure_assessment_plan(p.document, course),
        "summary": p.summary,
        "triggered": p.triggered,
        "analysis": evaluated_analysis(p.analysis),
        "warnings": check_document(course.plan, p.document.get("weeks", []), course.holiday_weeks),
        "changes": [
            {"item": c.item, "fromWeek": c.from_week, "toWeek": c.to_week, "hours": c.hours, "rationale": c.rationale}
            for c in changes
        ],
        "reviews": [
            {
                "fromStatus": r.from_status,
                "toStatus": r.to_status,
                "action": r.action,
                "actorEmail": r.actor_email,
                "actorRole": r.actor_role,
                "comment": r.comment,
                "createdAt": r.created_at,
            }
            for r in reviews
        ],
        "allowedActions": [
            {"action": t.action, "toStatus": t.to_status.value, "commentRequired": t.comment_required}
            for t in allowed_transitions(p.status, user.role)
        ],
        "canEdit": can_edit(p.status, user.role),
        "agentAvailable": get_agent_llm() is not None,
        "stageOwner": stage_owner(p.status),
        "sourceKind": course.source_kind,
        "createdAt": p.created_at,
        "updatedAt": p.updated_at,
    }
