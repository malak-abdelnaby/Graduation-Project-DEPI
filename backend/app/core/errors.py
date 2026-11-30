"""One consistent error format for every API response.

Every error the API returns looks like this:

    {"error": {"code": "invalid_credentials", "message": "...", "request_id": "..."}}

`code` is stable and meant for the frontend's logic, `message` is human-readable, and
`request_id` lets a user report an error that we can then find in the logs.
Unexpected exceptions are logged in full on the server, but the client only ever
sees a generic message, so internals such as SQL or file paths never leak.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Raise this from services for expected, user-facing errors."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id_var.get(),
    }
    if details is not None:
        body["details"] = details
    return {"error": body}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Report which field failed and why, but never echo the submitted value
        # (it could be a password).
        details = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "issue": e["msg"]}
            for e in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body("validation_error", "Some fields are invalid.", details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return JSONResponse(status_code=exc.status_code, content=error_body(code, str(exc.detail)))

    @app.exception_handler(OperationalError)
    async def handle_db_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
        # Connection-level database problems (DB restarting, network down) are temporary:
        # 503 tells the client to retry later, unlike 500 which signals a bug.
        logger.error("database unavailable", extra={"fields": {"error": type(exc.orig).__name__}})
        return JSONResponse(
            status_code=503,
            content=error_body(
                "database_unavailable", "The service is temporarily unavailable. Please retry."
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error")
        return JSONResponse(
            status_code=500,
            content=error_body("internal_error", "Something went wrong. Please try again."),
        )
