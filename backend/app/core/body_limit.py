"""Reject request bodies that are too large, while they are still arriving.

Checking a file's size *after* it has been received is too late: the server has already
spent memory and disk on it. This middleware counts bytes as they come in and stops the
request with 413 as soon as the limit is passed, whether or not the client declared a
Content-Length.

It's written as a "pure ASGI" middleware (a class with __call__(scope, receive, send)),
which wraps the `receive` function that delivers the body in chunks.
"""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_var


class _TooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    def __init__(
        self, app: ASGIApp, max_bytes: int, path_limits: dict[str, int] | None = None
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        # Path suffixes that may receive larger bodies (e.g. "/transcribe" for audio).
        self.path_limits = path_limits or {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        limit = next(
            (size for suffix, size in self.path_limits.items() if path.endswith(suffix)),
            self.max_bytes,
        )
        declared = dict(scope.get("headers", [])).get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await self._reject(send)
            return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not response_started:
                await self._reject(send)

    async def _reject(self, send: Send) -> None:
        body = json.dumps(
            {
                "error": {
                    "code": "request_too_large",
                    "message": "The request is too large.",
                    "request_id": request_id_var.get(),
                }
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
