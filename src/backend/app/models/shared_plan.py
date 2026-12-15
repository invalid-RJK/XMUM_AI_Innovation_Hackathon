from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class SharedPlan(SQLModel, table=True):
    """A reviewed course plan a lecturer sent to colleagues: the plan as it was then, with their decision."""

    id: str = Field(primary_key=True)
    proposal_id: str = Field(foreign_key="scheduleproposal.id", index=True)
    revision: int
    sender_email: str = Field(index=True)
    sender_name: str
    decision: str  # the workflow action taken: "approve" | "request_revision" | "reject"
    comment: str = ""
    document: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: str


class SharedPlanRecipient(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    shared_plan_id: str = Field(foreign_key="sharedplan.id", index=True)
    email: str = Field(index=True)
    name: str
    opened_at: str | None = None
