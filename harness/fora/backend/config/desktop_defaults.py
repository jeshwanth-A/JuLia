"""Apply environment variable defaults for desktop mode."""

from __future__ import annotations

import os


_DESKTOP_DEFAULTS = {
    "JULIA_AUTH_MODE": "none",
    "JULIA_PERSISTENCE_MODE": "sqlite",
    "JULIA_TRUSTED_DEV_EXECUTION": "1",
    "JULIA_AUTOSTART_OPENCODE": "true",
    "JULIA_CORS_ALLOW_LOCALHOST": "true",
}


def is_desktop_env() -> bool:
    """Return True when JULIA_ENV is set to 'desktop'."""
    return os.getenv("JULIA_ENV", "").strip().lower() == "desktop"


def apply_desktop_defaults() -> None:
    """Set environment variable defaults for desktop mode.

    Only sets a variable if it is not already explicitly set in the
    environment.  Called early during startup — before
    ``validate_auth_guardrails`` — so that desktop mode semantics are
    active before any guardrail or service initialization.
    """
    if not is_desktop_env():
        return
    for key, value in _DESKTOP_DEFAULTS.items():
        if os.getenv(key) is None:
            os.environ[key] = value
