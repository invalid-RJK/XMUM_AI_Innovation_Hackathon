"""Full flow through the HTTP API: ingest -> inquiry -> anonymous survey -> close -> review -> export."""

import io
import time
from datetime import datetime, timedelta, timezone

from docx import Document

from app.seed.sample_syllabus_files import write_sample_docx
from sqlmodel import Session

from app.core.database import engine
from app.services.collection import duplicate_submission_guard as guard
from tests.conftest import login


def reset_rate_limits() -> None:
    with Session(engine) as session:
        guard.reset_rate_limits(session)


def iso_in(**delta) -> str:
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat().replace("+00:00", "Z")


def full_answers(survey: dict) -> dict:
    answers = {}
    for q in survey["questions"]:
        if q["kind"] == "week_grid":
            answers[q["key"]] = {str(w["week"]): (5 if w["week"] == 6 else 2) for w in q["options"]["weeks"]}
        elif q["kind"] == "likert":
            answers[q["key"]] = 4
        elif q["kind"] == "number":
            answers[q["key"]] = 5
        else:
            answers[q["key"]] = "Week 6 deadlines pile up, contact me at x@y.com"
    return answers


def test_seed_and_auth(client):
    assert client.get("/api/inquiries").status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@uni.edu", "password": "nope"}).status_code == 401
    admin = login(client, "admin@uni.edu")
    assert client.get("/api/auth/me", headers=admin).json()["role"] == "admin"
    inquiries = client.get("/api/inquiries", headers=admin).json()
    statuses = {i["courseCode"]: i["status"] for i in inquiries}
    assert statuses == {"SOF106": "ongoing", "AIT103": "ongoing", "BSC123": "planned", "BSC125": "closed"}
    head = login(client, "head@uni.edu")
    assert client.post("/api/inquiries", headers=head, json={"courseCodes": ["SOF106"], "intake": "2027/02", "audiences": ["student"]}).status_code == 403


