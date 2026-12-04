"""
Детальный health endpoint — отдельные статусы для каждой зависимости.
/health        — liveness probe (k8s): быстро, без IO
/health/ready  — readiness probe (k8s): 503, когда обязательная зависимость лежит
"""

from __future__ import annotations

import time
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.config import Settings
from app.dependencies import get_db, get_settings
from app.logging_config import get_logger

router = APIRouter(tags=["health"])
logger = get_logger(__name__)


class ComponentStatus(BaseModel):
    status: Literal["ok", "degraded", "down"]
    latency_ms: float | None = None
    detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    environment: str
    uptime_s: float
    components: dict[str, ComponentStatus]


_start_time = time.time()
_redis_client: Any = None


def _get_redis_client(redis_url: str) -> Any:
    global _redis_client
    if _redis_client is None:
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(
            redis_url,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _redis_client


@router.get("/health", response_model=dict[str, Any])
async def liveness(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """
    Liveness probe — k8s убивает pod если этот endpoint недоступен.
    Никакого IO — только проверка что процесс жив.
    """
    return {"status": "ok", "environment": settings.environment}


@router.get(
    "/health/ready",
    response_model=HealthResponse,
    responses={503: {"description": "Обязательная зависимость (PostgreSQL) лежит."}},
)
async def readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """
    Readiness probe — k8s не шлёт трафик, пока этот endpoint не вернёт ok.
    Проверяет реальные зависимости: DB, Redis.

    HTTP-код — часть контракта, а не украшение: kubelet считает успехом 200–399,
    поэтому «status: down» в теле при 200 означал бы, что под с мёртвой базой
    остаётся в эндпоинте. Мёртвая база → 503. Redis — деградируемое состояние
    (кэш и rate-limit падают на память), поэтому degraded остаётся 200.
    """
    components: dict[str, ComponentStatus] = {}
    overall = "ok"

    # ── PostgreSQL / SQLite ───────────────────────────────────────────────────
    t0 = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        db_latency = round((time.perf_counter() - t0) * 1000, 2)
        components["database"] = ComponentStatus(status="ok", latency_ms=db_latency)
    except Exception as e:
        components["database"] = ComponentStatus(status="down", detail="Database check failed")
        overall = "down"
        logger.error("health_db_check_failed", error=str(e))

    # ── Redis ─────────────────────────────────────────────────────────────────
    t0 = time.perf_counter()
    try:
        r = _get_redis_client(settings.redis_url)
        await r.ping()
        redis_latency = round((time.perf_counter() - t0) * 1000, 2)
        components["redis"] = ComponentStatus(status="ok", latency_ms=redis_latency)
    except Exception as e:
        redis_latency = round((time.perf_counter() - t0) * 1000, 2)
        components["redis"] = ComponentStatus(
            status="degraded",
            latency_ms=redis_latency,
            detail="Redis unavailable — running degraded",
        )
        if overall == "ok":
            overall = "degraded"
        logger.warning("health_redis_check_failed", error=str(e))

    if overall == "down":
        response.status_code = 503

    return HealthResponse(
        status=overall,  # type: ignore[arg-type]
        version=__version__,
        environment=settings.environment,
        uptime_s=round(time.time() - _start_time, 1),
        components=components,
    )
