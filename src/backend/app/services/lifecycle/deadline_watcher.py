"""Background task: close inquiries whose deadline has passed."""

import asyncio
import logging

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.services.lifecycle.inquiry_lifecycle import close_expired_inquiries

log = logging.getLogger("lecture_assist.deadline_watcher")


async def run_deadline_watcher() -> None:
    while True:
        try:
            with Session(engine) as session:
                closed = close_expired_inquiries(session)
            if closed:
                log.info("Closed inquiries at deadline: %s", ", ".join(closed))
        except Exception:  # keep the watcher alive
            log.exception("Deadline watcher iteration failed")
        await asyncio.sleep(settings.deadline_check_interval)
