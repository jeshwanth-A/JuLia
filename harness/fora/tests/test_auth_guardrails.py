from __future__ import annotations

import pytest

from harness.fora.backend.services.auth_service import validate_auth_guardrails


def test_validate_auth_guardrails_allows_non_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.delenv("PYTHON_ENV", raising=False)
    validate_auth_guardrails()


def test_validate_auth_guardrails_rejects_dev_mode_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "1")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    with pytest.raises(RuntimeError, match="JULIA_DEV_MODE"):
        validate_auth_guardrails()


def test_validate_auth_guardrails_requires_supabase_auth_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "0")
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    with pytest.raises(RuntimeError, match="JULIA_AUTH_MODE"):
        validate_auth_guardrails()


def test_validate_auth_guardrails_requires_supabase_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "0")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="SUPABASE_URL"):
        validate_auth_guardrails()


def test_validate_auth_guardrails_requires_supabase_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "0")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY"):
        validate_auth_guardrails()


def test_validate_auth_guardrails_rejects_public_only_supabase_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_DEV_MODE", "0")
    monkeypatch.setenv("JULIA_AUTH_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY"):
        validate_auth_guardrails()
