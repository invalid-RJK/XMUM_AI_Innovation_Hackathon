"""Best-effort duplicate protection for anonymous survey links (CLAUDE.md step 3).

- A signed cookie marks that this browser already submitted to a link.
- A per-network rate limit, stored in the database so every serverless instance shares it,
  slows down scripted ballot stuffing. Only a keyed hash of (link, IP) is stored, with a
  timestamp, and rows are deleted after the window.
- Lecturer surveys need a lecturer sign-in; a keyed hash of the lecturer's email per inquiry
  stops a second answer. It is never linked to the response.
Neither the cookie, the IP nor the email is ever stored with a response. Known limitation:
for student links, clearing cookies / changing networks allows repeat submissions.
"""

import time

from fastapi import Request
from sqlmodel import Session, delete, func, select

from app.core.config import settings
from app.core.security import sign
from app.models import LecturerParticipation, SubmissionThrottle

COOKIE_PREFIX = "la_submitted_"
MAX_SUBMISSIONS_PER_IP = 5
WINDOW_SECONDS = 3600
MAX_FAILED_LOGINS = 10
LOGIN_WINDOW_SECONDS = 900


def cookie_name(survey_token: str) -> str:
    return f"{COOKIE_PREFIX}{survey_token[:12]}"


def cookie_value(survey_token: str) -> str:
    return sign(f"submitted:{survey_token}")


def already_submitted(survey_token: str, cookies: dict[str, str]) -> bool:
    return cookies.get(cookie_name(survey_token)) == cookie_value(survey_token)


def client_ip(request: Request) -> str:
    """Behind Vercel's proxy the socket peer is the proxy; the client IP is in forwarded headers."""
    if settings.trust_proxy_headers:
        for header in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
            value = request.headers.get(header, "").split(",")[0].strip()
            if value:
                return value
    return request.client.host if request.client else "unknown"


def rate_limited(session: Session, survey_token: str, ip: str) -> bool:
    """Count this attempt; True if the network already used up its attempts in the window. Commits."""
    now = time.time()
    key = sign(f"throttle:{survey_token}:{ip}")
    session.exec(delete(SubmissionThrottle).where(SubmissionThrottle.created_at < now - WINDOW_SECONDS))
    recent = session.exec(select(func.count()).select_from(SubmissionThrottle).where(SubmissionThrottle.key_hash == key)).one()
    limited = recent >= MAX_SUBMISSIONS_PER_IP
    if not limited:
        session.add(SubmissionThrottle(key_hash=key, created_at=now))
    session.commit()
    return limited


def _login_key(email: str, ip: str) -> str:
    return sign(f"login:{email}:{ip}")


def login_blocked(session: Session, email: str, ip: str) -> bool:
    """Too many wrong passwords for this account from this network recently. Keyed by both, so
    someone elsewhere cannot lock an account out."""
    recent = session.exec(
        select(func.count()).select_from(SubmissionThrottle).where(
            SubmissionThrottle.key_hash == _login_key(email, ip),
            SubmissionThrottle.created_at >= time.time() - LOGIN_WINDOW_SECONDS)
    ).one()
    return recent >= MAX_FAILED_LOGINS


def record_failed_login(session: Session, email: str, ip: str) -> None:
    session.add(SubmissionThrottle(key_hash=_login_key(email, ip), created_at=time.time()))
    session.commit()


def reset_rate_limits(session: Session) -> None:
    session.exec(delete(SubmissionThrottle))
    session.commit()


def _member_hash(email: str) -> str:
    return sign(f"participant:{email.lower()}")


def lecturer_participated(session: Session, inquiry_id: str, email: str) -> bool:
    return session.exec(select(LecturerParticipation).where(
        LecturerParticipation.inquiry_id == inquiry_id, LecturerParticipation.member_hash == _member_hash(email))).first() is not None


def record_lecturer_participation(session: Session, inquiry_id: str, email: str) -> None:
    session.add(LecturerParticipation(inquiry_id=inquiry_id, member_hash=_member_hash(email)))
