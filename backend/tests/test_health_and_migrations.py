"""Health endpoints, error format, and migration correctness."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient

from app.db.models import Base
from app.db.session import get_engine
from tests.conftest import alembic_config


def test_live(client: TestClient) -> None:
    assert client.get("/api/health/live").json() == {"status": "ok"}


def test_ready_reports_database_and_migrations(client: TestClient) -> None:
    response = client.get("/api/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok", "migrations": "ok"}


def test_every_response_has_a_request_id(client: TestClient) -> None:
    response = client.get("/api/health/live")
    assert len(response.headers["X-Request-ID"]) >= 8


def test_unknown_route_uses_standard_error_format(client: TestClient) -> None:
    body = client.get("/api/does-not-exist").json()
    assert body["error"]["code"] == "not_found"
    assert "request_id" in body["error"]


def test_models_match_migrations() -> None:
    """If this fails, a model changed without a migration. Run `alembic revision --autogenerate`."""
    with get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_migrations_downgrade_and_upgrade_cleanly() -> None:
    cfg = alembic_config()
    get_engine().dispose()  # release pooled connections so DROP TABLE isn't blocked
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
