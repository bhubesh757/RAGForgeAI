"""ASGI middleware assigning a request id to every request and logging access lines.

Implemented as pure ASGI (not ``BaseHTTPMiddleware``) so streaming responses (SSE) are
not buffered. Headers are never logged (they may carry credentials).
"""

import re
import time
import uuid

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.observability.logging import get_logger

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_CLIENT_REQUEST_ID = re.compile(r"^[A-Za-z0-9._\-]{1,128}$")
_logger = get_logger(__name__)


def resolve_request_id(client_value: str | None) -> str:
    """Echo a well-formed client request id, otherwise generate a new one."""
    if client_value and _VALID_CLIENT_REQUEST_ID.match(client_value):
        return client_value
    return uuid.uuid4().hex


class RequestIdMiddleware:
    """Sets ``scope["state"]["request_id"]``, binds it to logs and echoes it in responses."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap ``app``."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one ASGI connection."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        raw = headers.get(REQUEST_ID_HEADER.lower().encode())
        request_id = resolve_request_id(raw.decode("latin-1") if raw else None)
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        status_holder: dict[str, int] = {}

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                response_headers = MutableHeaders(scope=message)
                if REQUEST_ID_HEADER not in response_headers:
                    response_headers.append(REQUEST_ID_HEADER, request_id)
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            _logger.info(
                "http_request",
                method=scope.get("method"),
                path=scope.get("path"),
                status=status_holder.get("status"),
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            structlog.contextvars.unbind_contextvars("request_id")