def test_full_flow(client, tmp_path):
    reset_rate_limits()
    admin = login(client, "admin@uni.edu")

    # 1. ingest: upload -> review -> save
    path = write_sample_docx(tmp_path / "CSC201.docx")
    with path.open("rb") as f:
        r = client.post("/api/syllabi/parse", headers=admin, files={"file": ("CSC201.docx", f)})
    assert r.status_code == 200, r.text
    preview = r.json()
    assert preview["course"]["code"] == "CSC201" and len(preview["course"]["plan"]) == 14
    body = preview["course"] | {"uploadId": preview["uploadId"], "enrolledStudents": 40, "teachingStaff": 2}
    r = client.post("/api/courses", headers=admin, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["sourceFilename"] == "CSC201.docx"

    # 2. inquiry: planned -> ongoing
    r = client.post("/api/inquiries", headers=admin, json={"courseCodes": ["CSC201"], "intake": "2026/09", "audiences": ["student", "lecturer"]})
    inquiry = r.json()[0]
    assert inquiry["status"] == "planned" and inquiry["questions"]["source"] == "rule-based"
    # launching needs approved questions
    r = client.put(f"/api/inquiries/{inquiry['id']}/deadline", headers=admin, json={"deadline": iso_in(days=3)})
    assert r.status_code == 400 and "approve" in r.json()["detail"]
    # admin edits: core questions can't be removed; extras are validated; editing resets approval
    qs = client.get(f"/api/inquiries/{inquiry['id']}/questions", headers=admin).json()["student"]
    no_core = [q for q in qs if q["key"] != "week_load"]
    assert client.put(f"/api/inquiries/{inquiry['id']}/questions", headers=admin, json={"group": "student", "questions": no_core}).status_code == 400
    bad = qs + [{"key": "Bad Key", "kind": "likert", "prompt": "x"}]
    assert client.put(f"/api/inquiries/{inquiry['id']}/questions", headers=admin, json={"group": "student", "questions": bad}).status_code == 400
    edited = [q | ({"prompt": "Rate each week of CSC201."} if q["key"] == "week_load" else {}) for q in qs if q["key"] != "burnout"]
    edited.insert(-1, {"key": "lab_hours", "kind": "number", "prompt": "Hours per week on labs?", "options": {"min": 0, "max": 30}})
    r = client.put(f"/api/inquiries/{inquiry['id']}/questions", headers=admin, json={"group": "student", "questions": edited})
    assert r.status_code == 200 and r.json()["questions"]["source"] == "edited"
    assert client.put(f"/api/inquiries/{inquiry['id']}/questions", headers=login(client, "head@uni.edu"),
                      json={"group": "student", "questions": edited}).status_code == 403
    assert client.post(f"/api/inquiries/{inquiry['id']}/questions/approve", headers=admin).json()["questions"]["approvedBy"] == "admin@uni.edu"
    assert client.put(f"/api/inquiries/{inquiry['id']}/deadline", headers=admin, json={"deadline": iso_in(minutes=-1)}).status_code == 400
    inquiry = client.put(f"/api/inquiries/{inquiry['id']}/deadline", headers=admin, json={"deadline": iso_in(days=3)}).json()
    assert inquiry["status"] == "ongoing"
    token = inquiry["surveyLinks"]["student"].rsplit("/", 1)[1]

    # 3. anonymous survey: validation, submit, duplicate cookie
    survey = client.get(f"/api/public/surveys/{token}").json()
    assert survey["group"] == "student" and survey["open"] and not survey["alreadySubmitted"]
    keys = [q["key"] for q in survey["questions"]]
    assert keys[0] == "week_load" and keys[-1] == "comment" and "lab_hours" in keys and "burnout" not in keys
    assert survey["questions"][0]["prompt"] == "Rate each week of CSC201."
    assert client.put(f"/api/inquiries/{inquiry['id']}/questions", headers=admin, json={"group": "student", "questions": edited}).status_code == 400
    assert client.post(f"/api/public/surveys/{token}", json={"answers": {}}).status_code == 422
    r = client.post(f"/api/public/surveys/{token}", json={"answers": full_answers(survey)})
    assert r.status_code == 201, r.text
    accepted = 1
    assert client.get(f"/api/public/surveys/{token}").json()["alreadySubmitted"]
    assert client.post(f"/api/public/surveys/{token}", json={"answers": full_answers(survey)}).status_code == 409
    client.cookies.clear()
    for _ in range(9):  # attempts (incl. the invalid one) count toward the 5-per-hour IP limit
        r = client.post(f"/api/public/surveys/{token}", json={"answers": full_answers(survey)})
        client.cookies.clear()
        if r.status_code == 429:
            break
        accepted += 1
    assert r.status_code == 429
    reset_rate_limits()
    while accepted < 10:  # reach the 10-response minimum (as if from different networks)
        reset_rate_limits()
        assert client.post(f"/api/public/surveys/{token}", json={"answers": full_answers(survey)}).status_code == 201
        client.cookies.clear()
        accepted += 1
    # lecturer survey: needs a lecturer account, answered once, stored anonymously
    lecturer = login(client, "lecturer@uni.edu")
    ltoken = inquiry["surveyLinks"]["lecturer"].rsplit("/", 1)[1]
    assert client.get(f"/api/public/surveys/{ltoken}").status_code == 401
    assert client.get(f"/api/public/surveys/{ltoken}", headers=admin).status_code == 403
    mine = {s["token"]: s for s in client.get("/api/lecturer/surveys", headers=lecturer).json()}
    assert ltoken in mine and not mine[ltoken]["submitted"]
    lsurvey = client.get(f"/api/public/surveys/{ltoken}", headers=lecturer).json()
    assert lsurvey["group"] == "lecturer" and lsurvey["questions"]
    assert client.post(f"/api/public/surveys/{ltoken}", headers=lecturer, json={"answers": full_answers(lsurvey)}).status_code == 201
    assert client.post(f"/api/public/surveys/{ltoken}", headers=lecturer, json={"answers": full_answers(lsurvey)}).status_code == 409
    assert {s["token"]: s for s in client.get("/api/lecturer/surveys", headers=lecturer).json()}[ltoken]["submitted"]
    lect = client.post(f"/api/inquiries/{inquiry['id']}/simulate-responses", headers=admin, json={"group": "lecturer", "count": 1}).json()
    assert lect["responses"] == {"student": 10, "lecturer": 2}

    results = client.get(f"/api/inquiries/{inquiry['id']}/results", headers=admin).json()
    assert results["groups"]["student"]["fired"] and 6 in results["groups"]["student"]["flaggedWeeks"]
    comment_examples = [e for t in results["themes"] for e in t["examples"]]
    assert comment_examples and all("@" not in e for e in comment_examples)

    # 4. close -> proposal
    r = client.post(f"/api/inquiries/{inquiry['id']}/close", headers=admin)
    assert r.status_code == 200, r.text
    proposal = client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=admin).json()
    assert proposal["status"] == "PROPOSED" and proposal["triggered"] and proposal["changes"]
    assert proposal["canEdit"] and [a["action"] for a in proposal["allowedActions"]] == ["submit"]
    pid = proposal["id"]

    # 5. human edit, then workflow with role checks
    weeks = proposal["document"]["weeks"]
    weeks[2]["homework"] = "Queue simulation (shortened)"
    proposal = client.put(f"/api/proposals/{pid}/document", headers=admin, json={"document": {"weeks": weeks}}).json()
    assert proposal["document"]["weeks"][2]["homework"] == "Queue simulation (shortened)"
    assert proposal["warnings"] == []

    head, registrar = (login(client, e) for e in ("head@uni.edu", "registrar@uni.edu"))
    assert client.post(f"/api/proposals/{pid}/actions", headers=head, json={"action": "submit"}).status_code == 403
    # lecturers can't open a proposal until it reaches their review stage
    assert client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=lecturer).status_code == 404
    assert client.post(f"/api/proposals/{pid}/actions", headers=lecturer, json={"action": "submit"}).status_code == 404
    client.post(f"/api/proposals/{pid}/actions", headers=admin, json={"action": "submit"})
    assert [p["proposalId"] for p in client.get("/api/proposals/pending-review", headers=lecturer).json()] == [pid]
    assert client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=lecturer).json()["status"] == "LECTURER_REVIEW"
    assert client.put(f"/api/proposals/{pid}/document", headers=lecturer, json={"document": {}}).status_code == 403
    assert client.put(f"/api/proposals/{pid}/document", headers=admin, json={"document": {}}).status_code == 403
    client.post(f"/api/proposals/{pid}/actions", headers=lecturer, json={"action": "approve"})
    assert client.post(f"/api/proposals/{pid}/actions", headers=head, json={"action": "request_revision"}).status_code == 403  # comment required
    p = client.post(f"/api/proposals/{pid}/actions", headers=head, json={"action": "request_revision", "comment": "Keep Lab 4 in week 6"}).json()
    assert p["status"] == "REVISION_REQUESTED"
    assert client.post(f"/api/proposals/{pid}/actions", headers=lecturer, json={"action": "submit"}).status_code == 404
    p = client.post(f"/api/proposals/{pid}/actions", headers=admin, json={"action": "submit"}).json()
    assert p["status"] == "LECTURER_REVIEW" and p["revision"] == 2
    for who in (lecturer, head, registrar):
        p = client.post(f"/api/proposals/{pid}/actions", headers=who, json={"action": "approve"}).json()
    assert p["status"] == "APPROVED" and p["approved"]
    assert [r["toStatus"] for r in p["reviews"]][-3:] == ["DEPT_REVIEW", "REGISTRAR_REVIEW", "APPROVED"]

    # 6. export: DOCX edits the uploaded original; PDF renders the template
    r = client.get(f"/api/proposals/{pid}/export?format=docx", headers=admin)
    assert r.status_code == 200 and 'filename="CSC201_2026-09_syllabus.docx"' in r.headers["content-disposition"]
    doc = Document(io.BytesIO(r.content))
    assert doc.paragraphs[0].text.startswith("CSC201")  # original header, no DRAFT banner
    assert "Queue simulation (shortened)" in doc.tables[0].rows[2].cells[1].text
    r = client.get(f"/api/proposals/{pid}/export?format=pdf", headers=admin)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")

    audit = client.get(f"/api/proposals/{pid}/audit", headers=admin).json()
    actions = [a["action"] for a in audit]
    for expected in ("created", "launched", "closed", "proposed", "edited", "submit", "request_revision", "approve", "exported_docx"):
        assert expected in actions


