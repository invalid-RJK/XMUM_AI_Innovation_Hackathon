from enum import StrEnum

from sqlmodel import Field, SQLModel


class StaffRole(StrEnum):
    ADMIN = "admin"
    LECTURER = "lecturer"
    DEPT_HEAD = "dept_head"
    REGISTRAR = "registrar"


class StaffUser(SQLModel, table=True):
    """Staff/approver account. Survey respondents never have accounts."""

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    name: str
    role: StaffRole
    password_hash: str
