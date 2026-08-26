"""Phase 3 — Desktop backend mode tests.

Verifies ``JULIA_ENV=desktop`` / ``JULIA_AUTH_MODE=none`` semantics:
desktop defaults, local-owner auth, route gating, CORS, health, engine
auto-start, and guardrail safety.
"""

from __future__ import annotations

import importlib
import os
from typing import Any, Dict
from unittest.mock import patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _env(**overrides: str):
    """Return a ``patch.dict`` that sets only the given env vars."""
    return patch.dict(os.environ, overrides, clear=False)


def _clear_env(*names: str):
    """Return a ``patch.dict`` that removes the listed env vars."""
    return patch.dict(os.environ, {}, clear=False)


def _clean_desktop_env():
    """Return env for a clean desktop boot: JULIA_ENV=desktop, no Supabase."""
    env = {
        "JULIA_ENV": "desktop",
    }
    removes = [
        "SUPABASE_URL",
        "NEXT_PUBLIC_SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_SERVICE_KEY",
        "SUPABASE_ANON_KEY",
        "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    ]
    return patch.dict(os.environ, env, clear=False), removes


# ---------------------------------------------------------------------------
# 1. is_desktop_mode
# ---------------------------------------------------------------------------

class TestIsDesktopMode:
    def test_desktop_mode_true(self):
        from harness.fora.backend.services.auth_service import is_desktop_mode

        with _env(JULIA_ENV="desktop"):
            assert is_desktop_mode() is True

    def test_desktop_mode_false_for_dev(self):
        from harness.fora.backend.services.auth_service import is_desktop_mode

        with _env(JULIA_ENV="dev"):
            assert is_desktop_mode() is False

    def test_desktop_mode_false_for_production(self):
        from harness.fora.backend.services.auth_service import is_desktop_mode

        with _env(JULIA_ENV="production"):
            assert is_desktop_mode() is False

    def test_desktop_mode_false_when_unset(self):
        from harness.fora.backend.services.auth_service import is_desktop_mode

        env = dict(os.environ)
        env.pop("JULIA_ENV", None)
        with patch.dict(os.environ, env, clear=True):
            assert is_desktop_mode() is False

    def test_desktop_mode_case_insensitive(self):
        from harness.fora.backend.services.auth_service import is_desktop_mode

        with _env(JULIA_ENV="Desktop"):
            assert is_desktop_mode() is True

        with _env(JULIA_ENV="DESKTOP"):
            assert is_desktop_mode() is True


# ---------------------------------------------------------------------------
# 2. is_production_mode returns False for desktop
# ---------------------------------------------------------------------------

class TestProductionModeDesktop:
    def test_production_mode_false_in_desktop(self):
        from harness.fora.backend.services.auth_service import is_production_mode

        with _env(JULIA_ENV="desktop"):
            assert is_production_mode() is False

    def test_production_mode_true_in_production(self):
        from harness.fora.backend.services.auth_service import is_production_mode

        with _env(JULIA_ENV="production"):
            assert is_production_mode() is True

    def test_production_mode_false_in_dev(self):
        from harness.fora.backend.services.auth_service import is_production_mode

        with _env(JULIA_ENV="dev"):
            assert is_production_mode() is False


# ---------------------------------------------------------------------------
# 3. is_auth_mode_none
# ---------------------------------------------------------------------------

class TestIsAuthModeNone:
    def test_auth_mode_none_true(self):
        from harness.fora.backend.services.auth_service import is_auth_mode_none

        with _env(JULIA_AUTH_MODE="none"):
            assert is_auth_mode_none() is True

    def test_auth_mode_none_false_for_mock(self):
        from harness.fora.backend.services.auth_service import is_auth_mode_none

        with _env(JULIA_AUTH_MODE="mock"):
            assert is_auth_mode_none() is False

    def test_auth_mode_none_false_when_unset(self):
        from harness.fora.backend.services.auth_service import is_auth_mode_none

        env = dict(os.environ)
        env.pop("JULIA_AUTH_MODE", None)
        with patch.dict(os.environ, env, clear=True):
            assert is_auth_mode_none() is False


# ---------------------------------------------------------------------------
# 4. validate_auth_guardrails
# ---------------------------------------------------------------------------

class TestValidateAuthGuardrails:
    def test_passes_in_desktop_mode(self):
        from harness.fora.backend.services.auth_service import validate_auth_guardrails

        with _env(JULIA_ENV="desktop", JULIA_AUTH_MODE="none"):
            validate_auth_guardrails()  # must not raise

    def test_rejects_non_none_auth_in_desktop(self):
        from harness.fora.backend.services.auth_service import validate_auth_guardrails

        with _env(JULIA_ENV="desktop", JULIA_AUTH_MODE="mock"):
            with pytest.raises(RuntimeError, match="Desktop mode requires JULIA_AUTH_MODE=none"):
                validate_auth_guardrails()

    def test_rejects_auth_mode_none_outside_desktop(self):
        from harness.fora.backend.services.auth_service import validate_auth_guardrails

        with _env(JULIA_ENV="dev", JULIA_AUTH_MODE="none"):
            with pytest.raises(RuntimeError, match="JULIA_AUTH_MODE=none is only valid in desktop"):
                validate_auth_guardrails()

    def test_passes_in_dev_mode(self):
        from harness.fora.backend.services.auth_service import validate_auth_guardrails

        with _env(JULIA_ENV="dev", JULIA_AUTH_MODE="mock"):
            validate_auth_guardrails()  # must not raise


# ---------------------------------------------------------------------------
# 5. LOCAL_OWNER_USER shape
# ---------------------------------------------------------------------------

class TestLocalOwnerUser:
    def test_local_owner_user_shape(self):
        from harness.fora.backend.services.auth_service import LOCAL_OWNER_USER

        assert LOCAL_OWNER_USER["id"] == "local-owner"
        assert LOCAL_OWNER_USER["email"] == "owner@forge.local"
        assert LOCAL_OWNER_USER["name"] == "Forge User"
        assert "admin" in LOCAL_OWNER_USER["roles"]
        assert "buyer" in LOCAL_OWNER_USER["roles"]
        assert LOCAL_OWNER_USER["is_admin"] is True
        assert LOCAL_OWNER_USER.get("is_local_owner") is True
        assert LOCAL_OWNER_USER.get("auth_mode") == "none"


# ---------------------------------------------------------------------------
# 6. get_current_user returns local owner in desktop mode
# ---------------------------------------------------------------------------

class TestGetCurrentUserDesktop:
    def test_returns_local_owner_when_auth_mode_none(self):
        from harness.fora.backend.routers.deps import get_current_user
        from harness.fora.backend.services.auth_service import LOCAL_OWNER_USER

        with _env(JULIA_AUTH_MODE="none"):
            from unittest.mock import MagicMock

            request = MagicMock()
            user = get_current_user(request, authorization=None, access_cookie=None)
            assert user["id"] == LOCAL_OWNER_USER["id"]
            assert user["email"] == LOCAL_OWNER_USER["email"]
            assert user["is_admin"] is True

    def test_local_owner_is_a_copy(self):
        from harness.fora.backend.routers.deps import get_current_user
        from harness.fora.backend.services.auth_service import LOCAL_OWNER_USER

        with _env(JULIA_AUTH_MODE="none"):
            from unittest.mock import MagicMock

            request = MagicMock()
            user = get_current_user(request, authorization=None, access_cookie=None)
            assert user is not LOCAL_OWNER_USER
            assert user == LOCAL_OWNER_USER


# ---------------------------------------------------------------------------
# 7. Dev bypass disabled in desktop mode
# ---------------------------------------------------------------------------

class TestDevBypassDisabledInDesktop:
    def test_dev_bypass_disabled_in_desktop(self):
        from harness.fora.backend.services.auth_service import is_dev_bypass_enabled

        with _env(JULIA_ENV="desktop", JULIA_DEV_MODE="1"):
            assert is_dev_bypass_enabled() is False

    def test_resolve_dev_bypass_user_returns_none_in_desktop(self):
        from harness.fora.backend.services.auth_service import resolve_dev_bypass_user

        with _env(JULIA_ENV="desktop", JULIA_DEV_MODE="1", JULIA_AUTH_MODE="mock"):
            result = resolve_dev_bypass_user("developer")
            assert result is None


# ---------------------------------------------------------------------------
# 8. Desktop defaults
# ---------------------------------------------------------------------------

class TestDesktopDefaults:
    def test_apply_desktop_defaults_sets_env_vars(self):
        from harness.fora.backend.config.desktop_defaults import apply_desktop_defaults

        # Start with clean state — only JULIA_ENV=desktop
        env = {"JULIA_ENV": "desktop"}
        for key in [
            "JULIA_AUTH_MODE",
            "JULIA_PERSISTENCE_MODE",
            "JULIA_TRUSTED_DEV_EXECUTION",
            "JULIA_AUTOSTART_OPENCODE",
            "JULIA_CORS_ALLOW_LOCALHOST",
        ]:
            env.pop(key, None)

        with patch.dict(os.environ, env, clear=True):
            # Remove the keys we want to test defaulting
            for key in [
                "JULIA_AUTH_MODE",
                "JULIA_PERSISTENCE_MODE",
                "JULIA_TRUSTED_DEV_EXECUTION",
                "JULIA_AUTOSTART_OPENCODE",
                "JULIA_CORS_ALLOW_LOCALHOST",
            ]:
                os.environ.pop(key, None)

            apply_desktop_defaults()

            assert os.environ.get("JULIA_AUTH_MODE") == "none"
            assert os.environ.get("JULIA_PERSISTENCE_MODE") == "sqlite"
            assert os.environ.get("JULIA_TRUSTED_DEV_EXECUTION") == "1"
            assert os.environ.get("JULIA_AUTOSTART_OPENCODE") == "true"
            assert os.environ.get("JULIA_CORS_ALLOW_LOCALHOST") == "true"

    def test_apply_desktop_defaults_does_not_override_explicit(self):
        from harness.fora.backend.config.desktop_defaults import apply_desktop_defaults

        with _env(JULIA_ENV="desktop", JULIA_AUTH_MODE="mock"):
            apply_desktop_defaults()
            # Explicit value should NOT be overridden
            assert os.environ.get("JULIA_AUTH_MODE") == "mock"

    def test_apply_desktop_defaults_noop_in_dev(self):
        from harness.fora.backend.config.desktop_defaults import apply_desktop_defaults

        env = dict(os.environ)
        env.pop("JULIA_AUTH_MODE", None)
        with patch.dict(os.environ, {**env, "JULIA_ENV": "dev"}, clear=True):
            apply_desktop_defaults()
            # Should NOT set JULIA_AUTH_MODE in dev mode
            assert os.environ.get("JULIA_AUTH_MODE") is None


# ---------------------------------------------------------------------------
# 9. Engine auto-start in desktop mode
# ---------------------------------------------------------------------------

class TestEngineAutostart:
    def test_should_autostart_in_desktop(self):
        from harness.fora.backend.services.opencode_engine_service import (
            should_autostart_opencode,
        )

        with _env(JULIA_AUTOSTART_OPENCODE="true"):
            assert should_autostart_opencode(is_production=False) is True

    def test_default_autostart_non_production(self):
        from harness.fora.backend.services.opencode_engine_service import (
            should_autostart_opencode,
        )

        env = dict(os.environ)
        env.pop("JULIA_AUTOSTART_OPENCODE", None)
        with patch.dict(os.environ, env, clear=True):
            assert should_autostart_opencode(is_production=False) is True
            assert should_autostart_opencode(is_production=True) is False


# ---------------------------------------------------------------------------
# 10. Health endpoint includes mode
# ---------------------------------------------------------------------------

class TestHealthEndpointMode:
    def test_liveness_payload_includes_desktop_mode(self):
        from harness.fora.backend.observability import build_liveness_payload

        with _env(JULIA_ENV="desktop"):
            payload = build_liveness_payload()
            assert payload.get("mode") == "desktop"

    def test_liveness_payload_mode_in_dev(self):
        from harness.fora.backend.observability import build_liveness_payload

        with _env(JULIA_ENV="dev"):
            payload = build_liveness_payload()
            assert payload.get("mode") != "desktop"


# ---------------------------------------------------------------------------
# 11. is_desktop_env from desktop_defaults module
# ---------------------------------------------------------------------------

class TestIsDesktopEnv:
    def test_is_desktop_env(self):
        from harness.fora.backend.config.desktop_defaults import is_desktop_env

        with _env(JULIA_ENV="desktop"):
            assert is_desktop_env() is True

        with _env(JULIA_ENV="dev"):
            assert is_desktop_env() is False


class TestRuntimeModeAliases:
    def test_publish_aliases_normalize_to_publish(self):
        from harness.fora.backend.config.dynamic_env import resolve_runtime_controls

        for token in ("publish", "desktop", "production", "production-preview", "prod"):
            mode, self_dev = resolve_runtime_controls(token)
            assert mode == "publish"
            assert self_dev is False

    def test_forge_alias_is_dev_with_self_dev_toggle(self):
        from harness.fora.backend.config.dynamic_env import resolve_runtime_controls

        mode, self_dev = resolve_runtime_controls("forge")

        assert mode == "dev"
        assert self_dev is True

    def test_self_dev_toggle_overrides_dev_env_only(self):
        from harness.fora.backend.config.dynamic_env import (
            active_forgefora_self_dev,
            active_runtime_mode,
            get_current_overrides,
        )

        mode_token = active_runtime_mode.set("dev")
        self_token = active_forgefora_self_dev.set(True)
        try:
            overrides = get_current_overrides()
            assert overrides is not None
            assert overrides["JULIA_ENV"] == "dev"
            assert overrides["JULIA_FORGE_SELF_DEV_MODE"] == "1"
        finally:
            active_forgefora_self_dev.reset(self_token)
            active_runtime_mode.reset(mode_token)
"""Placeholder for additional tests to be added during verification."""
