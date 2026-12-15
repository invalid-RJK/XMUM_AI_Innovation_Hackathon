"""Keeps surveys and the sign-in from being abused.

- Surveys need a lecturer sign-in; a keyed hash of the lecturer's email per inquiry stops a second answer.
  It is never linked to the response.
- Wrong passwords are limited per account and network. Only a keyed hash of (email, IP) is stored, in the
  database so every serverless instance shares it.
"""

import time

from fastapi import Request
from sqlmodel import Session, delete, func, select

from app.core.config import settings
from app.core.security import sign
from app.models import LecturerParticipation, SubmissionThrottle

MAX_FAILED_LOGINS = 10
LOGIN_WINDOW_SECONDS = 900


def client_ip(request: Request) -> str:
    """Behind Vercel's proxy the socket peer is the proxy; the client IP is in forwarded headers."""
    if settings.trust_proxy_headers:
        for header in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
            value = request.headers.get(header, "").split(",")[0].strip()
            if value:
                return value
    return request.client.host if request.client else "unknown"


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
    now = time.time()
    session.exec(delete(SubmissionThrottle).where(SubmissionThrottle.created_at < now - LOGIN_WINDOW_SECONDS))
    session.add(SubmissionThrottle(key_hash=_login_key(email, ip), created_at=now))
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
