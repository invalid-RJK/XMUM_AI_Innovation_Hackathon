"""Inquiries created for students only, before the student survey was removed."""

from sqlmodel import Session

from app.core.database import engine
from app.models import RespondentGroup
from app.services.lifecycle.inquiry_lifecycle import survey_questions
from tests.test_api_end_to_end import iso_in, login


def _make_student_only(inquiry_id: str) -> None:
    with Session(engine) as session:
        for q in survey_questions(session, inquiry_id):
            q.group = RespondentGroup.STUDENT
            session.add(q)
        session.commit()


def test_student_only_inquiries_need_lecturer_questions(client):
    admin, lecturer = login(client, "admin@uni.edu"), login(client, "lecturer@uni.edu")
    made = [client.post("/api/inquiries", headers=admin, json={"courseCodes": ["SOF106"], "intake": i}).json()[0]
            for i in ("2034/02", "2034/09")]
    planned, ongoing = (f"/api/inquiries/{i['id']}" for i in made)
    client.post(f"{ongoing}/questions/approve", headers=admin)
    client.put(f"{ongoing}/deadline", headers=admin, json={"deadline": iso_in(days=1)})
    for i in made:
        _make_student_only(i["id"])

    # Planned: it cannot be approved until lecturer questions are drafted.
    assert client.post(f"{planned}/questions/approve", headers=admin).status_code == 400
    assert client.post(f"{planned}/questions/regenerate", headers=admin).status_code == 200
    assert client.post(f"{planned}/questions/approve", headers=admin).status_code == 200

    # Ongoing: never offered to lecturers as an empty survey; it can still be closed, with no changes.
    token = made[1]["surveyLink"].rsplit("/", 1)[1]
    assert token not in {s["token"] for s in client.get("/api/lecturer/surveys", headers=lecturer).json()}
    assert not client.get(f"/api/public/surveys/{token}", headers=lecturer).json()["open"]
    assert client.post(f"/api/public/surveys/{token}", headers=lecturer, json={"answers": {}}).status_code == 409
    assert client.post(f"{ongoing}/close", headers=admin).status_code == 200
    assert not client.get(f"/api/proposals/by-inquiry/{made[1]['id']}", headers=admin).json()["triggered"]
