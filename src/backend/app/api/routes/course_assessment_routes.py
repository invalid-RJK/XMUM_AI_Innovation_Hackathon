"""Course assessments: draft from a proposed syllabus, edit, and send to the head of department for approval.

Admins prepare them and the head of department decides. They contain exam questions and answers, so registrars see
only approved ones, and lecturers and students never see them.
"""

import logging
import uuid
from copy import deepcopy
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlmodel import Session, select, update

from app.api.dependencies import CourseEditors, InquiryViewers
from app.api.serializers import course_json
from app.core.audit import record_audit
from app.core.database import get_session
from app.core.time_utils import now_iso
from app.models import (
    AssessmentPlan,
    AssessmentPlanReview,
    AssessmentPlanStatus,
    Course,
    Inquiry,
    ProposalStatus,
    ScheduleProposal,
    StaffRole,
    StaffUser,
)
from app.schemas.api_inputs import AssessmentActionIn, AssessmentItemsIn, AssessmentKindIn, AssessmentSourceIn
from app.services.assessments.assessment_drafter import (
    KIND_NAMES,
    MARKED_BY_QUESTION,
    new_item,
    outline,
    problems,
    scope_of,
    write_contents,
)
from app.services.export.assessment_docx_writer import build_assessment_docx
from app.services.llm.claude_agent import llm_session
from app.services.llm.llm_provider import get_agent_llm
from app.services.storage.file_storage import get_storage

log = logging.getLogger("momosaai.assessments")
router = APIRouter(prefix="/api/course-assessments", tags=["course assessments"])
EDITABLE = (AssessmentPlanStatus.DRAFT, AssessmentPlanStatus.CHANGES_REQUESTED)
# action: (role, statuses it starts from, resulting status, comment required)
ACTIONS = {
    "submit": (StaffRole.ADMIN, EDITABLE, AssessmentPlanStatus.DEPT_REVIEW, False),
    "approve": (StaffRole.DEPT_HEAD, (AssessmentPlanStatus.DEPT_REVIEW,), AssessmentPlanStatus.APPROVED, False),
    "request_changes": (StaffRole.DEPT_HEAD, (AssessmentPlanStatus.DEPT_REVIEW,), AssessmentPlanStatus.CHANGES_REQUESTED, True),
}


def _course(session: Session, code: str) -> Course:
    course = session.get(Course, code)
    if not course:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found.")
    return course


def _visible(plan: AssessmentPlan, user: StaffUser) -> bool:
    return user.role != StaffRole.REGISTRAR or plan.status == AssessmentPlanStatus.APPROVED


def _current(session: Session, code: str, user: StaffUser | None = None) -> AssessmentPlan | None:
    """The newest version of a course's assessments (that `user` may see)."""
    plans = session.exec(select(AssessmentPlan).where(AssessmentPlan.course_code == code)
                         .order_by(AssessmentPlan.version.desc(), AssessmentPlan.created_at.desc())).all()
    return next((p for p in plans if user is None or _visible(p, user)), None)


def _editable(session: Session, plan_id: str) -> AssessmentPlan:
    plan = session.get(AssessmentPlan, plan_id)
    if not plan:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessments not found.")
    if plan.status not in EDITABLE or _current(session, plan.course_code).id != plan.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "These assessments can no longer be edited. Reload the page.")
    return plan


def _claim(session: Session, plan: AssessmentPlan, allowed: tuple[AssessmentPlanStatus, ...], expected: str, **values: Any) -> None:
    """Write only if the row is still as this request read it, so a save cannot slip in after a submit or
    overwrite someone else's save."""
    done = session.exec(
        update(AssessmentPlan)
        .where(AssessmentPlan.id == plan.id, AssessmentPlan.status.in_(allowed), AssessmentPlan.updated_at == expected)
        .values(updated_at=now_iso(), **values).execution_options(synchronize_session=False)
    ).rowcount
    if done != 1:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Someone else just changed these assessments. Reload and try again.")


