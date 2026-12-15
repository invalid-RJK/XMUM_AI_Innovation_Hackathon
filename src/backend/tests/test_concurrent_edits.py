"""Slow agent drafts and stale pages must never overwrite newer work or a version under review."""

import io

import pytest
from docx import Document

from app.api.routes import course_assessment_routes, proposal_routes
from app.services.lifecycle import inquiry_lifecycle
from tests.conftest import login


@pytest.fixture
def staff(client):
    return {n: login(client, f"{n}@uni.edu") for n in ("admin", "lecturer", "head", "registrar")}


def new_inquiry(client, admin, code="BSC125", intake="2030/02"):
    return client.post("/api/inquiries", headers=admin, json={"courseCodes": [code], "intake": intake, "audiences": ["student"]}).json()[0]["id"]


def launch(client, admin, inquiry):
    assert client.post(f"/api/inquiries/{inquiry}/questions/approve", headers=admin).status_code == 200
    r = client.put(f"/api/inquiries/{inquiry}/deadline", headers=admin, json={"deadline": "2031-01-01T08:00:00+08:00"})
    assert r.status_code == 200
    return r.json()


def proposal(client, admin, responses=0):
    inquiry = new_inquiry(client, admin)
    launch(client, admin, inquiry)
    if responses:
        client.post(f"/api/inquiries/{inquiry}/simulate-responses", headers=admin, json={"group": "student", "count": responses})
    client.post(f"/api/inquiries/{inquiry}/close", headers=admin)
    return client.get(f"/api/proposals/by-inquiry/{inquiry}", headers=admin).json()


def test_agent_revision_cannot_change_a_submitted_plan(client, staff, monkeypatch):
    admin = staff["admin"]
    p = proposal(client, admin, responses=40)
    url = f"/api/proposals/{p['id']}"
    real = proposal_routes.draft_schedule

    def slow(course, intake, decisions, agent, comments, insights):
        draft, _ = real(course, intake, decisions, None, comments, insights)
        draft.document["weeks"][0]["topic"] = "Written by the agent"
        assert client.post(f"{url}/actions", headers=admin, json={"action": "submit", "comment": ""}).status_code == 200
        return draft, "llm"

    monkeypatch.setattr(proposal_routes, "get_agent_llm", lambda: object())
    monkeypatch.setattr(proposal_routes, "draft_schedule", slow)
    assert client.post(f"{url}/revise-with-agent", headers=admin).status_code == 409
    monkeypatch.undo()
    after = client.get(f"/api/proposals/by-inquiry/{p['inquiryId']}", headers=staff["lecturer"]).json()
    assert after["status"] == "LECTURER_REVIEW" and after["document"]["weeks"] == p["document"]["weeks"]
    # lecturers see the proposal's own history, not the inquiry's
    assert {r["entity"] for r in client.get(f"{url}/audit", headers=staff["lecturer"]).json()} == {"proposal"}
    assert {r["entity"] for r in client.get(f"{url}/audit", headers=staff["head"]).json()} == {"proposal", "inquiry"}


def test_stale_and_blank_edits_are_refused(client, staff):
    admin = staff["admin"]
    p = proposal(client, admin)
    url, week = f"/api/proposals/{p['id']}/document", p["document"]["weeks"][0]["id"]
    edit = lambda patch, at: client.put(url, headers=admin, json={"document": patch, "updatedAt": at})  # noqa: E731
    assert edit({"weeks": [{"id": week, "topic": "  "}]}, p["updatedAt"]).status_code == 400
    assert edit({"courseName": " "}, p["updatedAt"]).status_code == 400
    assert edit({"weeks": [{"id": week, "topic": "First"}]}, p["updatedAt"]).status_code == 200
    assert edit({"weeks": [{"id": week, "topic": "Second"}]}, p["updatedAt"]).status_code == 409
    assert client.get(f"/api/proposals/by-inquiry/{p['inquiryId']}", headers=admin).json()["document"]["weeks"][0]["topic"] == "First"


