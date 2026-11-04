"""Visibility tier definitions for the JuLia orchestration kernel.

Every data object in the kernel is classified into one of three tiers
that control who may consume it.  These tiers are the architectural
foundation for the visibility firewall built in Phase 1.
"""

from __future__ import annotations

import enum
import re
import unicodedata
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

    forbidden_keys = {key.casefold() for key in FORBIDDEN_USER_KEYS}
    pattern_re = re.compile(r"<\s*(/?)\s*system[-_\s]?reminder", re.IGNORECASE)

    def _clean(value: str) -> str:
        return "".join(
            char for char in value if unicodedata.category(char) != "Cf"
        ).casefold()

    def _check_patterns(value: str, path: str) -> None:
        match = pattern_re.search(_clean(value))
        if match:
            pattern = FORBIDDEN_USER_PATTERNS[1 if match.group(1) else 0]
            violations.append(
                f"forbidden pattern '{pattern}' found in '{path}'"
            )

    # Check top-level keys
    for key in sorted(payload, key=str):
        if str(key).casefold() in forbidden_keys:
            violations.append(f"forbidden key '{key}' present in user-visible payload")

    # Check string values for forbidden patterns
    active_containers: set[int] = set()
    max_depth = 100

    def _check_value(value: Any, path: str) -> None:
        if isinstance(value, str):
            _check_patterns(value, path)
        elif isinstance(value, (bytes, bytearray)):
            _check_patterns(value.decode("utf-8", errors="replace"), path)
        elif isinstance(value, dict):
            if len(active_containers) >= max_depth or id(value) in active_containers:
                violations.append(f"payload too deep or cyclic at '{path}'")
                return
            active_containers.add(id(value))
            try:
                for k, v in value.items():
                    if str(k).casefold() in forbidden_keys:
                        violations.append(f"forbidden key '{k}' found at '{path}'")
                    _check_patterns(str(k), f"{path}.<key>")
                    _check_value(v, f"{path}.{k}")
            finally:
                active_containers.remove(id(value))
        elif isinstance(value, (list, tuple, set, frozenset)):
            if len(active_containers) >= max_depth or id(value) in active_containers:
                violations.append(f"payload too deep or cyclic at '{path}'")
                return
            active_containers.add(id(value))
            try:
                items = sorted(value, key=str) if isinstance(value, (set, frozenset)) else value
                for i, item in enumerate(items):
                    _check_value(item, f"{path}[{i}]")
            finally:
                active_containers.remove(id(value))

    for key, value in payload.items():
        _check_value(value, key)

    return violations


__all__ = [
    "FORBIDDEN_USER_KEYS",
    "FORBIDDEN_USER_PATTERNS",
    "VisibilityTier",
    "validate_user_visible",
]
