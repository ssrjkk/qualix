"""FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings


# Each application owns its configuration, engine and session factory.
def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_engine(application: FastAPI) -> AsyncEngine:
    engine: AsyncEngine | None = getattr(application.state, "db_engine", None)
    if engine is not None:
        return engine
    settings: Settings = application.state.settings
    # sqlite3's legacy transaction mode can release the first SAVEPOINT
    # without an enclosing BEGIN, making the outer rollback ineffective.
    # Python 3.12+ supports explicit PEP 249 transaction control.
    connect_args = (
        {"check_same_thread": False, "autocommit": False}
        if make_url(settings.database_url).get_backend_name() == "sqlite"
        else {}
    )
    engine = create_async_engine(settings.database_url, connect_args=connect_args, echo=False)
    application.state.db_engine = engine
    return engine


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    application = request.app
    engine = get_engine(application)
    factory: async_sessionmaker[AsyncSession] | None = getattr(
        application.state, "db_session_factory", None
    )
    if factory is None or factory.kw.get("bind") is not engine:
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        application.state.db_session_factory = factory
    async with factory() as session:
        yield session


async def get_current_user(
    authorization: str = Header(default=""),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    token = authorization.removeprefix("Bearer ")
    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    from app.api.auth import _verify_token

    username = _verify_token(token, settings.secret_key)
    if not username:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return {"username": username}
