"""Nobody should wait longer than needed: uploads, Claude retries and the deadline sweep are bounded."""

import asyncio
import dataclasses
import threading
import time
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from fpdf import FPDF

from app.services.ingest import document_text_extractor as extractor
from app.services.lifecycle import deadline_watcher
from app.services.llm import claude_agent
from app.services.llm.claude_agent import ClaudeAgent, LLMFailed, llm_session
from app.services.survey.question_set_builder import DesignedQuestionSet
from tests.test_claude_agent import FakeClient

REQUEST = httpx2.Request("POST", "http://api.test")


def _pdf(pages: int) -> bytes:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=10)
    for n in range(1, pages + 1):
        pdf.add_page()
        pdf.cell(0, 6, f"Page {n}")
    return bytes(pdf.output())


def test_long_pdf_is_cut_off_with_a_warning():
    doc = extractor.extract_document(_pdf(extractor.MAX_PDF_PAGES + 5), ".pdf")
    assert len(doc.paragraphs) == extractor.MAX_PDF_PAGES
    assert f"first {extractor.MAX_PDF_PAGES} of {extractor.MAX_PDF_PAGES + 5} pages" in doc.warnings[0]
    assert extractor.extract_document(_pdf(3), ".pdf").warnings == []


def _failing_agent(error: Exception) -> tuple[ClaudeAgent, FakeClient]:
    client = FakeClient(parse=error)
    return ClaudeAgent(client), client


def _ask(agent: ClaudeAgent):
    return agent.structured("t", system="s", prompt="p", output=DesignedQuestionSet)


def test_timeout_is_not_retried():
    agent, client = _failing_agent(anthropic.APITimeoutError(request=REQUEST))
    with llm_session(None), pytest.raises(LLMFailed):
        _ask(agent)
    assert len(client.parse_calls) == 1


def test_rate_limit_is_retried_while_there_is_time(monkeypatch):
    waits: list[float] = []
    monkeypatch.setattr(claude_agent, "time", SimpleNamespace(monotonic=time.monotonic, sleep=waits.append))
    error = anthropic.RateLimitError("slow down", response=httpx2.Response(429, headers={"retry-after": "7"}, request=REQUEST), body=None)
    agent, client = _failing_agent(error)
    with llm_session(None), pytest.raises(LLMFailed):
        _ask(agent)
    assert len(client.parse_calls) == claude_agent.MAX_RETRIES + 1
    assert len(waits) == claude_agent.MAX_RETRIES and all(7 <= w <= 8 for w in waits)
    with llm_session(None, budget_seconds=18), pytest.raises(LLMFailed):  # no time left for another try
        _ask(agent)
    assert len(client.parse_calls) == claude_agent.MAX_RETRIES + 2


def test_watcher_does_not_block_the_event_loop(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(deadline_watcher, "close_expired_inquiries", lambda _session: release.wait(5) and [])

    async def run() -> float:
        task = asyncio.create_task(deadline_watcher.run_deadline_watcher())
        started = time.monotonic()
        await asyncio.sleep(0.05)
        waited = time.monotonic() - started
        release.set()
        task.cancel()
        return waited

    assert asyncio.run(run()) < 2


def test_uploads_do_not_wait_for_the_deadline_sweep(client, monkeypatch):
    import app.main as main

    sweeps: list[float] = []
    monkeypatch.setattr(main, "settings", dataclasses.replace(main.settings, deadline_watcher=False))
    monkeypatch.setattr(main, "sweep_expired_if_due", sweeps.append)
    client.post("/api/syllabi/parse")
    client.post("/api/course-assessments/SOF106")
    assert sweeps == []
    client.get("/api/inquiries")
    assert len(sweeps) == 1
