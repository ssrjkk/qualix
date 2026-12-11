"""Browser regressions for sign-in feedback and password cleanup."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.pages.login_page import LoginPage


@pytest.mark.e2e
@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "Invalid username or password"),
        (429, "Too many sign-in attempts. Wait a moment and try again."),
        (503, "Sign-in is temporarily unavailable. Please try again shortly."),
    ],
)
def test_sign_in_feedback_for_http_status(
    page: Page, base_url: str, status: int, message: str
) -> None:
    page.route(
        "**/api/v1/auth/login",
        lambda route: route.fulfill(status=status, json={"detail": "Fixture response"}),
    )
    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    login = LoginPage(page)
    login.login("fixture-user", "fixture-password")
    expect(login.error_msg).to_have_text(message)
    expect(login.submit_btn).to_be_enabled()


@pytest.mark.e2e
def test_logout_returns_to_an_empty_password_field(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    login = LoginPage(page)
    login.login("test_user", "test_pass")
    login.expect_redirected_to_dashboard()
    page.get_by_test_id("logout-btn").click()

    login.expect_on_login_page()
    expect(login.password_input).to_have_value("")
    expect(login.username_input).to_be_focused()
