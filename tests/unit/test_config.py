"""Unit тесты app/config.py — Defaults и валидация secret_key."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.unit
class TestSecretKeyValidation:
    def test_empty_secret_rejected_in_production(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("SECRET_KEY", raising=False)
        with pytest.raises(ValidationError, match="secret_key must be set"):
            Settings(environment="production", secret_key="")

    def test_placeholder_secret_rejected_in_production(self) -> None:
        with pytest.raises(ValidationError, match="secret_key must be set"):
            Settings(environment="production", secret_key="change-me-in-production")

    def test_explicit_secret_is_kept(self) -> None:
        s = Settings(environment="production", secret_key="prod-secret-32-chars-long!!!")
        assert s.secret_key == "prod-secret-32-chars-long!!!"

    @pytest.mark.parametrize("environment", ["development", "test", "staging"])
    def test_empty_secret_replaced_outside_production(
        self, environment: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("SECRET_KEY", raising=False)
        s = Settings(environment=environment, secret_key="")
        assert len(s.secret_key) >= 32
        assert s.secret_key != ""

    def test_generated_secrets_differ_between_instances(self) -> None:
        assert Settings(environment="test").secret_key != Settings(environment="test").secret_key

    def test_placeholder_replaced_outside_production(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("SECRET_KEY", raising=False)
        s = Settings(environment="development", secret_key="change-me-in-production")
        assert s.secret_key != "change-me-in-production"


@pytest.mark.unit
class TestSettingsSources:
    def test_env_vars_override_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SECRET_KEY", "from-env-var-secret-32-chars!!!")
        monkeypatch.setenv("ENVIRONMENT", "test")
        monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./cfg_test.db")
        s = Settings()
        assert s.secret_key == "from-env-var-secret-32-chars!!!"
        assert s.environment == "test"
        assert s.database_url == "sqlite+aiosqlite:///./cfg_test.db"

    def test_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for var in ("SECRET_KEY", "ENVIRONMENT", "DATABASE_URL", "REDIS_URL", "KAFKA_BOOTSTRAP"):
            monkeypatch.delenv(var, raising=False)
        s = Settings()
        assert s.environment == "development"
        assert s.access_token_expire_minutes == 30
        assert s.redis_url == "redis://localhost:6379/0"
        assert s.kafka_bootstrap == "localhost:9092"
        assert s.allow_test_users is False


@pytest.mark.unit
class TestTestUsersGate:
    """ALLOW_TEST_USERS включает тестовые логины и не переживает production-старт."""

    def test_production_with_test_users_refuses_to_start(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("SECRET_KEY", "prod-secret-key-for-tests-only!!")
        monkeypatch.setenv("ALLOW_TEST_USERS", "1")
        monkeypatch.setenv("ADMIN_PASSWORD", "admin_pass")
        with pytest.raises(ValidationError, match="allow_test_users cannot be enabled"):
            Settings()

    @pytest.mark.parametrize("environment", ["development", "test", "staging"])
    def test_flag_reads_from_env(self, environment: str, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ENVIRONMENT", environment)
        monkeypatch.setenv("SECRET_KEY", "prod-secret-key-for-tests-only!!")
        monkeypatch.setenv("ALLOW_TEST_USERS", "1")
        monkeypatch.setenv("TEST_USER_PASSWORD", "from-env-1")
        monkeypatch.setenv("ADMIN_PASSWORD", "from-env-2")
        monkeypatch.setenv("LOAD_USER_PASSWORD", "from-env-3")
        s = Settings()
        assert s.allow_test_users is True
        assert (s.test_user_password, s.admin_password, s.load_user_password) == (
            "from-env-1",
            "from-env-2",
            "from-env-3",
        )

    def test_test_users_off_by_default_outside_production(self) -> None:
        s = Settings(environment="development", secret_key="dev-secret-key-for-tests-only!!")
        assert s.allow_test_users is False
        assert s.admin_password == ""
