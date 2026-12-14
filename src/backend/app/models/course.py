from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class Course(SQLModel, table=True):
    """A course and its ORIGINAL syllabus (week plan), as ingested or seeded."""

    code: str = Field(primary_key=True)
    name: str
    location: str = ""
    credits: int = 3
    total_hours: int = 42
    # Contact time: class meetings per week and the length of each, in minutes.
    classes_per_week: int = 2
    class_minutes: int = 90
    purpose: str = ""
    objectives: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    texts: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    # [{"week": 1, "topic": str, "homework": str, "due": str, "hours": float}]
    plan: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    # Weeks where nothing may be scheduled (e.g. public holidays).
    holiday_weeks: list[int] = Field(default_factory=list, sa_column=Column(JSON))
    enrolled_students: int = 80
    teaching_staff: int = 4
    # Original uploaded document (for in-place DOCX export).
    source_filename: str | None = None
    source_key: str | None = None  # key in file storage (local disk or Vercel Blob), e.g. uploads/<id>.docx
    source_kind: str | None = None  # "docx" | "pdf"
    created_at: str
