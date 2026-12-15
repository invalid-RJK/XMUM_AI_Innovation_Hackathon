"""Anti-abuse records for survey collection. Neither table is ever linked to a SurveyResponse."""

from sqlmodel import Field, SQLModel


class SubmissionThrottle(SQLModel, table=True):
    """One row per wrong password, for the sign-in limit (shared by all serverless instances).
    `key_hash` is HMAC(secret, email + client IP): neither is stored. Old rows are deleted."""

    id: int | None = Field(default=None, primary_key=True)
    key_hash: str = Field(index=True)
    created_at: float = Field(index=True)  # unix seconds


class LecturerParticipation(SQLModel, table=True):
    """Marks that a signed-in lecturer has answered an inquiry, so they can answer it only once.
    Stores HMAC(secret, email) and the inquiry only; it holds no answers and no response id."""

    id: int | None = Field(default=None, primary_key=True)
    inquiry_id: str = Field(foreign_key="inquiry.id", index=True)
    member_hash: str = Field(index=True)
