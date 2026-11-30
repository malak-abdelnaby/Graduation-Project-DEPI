"""Hardening tests: hostile uploads, session expiry, error leakage, log privacy, authorisation.

These try to break the app the way a careless or malicious client might.
"""

import io
import logging
import os
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import text

from app.core.config import Settings
from app.cv import text_extraction
from app.db.session import get_sessionmaker
from tests.conftest import CSRF, register
from tests.documents import make_docx

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def upload(client: TestClient, data: bytes, filename: str) -> dict:
    response = client.post("/api/cv", files={"file": (filename, data, DOCX)}, headers=CSRF)
    return {
        "status": response.status_code,
        "code": response.json()["error"]["code"] if response.status_code >= 400 else None,
    }


# ---------- hostile files ----------


def _pdf(pages: int, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if password:
        writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("label", "data", "filename", "expected"),
    [
        ("random bytes with a PDF header", b"%PDF-" + os.urandom(4000), "cv.pdf", "cv_unreadable"),
        ("password-protected PDF", _pdf(1, "secret"), "cv.pdf", "cv_unreadable"),
        ("PDF with too many pages", _pdf(25), "cv.pdf", "cv_unreadable"),
        ("PDF without text", _pdf(1), "cv.pdf", "cv_no_text"),
        ("truncated Word file", make_docx()[:2000], "cv.docx", "invalid_file"),
        ("zip without a Word document", _zip({"hello.txt": b"hi"}), "cv.docx", "invalid_file"),
        # 60 MB of zeros compresses to ~60 KB: a classic "zip bomb".
        (
            "zip bomb",
            _zip({"word/document.xml": b"<w/>", "big.bin": b"\0" * 60_000_000}),
            "cv.docx",
            "invalid_file",
        ),
        ("executable renamed to .pdf", b"MZ\x90\x00" + os.urandom(1000), "cv.pdf", "invalid_file"),
        ("script file", b"#!/bin/sh\nrm -rf /", "cv.sh", "unsupported_file_type"),
    ],
)
def test_hostile_uploads_are_rejected_safely(
    client: TestClient, label: str, data: bytes, filename: str, expected: str
) -> None:
    register(client)
    result = upload(client, data, filename)
    assert result["code"] == expected, label
    assert 400 <= result["status"] < 500, label
    assert client.get("/api/cv").status_code == 404  # nothing was stored


def test_extraction_reports_a_crashed_child_as_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    """If the parser process dies (e.g. hits its memory limit), the user gets a clean error."""

    class DeadPipe:
        def poll(self, timeout: float) -> bool:
            return True

        def recv(self) -> object:
            raise EOFError

        def close(self) -> None: ...

    class FakeProcess:
        def __init__(self, *args: object, **kwargs: object) -> None: ...
        def start(self) -> None: ...
        def is_alive(self) -> bool:
            return False

        def join(self, timeout: float) -> None: ...

    class FakeContext:
        Process = FakeProcess

        @staticmethod
        def Pipe(duplex: bool) -> tuple[DeadPipe, DeadPipe]:  # noqa: N802 - mirrors multiprocessing
            return DeadPipe(), DeadPipe()

    monkeypatch.setattr(text_extraction, "_context", FakeContext())
    from app.core.errors import AppError

    with pytest.raises(AppError) as error:
        text_extraction.extract_text(b"%PDF-", "pdf")
    assert error.value.code == "cv_unreadable"


# ---------- sessions and cookies ----------


def test_expired_sessions_are_rejected_and_cleaned_up(client: TestClient) -> None:
    register(client)
    with get_sessionmaker()() as db:
        db.execute(
            text("UPDATE auth_sessions SET expires_at = :t"),
            {"t": datetime.now(UTC) - timedelta(minutes=1)},
        )
        db.commit()
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    with get_sessionmaker()() as db:
        assert db.execute(text("SELECT count(*) FROM auth_sessions")).scalar_one() == 0


def test_cookies_are_secure_outside_development() -> None:
    # cookie_secure=None means "decide from APP_ENV" (the test environment itself sets
    # COOKIE_SECURE=false, so it's passed explicitly here).
    base = {"database_url": "postgresql+psycopg://x@y/z"}
    assert Settings(app_env="production", cookie_secure=None, **base).session_cookie_secure
    assert not Settings(app_env="development", cookie_secure=None, **base).session_cookie_secure
    assert Settings(app_env="development", cookie_secure=True, **base).session_cookie_secure


# ---------- errors never leak internals ----------


