"""Scheduled jobs. On Vercel a Cron Job calls this with `Authorization: Bearer $CRON_SECRET`."""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlmodel import Session

from app.core.config import settings
from app.core.database import get_session
from app.services.lifecycle.inquiry_lifecycle import close_expired_inquiries

router = APIRouter(prefix="/api/cron", tags=["cron"])


@router.get("/close-expired")
def close_expired(authorization: str = Header(default=""), session: Session = Depends(get_session)):
    """Backstop for inquiries whose deadline passed while nobody opened the app."""
    if not settings.cron_secret:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found.")
    if not hmac.compare_digest(authorization.encode(), f"Bearer {settings.cron_secret}".encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid cron secret.")
    return {"closed": close_expired_inquiries(session, actor="system:cron")}