def _reviews(session: Session, plan_id: str) -> list[AssessmentPlanReview]:
    return list(session.exec(select(AssessmentPlanReview).where(AssessmentPlanReview.plan_id == plan_id)
                             .order_by(AssessmentPlanReview.id)))


def _plan_json(session: Session, plan: AssessmentPlan, user: StaffUser) -> dict[str, Any]:
    session.refresh(plan)
    return {
        "id": plan.id, "courseCode": plan.course_code, "version": plan.version, "status": plan.status.value,
        "source": plan.source, "sourceFilename": plan.source_filename, "weeks": plan.weeks, "items": plan.items,
        "problems": problems(plan.items), "canEdit": user.role == StaffRole.ADMIN and plan.status in EDITABLE,
        "allowedActions": [a for a, (role, froms, _, _) in ACTIONS.items() if user.role == role and plan.status in froms],
        "reviews": [{"action": r.action, "actorEmail": r.actor_email, "actorRole": r.actor_role, "comment": r.comment,
                     "createdAt": r.created_at} for r in _reviews(session, plan.id)],
        "agentAvailable": get_agent_llm() is not None, "updatedAt": plan.updated_at,
    }


@router.get("")
def list_courses(session: Session = Depends(get_session), user: StaffUser = InquiryViewers):
    """Every course with a short summary of its current assessments (no questions or answers)."""
    out = []
    for course in session.exec(select(Course).order_by(Course.code)):
        plan = _current(session, course.code, user)
        kinds: dict[str, int] = {}
        for i in plan.items if plan else []:
            kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
        out.append(course_json(course) | {"assessments": plan and {
            "status": plan.status.value, "version": plan.version, "kinds": kinds, "updatedAt": plan.updated_at}})
    return out


@router.get("/{code}")
def course_assessments(code: str, session: Session = Depends(get_session), user: StaffUser = InquiryViewers):
    course = _course(session, code)
    plan = _current(session, code, user)
    return {"course": course_json(course), "plan": _plan_json(session, plan, user) if plan else None}


def _portal_source(session: Session, course: Course) -> tuple[str, list[dict[str, Any]], dict[str, str]]:
    """(source, weeks, dates): the course's newest approved proposal, or else its syllabus on file."""
    proposal = session.exec(
        select(ScheduleProposal).join(Inquiry, Inquiry.id == ScheduleProposal.inquiry_id)
        .where(Inquiry.course_code == course.code, ScheduleProposal.status == ProposalStatus.APPROVED)
        .order_by(ScheduleProposal.updated_at.desc())
    ).first()
    if not proposal:
        return "course", course.plan, {}
    document = proposal.document
    dates = {a["name"].lower(): a["date"] for a in document.get("assessments", [])}
    return "proposal", document["weeks"], dates


