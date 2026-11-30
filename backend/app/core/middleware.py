"""HTTP middleware: request IDs, request logging and CSRF protection.

Middleware wraps every request, so code that applies everywhere lives here instead of
being repeated in each endpoint.
"""

import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import CSRF_HEADER_NAME, CSRF_HEADER_VALUE
from app.core.errors import error_body
from app.core.logging import request_id_var

logger = logging.getLogger("intervo.request")

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Accept a client-supplied request ID only if it looks harmless (stops log injection).
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Give each request an ID, log one line per request, and echo the ID in a header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _REQUEST_ID_PATTERN.match(incoming) else uuid.uuid4().hex
        # Each request runs in its own asyncio task with its own copy of the context,
        # so this value can't leak into other requests. It's deliberately not reset:
        # the outer error handler still needs it to put the ID into a 500 response.
        request_id_var.set(request_id)
        start = time.perf_counter()
        status = 500  # stays 500 if the endpoint raises an unexpected exception
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            # Docker polls the health endpoints every few seconds; keep them out of INFO logs.
            level = logging.DEBUG if request.url.path.startswith("/api/health/") else logging.INFO
            # Path only, never the query string (it could contain personal data).
            logger.log(
                level,
                "request",
                extra={
                    "fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "status": status,
                        "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                    }
                },
            )


class CsrfHeaderMiddleware(BaseHTTPMiddleware):
    """Reject state-changing requests that lack our custom header.

    A malicious website can make a victim's browser submit a plain HTML form to our
    API (cross-site request forgery). Such a form cannot add custom headers, but our own
    frontend always sends `X-Requested-With: intervo`. Together with SameSite=Lax
    cookies, this blocks CSRF. See docs/decisions/0004-auth-email-password-sessions.md.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if (
            request.method not in _SAFE_METHODS
            and request.headers.get(CSRF_HEADER_NAME) != CSRF_HEADER_VALUE
        ):
            return JSONResponse(
                status_code=403,
                content=error_body("csrf_header_missing", f"Missing {CSRF_HEADER_NAME} header."),
            )
        return await call_next(request)