def test_deadline_watcher_closes_and_proposes(client):
    admin = login(client, "admin@uni.edu")
    inquiry = client.post("/api/inquiries", headers=admin, json={"courseCodes": ["MPU3192"], "intake": "2027/02", "audiences": ["student"]}).json()[0]
    client.post(f"/api/inquiries/{inquiry['id']}/questions/approve", headers=admin)
    client.put(f"/api/inquiries/{inquiry['id']}/deadline", headers=admin, json={"deadline": iso_in(seconds=1)})
    deadline = time.time() + 10
    while time.time() < deadline:
        if client.get(f"/api/inquiries/{inquiry['id']}", headers=admin).json()["status"] == "closed":
            break
        time.sleep(0.2)
    proposal = client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=admin).json()
    assert proposal["status"] == "PROPOSED" and not proposal["triggered"]  # no responses -> no changes


def test_lecturers_and_students_cannot_see_or_set_up_inquiries(client):
    lecturer = login(client, "lecturer@uni.edu")
    for method, path, body in (
        ("get", "/api/inquiries", None),
        ("post", "/api/inquiries", {"courseCodes": ["SOF106"], "intake": "2027/02", "audiences": ["student"]}),
        ("get", "/api/courses", None),
        ("post", "/api/courses", {"code": "XYZ101", "name": "x", "plan": [{"week": 1, "topic": "t", "hours": 1}]}),
    ):
        r = client.request(method.upper(), path, headers=lecturer, json=body)
        assert r.status_code == 403, (path, r.status_code)
    some_id = client.get("/api/inquiries", headers=login(client, "admin@uni.edu")).json()[0]["id"]
    for path in (f"/api/inquiries/{some_id}", f"/api/inquiries/{some_id}/results", f"/api/inquiries/{some_id}/questions"):
        assert client.get(path, headers=lecturer).status_code == 403
        assert client.get(path).status_code == 401  # students have no account at all
    assert client.get("/api/lecturer/surveys", headers=login(client, "head@uni.edu")).status_code == 403

    # Students only get the list of open student surveys: no counts, links to other groups or results.
    open_surveys = client.get("/api/public/surveys").json()
    assert {s["courseCode"] for s in open_surveys} >= {"SOF106"}
    assert all(set(s) == {"courseCode", "courseName", "intake", "deadline", "token"} for s in open_surveys)
    assert "BSC123" not in {s["courseCode"] for s in open_surveys}  # planned, not issued yet
    # Lecturers see only open lecturer surveys.
    assert all(set(s) >= {"token", "submitted"} for s in client.get("/api/lecturer/surveys", headers=lecturer).json())


