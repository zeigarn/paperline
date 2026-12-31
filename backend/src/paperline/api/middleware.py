"""Request ID, request log, security headers and the origin check."""

import logging
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from paperline.logs import request_id

logger = logging.getLogger("paperline.requests")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}
# Swagger UI loads its script from a CDN, so only this page has a wider policy.
DOCS_POLICY = (
    "default-src 'self'; img-src 'self' data: https://fastapi.tiangolo.com; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; frame-ancestors 'none'"
)


LARGEST_JSON_BYTES = 1024 * 1024
MULTIPART_OVERHEAD_BYTES = 64 * 1024


class RequestMiddleware:
    def __init__(
        self, app: ASGIApp, allowed_origins: tuple[str, ...], max_upload_bytes: int
    ) -> None:
        self.app = app
        self.allowed_origins = frozenset(allowed_origins)
        self.max_upload_bytes = max_upload_bytes

    def _limited(self, scope: Scope, receive: Receive) -> Receive:
        """Stops reading a body that is too large, before it fills the temporary folder."""
        upload = scope["path"].endswith("/documents")
        limit = self.max_upload_bytes + MULTIPART_OVERHEAD_BYTES if upload else LARGEST_JSON_BYTES
        received = 0

        async def limited() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, "The request is too large.")
            return message

        return limited

    def _forbidden_origin(self, scope: Scope) -> bool:
        """Cookies are sent by browsers for other sites too, so look at who is asking.

        Every current browser sends `Origin` with a changing request. A client without this header
        is not a browser and has no cookie of somebody else.
        """
        if scope["method"] in SAFE_METHODS:
            return False
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin is None:
            return headers.get("sec-fetch-site") not in (None, "same-origin", "none")
        return origin not in self.allowed_origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        current = str(uuid4())
        token = request_id.set(current)
        started = time.perf_counter()
        status = 500

        async def send_with_headers(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = current
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if scope["path"] == "/api/docs":
                    headers["Content-Security-Policy"] = DOCS_POLICY
            await send(message)

        try:
            if self._forbidden_origin(scope):
                problem = {
                    "type": "about:blank",
                    "title": "This request came from another website.",
                    "status": 403,
                    "code": "FORBIDDEN_ORIGIN",
                    "request_id": current,
                }
                response = JSONResponse(problem, 403, media_type="application/problem+json")
                await response(scope, receive, send_with_headers)
            else:
                await self.app(scope, self._limited(scope, receive), send_with_headers)
        finally:
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            request_id.reset(token)
