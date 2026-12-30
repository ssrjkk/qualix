"""
Middleware стек:
- RequestIDMiddleware  — уникальный X-Request-ID на каждый запрос
- LoggingMiddleware    — structured logging каждого запроса
- RateLimitMiddleware  — простой in-memory rate limit (prod: Redis)
"""

from __future__ import annotations

import math
import re
import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = structlog.get_logger(__name__)

_REQUEST_ID_RE = re.compile(r"^[a-zA-Z0-9\-_]{1,64}$")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Добавляет X-Request-ID к каждому запросу/ответу.
    Клиентский ID валидируется; если невалиден — генерируем server-side.
    """

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        client_id = request.headers.get("X-Request-ID", "")
        request_id = client_id if _REQUEST_ID_RE.fullmatch(client_id) else str(uuid.uuid4())

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    """Structured logging каждого HTTP запроса с duration."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            client=request.client.host if request.client else "unknown",
        )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to every response."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-XSS-Protection"] = "0"
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Sliding window rate limiter — in-memory.
    Production: заменить на Redis-based (sliding window counter).
    Лимит: 100 req/min per IP. Исключения: /health.
    """

    LIMIT = 100
    WINDOW = 60.0
    EXEMPT_PATHS = {"/health", "/docs", "/openapi.json", "/redoc"}
    _MAX_ENTRIES = 10_000
    _CLEANUP_INTERVAL = 100

    def __init__(self, app: ASGIApp, limit: int = 100, window: float = 60.0) -> None:
        super().__init__(app)
        self.limit = limit
        self.window = window
        self._requests: dict[str, list[float]] = {}
        self._request_count = 0

    def _cleanup_stale(self, now: float) -> None:
        cutoff = now - self.window
        stale_keys = [k for k, v in self._requests.items() if not v or v[-1] <= cutoff]
        for k in stale_keys:
            del self._requests[k]

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path in self.EXEMPT_PATHS:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        wall_now = time.time()

        self._request_count += 1
        if self._request_count % self._CLEANUP_INTERVAL == 0:
            self._cleanup_stale(now)

        window_start = now - self.window
        requests = self._requests.get(client_ip)
        capacity_exhausted = requests is None and len(self._requests) >= self._MAX_ENTRIES

        if not capacity_exhausted:
            requests = [t for t in (requests or []) if t > window_start]
            self._requests[client_ip] = requests

        if capacity_exhausted or (requests is not None and len(requests) >= self.limit):
            wait = max(0.0, requests[0] + self.window - now) if requests else self.window
            logger.warning(
                "rate_limit_exceeded",
                client_ip=client_ip,
                path=request.url.path,
                requests_in_window=len(requests or []),
            )
            return Response(
                content='{"detail":"Too many requests"}',
                status_code=429,
                headers={
                    "Content-Type": "application/json",
                    "Retry-After": str(max(1, math.ceil(wait))),
                    "X-RateLimit-Limit": str(self.limit),
                    "X-RateLimit-Reset": str(math.ceil(wall_now + wait)),
                },
            )

        assert requests is not None
        requests.append(now)
        # Snapshot the admission decision before awaiting downstream code. Another
        # request may prune this client while the current response is in flight.
        remaining = max(0, self.limit - len(requests))
        reset_at = math.ceil(wall_now + max(0.0, requests[0] + self.window - now))
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(reset_at)
        return response
