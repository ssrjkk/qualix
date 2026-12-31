"""Hermetic middleware header regressions."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.middleware import RateLimitMiddleware, RequestIDMiddleware


@pytest.mark.unit
@pytest.mark.asyncio
async def test_rate_limit_headers_are_wall_clock_and_never_retry_too_early() -> None:
    middleware = RateLimitMiddleware(MagicMock(), limit=1, window=0.5)
    request = MagicMock()
    request.client.host = "local-test-client"
    request.url.path = "/test"
    response = MagicMock()
    response.headers = {}
    downstream = AsyncMock(return_value=response)

    # Monotonic timestamps protect enforcement from system clock changes. Header
    # consumers need a Unix timestamp and a positive whole-second Retry-After.
    with patch("app.middleware.time") as clocks:
        clocks.monotonic.return_value = 100.0
        clocks.time.return_value = 1_700_000_000.0
        accepted = await middleware.dispatch(request, downstream)
        assert accepted.headers["X-RateLimit-Reset"] == "1700000001"

        clocks.monotonic.return_value = 100.25
        clocks.time.return_value = 1_700_000_000.25
        rejected = await middleware.dispatch(request, downstream)
        assert rejected.status_code == 429
        assert rejected.headers["Retry-After"] == "1"
        assert rejected.headers["X-RateLimit-Reset"] == "1700000001"


@pytest.mark.unit
@pytest.mark.asyncio
async def test_request_id_rejects_non_literal_suffix() -> None:
    middleware = RequestIDMiddleware(MagicMock())
    request = MagicMock()
    request.headers.get.return_value = "request-id\n"
    response = MagicMock()
    response.headers = {}
    accepted = await middleware.dispatch(request, AsyncMock(return_value=response))
    assert accepted.headers["X-Request-ID"] != "request-id\n"
    assert "\n" not in accepted.headers["X-Request-ID"]