@router.post("/{code}", status_code=201)
def draft_assessments(code: str, body: AssessmentSourceIn, session: Session = Depends(get_session), user: StaffUser = CourseEditors):
    """Draft a new version from an uploaded proposed syllabus, or from what the portal already has."""
    course = _course(session, code)
    current = _current(session, code)
    if current and current.status == AssessmentPlanStatus.DEPT_REVIEW:
        raise HTTPException(status.HTTP_409_CONFLICT, f"The assessments of {code} are with the head of department. Wait for the decision first.")
    if body.plan:
        source, plan, dates = "upload", [w.model_dump() for w in body.plan], {k.lower(): v for k, v in body.dates.items()}
        if [w["week"] for w in plan] != list(range(1, len(plan) + 1)):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Weeks must be numbered 1..N in order.")
    else:
        source, plan, dates = _portal_source(session, course)
    started_from = current and (current.id, current.updated_at)
    items = outline(plan, dates)
    if len(items) > 40:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This syllabus lists more than 40 assessments. Check the weekly plan.")
    with llm_session(session, "course", code):
        write_contents(items, items, course, get_agent_llm())
    # Drafting can take minutes. The row lock makes parallel drafts of one course take turns here, and only the
    # first is kept: a later one would hide a version that was edited or submitted meanwhile.
    session.exec(select(Course).where(Course.code == code).with_for_update()).one()
    current = _current(session, code)
    if current:
        session.refresh(current)
    if (current and (current.id, current.updated_at)) != started_from:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"The assessments of {code} changed while this draft was written. Reload the page.")
    now = now_iso()
    row = AssessmentPlan(id=uuid.uuid4().hex[:10], course_code=code, version=current.version + 1 if current else 1, source=source,
                         source_filename=body.filename if body.plan else None, items=items, created_by=user.email,
                         weeks=[{"week": w["week"], "topic": w["topic"]} for w in plan], created_at=now, updated_at=now)
    session.add(row)
    record_audit(session, entity="assessment_plan", entity_id=row.id, action="drafted", actor=user.email,
                 detail={"course": code, "source": source, "items": len(items), "byClaude": sum(i["method"] == "llm" for i in items)})
    session.commit()
    if body.upload_id:
        _delete_unused_upload(session, body.upload_id)
    return _plan_json(session, row, user)


def _delete_unused_upload(session: Session, upload_id: str) -> None:
    """The assessments do not need the uploaded file; only a course saved from it does (its DOCX export)."""
    keys = [f"uploads/{upload_id}{suffix}" for suffix in (".docx", ".pdf", ".name")]
    if session.exec(select(Course).where(Course.source_key.in_(keys))).first():
        return
    try:
        for key in keys:
            if get_storage().exists(key):
                get_storage().delete(key)
    except Exception:  # cleaning up must never fail the request
        log.exception("Could not delete upload %s", upload_id)


