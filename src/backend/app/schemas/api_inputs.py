"""Request bodies. JSON uses camelCase to match the TypeScript frontend."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class LoginIn(CamelModel):
    email: str
    password: str


class PlanWeekIn(CamelModel):
    week: int = Field(ge=1)
    topic: str = Field(min_length=1)
    homework: str = ""
    due: str = ""
    hours: float = Field(ge=0, le=80)


class CourseUpsertIn(CamelModel):
    code: str = Field(min_length=2, max_length=16, pattern=r"^[A-Z]{2,4}\d{3,4}[A-Z]?$")
    name: str = Field(min_length=1)
    location: str = ""
    credits: int = Field(default=3, ge=1, le=20)
    total_hours: int = Field(default=42, ge=1, le=400)
    purpose: str = ""
    objectives: list[str] = []
    texts: list[str] = []
    plan: list[PlanWeekIn] = Field(min_length=1)
    holiday_weeks: list[int] = []
    enrolled_students: int = Field(default=80, ge=1, le=5000)
    teaching_staff: int = Field(default=4, ge=1, le=200)
    upload_id: str | None = None


class InquiryCreateIn(CamelModel):
    course_codes: list[str] = Field(min_length=1)
    intake: str = Field(pattern=r"^\d{4}/\d{2}$")
    audiences: list[Literal["student", "lecturer"]] = Field(min_length=1)


class DeadlineIn(CamelModel):
    deadline: str


class QuestionsIn(CamelModel):
    group: Literal["student", "lecturer"]
    questions: list[dict[str, Any]]


class SimulateIn(CamelModel):
    group: Literal["student", "lecturer"]
    count: int = Field(default=10, ge=1, le=200)


class SurveySubmitIn(CamelModel):
    answers: dict[str, Any]


class ProposalDocumentIn(CamelModel):
    document: dict[str, Any]


class ProposalActionIn(CamelModel):
    action: Literal["submit", "approve", "request_revision", "reject"]
    comment: str = ""
