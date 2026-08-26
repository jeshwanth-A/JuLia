"""Protected base view template helpers."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

from ...contracts import BaseViewTemplate


BASE_VIEW_TEMPLATE_PATH = Path(__file__).resolve().parent / "base_view.json"


def load_base_view_template() -> BaseViewTemplate:
    """Load the protected base view template from disk."""
    try:
        payload = json.loads(BASE_VIEW_TEMPLATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return BaseViewTemplate(state={})

    state = payload.get("state")
    return BaseViewTemplate(
        template_id=str(
            payload.get("template_id", "views.base.default") or "views.base.default"
        ),
        name=str(payload.get("name", "Base View") or "Base View"),
        state=deepcopy(state) if isinstance(state, dict) else {},
        protected=bool(payload.get("protected", True)),
    )


__all__ = ["BASE_VIEW_TEMPLATE_PATH", "load_base_view_template"]
