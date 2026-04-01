"""Compatibility wrapper for StoreClient system move."""

from __future__ import annotations

from system.store import store_client as _store_client
from system.store.store_client import (
    InstallResult,
    SecurityError,
    StoreClient,
    StorePackage,
    Suggestion,
)

# Expose module-level imports used by legacy monkeypatch paths in tests.
urllib = _store_client.urllib

__all__ = [
    "InstallResult",
    "SecurityError",
    "StoreClient",
    "StorePackage",
    "Suggestion",
]
