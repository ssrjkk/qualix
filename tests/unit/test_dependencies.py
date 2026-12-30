"""Unit tests for application-scoped settings and database engines."""

from __future__ import annotations

import pytest
from fastapi import Request

from app.config import Settings
from app.dependencies import get_engine, get_settings
from app.main import create_app


@pytest.mark.unit
class TestGetSettings:
    def test_get_settings_returns_app_settings(self) -> None:
        application = create_app(Settings())
        request = Request({"type": "http", "app": application})
        assert get_settings(request) is application.state.settings

    def test_get_settings_with_custom_values(self) -> None:
        custom = Settings(secret_key="custom-secret-for-test-32!")
        application = create_app(custom)
        request = Request({"type": "http", "app": application})
        assert get_settings(request) is custom

    async def test_get_engine_creates_app_engine(self) -> None:
        application = create_app(Settings(database_url="sqlite+aiosqlite:///:memory:"))
        engine = get_engine(application)
        try:
            assert engine is application.state.db_engine
        finally:
            await engine.dispose()

    async def test_get_engine_returns_same_app_instance(self) -> None:
        application = create_app(Settings(database_url="sqlite+aiosqlite:///:memory:"))
        engine = get_engine(application)
        try:
            assert get_engine(application) is engine
        finally:
            await engine.dispose()
