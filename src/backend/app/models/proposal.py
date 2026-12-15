from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class ProposalStatus(StrEnum):
    PROPOSED = "PROPOSED"
    LECTURER_REVIEW = "LECTURER_REVIEW"
    DEPT_REVIEW = "DEPT_REVIEW"
    REGISTRAR_REVIEW = "REGISTRAR_REVIEW"
    REVISION_REQUESTED = "REVISION_REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class TriggerEvent(SQLModel, table=True):
    """Deterministic trigger evaluation for one inquiry x group (never LLM-decided)."""

    id: int | None = Field(default=None, primary_key=True)
    inquiry_id: str = Field(foreign_key="inquiry.id", index=True)
    group: str
    responses: int
    required_responses: int
    overall_share: float
    peak_share: float
    flagged_weeks: list[int] = Field(default_factory=list, sa_column=Column(JSON))
    fired: bool
    reason: str
    created_at: str


class ScheduleProposal(SQLModel, table=True):
    """Agent-drafted syllabus. Starts PROPOSED; only humans move it forward."""

    id: str = Field(primary_key=True)
    inquiry_id: str = Field(foreign_key="inquiry.id", unique=True, index=True)
    status: ProposalStatus = ProposalStatus.PROPOSED
    revision: int = 1
    # Syllabus document: courseName, location, intake, purpose, objectives, texts, classesPerWeek, classMinutes,
    # weeks[] (topic, originalTopic, date, hours; `due` is kept internally for the balancer), assessments[], finalExam
    document: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    summary: str
    triggered: bool
    analysis: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: str
    updated_at: str


class ProposalChange(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    proposal_id: str = Field(foreign_key="scheduleproposal.id", index=True)
    item: str
    from_week: int
    to_week: int
    hours: float
    rationale: str


class ProposalReview(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    proposal_id: str = Field(foreign_key="scheduleproposal.id", index=True)
    from_status: str
    to_status: str
    action: str
    actor_email: str
    actor_role: str
    comment: str = ""
    created_at: str


class AuditLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    entity: str = Field(index=True)
    entity_id: str = Field(index=True)
    action: str
    actor: str
    detail: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: str
