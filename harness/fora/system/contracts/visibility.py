"""Visibility tier definitions for the JuLia orchestration kernel.

Every data object in the kernel is classified into one of three tiers
that control who may consume it.  These tiers are the architectural
foundation for the visibility firewall built in Phase 1.
"""

from __future__ import annotations

import enum
from typing import Any, Dict


class VisibilityTier(str, enum.Enum):
    """Canonical visibility tiers.

    * ``SYSTEM_ONLY`` — internal kernel state, scheduler heuristics,
      planner trace.  Consumed only by kernel modules.
    * ``BRAIN_VISIBLE`` — tool observations, turn state, execution scope.
      Consumed by brain adapters (React, OpenCode, …).
    * ``USER_VISIBLE`` — response envelope, public step summaries,
      safe progress text.  Consumed by frontend / API clients.
    """

    SYSTEM_ONLY = "system_only"
    BRAIN_VISIBLE = "brain_visible"
    USER_VISIBLE = "user_visible"

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------

    def is_visible_to_brain(self) -> bool:
        return self in (VisibilityTier.BRAIN_VISIBLE, VisibilityTier.USER_VISIBLE)

    def is_visible_to_user(self) -> bool:
        return self is VisibilityTier.USER_VISIBLE


# ---------------------------------------------------------------------------
# Forbidden payload patterns — content that must NEVER appear at user tier
# ---------------------------------------------------------------------------

FORBIDDEN_USER_PATTERNS: list[str] = [
    "<system-reminder>",
    "</system-reminder>",
]

FORBIDDEN_USER_KEYS: set[str] = {
    "thought",
    "planner_trace",
    "system_reminder",
    "internal_debug",
}


def validate_user_visible(payload: Dict[str, Any]) -> list[str]:
    """Return a list of violations if *payload* contains forbidden content.

    An empty list means the payload is safe for user-visible delivery.
    """
    violations: list[str] = []

    # Check top-level keys
    for key in FORBIDDEN_USER_KEYS:
        if key in payload:
            violations.append(f"forbidden key '{key}' present in user-visible payload")

    # Check string values for forbidden patterns
    def _check_value(value: Any, path: str) -> None:
        if isinstance(value, str):
            for pattern in FORBIDDEN_USER_PATTERNS:
                if pattern in value:
                    violations.append(
                        f"forbidden pattern '{pattern}' found in '{path}'"
                    )
        elif isinstance(value, dict):
            for k, v in value.items():
                _check_value(v, f"{path}.{k}")
        elif isinstance(value, (list, tuple)):
            for i, v in enumerate(value):
                _check_value(v, f"{path}[{i}]")

    for key, value in payload.items():
        _check_value(value, key)

    return violations


__all__ = [
    "FORBIDDEN_USER_KEYS",
    "FORBIDDEN_USER_PATTERNS",
    "VisibilityTier",
    "validate_user_visible",
]
