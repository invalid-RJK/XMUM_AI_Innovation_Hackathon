"""FastAPI entry point: `uvicorn app.main:app --reload` from src/backend (also the Vercel entrypoint)."""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool
from sqlmodel import Session

from app.api.routes import (
    auth_routes,
    course_assessment_routes,
    course_routes,
    inquiry_routes,
    proposal_routes,
    public_survey_routes,
    shared_plan_routes,
    system_routes,
)
from app.core.config import settings
from app.core.database import create_tables, engine
from app.seed.demo_data import seed_demo_data
from app.services.lifecycle.deadline_watcher import run_deadline_watcher
from app.services.lifecycle.inquiry_lifecycle import sweep_expired_if_due
from app.services.llm.llm_provider import llm_status

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("momosaai")


@asynccontextmanager
async def lifespan(_: FastAPI):
    create_tables()
    if settings.seed_demo_data:
        with Session(engine) as session:
            seed_demo_data(session)
    watcher = asyncio.create_task(run_deadline_watcher()) if settings.deadline_watcher else None
    yield
    if watcher:
        watcher.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await watcher


app = FastAPI(title="MomosaAI API", version="0.3.0", lifespan=lifespan)

for router in (auth_routes.router, course_routes.router, inquiry_routes.router, public_survey_routes.router,
               public_survey_routes.lecturer_router, proposal_routes.router,
               shared_plan_routes.router, course_assessment_routes.router, system_routes.router):
    app.include_router(router)


# Closing an inquiry can take minutes with Claude. Pages that do not show inquiries must not wait for it, least of
# all a document upload: its own Claude time would come on top, close to the function limit.
NO_SWEEP = ("/api/cron", "/api/health", "/api/auth", "/api/syllabi", "/api/courses", "/api/course-assessments")


@app.middleware("http")
async def close_expired_on_request(request: Request, call_next):
    """Without the background watcher (serverless), close inquiries past their deadline before
    answering, so pages and survey links never act on a stale 'ongoing' inquiry."""
    path = request.url.path
    if not settings.deadline_watcher and path.startswith("/api/") and not path.startswith(NO_SWEEP):
        try:
            await run_in_threadpool(sweep_expired_if_due, settings.request_sweep_interval)
        except Exception:  # never fail the request because of the sweep
            log.exception("On-request deadline sweep failed")
    return await call_next(request)


@app.middleware("http")
async def private_responses(request: Request, call_next):
    """API answers hold staff-only data and exam answers: never cached, never guessed to be another type."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


@app.get("/api/health")
def health():
    return {"ok": True, "llm": llm_status(), "storage": settings.storage_backend,
            "database": "sqlite" if settings.is_sqlite else "postgres"}
