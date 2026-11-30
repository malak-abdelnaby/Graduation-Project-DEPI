"""GET /api/progress: trends from saved reports, with comparability rules."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_sessionmaker
from tests.conftest import CSRF, register

GOOD = (
    "An index is a sorted b-tree so lookups avoid a full table scan; writes must maintain "
    "it and it uses extra storage. Transactions are all or nothing with rollback."
)


def complete_interview(client: TestClient, job_id: str, answer: str = GOOD) -> str:
    draft = client.post(
        "/api/interviews",
        headers=CSRF,
        json={"job_id": job_id, "interview_type": "technical", "num_questions": 3},
    ).json()
    interview = client.post(f"/api/interviews/{draft['id']}/start", headers=CSRF).json()
    while interview["status"] == "in_progress":
        interview = client.post(
            f"/api/interviews/{interview['id']}/answers",
            json={"question_id": interview["current_question"]["id"], "text": answer},
            headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
        ).json()
    return interview["id"]


def test_progress_is_empty_for_a_new_user(client: TestClient) -> None:
    register(client)
    progress = client.get("/api/progress").json()
    assert progress["completed"] == 0
    assert progress["coverage_trend"] == [] and progress["ml_trend"] == []
    assert progress["competencies"] == []
    assert progress["counts"] == {"draft": 0, "in_progress": 0, "completed": 0, "abandoned": 0}


def test_progress_tracks_completed_interviews_in_order(client: TestClient) -> None:
    register(client)
    job = client.post("/api/jobs", json={"role_key": "backend_engineer"}, headers=CSRF).json()
    first = complete_interview(client, job["id"], answer="I don't know.")
    second = complete_interview(client, job["id"])
    progress = client.get("/api/progress").json()

    assert progress["completed"] == 2
    assert [p["interview_id"] for p in progress["coverage_trend"]] == [first, second]
    assert progress["coverage_trend"][0]["value"] <= progress["coverage_trend"][1]["value"]
    assert len(progress["ml_trend"]) == 2  # the shipped model scored both
    assert all(0 <= p["value"] <= 1 for p in progress["ml_trend"])

    technical = next(c for c in progress["competencies"] if c["key"] == "technical_knowledge")
    assert technical["sessions"] == 2
    assert technical["latest"] is not None
    assert 0 <= technical["average"] <= 1


def test_reports_with_an_older_methodology_are_not_plotted(client: TestClient) -> None:
    register(client)
    job = client.post("/api/jobs", json={"role_key": "backend_engineer"}, headers=CSRF).json()
    old = complete_interview(client, job["id"])
    client.get(f"/api/interviews/{old}/report")  # build and save the report
    with get_sessionmaker()() as db:
        db.execute(text("UPDATE session_reports SET methodology_version = 'eval-0'"))
        db.commit()
    complete_interview(client, job["id"])

    progress = client.get("/api/progress").json()
    assert progress["completed"] == 2
    assert progress["excluded_sessions"] == 1
    assert len(progress["coverage_trend"]) == 1
    assert progress["coverage_trend"][0]["interview_id"] != old


def test_progress_is_private(client: TestClient) -> None:
    register(client)
    job = client.post("/api/jobs", json={"role_key": "backend_engineer"}, headers=CSRF).json()
    complete_interview(client, job["id"])
    from app.main import app

    with TestClient(app) as other:
        register(other, email="grace@example.com")
        assert other.get("/api/progress").json()["completed"] == 0
    assert client.get("/api/progress").json()["completed"] == 1
