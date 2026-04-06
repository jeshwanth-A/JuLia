from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _default_auth_test_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JULIA_AUTH_REQUIRE_SIGNUP_EMAIL_OTP", "0")