def test_upload_limit_and_admin_only(client):
    admin, lecturer = login(client, "admin@uni.edu"), login(client, "lecturer@uni.edu")
    big = b"0" * (4 * 1024 * 1024 + 10)
    assert client.post("/api/syllabi/parse", headers=admin, files={"file": ("big.pdf", big)}).status_code == 413
    assert client.post("/api/syllabi/parse", headers=lecturer, files={"file": ("x.pdf", b"x")}).status_code == 403


def test_close_is_atomic_and_cron_endpoint(client):
    from app.core.config import settings
    from app.models import Inquiry
    from app.services.lifecycle.inquiry_lifecycle import LifecycleError, close_inquiry, sweep_expired_if_due

    admin = login(client, "admin@uni.edu")
    inquiry = client.post("/api/inquiries", headers=admin, json={"courseCodes": ["SOF106"], "intake": "2028/02", "audiences": ["student"]}).json()[0]
    client.post(f"/api/inquiries/{inquiry['id']}/questions/approve", headers=admin)
    client.put(f"/api/inquiries/{inquiry['id']}/deadline", headers=admin, json={"deadline": iso_in(days=1)})
    with Session(engine) as first, Session(engine) as second:
        a, b = first.get(Inquiry, inquiry["id"]), second.get(Inquiry, inquiry["id"])  # both see "ongoing"
        close_inquiry(first, a, "test")
        first.commit()
        try:
            close_inquiry(second, b, "test")
            raise AssertionError("second close should fail")
        except LifecycleError:
            pass
    assert client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=admin).status_code == 200

    assert client.get("/api/cron/close-expired").status_code == 404  # disabled without CRON_SECRET
    object.__setattr__(settings, "cron_secret", "s3cret")
    try:
        assert client.get("/api/cron/close-expired", headers={"Authorization": "Bearer nope"}).status_code == 401
        r = client.get("/api/cron/close-expired", headers={"Authorization": "Bearer s3cret"})
        assert r.status_code == 200 and isinstance(r.json()["closed"], list)
    finally:
        object.__setattr__(settings, "cron_secret", None)
    assert isinstance(sweep_expired_if_due(0), list)


def test_sign_in_options(client):
    opts = client.get("/api/auth/options").json()
    assert opts["demoPassword"] == "demo1234" and len(opts["demoAccounts"]) == 4
