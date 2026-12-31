"""Unit тесты auth router — прямые вызовы с AsyncMock."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api import auth as auth_module
from app.config import Settings
from app.models.db import UserORM


def _make_user(email: str = "u@t.com", password: str = "Pass1!") -> UserORM:
    from app.security import hash_password

    u = UserORM()
    u.id = 1
    u.username = "testuser"
    u.email = email
    u.hashed_password = hash_password(password)
    u.is_active = True
    u.created_at = datetime.now(UTC)
    u.updated_at = datetime.now(UTC)
    return u


def _mock_settings(
    secret: str = "test-secret-key-32chars!",
    *,
    allow_test_users: bool = True,
) -> MagicMock:
    s = MagicMock()
    s.secret_key = secret
    s.access_token_expire_minutes = 30
    s.environment = "test"
    s.allow_test_users = allow_test_users
    s.test_user_password = "test_pass"
    s.admin_password = "admin_pass"
    s.load_user_password = "pass"
    return s


@pytest.mark.unit
class TestLoginRouter:
    async def test_hardcoded_test_user_returns_token(self) -> None:
        mock_db = AsyncMock()
        result = await auth_module.login(
            data=auth_module.LoginRequest(username="test_user", password="test_pass"),
            db=mock_db,
            settings=_mock_settings(),
        )
        assert result.access_token
        assert result.token_type == "bearer"

    async def test_hardcoded_admin_returns_token(self) -> None:
        mock_db = AsyncMock()
        result = await auth_module.login(
            data=auth_module.LoginRequest(username="admin", password="admin_pass"),
            db=mock_db,
            settings=_mock_settings(),
        )
        assert result.access_token

    async def test_db_user_correct_password_returns_token(self) -> None:
        mock_db = AsyncMock()
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(
                return_value=_make_user("db@t.com", "DbPass1!")
            )
            result = await auth_module.login(
                data=auth_module.LoginRequest(username="db@t.com", password="DbPass1!"),
                db=mock_db,
                settings=_mock_settings(),
            )
        assert result.access_token

    async def test_db_user_not_found_raises_401(self) -> None:
        mock_db = AsyncMock()
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await auth_module.login(
                    data=auth_module.LoginRequest(username="ghost@t.com", password="Pass1!"),
                    db=mock_db,
                    settings=_mock_settings(),
                )
        assert exc.value.status_code == 401

    async def test_db_user_wrong_password_raises_401(self) -> None:
        mock_db = AsyncMock()
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(
                return_value=_make_user("u@t.com", "RealPass1!")
            )
            with pytest.raises(HTTPException) as exc:
                await auth_module.login(
                    data=auth_module.LoginRequest(username="u@t.com", password="WrongPass1!"),
                    db=mock_db,
                    settings=_mock_settings(),
                )
        assert exc.value.status_code == 401

    async def test_token_grants_db_user_access(self) -> None:
        """Token созданный для DB юзера валидируется через _verify_token."""
        mock_db = AsyncMock()
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=_make_user("u@t.com", "Pass1!"))
            resp = await auth_module.login(
                data=auth_module.LoginRequest(username="u@t.com", password="Pass1!"),
                db=mock_db,
                settings=_mock_settings(),
            )
        # Верифицируем полученный токен
        username = auth_module._verify_token(resp.access_token, "test-secret-key-32chars!")
        assert username == "testuser"


@pytest.mark.unit
class TestProductionDisablesTestUsers:
    """test/development backdoor не должен работать в production."""

    @pytest.mark.parametrize(
        ("username", "password"),
        [
            ("test_user", "test_pass"),
            ("admin", "admin_pass"),
            ("load_user", "pass"),
        ],
    )
    async def test_production_disables_hardcoded_users(self, username: str, password: str) -> None:
        prod = Settings(environment="production", secret_key="prod-secret-key-for-tests-only!!")
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await auth_module.login(
                    data=auth_module.LoginRequest(username=username, password=password),
                    db=AsyncMock(),
                    settings=prod,
                )
        assert exc.value.status_code == 401
        # запрос ушёл в реальные креды, а не в hardcoded-словарь
        repo.return_value.get_by_email.assert_awaited_once_with(username)


@pytest.mark.unit
class TestAllowTestUsersGate:
    """ALLOW_TEST_USERS — единственный выключатель тестовых логинов."""

    @pytest.mark.parametrize("environment", ["test", "development", "staging"])
    @pytest.mark.parametrize(
        ("username", "password"),
        [
            ("test_user", "test_pass"),
            ("admin", "admin_pass"),
            ("load_user", "pass"),
        ],
    )
    async def test_flag_off_blocks_test_logins_in_any_environment(
        self, username: str, password: str, environment: str
    ) -> None:
        s = _mock_settings(allow_test_users=False)
        s.environment = environment
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await auth_module.login(
                    data=auth_module.LoginRequest(username=username, password=password),
                    db=AsyncMock(),
                    settings=s,
                )
        assert exc.value.status_code == 401
        repo.return_value.get_by_email.assert_awaited_once_with(username)

    async def test_flag_on_without_configured_password_blocks_login(self) -> None:
        """ALLOW_TEST_USERS=1 с пустым паролем из env не пускает внутрь по пустому паролю."""
        s = _mock_settings()
        s.admin_password = ""
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await auth_module.login(
                    data=auth_module.LoginRequest(username="admin", password="anything"),
                    db=AsyncMock(),
                    settings=s,
                )
        assert exc.value.status_code == 401

    async def test_password_comes_from_settings_not_source(self) -> None:
        """Слово "admin_pass" больше не магия: работает то, что пришло из env."""
        s = _mock_settings()
        s.admin_password = "rotated-admin-password"
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=None)
            token = await auth_module.login(
                data=auth_module.LoginRequest(username="admin", password="rotated-admin-password"),
                db=AsyncMock(),
                settings=s,
            )
        assert token.access_token
        repo.return_value.get_by_email.assert_not_awaited()


@pytest.mark.unit
class TestUnicodeCredentials:
    async def test_valid_unicode_test_password(self) -> None:
        settings = _mock_settings()
        settings.test_user_password = "\u00e9-secret"
        result = await auth_module.login(
            data=auth_module.LoginRequest(username="test_user", password="\u00e9-secret"),
            db=AsyncMock(),
            settings=settings,
        )
        assert result.access_token

    async def test_wrong_unicode_test_password_returns_401(self) -> None:
        with patch("app.api.auth.UserRepository") as repo:
            repo.return_value.get_by_email = AsyncMock(return_value=None)
            with pytest.raises(HTTPException) as exc:
                await auth_module.login(
                    data=auth_module.LoginRequest(username="test_user", password="\u00e9-wrong"),
                    db=AsyncMock(),
                    settings=_mock_settings(),
                )
        assert exc.value.status_code == 401
