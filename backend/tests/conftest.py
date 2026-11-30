"""Shared test fixtures.

Tests run against a real PostgreSQL database (not SQLite), so they exercise the same SQL,
constraints and migrations as production. The test database is separate from the app's
database: TEST_DATABASE_URL must point to it. It is created if missing, migrated once per
test run, and emptied between tests.

Run with Docker (recommended):  docker compose --profile test run --rm backend-test
"""

import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")
if not TEST_DATABASE_URL:
    raise RuntimeError("Set TEST_DATABASE_URL to a dedicated test database before running tests.")
if make_url(TEST_DATABASE_URL).database in {None, "", "intervo"}:
    raise RuntimeError("TEST_DATABASE_URL must not point at the main 'intervo' database.")

# Configure the app for tests before any app module reads settings.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"
os.environ.setdefault("COOKIE_SECURE", "false")  # TestClient talks plain HTTP
# Background jobs (evaluation, reports, CV enrichment) run synchronously in tests.
os.environ["BACKGROUND_INLINE"] = "true"
# Tests never reach out to job APIs, Ollama or speech engines.
os.environ["JOB_FETCH_ENABLED"] = "false"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["STT_PROVIDER"] = "none"
# Uploaded files go to a throwaway folder, never to the real uploads volume.
UPLOAD_DIR = tempfile.mkdtemp(prefix="intervo-test-uploads-")
os.environ["UPLOAD_DIR"] = UPLOAD_DIR

CSRF = {"X-Requested-With": "intervo"}


def _ensure_database_exists(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()


def alembic_config() -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    _ensure_database_exists(TEST_DATABASE_URL)
    cfg = alembic_config()
    command.downgrade(cfg, "base")  # start clean even if a previous run crashed
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    yield
    from app.core.rate_limit import reset_all_limiters
    from app.db.session import get_engine

    # CASCADE follows foreign keys, so this empties every table that belongs to a user.
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE users CASCADE"))
    reset_all_limiters()
    from app.llm.provider import set_llm_provider
    from app.speech.stt import set_stt

    set_llm_provider(None)
    set_stt(None)
    with get_engine().begin() as conn:  # shared tables that don't belong to a user
        conn.execute(text("TRUNCATE job_listings, job_fetch_log CASCADE"))
    for child in Path(UPLOAD_DIR).iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def register(
    client: TestClient,
    email: str = "ada@example.com",
    password: str = "correct horse battery",
    display_name: str = "Ada",
):
    return client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
        headers=CSRF,
    )
