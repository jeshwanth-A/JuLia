"""Query scope normalization helpers.

Dual-scope model:
- memory_scope: conversation | focus | project | workspace
- access_scope: project | workspace
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

MEMORY_SCOPE_VALUES = {"conversation", "focus", "project", "workspace"}
ACCESS_SCOPE_VALUES = {"project", "workspace"}

DEFAULT_MEMORY_SCOPE = "conversation"
DEFAULT_ACCESS_SCOPE = "project"


def _normalize_scope(value: Any, *, allowed: set[str], default: str) -> str:
    token = str(value or "").strip().lower()
    return token if token in allowed else default


def normalize_memory_scope(value: Any) -> str:
    return _normalize_scope(
        value,
        allowed=MEMORY_SCOPE_VALUES,
        default=DEFAULT_MEMORY_SCOPE,
    )


def normalize_access_scope(value: Any) -> str:
    return _normalize_scope(
        value,
        allowed=ACCESS_SCOPE_VALUES,
        default=DEFAULT_ACCESS_SCOPE,
    )


def resolve_query_scopes(
    *,
    memory_scope: Any = None,
    access_scope: Any = None,
    context: Mapping[str, Any] | None = None,
    session_overrides: Mapping[str, Any] | None = None,
) -> tuple[str, str]:
    context_payload = dict(context) if isinstance(context, Mapping) else {}
    overrides_payload = (
        dict(session_overrides) if isinstance(session_overrides, Mapping) else {}
    )
    resolved_memory_scope = normalize_memory_scope(
        memory_scope
        or context_payload.get("memory_scope")
        or overrides_payload.get("memory_scope")
    )
    resolved_access_scope = normalize_access_scope(
        access_scope
        or context_payload.get("access_scope")
        or overrides_payload.get("access_scope")
    )
    return resolved_memory_scope, resolved_access_scope


__all__ = [
    "ACCESS_SCOPE_VALUES",
    "DEFAULT_ACCESS_SCOPE",
    "DEFAULT_MEMORY_SCOPE",
    "MEMORY_SCOPE_VALUES",
    "normalize_access_scope",
    "normalize_memory_scope",
    "resolve_query_scopes",
]