@router.get("/plans/{plan_id}/export")
def export_plan(plan_id: str, answers: bool = False, session: Session = Depends(get_session), user: StaffUser = InquiryViewers):
    """Word file of every assessment: the papers for students, or with `answers` the marking guide for staff."""
    plan = session.get(AssessmentPlan, plan_id)
    if not plan or not _visible(plan, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessments not found.")
    approved = plan.status == AssessmentPlanStatus.APPROVED
    course = _course(session, plan.course_code)
    content = build_assessment_docx(course.code, course.name, plan.items, answers=answers, approved=approved)
    name = f"{course.code}_v{plan.version}_{'marking_guide' if answers else 'assessments'}{'' if approved else '_DRAFT'}.docx"
    record_audit(session, entity="assessment_plan", entity_id=plan.id, action="exported", actor=user.email, detail={"answers": answers})
    session.commit()
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.put("/plans/{plan_id}")
def save_items(plan_id: str, body: AssessmentItemsIn, session: Session = Depends(get_session), user: StaffUser = CourseEditors):
    plan = _editable(session, plan_id)
    known = {i["id"]: i for i in plan.items}
    items = []
    for incoming in body.items:
        item = incoming.model_dump()
        before = known.pop(item["id"], None)
        if before is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown or repeated assessment. Reload the page.")
        if item["week"] is not None and item["week"] > len(plan.weeks):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Week {item['week']} is not in this syllabus.")
        item["scope"] = [s.strip() for s in item["scope"] if s.strip()]
        if item["kind"] not in MARKED_BY_QUESTION:
            for q in item["questions"]:
                q["marks"] = 0
        same = all(before[k] == item[k] for k in ("instructions", "questions", "criteria"))
        items.append(item | {"method": before["method"] if same else "edited"})
    _claim(session, plan, EDITABLE, body.updated_at, items=items)
    record_audit(session, entity="assessment_plan", entity_id=plan.id, action="edited", actor=user.email, detail={"items": len(items)})
    session.commit()
    return _plan_json(session, plan, user)


def _comments(session: Session, plan: AssessmentPlan) -> list[str]:
    return [r.comment for r in _reviews(session, plan.id) if r.action == "request_changes"][-3:]


@router.post("/plans/{plan_id}/items", status_code=201)
def add_item(plan_id: str, body: AssessmentKindIn, session: Session = Depends(get_session), user: StaffUser = CourseEditors):
    """Add an assessment the syllabus does not list, drafted like the others. Its share of the grade starts at 0."""
    plan = _editable(session, plan_id)
    expected, items = plan.updated_at, deepcopy(plan.items)
    if len(items) >= 40:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A course has at most 40 assessments.")
    number = sum(i["kind"] == body.kind for i in items) + 1
    name = KIND_NAMES[body.kind] + (f" {number}" if number > 1 or body.kind in ("quiz", "assignment") else "")
    next_id = max((int(i["id"][1:]) for i in items), default=0) + 1
    item = new_item(f"a{next_id}", body.kind, name, None if body.kind == "final_exam" else len(plan.weeks))
    item["scope"] = scope_of(body.kind, item["week"], plan.weeks, items)
    return _write_one(session, plan, user, item, [*items, item], expected, "item_added")


@router.post("/plans/{plan_id}/items/{item_id}/redraft")
def redraft_item(plan_id: str, item_id: str, session: Session = Depends(get_session), user: StaffUser = CourseEditors):
    """Write one assessment's questions, answers and criteria again, following the head of department's comments."""
    plan = _editable(session, plan_id)
    expected, items = plan.updated_at, deepcopy(plan.items)
    item = next((i for i in items if i["id"] == item_id), None)
    if not item:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found.")
    return _write_one(session, plan, user, item, items, expected, "item_redrafted")


def _write_one(session: Session, plan: AssessmentPlan, user: StaffUser, item: dict[str, Any], items: list[dict[str, Any]],
               expected: str, action: str) -> dict[str, Any]:
    agent = get_agent_llm()
    before = deepcopy(item)
    with llm_session(session, "assessment_plan", plan.id):
        write_contents([item], items, _course(session, plan.course_code), agent, _comments(session, plan))
    if agent is not None and item["method"] != "llm" and before["questions"]:
        session.commit()  # keep the audit record of the failed attempt, and the assessment as it was
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The agent could not redraft this assessment. It is unchanged; try again or edit it.")
    _claim(session, plan, EDITABLE, expected, items=items)
    record_audit(session, entity="assessment_plan", entity_id=plan.id, action=action, actor=user.email,
                 detail={"item": item["name"], "method": item["method"]})
    session.commit()
    return _plan_json(session, plan, user)


@router.post("/plans/{plan_id}/actions")
def act(plan_id: str, body: AssessmentActionIn, session: Session = Depends(get_session), user: StaffUser = InquiryViewers):
    plan = session.get(AssessmentPlan, plan_id)
    if not plan or not _visible(plan, user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessments not found.")
    role, froms, to, comment_required = ACTIONS[body.action]
    if user.role != role:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot do this.")
    if plan.status not in froms or _current(session, plan.course_code).id != plan.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "These assessments are not at that stage any more. Reload the page.")
    comment = body.comment.strip()
    if comment_required and not comment:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Add a comment that says what should change.")
    if body.action == "submit" and (missing := problems(plan.items)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, {"errors": missing})
    # The decision is about the version the person has on screen.
    _claim(session, plan, froms, body.updated_at, status=to)
    session.add(AssessmentPlanReview(plan_id=plan.id, action=body.action, actor_email=user.email, actor_role=user.role.value,
                                     comment=comment, created_at=now_iso()))
    record_audit(session, entity="assessment_plan", entity_id=plan.id, action=body.action, actor=user.email,
                 detail={"course": plan.course_code, "to": to.value})
    session.commit()
    return _plan_json(session, plan, user)
