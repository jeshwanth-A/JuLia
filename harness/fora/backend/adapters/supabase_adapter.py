"""Shared Supabase client adapter with process-local caching."""

from __future__ import annotations

import hashlib
from threading import RLock
from typing import Any, Dict

try:
    from supabase import create_client
except Exception:  # pragma: no cover - optional dependency.
    create_client = None  # type: ignore[assignment]


_LOCK = RLock()
_CLIENTS: Dict[str, Any] = {}


def get_supabase_client(url: str, key: str) -> Any | None:
    if create_client is None:
        return None
    url_token = str(url).strip()
    key_token = str(key).strip()
    if not url_token or not key_token:
        return None
    cache_key = f"{url_token}::{hashlib.sha256(key_token.encode('utf-8')).hexdigest()}"
    with _LOCK:
        client = _CLIENTS.get(cache_key)
        if client is None:
            client = create_client(url_token, key_token)
            _CLIENTS[cache_key] = client
        return client


def clear_supabase_clients() -> None:
    with _LOCK:
        _CLIENTS.clear()
