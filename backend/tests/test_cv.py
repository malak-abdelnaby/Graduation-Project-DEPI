"""CV upload, validation, extraction, review, replacement and deletion."""

import os
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.cv.parser import estimate_years, parse_cv
from tests.conftest import CSRF, UPLOAD_DIR, register
from tests.documents import SAMPLE_CV_LINES, make_docx, make_pdf

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def upload(client: TestClient, data: bytes, filename: str = "cv.docx", ctype: str = DOCX_TYPE):
    return client.post("/api/cv", files={"file": (filename, data, ctype)}, headers=CSRF)


@pytest.fixture
def keep_files():
    settings = get_settings()
    settings.cv_keep_file = True
    yield
    settings.cv_keep_file = False


def stored_files() -> list[Path]:
    return [p for p in Path(UPLOAD_DIR).rglob("*") if p.is_file()]


# ---------- parser (no database needed) ----------


def test_parser_extracts_structured_fields() -> None:
    result = parse_cv("\n".join(SAMPLE_CV_LINES))
    assert {"Python", "FastAPI", "PostgreSQL", "Docker", "Django", "React"} <= set(result.skills)
    assert "Software Engineer" in result.job_titles
    assert "Junior Developer" in result.job_titles
    assert any("BSc Computer Science" in e for e in result.education)
    assert result.projects[0] == "Budget Tracker"
    assert {"experience", "education", "projects", "skills"} <= set(result.sections_found)


def test_years_of_experience_merges_overlapping_ranges() -> None:
    lines = ["Jan 2020 - Dec 2020", "Jun 2020 - Jun 2021", "2023 - Present"]
    # 2020-01..2021-06 = 17 months, plus 2023-01..2024-01 = 12 months -> 29 months
    assert estimate_years(lines, today=date(2024, 1, 15)) == 2.4


def test_parser_explains_what_it_could_not_find() -> None:
    result = parse_cv("Just a few words about cooking and gardening, nothing else here.")
    assert result.skills == []
    assert any("skills" in note.lower() for note in result.notes)
    assert any("experience" in note.lower() for note in result.notes)


# ---------- upload API ----------


def test_upload_docx_extracts_and_stores_privately(client: TestClient) -> None:
    register(client)
    response = upload(client, make_docx(), filename="../../etc/My CV.docx")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["file_type"] == "docx"
    assert "Python" in body["extracted"]["skills"]
    assert body["reviewed"]["skills"] == body["extracted"]["skills"]
    assert body["extracted"]["years_experience"] is not None
    # The original name is kept for display only, without its path.
    assert body["original_filename"] == "My CV.docx"

    # Privacy default (CV_KEEP_FILE=false): the file itself is never written to disk.
    assert body["file_retained"] is False
    assert stored_files() == []


def test_cv_file_is_stored_safely_when_retention_is_enabled(client: TestClient, keep_files) -> None:
    register(client)
    body = upload(client, make_docx(), filename="../../etc/My CV.docx").json()
    assert body["file_retained"] is True
    files = stored_files()
    assert len(files) == 1
    assert "My CV" not in str(files[0])  # the path is server-generated
    assert oct(files[0].stat().st_mode & 0o777) == "0o600"


def test_upload_pdf(client: TestClient) -> None:
    register(client)
    response = upload(client, make_pdf(), filename="cv.pdf", ctype="application/pdf")
    assert response.status_code == 201, response.text
    assert "PostgreSQL" in response.json()["extracted"]["skills"]


def test_file_type_is_checked_by_content_not_name(client: TestClient) -> None:
    register(client)
    fake = upload(client, b"just some text, not a PDF", filename="cv.pdf", ctype="application/pdf")
    assert fake.status_code == 422
    assert fake.json()["error"]["code"] == "invalid_file"

    old_word = upload(client, b"\xd0\xcf\x11\xe0 legacy", filename="cv.doc")
    assert old_word.status_code == 415

    text_file = upload(client, b"hello", filename="cv.txt", ctype="text/plain")
    assert text_file.status_code == 415
    assert upload(client, b"", filename="cv.pdf").status_code == 422
    assert stored_files() == []


def test_too_large_files_are_rejected(client: TestClient) -> None:
    register(client)
    slightly_too_big = b"%PDF-" + b"0" * (5 * 1024 * 1024)
    response = upload(client, slightly_too_big, filename="cv.pdf")
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"

    huge = b"%PDF-" + b"0" * (7 * 1024 * 1024)
    response = upload(client, huge, filename="cv.pdf")
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_pdf_without_text_is_rejected_with_explanation(client: TestClient) -> None:
    register(client)
    response = upload(client, make_pdf(["   "]), filename="scan.pdf", ctype="application/pdf")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "cv_no_text"


def test_replacing_a_cv_removes_the_old_file(client: TestClient, keep_files) -> None:
    register(client)
    first = upload(client, make_docx()).json()
    second = upload(client, make_pdf(), filename="new.pdf", ctype="application/pdf").json()
    assert first["id"] == second["id"]  # still one CV per user
    assert second["file_type"] == "pdf"
    files = stored_files()
    assert len(files) == 1 and files[0].suffix == ".pdf"


def test_review_edits_are_validated_and_kept_separately(client: TestClient) -> None:
    register(client)
    upload(client, make_docx())
    bad = client.put("/api/cv/review", json={"skills": ["Basket Weaving"]}, headers=CSRF)
    assert bad.status_code == 422

    edit = {
        "skills": ["python", "Kubernetes"],
        "job_titles": ["Backend Engineer"],
        "education": [],
        "projects": ["Budget Tracker"],
        "years_experience": 4,
    }
    response = client.put("/api/cv/review", json=edit, headers=CSRF)
    assert response.status_code == 200
    body = response.json()
    assert body["reviewed"]["skills"] == ["Python", "Kubernetes"]  # canonical names
    assert "Django" in body["extracted"]["skills"]  # the parser's original output is kept


def test_delete_cv_and_account_remove_files(client: TestClient, keep_files) -> None:
    register(client)
    upload(client, make_docx())
    assert client.delete("/api/cv", headers=CSRF).status_code == 204
    assert stored_files() == []
    assert client.get("/api/cv").status_code == 404

    upload(client, make_docx())
    response = client.request(
        "DELETE", "/api/auth/account", json={"password": "correct horse battery"}, headers=CSRF
    )
    assert response.status_code == 204
    assert stored_files() == []


def test_cv_requires_login(client: TestClient) -> None:
    assert upload(client, make_docx()).status_code == 401


def test_skills_endpoint_lists_taxonomy(client: TestClient) -> None:
    skills = client.get("/api/skills").json()["skills"]
    names = {s["name"] for s in skills}
    assert {"Python", "PostgreSQL", "React"} <= names


def test_upload_dir_is_isolated_for_tests() -> None:
    assert os.environ["UPLOAD_DIR"] == UPLOAD_DIR
