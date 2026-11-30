"""The interview workflow through the API: configure, start, answer, follow-ups, resume."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import get_sessionmaker
from tests.conftest import CSRF, register
from tests.documents import make_docx

STRONG_GENERIC_ANSWER = (
    "At the time our team had a tight deadline on a project. I decided to split the work, "
    "I built the core API and I organised daily check-ins. As a result we delivered on time "
    "and reduced errors by 30 percent. I learned to plan buffers; next time I would start "
    "testing earlier. An index uses a b-tree so lookups avoid a scan; writes must maintain "
    "it and it uses storage. Transactions are all or nothing with rollback and isolation."
)


def setup_job(client: TestClient, role: str = "backend_engineer") -> str:
    register(client)
    return client.post("/api/jobs", json={"role_key": role}, headers=CSRF).json()["id"]


def create_and_start(client: TestClient, job_id: str, **config: object) -> dict:
    body = {"job_id": job_id, "interview_type": "technical", "num_questions": 3, **config}
    draft = client.post("/api/interviews", json=body, headers=CSRF)
    assert draft.status_code == 201, draft.text
    assert draft.json()["status"] == "draft"
    started = client.post(f"/api/interviews/{draft.json()['id']}/start", headers=CSRF)
    assert started.status_code == 200, started.text
    return started.json()


def answer(client: TestClient, interview: dict, text_: str, key: str | None = None):
    return client.post(
        f"/api/interviews/{interview['id']}/answers",
        json={"question_id": interview["current_question"]["id"], "text": text_},
        headers={**CSRF, "Idempotency-Key": key or uuid.uuid4().hex},
    )


def test_full_interview_flow_with_follow_up(client: TestClient) -> None:
    job_id = setup_job(client)
    interview = create_and_start(client, job_id)
    assert interview["status"] == "in_progress"
    assert interview["progress"] == {"main_answered": 0, "main_total": 3, "follow_ups": 0}
    # Only the current question is visible; upcoming ones stay hidden.
    assert len(interview["questions"]) == 1
    assert interview["current_question"]["reference_answer"] is None
    assert interview["current_question"]["selection_reason"]

    # A very short answer covers few rubric points, so a follow-up is asked.
    response = answer(client, interview, "I am not sure.")
    assert response.status_code == 201
    interview = response.json()
    follow_up = interview["current_question"]
    assert follow_up["kind"] == "follow_up"
    assert follow_up["number"] == 2
    assert "could you also cover" in follow_up["text"].lower()

    # Follow-ups never get their own follow-ups.
    interview = answer(client, interview, "Still not sure.").json()
    assert interview["current_question"]["kind"] == "main"

    while interview["status"] == "in_progress":
        interview = answer(client, interview, STRONG_GENERIC_ANSWER).json()

    assert interview["status"] == "completed"
    assert interview["current_question"] is None
    assert interview["progress"]["main_answered"] == 3
    assert interview["ended_at"] is not None
    # After completion, everything is revealed for learning.
    mains = [q for q in interview["questions"] if q["kind"] == "main"]
    assert all(q["reference_answer"] and q["rubric_points"] for q in mains)
    assert all(q["answer"]["evaluation_status"] == "completed" for q in interview["questions"])


def test_resume_after_refresh_returns_the_same_question(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    interview = answer(client, interview, STRONG_GENERIC_ANSWER).json()
    reloaded = client.get(f"/api/interviews/{interview['id']}").json()
    assert reloaded["current_question"]["id"] == interview["current_question"]["id"]
    assert reloaded["progress"] == interview["progress"]


def test_duplicate_submission_is_idempotent(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    first = answer(client, interview, STRONG_GENERIC_ANSWER, key="same-key-123")
    retry = answer(client, interview, STRONG_GENERIC_ANSWER, key="same-key-123")
    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["progress"] == first.json()["progress"]
    with get_sessionmaker()() as db:
        assert db.execute(text("SELECT count(*) FROM answers")).scalar_one() == 1

    conflicting = answer(client, interview, "A different answer", key="other-key-456")
    assert conflicting.status_code == 409
    assert conflicting.json()["error"]["code"] == "already_answered"


def test_answers_must_follow_the_order(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    with get_sessionmaker()() as db:
        later = (
            db.execute(
                text(
                    "SELECT id FROM session_questions WHERE session_id = :s ORDER BY position DESC"
                ),
                {"s": interview["id"]},
            )
            .scalars()
            .first()
        )
    response = client.post(
        f"/api/interviews/{interview['id']}/answers",
        json={"question_id": str(later), "text": "Skipping ahead"},
        headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_current_question"


def test_answer_validation(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    assert answer(client, interview, "   ").status_code == 422
    assert answer(client, interview, "x" * 5001).status_code == 422
    missing_key = client.post(
        f"/api/interviews/{interview['id']}/answers",
        json={"question_id": interview["current_question"]["id"], "text": "hello"},
        headers=CSRF,
    )
    assert missing_key.status_code == 422


def test_state_transitions_are_enforced(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    again = client.post(f"/api/interviews/{interview['id']}/start", headers=CSRF)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "invalid_state_transition"

    abandoned = client.post(f"/api/interviews/{interview['id']}/abandon", headers=CSRF)
    assert abandoned.json()["status"] == "abandoned"
    late = answer(client, interview, STRONG_GENERIC_ANSWER)
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "interview_not_active"


def test_inactive_interviews_are_abandoned_after_seven_days(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    with get_sessionmaker()() as db:
        db.execute(
            text("UPDATE interview_sessions SET last_activity_at = :t WHERE id = :id"),
            {"t": datetime.now(UTC) - timedelta(days=8), "id": interview["id"]},
        )
        db.commit()
    assert client.get(f"/api/interviews/{interview['id']}").json()["status"] == "abandoned"


def test_cv_personalises_questions_and_is_snapshotted(client: TestClient) -> None:
    job_id = setup_job(client)
    client.post(
        "/api/cv",
        files={"file": ("cv.docx", make_docx(), "application/octet-stream")},
        headers=CSRF,
    )
    interview = create_and_start(client, job_id, interview_type="behavioral", num_questions=4)
    assert interview["used_cv"] is True
    first = interview["current_question"]
    assert first["source"] == "template"
    assert "your cv" in first["text"].lower()

    # Deleting the CV and the job later doesn't break the interview (snapshots + SET NULL).
    client.delete("/api/cv", headers=CSRF)
    client.delete(f"/api/jobs/{job_id}", headers=CSRF)
    reloaded = client.get(f"/api/interviews/{interview['id']}").json()
    assert reloaded["job_id"] is None
    assert reloaded["job_title"] == "Software Engineer (Backend)"
    assert reloaded["current_question"]["id"] == first["id"]


def test_history_lists_sessions_newest_first(client: TestClient) -> None:
    job_id = setup_job(client)
    first = create_and_start(client, job_id)
    second = create_and_start(client, job_id)
    listed = client.get("/api/interviews").json()
    assert [s["id"] for s in listed] == [second["id"], first["id"]]


def test_interviews_are_private(client: TestClient) -> None:
    interview = create_and_start(client, setup_job(client))
    from app.main import app

    with TestClient(app) as other:
        register(other, email="grace@example.com")
        assert other.get(f"/api/interviews/{interview['id']}").status_code == 404
        assert answer(other, interview, STRONG_GENERIC_ANSWER).status_code == 404
        assert other.get("/api/interviews").json() == []
        foreign_job = other.post(
            "/api/interviews",
            headers=CSRF,
            json={"job_id": interview["job_id"], "interview_type": "technical", "num_questions": 3},
        )
        assert foreign_job.status_code == 404
