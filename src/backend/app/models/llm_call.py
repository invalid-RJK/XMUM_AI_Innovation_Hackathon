from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class LlmCall(SQLModel, table=True):
    """Audit record of one Claude API request: what was sent, what came back, and the outcome.
    The analyzer only ever sends aggregates and sanitized comments, never respondent-level rows."""

    id: int | None = Field(default=None, primary_key=True)
    task: str = Field(index=True)  # ingest | survey_design | analyze | propose
    entity: str = Field(default="", index=True)  # e.g. "inquiry", "proposal", "upload"
    entity_id: str = Field(default="", index=True)
    model: str
    status: str  # ok | invalid | refusal | error | skipped
    request: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    response: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    error: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0
    created_at: str