def test_questions_stay_fixed_when_launched_during_a_redraft(client, staff, monkeypatch):
    admin = staff["admin"]
    inquiry = new_inquiry(client, admin)
    before = client.get(f"/api/inquiries/{inquiry}/questions", headers=admin).json()
    real, launched = inquiry_lifecycle.design_question_set, []

    def slow(course, group, agent):
        if not launched:
            launched.append(launch(client, admin, inquiry))
        questions, source = real(course, group, None)
        return [q | {"prompt": "Changed " + q["prompt"]} for q in questions], source

    monkeypatch.setattr(inquiry_lifecycle, "design_question_set", slow)
    assert client.post(f"/api/inquiries/{inquiry}/questions/regenerate", headers=admin).status_code == 400
    assert client.get(f"/api/inquiries/{inquiry}/questions", headers=admin).json() == before
    assert launched[0]["deadline"] == "2031-01-01T00:00:00.000Z"  # stored in UTC
    r = client.put(f"/api/inquiries/{inquiry}/deadline", headers=admin, json={"deadline": "soon"})
    assert r.status_code == 400 and "isoformat" not in r.text


def test_parallel_drafts_keep_one_version(client, staff, monkeypatch):
    admin, url = staff["admin"], "/api/course-assessments/BSC123"
    real, nested = course_assessment_routes.write_contents, []

    def slow(*args):
        real(*args)
        if not nested:
            nested.append(None)
            nested[0] = client.post(url, headers=admin, json={})

    monkeypatch.setattr(course_assessment_routes, "write_contents", slow)
    assert client.post(url, headers=admin, json={}).status_code == 409
    assert nested[0].status_code == 201
    assert client.get(url, headers=admin).json()["plan"]["id"] == nested[0].json()["id"]


def test_assessment_export(client, staff):
    admin, url = staff["admin"], "/api/course-assessments"
    plan = client.post(f"{url}/BSC123", headers=admin, json={}).json()
    export = f"{url}/plans/{plan['id']}/export"
    text = lambda r: "\n".join(p.text for p in Document(io.BytesIO(r.content)).paragraphs)  # noqa: E731
    paper, guide = client.get(export, headers=admin), client.get(f"{export}?answers=true", headers=admin)
    question = next(i for i in plan["items"] if i["kind"] == "final_exam")["questions"][0]
    assert question["question"] in text(paper) and "Answer:" not in text(paper) and question["answer"] not in text(paper)
    assert question["answer"] in text(guide) and "MARKING GUIDE" in text(guide) and "DRAFT" in text(paper)
    assert paper.headers["cache-control"] == "no-store"
    assert client.get(export, headers=staff["lecturer"]).status_code == 403
    assert client.get(export, headers=staff["registrar"]).status_code == 404  # not approved yet


def test_database_stays_writable_while_claude_works(client, staff, monkeypatch):
    """Claude calls take a minute: creating or closing an inquiry must not hold the write lock meanwhile."""
    import sqlite3

    from app.core.database import engine

    checked = []

    def assert_unlocked(name):
        with sqlite3.connect(engine.url.database, timeout=0.5) as other:
            other.execute("BEGIN IMMEDIATE")
            other.rollback()
        checked.append(name)

    for name in ("design_question_set", "analyze_feedback", "draft_schedule"):
        real = getattr(inquiry_lifecycle, name)
        monkeypatch.setattr(inquiry_lifecycle, name, lambda *a, _r=real, _n=name, **k: (assert_unlocked(_n), _r(*a, **k))[1])
    admin = staff["admin"]
    r = client.post("/api/inquiries", headers=admin, json={"courseCodes": ["BSC125", "BSC123"], "intake": "2031/02", "audiences": ["student"]})
    assert r.status_code == 201 and len(r.json()) == 2
    launch(client, admin, r.json()[0]["id"])
    assert client.post(f"/api/inquiries/{r.json()[0]['id']}/close", headers=admin).status_code == 200
    assert checked.count("design_question_set") == 4 and {"analyze_feedback", "draft_schedule"} <= set(checked)
