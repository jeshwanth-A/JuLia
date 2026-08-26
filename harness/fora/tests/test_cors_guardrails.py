from __future__ import annotations

import pytest

from harness.fora.backend import main


def test_allowed_origins_rewrites_wildcard_to_local_allowlist_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*")
    assert main._allowed_origins() == main._LOCAL_DEV_CORS_ALLOW_ORIGINS
    assert main._allowed_origin_regex() == main._LOCAL_DEV_CORS_ALLOW_ORIGIN_REGEX


def test_allowed_origins_defaults_to_local_allowlist_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("CORS_ALLOW_ORIGINS", raising=False)
    assert main._allowed_origins() == main._LOCAL_DEV_CORS_ALLOW_ORIGINS
    assert main._allowed_origin_regex() == main._LOCAL_DEV_CORS_ALLOW_ORIGIN_REGEX


def test_allowed_origins_rejects_wildcard_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="CORS_ALLOW_ORIGINS"):
        main._allowed_origins()
    assert main._allowed_origin_regex() is None


def test_allowed_origins_keep_explicit_dev_allowlist_without_regex(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "http://localhost:3000")

    assert main._allowed_origins() == ["http://localhost:3000"]
    assert main._allowed_origin_regex() is None

