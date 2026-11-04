"""Throwaway data roots for a Fora test run, no live error reporting, and no
provider keys from the developer's shell.

Loaded by ``harness/fora/conftest.py`` and ``tests/conftest.py`` before any
Fora module: ``system.kernel.paths`` fixes ``USER_ROOT`` at import time.
Without it a test run wrote into the real ``JuLia/user`` tree (kernel turns,
letter runtimes, settings), the real ``~/.forge/data/forge-dev.db``, and sent
errors to the live Sentry project (``backend/observability.py`` has a default
DSN for real runs; an empty ``JULIA_SENTRY_DSN`` turns it off).

Only the standard library is imported here at module level.
"""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
from pathlib import Path
from typing import Dict

_ROOT: Path | None = None

# Provider credentials from the developer's shell (OPENAI_API_KEY with an
# OPENAI_BASE_URL, OPENROUTER_API_KEY, ...). Tests read them through the
# leftover in-process model clients: results depended on the shell, and a test
# could spend real money with a real key. Tests that need a key set their own.
_CREDENTIAL_EXACT = frozenset(
    {"OPENAI_BASE_URL", "OPENAI_API_BASE", "ANTHROPIC_BASE_URL", "NVAPI_KEY"}
)


def _is_provider_credential(name: str) -> bool:
    upper = name.upper()
    return "API_KEY" in upper or upper in _CREDENTIAL_EXACT


def apply() -> Path:
    """Point the persistence env vars at one temp folder for this process."""
    global _ROOT
    if _ROOT is not None:
        return _ROOT
    for name in [key for key in os.environ if _is_provider_credential(key)]:
        os.environ.pop(name, None)
    root = Path(tempfile.mkdtemp(prefix="fora-tests-"))
    (root / "user").mkdir()
    (root / "forge-data").mkdir()
    os.environ["JULIA_USER_ROOT"] = str(root / "user")
    os.environ["JULIA_SQLITE_DB_PATH"] = str(root / "forge-data" / "forge-test.db")
    os.environ["JULIA_PERSISTENCE_STATE_FILE"] = str(root / "persistence_state.json")
    os.environ["JULIA_SENTRY_DSN"] = ""
    atexit.register(shutil.rmtree, root, True)
    _ROOT = root
    return root


def pin_mode_databases(root: Path) -> None:
    """The dev/publish switcher pins real ~/.forge/data paths; use the temp ones."""
    from harness.fora.backend.config import dynamic_env

    data = root / "forge-data"
    dynamic_env._FORGE_DATA_DIR = str(data)
    dynamic_env._MODE_SQLITE_DB_PATHS = {
        "dev": str(data / "forge-dev.db"),
        "publish": str(data / "forge-publish.db"),
    }


def snapshot_env() -> Dict[str, str]:
    return dict(os.environ)


def restore_env(saved: Dict[str, str]) -> None:
    """Undo env changes a test made without monkeypatch (they leaked onward)."""
    current = dict(os.environ)
    for key in current.keys() - saved.keys():
        os.environ.pop(key, None)
    for key, value in saved.items():
        if current.get(key) != value:
            os.environ[key] = value


__all__ = ["apply", "pin_mode_databases", "restore_env", "snapshot_env"]
