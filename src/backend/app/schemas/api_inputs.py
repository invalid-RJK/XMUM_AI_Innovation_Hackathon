"""Request bodies. JSON uses camelCase to match the TypeScript frontend."""

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


# Characters that XML (DOCX export) and Postgres cannot store.
_UNSTORABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _storable(value: Any) -> Any:
    if isinstance(value, str):
        return _UNSTORABLE.sub("", value)
    if isinstance(value, list):
        return [_storable(v) for v in value]
    if isinstance(value, dict):
        return {_storable(k): _storable(v) for k, v in value.items()}
    return value


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    @model_validator(mode="before")
    @classmethod
    def _drop_unstorable_characters(cls, data: Any) -> Any:
        return _storable(data)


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
    classes_per_week: int = Field(default=2, ge=1, le=7)
    class_minutes: int = Field(default=90, ge=15, le=480)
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
    intake: str = Field(pattern=r"^20\d{2}/(0[1-9]|1[0-2])$")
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


class DocumentWeekPatch(CamelModel):
    id: str
    date: str | None = None
    topic: str | None = None
    hours: float | None = Field(default=None, ge=0, le=200, allow_inf_nan=False)


class AssessmentPatch(CamelModel):
    """An assessment of the proposal: its week (moves it), date and details. Name and kind are fixed."""

    id: str
    week: int | None = Field(default=None, ge=1, le=60)
    date: str | None = Field(default=None, max_length=40)
    scope: list[str] | None = Field(default=None, max_length=60)
    topics: list[str] | None = Field(default=None, max_length=10)
    details: str | None = Field(default=None, max_length=2000)


class DocumentPatch(CamelModel):
    """The editable part of a syllabus document; other fields the editor sends back are ignored."""

    course_name: str | None = None
    location: str | None = None
    purpose: str | None = None
    objectives: list[str] | None = None
    texts: list[str] | None = None
    final_exam: str | None = None
    classes_per_week: int | None = Field(default=None, ge=1, le=7)
    class_minutes: int | None = Field(default=None, ge=15, le=480)
    weeks: list[DocumentWeekPatch] = []
    assessments: list[AssessmentPatch] = []


class ProposalDocumentIn(CamelModel):
    document: DocumentPatch
    updated_at: str | None = None  # the version being edited, so a stale page cannot overwrite a newer one


class SendReviewIn(CamelModel):
    """A lecturer's decision on a proposed plan and the staff accounts the reviewed plan is sent to."""

    recipients: list[str] = Field(min_length=1, max_length=100)
    action: Literal["approve", "request_revision", "reject"]
    comment: str = Field(default="", max_length=4000)


AssessmentKind = Literal["quiz", "assignment", "midterm", "presentation", "final_project", "final_exam"]


class AssessmentSourceIn(CamelModel):
    """The reviewed plan of an uploaded proposed syllabus. Empty: use what the portal has for the course."""

    plan: list[PlanWeekIn] = Field(default=[], max_length=60)
    dates: dict[str, str] = Field(default={}, max_length=200)
    filename: str | None = Field(default=None, max_length=300)
    upload_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")  # deleted unless a course keeps the file


class AssessmentQuestionIn(CamelModel):
    question: str = Field(max_length=4000)
    answer: str = Field(max_length=8000)
    marks: int = Field(ge=0, le=1000)


class AssessmentCriterionIn(CamelModel):
    name: str = Field(max_length=200)
    description: str = Field(max_length=1000)
    marks: int = Field(ge=0, le=1000)


class AssessmentItemIn(CamelModel):
    id: str = Field(max_length=20)
    name: str = Field(min_length=1, max_length=200)
    kind: AssessmentKind
    week: int | None = Field(default=None, ge=1)
    date: str = Field(default="", max_length=40)
    weight: float = Field(ge=0, le=100, allow_inf_nan=False)
    marks: int = Field(ge=1, le=1000)
    minutes: int | None = Field(default=None, ge=1, le=600)
    instructions: str = Field(default="", max_length=4000)
    scope: list[str] = Field(default=[], max_length=60)
    questions: list[AssessmentQuestionIn] = Field(max_length=60)
    criteria: list[AssessmentCriterionIn] = Field(max_length=20)


class AssessmentItemsIn(CamelModel):
    items: list[AssessmentItemIn] = Field(max_length=40)
    updated_at: str  # the version being edited, so two people cannot overwrite each other


class AssessmentKindIn(CamelModel):
    kind: AssessmentKind


class AssessmentActionIn(CamelModel):
    action: Literal["submit", "approve", "request_changes"]
    comment: str = Field(default="", max_length=4000)
    updated_at: str


class ProposalActionIn(CamelModel):
    action: Literal["submit", "approve", "request_revision", "reject"]
    comment: str = ""
