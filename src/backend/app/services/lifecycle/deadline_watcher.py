"""Background task: close inquiries whose deadline has passed."""

import asyncio
import logging

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.services.lifecycle.inquiry_lifecycle import close_expired_inquiries

log = logging.getLogger("momosaai.deadline_watcher")


def _close_expired() -> list[str]:
    with Session(engine) as session:
        return close_expired_inquiries(session)


async def run_deadline_watcher() -> None:
    while True:
        try:
            # In a thread: closing can wait minutes for Claude, and on the event loop that froze every request.
            closed = await asyncio.to_thread(_close_expired)
            if closed:
                log.info("Closed inquiries at deadline: %s", ", ".join(closed))
        except Exception:  # keep the watcher alive
            log.exception("Deadline watcher iteration failed")
        await asyncio.sleep(settings.deadline_check_interval)
