from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class AssessmentPlanStatus(StrEnum):
    DRAFT = "DRAFT"
    DEPT_REVIEW = "DEPT_REVIEW"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    APPROVED = "APPROVED"


class AssessmentPlan(SQLModel, table=True):
    """The full assessments of one course: questions, answers, criteria and marks. A new upload or redraft
    adds a row; the newest row of a course is the current one, so approved versions are never overwritten."""

    id: str = Field(primary_key=True)
    course_code: str = Field(foreign_key="course.code", index=True)
    version: int = 1
    status: AssessmentPlanStatus = AssessmentPlanStatus.DRAFT
    # Where the weeks came from: "upload" (a proposed syllabus file) | "proposal" (approved in the portal) | "course"
    source: str
    source_filename: str | None = None
    weeks: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))  # [{week, topic}]
    # [{id, name, kind, week, date, weight, marks, minutes, instructions, scope[], method,
    #   questions[{question, answer, marks}], criteria[{name, description, marks}]}]
    items: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    created_by: str
    created_at: str
    updated_at: str


class AssessmentPlanReview(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    plan_id: str = Field(foreign_key="assessmentplan.id", index=True)
    action: str  # "submit" | "approve" | "request_changes"
    actor_email: str
    actor_role: str
    comment: str = ""
    created_at: str
