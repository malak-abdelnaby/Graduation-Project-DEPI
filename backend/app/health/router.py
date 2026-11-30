"""Health endpoints, used by Docker health checks and by humans debugging.

- /api/health/live  : "is the process running?" Never touches the database.
- /api/health/ready : "can it serve real traffic?" Checks that the database is reachable
                      and that the schema is fully migrated.
"""

import logging
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db.session import get_engine
from app.ml.inference import get_correctness_service

router = APIRouter(prefix="/api/health", tags=["health"])
logger = logging.getLogger(__name__)

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _expected_revision() -> str | None:
    script = ScriptDirectory.from_config(Config(str(_ALEMBIC_INI)))
    return script.get_current_head()


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready() -> JSONResponse:
    checks: dict[str, str] = {}
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
            current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        checks["migrations"] = "ok" if current == _expected_revision() else "pending"
    except Exception as exc:
        # Log the reason for operators, but don't send connection details to clients.
        logger.warning("readiness check failed", extra={"fields": {"error": type(exc).__name__}})
        checks.setdefault("database", "unavailable")
        checks.setdefault("migrations", "unknown")
    healthy = all(v == "ok" for v in checks.values())
    # The ML model is informational: without it the app still works, using a clearly
    # labelled heuristic, so it doesn't affect readiness.
    ml = get_correctness_service().status()
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={
            "status": "ok" if healthy else "unavailable",
            "checks": checks,
            "ml_model": {"status": ml["status"], "version": ml["version"]},
        },
    )
