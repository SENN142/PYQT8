import json
import os
import sys
import uuid
from datetime import datetime
from typing import Any

from fastapi import Request
from loguru import logger
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings
from app.exceptions import CustomExceptionA, CustomExceptionB


SENSITIVE_HEADERS = {
    "authorization", "proxy-authorization", "cookie", "set-cookie",
    "x-api-key", "x-auth-token",
}
SENSITIVE_BODY_FIELDS = {
    "password", "passwd", "token", "access_token", "refresh_token",
    "secret", "api_key", "client_secret", "authorization", "cookie",
}
BODY_LIMIT = 2048
MAX_LOG_BYTES = 10_000_000


def rotate_daily_or_size(message, file) -> bool:
    """Rotate at a new calendar day or before the next record exceeds 10 MB."""
    file.flush()
    stat = os.fstat(file.fileno())
    if stat.st_size == 0:
        return False
    now = message.record["time"]
    previous_day = datetime.fromtimestamp(stat.st_mtime, tz=now.tzinfo).date()
    next_size = stat.st_size + len(str(message).encode("utf-8"))
    return previous_day < now.date() or next_size > MAX_LOG_BYTES


def mask_sensitive_data(data: Any, mask: str = "***") -> Any:
    if isinstance(data, dict):
        return {
            key: mask if key.lower().replace("-", "_") in SENSITIVE_BODY_FIELDS
            else mask_sensitive_data(value, mask)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [mask_sensitive_data(value, mask) for value in data]
    return data


def mask_headers(headers: dict[str, str]) -> dict[str, str]:
    return {
        key: "***" if key.lower() in SENSITIVE_HEADERS else value
        for key, value in headers.items()
    }


class RequestBodyCaptureMiddleware:
    """Captures at most BODY_LIMIT + 1 bytes without consuming the request twice."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        state = scope.setdefault("state", {})
        captured = bytearray()
        state["log_body"] = captured
        state["log_body_complete"] = False

        async def receive_with_capture() -> Message:
            message = await receive()
            if message["type"] == "http.request":
                remaining = BODY_LIMIT + 1 - len(captured)
                if remaining > 0:
                    captured.extend(message.get("body", b"")[:remaining])
                if not message.get("more_body", False):
                    state["log_body_complete"] = True
            return message

        await self.app(scope, receive_with_capture, send)


def setup_logging():
    logger.remove()
    logger.add(
        sys.stdout,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {message} | {extra}",
        level=settings.log_level,
        colorize=True,
        backtrace=False,
        diagnose=False,
    )
    logger.add(
        settings.log_file,
        rotation=rotate_daily_or_size,
        retention="7 days",
        compression="gz",
        serialize=True,
        level=settings.log_level,
        enqueue=True,
        encoding="utf-8",
        backtrace=False,
        diagnose=False,
    )


async def get_request_body(request: Request, max_bytes: int = BODY_LIMIT) -> str:
    """Returns a masked JSON string, never raw invalid or truncated data."""
    try:
        raw = bytes(getattr(request.state, "log_body", b""))
        if len(raw) > min(max_bytes, BODY_LIMIT):
            return "[TRUNCATED]"
        if not getattr(request.state, "log_body_complete", False):
            return "[UNABLE TO READ BODY]"
        if not raw:
            return ""
        return json.dumps(mask_sensitive_data(json.loads(raw)), ensure_ascii=False)
    except (ValueError, TypeError, UnicodeError):
        return "[NON-JSON BODY OMITTED]"


async def request_context(request: Request, request_id: str | None = None) -> dict:
    request_id = (
        request_id or getattr(request.state, "request_id", None)
        or request.headers.get("X-Request-ID") or str(uuid.uuid4())
    )
    body = None
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        body = await get_request_body(request)
    headers = mask_headers(dict(request.headers))
    if "x-request-id" in headers:
        headers["x-request-id"] = request_id
    return {
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "client_host": request.client.host if request.client else None,
        "client_port": request.client.port if request.client else None,
        "headers": headers,
        "query_params": mask_sensitive_data(dict(request.query_params)),
        "path_params": mask_sensitive_data(dict(request.path_params)),
        "cookies": {key: "***" for key in request.cookies},
        "body": body,
        "content_type": request.headers.get("content-type"),
    }


async def log_error(request: Request, exc: Exception, status_code: int,
                    request_id: str | None = None):
    try:
        context = await request_context(request, request_id)
    except Exception:
        context = {"request_id": getattr(request.state, "request_id", None),
                   "method": request.method, "path": request.url.path}
    # Avoid exposing arbitrary exception messages and validation inputs in logs.
    safe_message = str(exc) if isinstance(exc, (CustomExceptionA, CustomExceptionB)) else "Request failed"
    bound = logger.bind(
        **context, status_code=status_code,
        error_type=type(exc).__name__, error_message=safe_message,
    )
    if exc.__traceback__ is not None:
        bound = bound.opt(exception=(type(exc), Exception(safe_message), exc.__traceback__))
    bound.error("Request error")


async def log_echo(request: Request):
    logger.bind(**(await request_context(request)), status_code=200).info("Echo request")


setup_logging()
