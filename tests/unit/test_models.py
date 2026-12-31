"""Unit тесты Pydantic моделей — валидация, нормализация, rejection."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models.user import PaymentRequest, UserCreate


class TestUserCreate:
    @pytest.mark.unit
    def test_valid_user_passes(self) -> None:
        u = UserCreate(username="sergey_qa", email="qa_user@example.com", password="ValidPass1!")
        assert u.username == "sergey_qa"
        assert u.email == "qa_user@example.com"

    @pytest.mark.unit
    def test_email_normalized_to_lowercase(self) -> None:
        u = UserCreate(username="usr", email="TEST@EXAMPLE.COM", password="ValidPass1!")
        assert u.email == "test@example.com"

    @pytest.mark.unit
    def test_username_stripped(self) -> None:
        u = UserCreate(username="  spacey  ", email="a@b.com", password="ValidPass1!")
        assert u.username == "spacey"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("password", "match"),
        [
            ("short1A", ""),  # too short
            ("nouppercase1!", "uppercase"),
            ("NODIGIT!abc", "digit"),
            ("a" * 129, ""),  # too long
        ],
    )
    def test_invalid_passwords_rejected(self, password: str, match: str) -> None:
        with pytest.raises(ValidationError) as exc:
            UserCreate(username="usr", email="a@b.com", password=password)
        if match:
            assert match in str(exc.value).lower()

    @pytest.mark.unit
    @pytest.mark.parametrize("field", ["username", "email", "password"])
    def test_missing_required_field_raises(self, field: str) -> None:
        data = {"username": "u", "email": "a@b.com", "password": "ValidPass1!"}
        del data[field]
        with pytest.raises(ValidationError):
            UserCreate(**data)

    @pytest.mark.unit
    def test_username_too_short_raises(self) -> None:
        with pytest.raises(ValidationError):
            UserCreate(username="x", email="a@b.com", password="ValidPass1!")

    @pytest.mark.unit
    def test_username_too_long_raises(self) -> None:
        with pytest.raises(ValidationError):
            UserCreate(username="a" * 65, email="a@b.com", password="ValidPass1!")

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "username", ["bad user", "bad!user", "user/name", "привет", "tab\tuser", "usr\x00"]
    )
    def test_username_invalid_chars_raises(self, username: str) -> None:
        with pytest.raises(ValidationError, match="may only contain"):
            UserCreate(username=username, email="a@b.com", password="ValidPass1!")

    @pytest.mark.unit
    @pytest.mark.parametrize("username", ["sergey.qa", "sergey-qa", "sergey_qa", "QA123"])
    def test_username_allowed_characters(self, username: str) -> None:
        u = UserCreate(username=username, email="a@b.com", password="ValidPass1!")
        assert u.username == username


@pytest.mark.unit
@pytest.mark.parametrize("field", ["username", "email"])
@pytest.mark.parametrize("malformed", [None, 42, True, ["fixture"], {"x": "fixture"}])
def test_new_user_malformed_form_field_is_validation_error(field: str, malformed: object) -> None:
    data: dict[str, object] = {
        "username": "valid_user",
        "email": "fixture@example.test",
        "password": "ValidPass1!",
    }
    data[field] = malformed
    with pytest.raises(ValidationError) as exc:
        UserCreate.model_validate(data)
    assert exc.value.errors()[0]["loc"] == (field,)


class TestPaymentRequest:
    @pytest.mark.unit
    @pytest.mark.parametrize("currency", ["USD", "EUR", "RUB", "USDT", "GBP", "JPY"])
    def test_valid_currencies(self, currency: str) -> None:
        p = PaymentRequest(amount=100.0, currency=currency, description="ok")
        assert p.currency == currency

    @pytest.mark.unit
    @pytest.mark.parametrize("currency", ["lol", "XRP", "DOGE", "BTC"])
    def test_invalid_currencies_rejected(self, currency: str) -> None:
        with pytest.raises(ValidationError):
            PaymentRequest(amount=100.0, currency=currency, description="bad")

    @pytest.mark.unit
    @pytest.mark.parametrize("amount", [0.0, -1.0, -0.001])
    def test_non_positive_amount_rejected(self, amount: float) -> None:
        with pytest.raises(ValidationError):
            PaymentRequest(amount=amount, currency="USD", description="bad")

    @pytest.mark.unit
    def test_over_max_amount_rejected(self) -> None:
        with pytest.raises(ValidationError):
            PaymentRequest(amount=1_000_001.0, currency="USD", description="bad")

    @pytest.mark.unit
    def test_currency_case_insensitive(self) -> None:
        p = PaymentRequest(amount=1.0, currency="usd", description="ok")
        assert p.currency == "USD"
