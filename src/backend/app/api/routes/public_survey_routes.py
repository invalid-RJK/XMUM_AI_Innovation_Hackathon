"""Survey answering (step 3), for signed-in lecturers only. No identity is ever stored with a response.

They see only open (ongoing) inquiries and can answer each once. The sign-in is used for that check alone:
a response is stored as group tag + answers, with nothing that identifies the lecturer.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.api.dependencies import Lecturers, optional_user
from app.core.database import get_session
from app.core.time_utils import now_iso, parse_iso, utc_now
from app.models import Course, Inquiry, InquiryStatus, RespondentGroup, StaffRole, StaffUser, SurveyResponse
from app.schemas.api_inputs import SurveySubmitIn
from app.services.collection import duplicate_submission_guard as guard
from app.services.lifecycle.inquiry_lifecycle import survey_questions
from app.services.survey.question_set_builder import validate_answers

router = APIRouter(prefix="/api/public/surveys", tags=["survey"])
lecturer_router = APIRouter(prefix="/api/lecturer", tags=["lecturer"])


def _resolve(session: Session, token: str) -> Inquiry:
    inquiry = session.exec(select(Inquiry).where(Inquiry.lecturer_token == token)).first()
    if not inquiry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This survey link is not valid.")
    return inquiry


def _require_lecturer(user: StaffUser | None) -> StaffUser:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in with your lecturer account to answer this survey.")
    if user.role != StaffRole.LECTURER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only lecturer accounts can answer surveys.")
    return user


def _questions(session: Session, inquiry: Inquiry) -> list[dict]:
    return [{"key": q.key, "part": q.part, "kind": q.kind, "prompt": q.prompt, "options": q.options, "required": q.required}
            for q in survey_questions(session, inquiry.id)]


def _is_open(inquiry: Inquiry) -> bool:
    return inquiry.status == InquiryStatus.ONGOING and bool(inquiry.deadline) and parse_iso(inquiry.deadline) > utc_now()


@lecturer_router.get("/surveys")
def open_surveys(session: Session = Depends(get_session), user: StaffUser = Lecturers):
    """Currently open surveys, and whether this lecturer already answered each. No counts, no results."""
    rows = session.exec(select(Inquiry).where(Inquiry.status == InquiryStatus.ONGOING).order_by(Inquiry.deadline)).all()
    courses = {c.code: c for c in session.exec(select(Course))}
    return [
        {"courseCode": i.course_code, "courseName": courses[i.course_code].name, "intake": i.intake, "deadline": i.deadline,
         "token": i.lecturer_token, "submitted": guard.lecturer_participated(session, i.id, user.email)}
        for i in rows if _is_open(i) and survey_questions(session, i.id)  # older ones could ask students only
    ]


@router.get("/{token}")
def get_survey(token: str, session: Session = Depends(get_session), user: StaffUser | None = Depends(optional_user)):
    inquiry = _resolve(session, token)
    submitted = guard.lecturer_participated(session, inquiry.id, _require_lecturer(user).email)
    course = session.get(Course, inquiry.course_code)
    questions = _questions(session, inquiry)
    is_open = _is_open(inquiry) and bool(questions)
    return {
        "courseCode": course.code,
        "courseName": course.name,
        "intake": inquiry.intake,
        "status": inquiry.status.value,
        "open": is_open,
        "deadline": inquiry.deadline,
        "questions": questions if is_open and not submitted else [],
        "alreadySubmitted": submitted,
    }


@router.post("/{token}", status_code=201)
def submit_survey(token: str, body: SurveySubmitIn, session: Session = Depends(get_session),
                  user: StaffUser | None = Depends(optional_user)):
    inquiry = _resolve(session, token)
    lecturer = _require_lecturer(user)
    if not _is_open(inquiry):
        raise HTTPException(status.HTTP_409_CONFLICT, "This survey is closed.")
    questions = _questions(session, inquiry)
    if not questions:
        raise HTTPException(status.HTTP_409_CONFLICT, "This survey has no questions for lecturers.")
    if guard.lecturer_participated(session, inquiry.id, lecturer.email):
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already answered this survey.")
    answers, errors = validate_answers(questions, body.answers)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"errors": errors})
    # Only the group tag and answers are stored: no account, IP, user agent or timestamp precision beyond submission time.
    session.add(SurveyResponse(inquiry_id=inquiry.id, group=RespondentGroup.LECTURER, answers=answers, submitted_at=now_iso()))
    guard.record_lecturer_participation(session, inquiry.id, lecturer.email)
    try:
        session.commit()
    except IntegrityError as e:  # the same lecturer's other request got there first
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already answered this survey.") from e
    return {"ok": True}
