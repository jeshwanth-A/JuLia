"""Node view ↔ response view. Tab flips; finished turn lands on response."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

RESPONSE_VIEW = "response"
NODE_VIEW = "node"


def toggle_view(current: str) -> str:
    return NODE_VIEW if current == RESPONSE_VIEW else RESPONSE_VIEW


def default_view_after_turn(asks: Iterable[Mapping[str, Any]] | None) -> str:
    """Final response is the response view after a finished turn."""
    for item in asks or []:
        kind = str(item.get("kind") or "").strip().lower()
        if kind == "done":
            return RESPONSE_VIEW
    return RESPONSE_VIEW