def test_unexpected_errors_return_a_generic_message(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(client)
    from app.jobs import service

    def explode(*args: object) -> None:
        raise RuntimeError("password=hunter2 at /app/secret/path.py line 42")

    monkeypatch.setattr(service, "list_jobs", explode)
    response = TestClient(client.app, raise_server_exceptions=False)
    response.cookies.update(client.cookies)
    result = response.get("/api/jobs")
    assert result.status_code == 500
    body = result.text
    assert "hunter2" not in body and "/app/" not in body and "Traceback" not in body
    assert result.json()["error"]["code"] == "internal_error"
    assert result.json()["error"]["request_id"]


def test_failed_evaluation_keeps_the_answer_and_retries_later(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(client)
    job = client.post("/api/jobs", json={"role_key": "general"}, headers=CSRF).json()
    draft = client.post(
        "/api/interviews",
        headers=CSRF,
        json={"job_id": job["id"], "interview_type": "behavioral", "num_questions": 3},
    ).json()
    interview = client.post(f"/api/interviews/{draft['id']}/start", headers=CSRF).json()

    from app.evaluation import service as evaluation_service

    def broken(**kwargs: object) -> None:
        raise RuntimeError("evaluation crashed")

    monkeypatch.setattr(evaluation_service, "evaluate", broken)
    while interview["status"] == "in_progress":
        interview = client.post(
            f"/api/interviews/{interview['id']}/answers",
            json={
                "question_id": interview["current_question"]["id"],
                "text": "At the time I led the project and as a result we shipped early.",
            },
            headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
        ).json()
    assert all(q["answer"]["evaluation_status"] == "failed" for q in interview["questions"])

    monkeypatch.undo()  # evaluation works again: the report retries the failed ones
    report = client.get(f"/api/interviews/{interview['id']}/report").json()["content"]
    assert all(q["evaluation_status"] == "completed" for q in report["questions"])


# ---------- privacy in logs ----------


def test_logs_never_contain_passwords_tokens_or_answers(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    secret_answer = "My secret answer mentions Zanzibar-Quokka-42 deliberately."
    password = "correct horse battery"
    with caplog.at_level(logging.DEBUG):
        register(client, password=password)
        client.post("/api/cv", files={"file": ("cv.docx", make_docx(), DOCX)}, headers=CSRF)
        job = client.post("/api/jobs", json={"role_key": "general"}, headers=CSRF).json()
        draft = client.post(
            "/api/interviews",
            headers=CSRF,
            json={"job_id": job["id"], "interview_type": "behavioral", "num_questions": 3},
        ).json()
        interview = client.post(f"/api/interviews/{draft['id']}/start", headers=CSRF).json()
        client.post(
            f"/api/interviews/{interview['id']}/answers",
            json={"question_id": interview["current_question"]["id"], "text": secret_answer},
            headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
        )
    logged = "\n".join(r.getMessage() + str(getattr(r, "fields", "")) for r in caplog.records)
    token = client.cookies.get("intervo_session") or "no-token"
    for secret in (password, token, "Zanzibar-Quokka", "Budget Tracker", "ada@example.com"):
        assert secret not in logged, secret


# ---------- authorisation sweep ----------


def test_every_resource_endpoint_hides_other_users_data(client: TestClient) -> None:
    register(client)
    job = client.post("/api/jobs", json={"role_key": "general"}, headers=CSRF).json()
    draft = client.post(
        "/api/interviews",
        headers=CSRF,
        json={"job_id": job["id"], "interview_type": "behavioral", "num_questions": 3},
    ).json()
    interview_id = draft["id"]
    from app.main import app

    with TestClient(app) as other:
        register(other, email="mallory@example.com")
        attempts = [
            other.get(f"/api/jobs/{job['id']}"),
            other.delete(f"/api/jobs/{job['id']}", headers=CSRF),
            other.get(f"/api/interviews/{interview_id}"),
            other.post(f"/api/interviews/{interview_id}/start", headers=CSRF),
            other.post(f"/api/interviews/{interview_id}/abandon", headers=CSRF),
            other.get(f"/api/interviews/{interview_id}/report"),
            other.post(
                f"/api/interviews/{interview_id}/answers",
                headers={**CSRF, "Idempotency-Key": uuid.uuid4().hex},
                json={"question_id": str(uuid.uuid4()), "text": "x"},
            ),
        ]
        assert [r.status_code for r in attempts] == [404] * len(attempts)
    # The owner's data is untouched.
    assert client.get(f"/api/interviews/{interview_id}").json()["status"] == "draft"
    assert client.get(f"/api/jobs/{job['id']}").status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/api/auth/me",
        "/api/profile",
        "/api/cv",
        "/api/jobs",
        "/api/interviews",
        "/api/progress",
        f"/api/interviews/{uuid.uuid4()}/report",
    ],
)
def test_protected_endpoints_require_login(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401
