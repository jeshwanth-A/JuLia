"""Dynamic environment variable patches for Forgefora dev/publish previews."""

from __future__ import annotations

import contextvars
import os
from pathlib import Path
from typing import Any, Dict, Optional

# ContextVars bind preview controls to each individual request or async task.
# Public runtime modes are "dev" and "publish"; legacy values are normalized.
active_runtime_mode: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "active_runtime_mode", default=None
)
active_forgefora_self_dev: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "active_forgefora_self_dev", default=False
)

# Safety check: if the real physical env is production, we completely disable the switcher patches.
_PHYSICAL_ENV = str(os.environ.get("JULIA_ENV", "")).strip().lower()
IS_PRODUCTION_DEPLOYMENT = _PHYSICAL_ENV in {"prod", "production"}

# Capture paths BEFORE os.environ is patched below. get_current_overrides must
# never call Path.home()/os.getenv — that re-enters the patch and recurses.
_FORGE_DATA_DIR = str((Path.home() / ".forge" / "data").resolve())
_MODE_SQLITE_DB_PATHS = {
    "dev": str(Path(_FORGE_DATA_DIR) / "forge-dev.db"),
    "publish": str(Path(_FORGE_DATA_DIR) / "forge-publish.db"),
}


# Strict environment variable overrides matching the dev.py launches exactly.
# JULIA_SQLITE_DB_PATH is applied dynamically in get_current_overrides so Dev
# and Publish never share a database (even inside one process via the switcher).
MODE_ENV_OVERRIDES: Dict[str, Dict[str, str]] = {
    "dev": {
        "JULIA_ENV": "dev",
        "JULIA_PERSISTENCE_MODE": "sqlite",
        "JULIA_TRUSTED_DEV_EXECUTION": "1",
        "JULIA_DEV_MAX_ACTIVE_PROJECTS": "50",
        "JULIA_FORGE_SELF_DEV_MODE": "",
    },
    "publish": {
        "JULIA_ENV": "desktop",
        "JULIA_AUTH_MODE": "none",
        "JULIA_PERSISTENCE_MODE": "sqlite",
        "JULIA_TRUSTED_DEV_EXECUTION": "1",
        "JULIA_AUTOSTART_OPENCODE": "true",
        "JULIA_CORS_ALLOW_LOCALHOST": "true",
        "JULIA_FORGE_SELF_DEV_MODE": "",
    },
}


def normalize_runtime_mode(value: Any) -> Optional[str]:
    token = str(value or "").strip().lower()
    if token in {"dev", ""}:
        return "dev" if token else None
    if token == "forge":
        return "dev"
    if token in {"publish", "desktop", "production", "production-preview", "prod"}:
        return "publish"
    return None


def is_truthy_flag(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def resolve_runtime_controls(
    mode_value: Any,
    forgefora_self_dev_value: Any = None,
) -> tuple[Optional[str], bool]:
    raw_mode = str(mode_value or "").strip().lower()
    mode = normalize_runtime_mode(raw_mode)
    self_dev = is_truthy_flag(forgefora_self_dev_value) or raw_mode == "forge"
    if mode == "publish":
        self_dev = False
    return mode, self_dev


def get_current_overrides() -> Optional[Dict[str, str]]:
    """Return environment overrides for the current request context if active."""
    if IS_PRODUCTION_DEPLOYMENT:
        return None
    mode = active_runtime_mode.get()
    if not mode:
        return None
    base = MODE_ENV_OVERRIDES.get(mode)
    if not base:
        return None
    overrides = dict(base)
    overrides["JULIA_SQLITE_DB_PATH"] = _mode_sqlite_db_path(mode)
    if mode == "dev" and active_forgefora_self_dev.get():
        overrides["JULIA_FORGE_SELF_DEV_MODE"] = "1"
    return overrides


# Original method references to avoid infinite recursion
_orig_getitem = os.environ.__class__.__getitem__
_orig_get = os.environ.__class__.get
_orig_contains = os.environ.__class__.__contains__
_orig_iter = os.environ.__class__.__iter__
_orig_getenv = os.getenv


def _fora_for_fora_enabled() -> bool:
    # Unpatched __getitem__. Mapping.get would call patched __getitem__.
    try:
        raw = _orig_getitem(os.environ, "JULIA_FORA_FOR_FORA")
    except KeyError:
        raw = ""
    return str(raw or "").strip().lower() in {"1", "true", "yes", "on"}


def _mode_sqlite_db_path(mode: str) -> str:
    """Absolute path for the mode-isolated local SQLite database."""
    if mode == "dev" and _fora_for_fora_enabled():
        return str(Path(_FORGE_DATA_DIR) / "forge-foraoffora.db")
    return _MODE_SQLITE_DB_PATHS.get(mode) or _MODE_SQLITE_DB_PATHS["dev"]


def patched_getitem(self, key: str) -> str:
    overrides = get_current_overrides()
    if overrides and key in overrides:
        return overrides[key]
    return _orig_getitem(self, key)


def patched_get(self, key: str, default: Any = None) -> Any:
    overrides = get_current_overrides()
    if overrides and key in overrides:
        return overrides[key]
    return _orig_get(self, key, default)


def patched_contains(self, key: str) -> bool:
    overrides = get_current_overrides()
    if overrides and key in overrides:
        return True
    return _orig_contains(self, key)


def patched_iter(self):
    keys = set(_orig_iter(self))
    overrides = get_current_overrides()
    if overrides:
        keys.update(overrides.keys())
    return iter(keys)


def patched_getenv(key: str, default: Any = None) -> Any:
    overrides = get_current_overrides()
    if overrides and key in overrides:
        return overrides[key]
    return _orig_getenv(key, default)


# Apply the patches to the os.environ class (os._Environ) and the os module
os.environ.__class__.__getitem__ = patched_getitem
os.environ.__class__.get = patched_get
os.environ.__class__.__contains__ = patched_contains
os.environ.__class__.__iter__ = patched_iter
os.getenv = patched_getenv
