"""HTTP middleware."""

import logging
import time
import uuid
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from starlette.datastructures import Headers
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import AppError, file_too_large

logger = logging.getLogger("app.request")


def add_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        # Path only: query strings and headers may carry sensitive data.
        fields = {"request_id": request_id, "method": request.method, "path": request.url.path}
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("request failed", extra=fields)
            # Answer here, inside CORS, so the browser is allowed to read the error.
            error = AppError(500, "internal_error", "Something went wrong.")
            response = JSONResponse(error.body(), status_code=error.status_code)
        fields["status"] = response.status_code
        fields["duration_ms"] = round((time.perf_counter() - start) * 1000, 2)
        logger.info("request completed", extra=fields)
        response.headers["X-Request-ID"] = request_id
        return response


# Room for multipart boundaries and headers on top of the file itself.
_MULTIPART_OVERHEAD = 64 * 1024


class RequestGuardMiddleware:
    """Reject foreign-origin writes and oversized bodies before they are parsed.

    CORS stops other sites *reading* responses, but a multipart POST still
    reaches the server, so the Origin of state-changing requests is checked.
    """

    def __init__(self, app: ASGIApp, *, allowed_origins: list[str], max_upload_bytes: int) -> None:
        self.app = app
        self.allowed_origins = set(allowed_origins)
        self.max_upload_bytes = max_upload_bytes

    def _origin_allowed(self, headers: Headers) -> bool:
        origin = headers.get("origin")
        if not origin or origin in self.allowed_origins:
            return True
        return urlsplit(origin).netloc == headers.get("host")  # same origin, e.g. /docs

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        limit = self.max_upload_bytes + _MULTIPART_OVERHEAD
        length = headers.get("content-length", "")
        error: AppError | None = None
        if not self._origin_allowed(headers):
            error = AppError(403, "origin_not_allowed", "Requests from this origin are not allowed.")
        elif length.isdigit() and int(length) > limit:
            error = file_too_large(self.max_upload_bytes)
        if error:
            await JSONResponse(error.body(), status_code=error.status_code)(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:  # covers requests without Content-Length
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise file_too_large(self.max_upload_bytes)
            return message

        await self.app(scope, limited_receive, send)
