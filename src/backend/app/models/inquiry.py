import secrets
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class InquiryStatus(StrEnum):
    PLANNED = "planned"  # created, no deadline yet
    ONGOING = "ongoing"  # collecting anonymous responses until the deadline
    CLOSED = "closed"  # deadline reached; trigger evaluated, proposal drafted


class RespondentGroup(StrEnum):
    STUDENT = "student"  # only in rows saved before the student survey was removed
    LECTURER = "lecturer"


class Inquiry(SQLModel, table=True):
    """A workload survey of the lecturers of one course, for one intake."""

    id: str = Field(primary_key=True)
    course_code: str = Field(foreign_key="course.code", index=True)
    intake: str
    status: InquiryStatus = InquiryStatus.PLANNED
    created_at: str
    created_by: str
    launched_at: str | None = None
    deadline: str | None = None
    closed_at: str | None = None
    # Trigger config: fire when >= fraction of a group rates a week >= baseline (1-5).
    baseline: int = 4
    fraction: float = 0.3
    min_responses: int = 10
    invited_lecturers: int = 0
    # Survey questions: who wrote them ("llm" | "rule-based" | "edited") and the admin approval
    # that is required before the inquiry can be launched.
    questions_source: str | None = None
    questions_approved_at: str | None = None
    questions_approved_by: str | None = None
    lecturer_token: str = Field(unique=True, index=True)  # the survey link
    # Left over from the student survey (removed). Never read; existing databases require a value.
    audiences: list[str] = Field(default_factory=lambda: ["lecturer"], sa_column=Column(JSON))
    invited_students: int = 0
    student_token: str = Field(default_factory=lambda: secrets.token_urlsafe(16), unique=True, index=True)


class SurveyQuestion(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    inquiry_id: str = Field(foreign_key="inquiry.id", index=True)
    group: RespondentGroup
    position: int
    part: str = "timetable"  # survey part: "timetable" (time and assessments) | "difficulty" (the course itself)
    key: str
    prompt: str
    kind: str  # "week_grid" | "likert" | "number" | "text"
    options: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    required: bool = True


class SurveyResponse(SQLModel, table=True):
    """One anonymous submission. Deliberately stores NO identity (no user, IP, cookie)."""

    id: int | None = Field(default=None, primary_key=True)
    inquiry_id: str = Field(foreign_key="inquiry.id", index=True)
    group: RespondentGroup
    answers: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    submitted_at: str
