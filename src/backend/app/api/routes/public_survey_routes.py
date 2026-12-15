"""Survey answering (CLAUDE.md step 3). No identity is ever stored with a response.

- Students: no accounts. They open a per-inquiry link, or pick from the list of open student surveys.
- Lecturers: must be signed in with a lecturer account to open a lecturer survey; they see only
  open (ongoing) inquiries and can answer each once. Their answers are stored exactly like
  student answers: group tag + answers, nothing that identifies them.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, or_, select

from app.api.dependencies import Lecturers, optional_user
from app.core.database import get_session
from app.core.time_utils import now_iso, parse_iso, utc_now
from app.models import Course, Inquiry, InquiryStatus, RespondentGroup, StaffRole, StaffUser, SurveyQuestion, SurveyResponse
from app.schemas.api_inputs import SurveySubmitIn
from app.services.collection import duplicate_submission_guard as guard
from app.services.survey.question_set_builder import validate_answers

router = APIRouter(prefix="/api/public/surveys", tags=["public survey"])
lecturer_router = APIRouter(prefix="/api/lecturer", tags=["lecturer"])


def _resolve(session: Session, token: str) -> tuple[Inquiry, RespondentGroup]:
    inquiry = session.exec(
        select(Inquiry).where(or_(Inquiry.student_token == token, Inquiry.lecturer_token == token))
    ).first()
    if not inquiry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This survey link is not valid.")
    group = RespondentGroup.STUDENT if inquiry.student_token == token else RespondentGroup.LECTURER
    if group.value not in inquiry.audiences:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This survey link is not valid.")
    return inquiry, group


def _require_lecturer(user: StaffUser | None) -> StaffUser:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in with your lecturer account to answer this survey.")
    if user.role != StaffRole.LECTURER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only lecturer accounts can answer lecturer surveys.")
    return user


def _questions(session: Session, inquiry: Inquiry, group: RespondentGroup) -> list[dict]:
    rows = session.exec(
        select(SurveyQuestion)
        .where(SurveyQuestion.inquiry_id == inquiry.id, SurveyQuestion.group == group)
        .order_by(SurveyQuestion.position)
    ).all()
    return [{"key": q.key, "part": q.part, "kind": q.kind, "prompt": q.prompt, "options": q.options, "required": q.required} for q in rows]


def _is_open(inquiry: Inquiry) -> bool:
    return inquiry.status == InquiryStatus.ONGOING and bool(inquiry.deadline) and parse_iso(inquiry.deadline) > utc_now()


def _open_inquiries(session: Session, group: RespondentGroup) -> list[tuple[Inquiry, Course]]:
    rows = session.exec(select(Inquiry).where(Inquiry.status == InquiryStatus.ONGOING).order_by(Inquiry.deadline)).all()
    courses = {c.code: c for c in session.exec(select(Course))}
    return [(i, courses[i.course_code]) for i in rows if group.value in i.audiences and _is_open(i)]


def _listing(inquiry: Inquiry, course: Course, token: str) -> dict:
    return {"courseCode": course.code, "courseName": course.name, "intake": inquiry.intake,
            "deadline": inquiry.deadline, "token": token}


@router.get("")
def open_student_surveys(session: Session = Depends(get_session)):
    """Currently open student surveys. Only what a student needs to pick one: no counts, no results."""
    return [_listing(i, c, i.student_token) for i, c in _open_inquiries(session, RespondentGroup.STUDENT)]


@lecturer_router.get("/surveys")
def open_lecturer_surveys(session: Session = Depends(get_session), user: StaffUser = Lecturers):
    """Currently open lecturer surveys, and whether this lecturer already answered each."""
    return [
        _listing(i, c, i.lecturer_token) | {"submitted": guard.lecturer_participated(session, i.id, user.email)}
        for i, c in _open_inquiries(session, RespondentGroup.LECTURER)
    ]


@router.get("/{token}")
def get_survey(token: str, request: Request, session: Session = Depends(get_session),
               user: StaffUser | None = Depends(optional_user)):
    inquiry, group = _resolve(session, token)
    if group == RespondentGroup.LECTURER:
        lecturer = _require_lecturer(user)
        submitted = guard.lecturer_participated(session, inquiry.id, lecturer.email)
    else:
        submitted = guard.already_submitted(token, request.cookies)
    course = session.get(Course, inquiry.course_code)
    is_open = _is_open(inquiry)
    return {
        "courseCode": course.code,
        "courseName": course.name,
        "intake": inquiry.intake,
        "group": group.value,
        "status": inquiry.status.value,
        "open": is_open,
        "deadline": inquiry.deadline,
        "questions": _questions(session, inquiry, group) if is_open and not submitted else [],
        "alreadySubmitted": submitted,
    }


@router.post("/{token}", status_code=201)
def submit_survey(token: str, body: SurveySubmitIn, request: Request, response: Response,
                  session: Session = Depends(get_session), user: StaffUser | None = Depends(optional_user)):
    inquiry, group = _resolve(session, token)
    lecturer = _require_lecturer(user) if group == RespondentGroup.LECTURER else None
    if not _is_open(inquiry):
        raise HTTPException(status.HTTP_409_CONFLICT, "This survey is closed.")
    if lecturer:
        if guard.lecturer_participated(session, inquiry.id, lecturer.email):
            raise HTTPException(status.HTTP_409_CONFLICT, "You have already answered this survey.")
    elif guard.already_submitted(token, request.cookies):
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already submitted this survey from this browser.")
    answers, errors = validate_answers(_questions(session, inquiry, group), body.answers)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"errors": errors})
    # Counted after validation, so a form filled in wrongly does not use up the network's allowance.
    if not lecturer and guard.rate_limited(session, token, guard.client_ip(request)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many submissions from this network. Try again later.")
    # Only the group tag and answers are stored: no IP, cookie, account, user agent or timestamp precision beyond submission time.
    session.add(SurveyResponse(inquiry_id=inquiry.id, group=group, answers=answers, submitted_at=now_iso()))
    if lecturer:
        guard.record_lecturer_participation(session, inquiry.id, lecturer.email)
    try:
        session.commit()
    except IntegrityError as e:  # the same lecturer's other request got there first
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already answered this survey.") from e
    if not lecturer:
        response.set_cookie(guard.cookie_name(token), guard.cookie_value(token), max_age=60 * 60 * 24 * 180,
                            httponly=True, samesite="lax", secure=request.url.scheme == "https")
    return {"ok": True}
