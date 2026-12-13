from collections.abc import Callable

from fastapi import Depends, Header, HTTPException, status
from sqlmodel import Session, select

from app.core.database import get_session
from app.core.security import read_access_token
from app.models import StaffRole, StaffUser


def current_user(authorization: str = Header(default=""), session: Session = Depends(get_session)) -> StaffUser:
    token = authorization.removeprefix("Bearer ").strip()
    email = read_access_token(token) if token else None
    user = session.exec(select(StaffUser).where(StaffUser.email == email)).first() if email else None
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in required.")
    return user


def require_roles(*roles: StaffRole) -> Callable[..., StaffUser]:
    def check(user: StaffUser = Depends(current_user)) -> StaffUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"This action needs role: {', '.join(r.value for r in roles)}.")
        return user

    return check


def optional_user(authorization: str = Header(default=""), session: Session = Depends(get_session)) -> StaffUser | None:
    """The signed-in staff user if a valid bearer token was sent, else None (public endpoints)."""
    token = authorization.removeprefix("Bearer ").strip()
    email = read_access_token(token) if token else None
    return session.exec(select(StaffUser).where(StaffUser.email == email)).first() if email else None


# Who may do what. Lecturers never see or set up inquiries: they only answer open lecturer
# surveys and review proposals at the lecturer stage. Students have no accounts at all.
CourseEditors = Depends(require_roles(StaffRole.ADMIN))
InquiryManagers = Depends(require_roles(StaffRole.ADMIN))
InquiryViewers = Depends(require_roles(StaffRole.ADMIN, StaffRole.DEPT_HEAD, StaffRole.REGISTRAR))
Lecturers = Depends(require_roles(StaffRole.LECTURER))
AnyStaff = Depends(current_user)
