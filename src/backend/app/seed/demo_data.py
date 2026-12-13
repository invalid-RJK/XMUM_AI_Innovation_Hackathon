"""Seed an empty database with demo staff accounts, courses and inquiries."""

import json
import random
from datetime import timedelta
from pathlib import Path

from sqlmodel import Session, select

from app.core.security import hash_password
from app.core.time_utils import now_iso, to_iso, utc_now
from app.models import Course, ProposalStatus, ScheduleProposal, StaffRole, StaffUser, SurveyResponse
from app.models.inquiry import RespondentGroup
from app.seed.simulated_responses import simulate_answers
from app.services.lifecycle.inquiry_lifecycle import approve_questions, close_inquiry, create_inquiry, set_deadline

DEMO_PASSWORD = "demo1234"
DEMO_USERS = [
    ("admin@uni.edu", "Academic Admin", StaffRole.ADMIN),
    ("lecturer@uni.edu", "Dr. Lee (Lecturer)", StaffRole.LECTURER),
    ("head@uni.edu", "Prof. Tan (Head of Dept.)", StaffRole.DEPT_HEAD),
    ("registrar@uni.edu", "Ms. Lim (Registrar)", StaffRole.REGISTRAR),
]
CATALOG = Path(__file__).with_name("course_catalog.json")


def seed_demo_data(session: Session, passwords: dict[str, str] | None = None) -> bool:
    """Seed an EMPTY database. `passwords` maps email -> password (default: DEMO_PASSWORD for all,
    only acceptable locally; `python -m app.seed` generates strong ones for deployments)."""
    if session.exec(select(StaffUser)).first():
        return False
    rng = random.Random(42)

    for email, name, role in DEMO_USERS:
        password = (passwords or {}).get(email, DEMO_PASSWORD)
        session.add(StaffUser(email=email, name=name, role=role, password_hash=hash_password(password)))
    courses = {}
    for data in json.loads(CATALOG.read_text()):
        course = Course(**data, created_at=now_iso())
        session.add(course)
        courses[course.code] = course
    session.flush()

    admin = "admin@uni.edu"
    both = ["student", "lecturer"]

    def add_responses(inquiry_id: str, course: Course, students: int, lecturers: int) -> None:
        for group, n in (("student", students), ("lecturer", lecturers)):
            for answers in simulate_answers(course, group, n, rng):
                session.add(SurveyResponse(inquiry_id=inquiry_id, group=RespondentGroup(group), answers=answers, submitted_at=now_iso()))

    # Ongoing, closes in 6 days.
    sof = create_inquiry(session, courses["SOF106"], "2026/09", both, admin)
    approve_questions(session, sof, admin)
    set_deadline(session, sof, to_iso(utc_now() + timedelta(days=6)), admin)
    sof.launched_at = to_iso(utc_now() - timedelta(days=7))
    add_responses(sof.id, courses["SOF106"], 46, 2)

    # Ongoing, closes 2 minutes after first start: shows the automatic close + redirect.
    ait = create_inquiry(session, courses["AIT103"], "2026/09", both, admin)
    approve_questions(session, ait, admin)
    set_deadline(session, ait, to_iso(utc_now() + timedelta(minutes=2)), admin)
    add_responses(ait.id, courses["AIT103"], 98, 5)

    # Planned: no deadline yet.
    create_inquiry(session, courses["BSC123"], "2026/09", ["student"], admin)

    # Closed earlier, proposal already submitted and waiting for the head of department.
    bsc = create_inquiry(session, courses["BSC125"], "2026/09", both, admin)
    approve_questions(session, bsc, admin)
    set_deadline(session, bsc, to_iso(utc_now() + timedelta(days=1)), admin)
    add_responses(bsc.id, courses["BSC125"], 70, 4)
    session.flush()
    proposal = close_inquiry(session, bsc, "system:seed")
    proposal.status = ProposalStatus.DEPT_REVIEW
    session.add(proposal)
    _seed_reviews(session, proposal)

    session.commit()
    return True


def _seed_reviews(session: Session, proposal: ScheduleProposal) -> None:
    from app.models import ProposalReview

    for frm, to, action, actor, role, comment in (
        ("PROPOSED", "LECTURER_REVIEW", "submit", "admin@uni.edu", "admin", ""),
        ("LECTURER_REVIEW", "DEPT_REVIEW", "approve", "lecturer@uni.edu", "lecturer", "Moves look fine for my labs."),
    ):
        session.add(ProposalReview(proposal_id=proposal.id, from_status=frm, to_status=to, action=action,
                                   actor_email=actor, actor_role=role, comment=comment, created_at=now_iso()))
