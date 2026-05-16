"""Helpers for separating internal tool-control flags from tool arguments."""

from __future__ import annotations

from typing import Any, Dict


INTERNAL_TOOL_APPROVAL_KEYS = frozenset(
    {"_permission_approved", "_cost_approved", "__approved__"}
)


def strip_internal_tool_approval_flags(args: Dict[str, Any] | None) -> Dict[str, Any]:
    payload = dict(args or {})
    for key in INTERNAL_TOOL_APPROVAL_KEYS:
        payload.pop(key, None)
    return payload
