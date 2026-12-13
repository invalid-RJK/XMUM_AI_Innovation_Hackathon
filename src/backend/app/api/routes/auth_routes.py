from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlmodel import Session, select

from app.api.dependencies import AnyStaff
from app.api.serializers import user_json
from app.core.config import settings
from app.core.database import get_session
from app.core.security import create_access_token, verify_password
from app.models import StaffUser
from app.schemas.api_inputs import LoginIn
from app.services.collection import duplicate_submission_guard as guard

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, request: Request, session: Session = Depends(get_session)):
    email, ip = body.email.strip().lower(), guard.client_ip(request)
    if guard.login_blocked(session, email, ip):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many wrong passwords. Try again in 15 minutes.")
    user = session.exec(select(StaffUser).where(StaffUser.email == email)).first()
    if not user or not verify_password(body.password, user.password_hash):
        guard.record_failed_login(session, email, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password.")
    return {"token": create_access_token(user.email), "user": user_json(user)}


@router.get("/options")
def sign_in_options():
    """What the sign-in page may show. Demo accounts are listed only on local/demo setups."""
    if not settings.show_demo_logins:
        return {"demoAccounts": [], "demoPassword": None}
    from app.seed.demo_data import DEMO_PASSWORD, DEMO_USERS

    return {"demoAccounts": [{"email": e, "role": r.value} for e, _, r in DEMO_USERS], "demoPassword": DEMO_PASSWORD}


@router.get("/me")
def me(user: StaffUser = AnyStaff):
    return user_json(user)
