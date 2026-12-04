"""API тесты для health endpoints — liveness + readiness."""

from __future__ import annotations

import re
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.mark.api
class TestLivenessProbe:
    async def test_health_200(self, client: AsyncClient) -> None:
        resp = await client.get("/health")
        assert resp.status_code == 200

    async def test_health_returns_ok_status(self, client: AsyncClient) -> None:
        data = (await client.get("/health")).json()
        assert data["status"] == "ok"

    async def test_health_returns_environment(self, client: AsyncClient) -> None:
        data = (await client.get("/health")).json()
        assert data["environment"] == "test"

    async def test_health_no_auth_required(self, client: AsyncClient) -> None:
        """Liveness probe должен быть публичным — k8s не передаёт auth."""
        resp = await client.get("/health")
        assert resp.status_code == 200

    async def test_health_fast_response(self, client: AsyncClient) -> None:
        """Liveness probe — без IO, должен отвечать быстро."""
        import time

        start = time.perf_counter()
        await client.get("/health")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert elapsed_ms < 500, f"Liveness probe too slow: {elapsed_ms:.0f}ms"


@pytest.mark.api
class TestReadinessProbe:
    async def test_health_ready_200(self, client: AsyncClient) -> None:
        resp = await client.get("/health/ready")
        assert resp.status_code == 200

    async def test_health_ready_has_components(self, client: AsyncClient) -> None:
        data = (await client.get("/health/ready")).json()
        assert "components" in data
        assert "database" in data["components"]

    async def test_health_ready_database_ok(self, client: AsyncClient) -> None:
        data = (await client.get("/health/ready")).json()
        db = data["components"]["database"]
        assert db["status"] == "ok"
        assert db["latency_ms"] is not None
        assert db["latency_ms"] >= 0

    async def test_health_ready_has_version(self, client: AsyncClient) -> None:
        data = (await client.get("/health/ready")).json()
        assert re.fullmatch(r"\d+\.\d+\.\d+", data["version"])

    async def test_health_ready_has_uptime(self, client: AsyncClient) -> None:
        data = (await client.get("/health/ready")).json()
        assert "uptime_s" in data
        assert data["uptime_s"] >= 0

    async def test_health_ready_redis_degraded_not_down(self, client: AsyncClient) -> None:
        """Redis недоступен в тестовой среде — статус degraded, не down."""
        data = (await client.get("/health/ready")).json()
        redis_status = data["components"].get("redis", {}).get("status", "ok")
        # Redis может быть ok (если fakeredis) или degraded (если недоступен)
        # Главное — не down и не вызывает падение всего health endpoint
        assert redis_status in ("ok", "degraded")
        # Общий статус не должен быть down из-за Redis
        assert data["status"] in ("ok", "degraded")


@pytest.mark.api
class TestReadinessProbeFailureModes:
    """Контракт: kubelet засчитывает 200-399, поэтому 503 — единственное, что реально
    выводит под с мёртвой базой из Service endpoint.

    Приложение берём из сессионной фикстуры, а не вторым create_app(): тот пишет в
    модульные globals app.dependencies (_test_settings, _shared_engine), и второй вызов
    молча переключает настройки на дефолтные во всём процессе — после этого test_user
    вход отключается и сыплются чужие тесты.
    """

    @staticmethod
    def _dead_db() -> Any:
        from unittest.mock import AsyncMock

        dead = AsyncMock()
        dead.execute = AsyncMock(side_effect=RuntimeError("connection refused"))

        async def session() -> Any:
            yield dead

        return session

    @staticmethod
    def _ok_db() -> Any:
        from unittest.mock import AsyncMock

        ok = AsyncMock()
        ok.execute = AsyncMock(return_value=None)

        async def session() -> Any:
            return ok

        return session

    async def _get(self, app: Any, path: str) -> Any:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            return await c.get(path)

    async def test_db_down_returns_503(self, app: Any) -> None:
        from app.dependencies import get_db

        app.dependency_overrides[get_db] = self._dead_db()
        try:
            resp = await self._get(app, "/health/ready")
        finally:
            app.dependency_overrides.pop(get_db, None)

        assert resp.status_code == 503, resp.text
        assert resp.json()["status"] == "down"
        assert resp.json()["components"]["database"]["status"] == "down"

    async def test_liveness_stays_200_when_db_is_down(self, app: Any) -> None:
        """Liveness — про процесс, а не про базу: мёртвая база его ронять не должна."""
        from app.dependencies import get_db

        app.dependency_overrides[get_db] = self._dead_db()
        try:
            live = await self._get(app, "/health")
            ready = await self._get(app, "/health/ready")
        finally:
            app.dependency_overrides.pop(get_db, None)

        assert live.status_code == 200
        assert ready.status_code == 503

    async def test_redis_down_degrades_but_stays_ready(self, app: Any) -> None:
        """Redis лежит (кэш и rate-limit падают в память) — под остаётся в ротации, 200."""
        from unittest.mock import AsyncMock, patch

        from app.api import health as health_module
        from app.dependencies import get_db

        dead_redis = AsyncMock()
        dead_redis.ping = AsyncMock(side_effect=TimeoutError("redis unavailable"))
        app.dependency_overrides[get_db] = self._ok_db()
        # _redis_client кэшируется на уровне модуля: без сброса patch не вызывается
        # вообще, и исход зависел бы от порядка тестов.
        health_module._redis_client = None
        try:
            with patch("redis.asyncio.from_url", return_value=dead_redis):
                resp = await self._get(app, "/health/ready")
        finally:
            health_module._redis_client = None
            app.dependency_overrides.pop(get_db, None)

        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "degraded"
        assert resp.json()["components"]["redis"]["status"] == "degraded"
        assert resp.json()["components"]["database"]["status"] == "ok"

    async def test_ready_documents_503_in_openapi(self, app: Any) -> None:
        """Код, не записанный в схему, — контракт, который никто не проверяет."""
        schema = app.openapi()["paths"]["/health/ready"]["get"]["responses"]
        assert "503" in schema


@pytest.mark.unit
class TestHealthRouterDirect:
    """Прямые unit тесты health роутера — покрываем DB-down и Redis-ok пути."""

    async def test_db_down_sets_overall_down(self) -> None:
        """DB unavailable → overall = 'down' и HTTP 503."""
        from unittest.mock import AsyncMock, MagicMock

        from fastapi import Response

        from app.api.health import readiness
        from app.config import Settings

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(side_effect=Exception("Connection refused"))
        mock_settings = MagicMock(spec=Settings)
        mock_settings.redis_url = "redis://localhost:9999/0"  # invalid port
        mock_settings.environment = "test"

        response = Response()
        result = await readiness(response=response, db=mock_db, settings=mock_settings)

        assert result.status == "down"
        assert result.components["database"].status == "down"
        assert result.components["database"].detail is not None
        assert response.status_code == 503

    async def test_redis_ok_when_available(self) -> None:
        """Redis доступен в health-пробе."""
        from unittest.mock import AsyncMock, MagicMock, patch

        from fastapi import Response

        from app.api.health import readiness
        from app.config import Settings

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(return_value=None)

        mock_settings = MagicMock(spec=Settings)
        mock_settings.redis_url = "redis://localhost:6379/0"
        mock_settings.environment = "test"

        mock_redis = AsyncMock()
        mock_redis.ping = AsyncMock(return_value=True)
        mock_redis.aclose = AsyncMock()

        response = Response()
        with patch("redis.asyncio.from_url", return_value=mock_redis):
            result = await readiness(response=response, db=mock_db, settings=mock_settings)

        assert result.components["database"].status == "ok"
        assert response.status_code == 200
