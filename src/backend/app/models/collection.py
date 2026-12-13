"""Anti-abuse records for survey collection. Neither table is ever linked to a SurveyResponse."""

from sqlmodel import Field, SQLModel


class SubmissionThrottle(SQLModel, table=True):
    """One row per submission attempt, for the per-network rate limit (shared by all serverless instances).
    `key_hash` is HMAC(secret, survey token + client IP): the raw IP is never stored. Rows expire after the window."""

    id: int | None = Field(default=None, primary_key=True)
    key_hash: str = Field(index=True)
    created_at: float = Field(index=True)  # unix seconds


class LecturerParticipation(SQLModel, table=True):
    """Marks that a signed-in lecturer has answered an inquiry, so they can answer it only once.
    Stores HMAC(secret, email) and the inquiry only; it holds no answers and no response id."""

    id: int | None = Field(default=None, primary_key=True)
    inquiry_id: str = Field(foreign_key="inquiry.id", index=True)
    member_hash: str = Field(index=True)
