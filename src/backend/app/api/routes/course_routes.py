"""Courses and syllabus ingest (CLAUDE.md step 1). Admin only for changes."""

import logging
import re
import uuid
from pathlib import PurePath

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlmodel import Session, select

from app.api.dependencies import CourseEditors, InquiryViewers
from app.api.serializers import course_json
from app.core.audit import record_audit
from app.core.config import settings
from app.core.database import get_session
from app.core.time_utils import now_iso
from app.models import Course, Inquiry, InquiryStatus, ProposalStatus, ScheduleProposal, StaffUser
from app.schemas.api_inputs import CourseUpsertIn
from app.services.ingest.document_text_extractor import UnsupportedDocumentError, extract_document
from app.services.ingest.llm_syllabus_extractor import extract_syllabus
from app.services.ingest.syllabus_structure_parser import assessment_dates
from app.services.llm.claude_agent import llm_session
from app.services.llm.llm_provider import get_agent_llm
from app.services.proposal.assessment_plan import default_class_minutes
from app.services.storage.file_storage import get_storage

log = logging.getLogger("momosaai.ingest")
router = APIRouter(prefix="/api", tags=["courses"])
# Vercel Functions accept request bodies up to 4.5 MB; stay under it with multipart overhead.
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
ALLOWED_SUFFIXES = {".docx", ".pdf"}
CONTENT_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
}
UPLOAD_ID = re.compile(r"^[0-9a-f]{32}$")


@router.get("/courses")
def list_courses(session: Session = Depends(get_session), _: StaffUser = InquiryViewers):
    return [course_json(c) for c in session.exec(select(Course).order_by(Course.code))]


@router.get("/courses/{code}")
def get_course(code: str, session: Session = Depends(get_session), _: StaffUser = InquiryViewers):
    course = session.get(Course, code)
    if not course:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Course not found.")
    return course_json(course, detail=True)


@router.post("/syllabi/parse")
def parse_uploaded_syllabus(file: UploadFile, session: Session = Depends(get_session), user: StaffUser = CourseEditors):
    """Upload a syllabus and get a structured preview to review before saving."""
    filename = PurePath(file.filename or "syllabus").name
    suffix = PurePath(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload a .docx or .pdf syllabus.")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "File is larger than 4 MB.")
    upload_id = uuid.uuid4().hex
    try:
        document = extract_document(data, suffix)
    except UnsupportedDocumentError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    except Exception as e:  # corrupt / encrypted documents
        log.warning("Unreadable upload: %s", e)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "Could not read this document. It may be damaged or password-protected; save a new copy and try again.") from e
    with llm_session(session, "upload", upload_id, settings.llm_ingest_seconds):
        parsed, method = extract_syllabus(document, filename, get_agent_llm())
    session.commit()  # LLM audit records

    # Keep the original only once it parsed, so export can edit it in place after the course is saved.
    storage = get_storage()
    storage.put(f"uploads/{upload_id}{suffix}", data, CONTENT_TYPES[suffix])
    storage.put(f"uploads/{upload_id}.name", filename.encode(), "text/plain; charset=utf-8")

    return {
        "uploadId": upload_id,
        "filename": filename,
        "kind": suffix.lstrip("."),
        "method": method,
        "semesterLine": parsed.semester_line,
        "finalExamLabel": parsed.final_exam_label,
        "warnings": document.warnings + parsed.warnings,
        "dates": assessment_dates(document) | ({"Final exam": parsed.final_exam_label} if parsed.final_exam_label else {}),
        "course": {
            "code": parsed.code,
            "name": parsed.name,
            "location": parsed.location,
            "credits": parsed.credits,
            "totalHours": parsed.credits * 14,
            "classesPerWeek": parsed.classes_per_week or 2,
            "classMinutes": parsed.class_minutes or default_class_minutes(parsed.credits, parsed.classes_per_week or 2),
            "purpose": parsed.purpose,
            "objectives": parsed.objectives,
            "texts": parsed.texts,
            "plan": [{k: w[k] for k in ("week", "topic", "homework", "due", "hours")} for w in parsed.plan],
            "holidayWeeks": [],
            "enrolledStudents": 80,
            "teachingStaff": 4,
        },
    }


def _require_not_in_use(session: Session, code: str) -> None:
    """Survey questions, the running survey and undecided proposals are built on the course's week plan,
    so it must not change under them."""
    inquiries = session.exec(select(Inquiry).where(Inquiry.course_code == code)).all()
    if any(i.status != InquiryStatus.CLOSED for i in inquiries):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"{code} has a planned or ongoing inquiry. Close or delete it before replacing the syllabus.")
    decided = (ProposalStatus.APPROVED, ProposalStatus.REJECTED)
    ids = [i.id for i in inquiries]
    if ids and session.exec(select(ScheduleProposal).where(ScheduleProposal.inquiry_id.in_(ids),
                                                          ScheduleProposal.status.not_in(decided))).first():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"{code} has a proposal still under review. Approve or reject it before replacing the syllabus.")


@router.post("/courses")
def upsert_course(body: CourseUpsertIn, session: Session = Depends(get_session), user: StaffUser = CourseEditors):
    """Create or replace a course from a reviewed (possibly edited) ingest preview."""
    weeks = [w.week for w in body.plan]
    if weeks != list(range(1, len(weeks) + 1)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Weeks must be numbered 1..N in order.")
    _require_not_in_use(session, body.code)
    course = session.get(Course, body.code) or Course(code=body.code, name=body.name, created_at=now_iso())
    data = body.model_dump(exclude={"upload_id", "code"})
    data["plan"] = [w.model_dump() for w in body.plan]
    for key, value in data.items():
        setattr(course, key, value)
    if body.upload_id:
        if not UPLOAD_ID.match(body.upload_id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid upload id.")
        storage = get_storage()
        key = next((f"uploads/{body.upload_id}{sfx}" for sfx in sorted(ALLOWED_SUFFIXES)
                    if storage.exists(f"uploads/{body.upload_id}{sfx}")), None)
        if not key:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload not found; upload the syllabus again.")
        name = storage.get(f"uploads/{body.upload_id}.name")
        course.source_key = key
        course.source_kind = key.rsplit(".", 1)[1]
        course.source_filename = name.decode() if name else key.rsplit("/", 1)[1]
    session.add(course)
    record_audit(session, entity="course", entity_id=course.code, action="saved", actor=user.email,
                 detail={"weeks": len(body.plan), "source": course.source_kind})
    session.commit()
    session.refresh(course)
    return course_json(course, detail=True)
