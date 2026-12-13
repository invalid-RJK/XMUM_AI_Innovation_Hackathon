import os
import tempfile

# Isolated data dir per test session; must be set before `app` is imported.
os.environ["LA_DATA_DIR"] = tempfile.mkdtemp(prefix="la-test-")
os.environ.setdefault("LA_DEADLINE_CHECK_SECONDS", "0.2")
os.environ["LA_LLM"] = "off"  # tests never call the real API; Claude paths are tested with a fake client

import json  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.models import Course  # noqa: E402

CATALOG = Path(__file__).resolve().parents[1] / "app" / "seed" / "course_catalog.json"


@pytest.fixture
def catalog_course():
    def make(code: str = "SOF106") -> Course:
        data = next(c for c in json.loads(CATALOG.read_text()) if c["code"] == code)
        return Course(**data, created_at="2026-01-01T00:00:00.000Z")

    return make


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str) -> dict[str, str]:
    r = client.post("/api/auth/login", json={"email": email, "password": "demo1234"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
