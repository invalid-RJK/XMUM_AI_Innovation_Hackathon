"""Regression tests for holes found by probing the running API."""

import threading

from sqlmodel import Session

from app.core.database import engine
from app.services.collection import duplicate_submission_guard as guard
from tests.conftest import login
from tests.test_api_end_to_end import full_answers, iso_in, reset_rate_limits


def make_course(client, admin, code):
    plan = [{"week": w, "topic": f"Topic {w}", "due": "Lab 1" if w == 6 else "", "hours": 6} for w in range(1, 11)]
    r = client.post("/api/courses", headers=admin, json={"code": code, "name": "Hardening", "plan": plan, "teachingStaff": 2})
    assert r.status_code == 200, r.text
    return plan


def make_inquiry(client, admin, code, launch=True):
    r = client.post("/api/inquiries", headers=admin,
                    json={"courseCodes": [code], "intake": "2027/02", "audiences": ["student", "lecturer"]})
    inquiry = r.json()[0]
    if launch:
        client.post(f"/api/inquiries/{inquiry['id']}/questions/approve", headers=admin)
        r = client.put(f"/api/inquiries/{inquiry['id']}/deadline", headers=admin, json={"deadline": iso_in(days=1)})
        assert r.status_code == 200, r.text
    return inquiry


def together(n, call):
    """Run `call` n times at once and return the status codes."""
    barrier, codes = threading.Barrier(n), []

    def run():
        barrier.wait()
        codes.append(call().status_code)

    threads = [threading.Thread(target=run) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return sorted(codes)


def test_odd_tokens_are_refused_not_crashed(client):
    for header in (b"Bearer abc.\xe9", b"Bearer \xe9.abc", b"Bearer a.b.c", b"Bearer ."):
        assert client.get("/api/inquiries", headers=[(b"authorization", header)]).status_code == 401


def test_impossible_intake_month_is_refused(client):
    admin = login(client, "admin@uni.edu")
    for intake in ("2027/00", "2027/13", "2027/99", "0000/01"):
        r = client.post("/api/inquiries", headers=admin, json={"courseCodes": ["SOF106"], "intake": intake, "audiences": ["student"]})
        assert r.status_code == 422, intake


def test_wrong_passwords_are_limited(client):
    body = {"email": "registrar@uni.edu", "password": "wrong"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(guard.MAX_FAILED_LOGINS + 2)]
    assert codes == [401] * guard.MAX_FAILED_LOGINS + [429, 429]
    assert client.post("/api/auth/login", json=body | {"password": "demo1234"}).status_code == 429
    login(client, "admin@uni.edu")  # other accounts are unaffected
    with Session(engine) as session:
        guard.reset_rate_limits(session)


def test_course_in_use_cannot_be_replaced_and_lecturer_answers_once(client):
    reset_rate_limits()
    admin, lecturer = login(client, "admin@uni.edu"), login(client, "lecturer@uni.edu")
    plan = make_course(client, admin, "HRD101")
    inquiry = make_inquiry(client, admin, "HRD101")
    replace = {"code": "HRD101", "name": "Changed", "plan": plan[:1]}
    assert client.post("/api/courses", headers=admin, json=replace).status_code == 409

    token = inquiry["surveyLinks"]["lecturer"].rsplit("/", 1)[1]
    answers = full_answers(client.get(f"/api/public/surveys/{token}", headers=lecturer).json())
    codes = together(6, lambda: client.post(f"/api/public/surveys/{token}", headers=lecturer, json={"answers": answers}))
    assert codes == [201] + [409] * 5


def test_bad_proposal_edits_are_rejected_and_exports_keep_working(client):
    admin = login(client, "admin@uni.edu")
    make_course(client, admin, "HRD102")
    inquiry = make_inquiry(client, admin, "HRD102")
    proposal_id = client.post(f"/api/inquiries/{inquiry['id']}/close", headers=admin).json()["proposalId"]
    url = f"/api/proposals/{proposal_id}"
    document = client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=admin).json()["document"]
    week = document["weeks"][1]["id"]

    for bad in ({"weeks": "x"}, {"weeks": [{"id": week, "hours": "abc"}]}, {"weeks": [{"id": week, "hours": -1}]},
                {"courseName": 5}, {"objectives": "abc"}, {"weeks": [{"id": week, "topic": 7}]}):
        assert client.put(f"{url}/document", headers=admin, json={"document": bad}).status_code == 422, bad

    document["weeks"][1]["topic"] = "a\x00b\x0bc"
    r = client.put(f"{url}/document", headers=admin, json={"document": document})
    assert r.status_code == 200 and r.json()["document"]["weeks"][1]["topic"] == "abc"
    for fmt in ("docx", "pdf"):
        assert client.get(f"{url}/export?format={fmt}", headers=admin).status_code == 200

    # still undecided: the course stays locked; two simultaneous submits give one winner
    assert client.post("/api/courses", headers=admin,
                       json={"code": "HRD102", "name": "X", "plan": [{"week": 1, "topic": "t", "hours": 1}]}).status_code == 409
    codes = together(6, lambda: client.post(f"{url}/actions", headers=admin, json={"action": "submit"}))
    assert codes[0] == 200 and codes[1] != 200
    reviews = client.get(f"/api/proposals/by-inquiry/{inquiry['id']}", headers=admin).json()["reviews"]
    assert len(reviews) == 1
