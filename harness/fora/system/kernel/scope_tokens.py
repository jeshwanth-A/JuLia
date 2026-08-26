"""Shared validators for user-visible runtime scope tokens."""

from __future__ import annotations

import re
from typing import Any


_SAFE_SCOPE_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,191}$")


def normalize_project_scope_token(value: Any) -> str | None:
    """Return a safe project scope token or raise on path-like input."""
    token = str(value or "").strip()
    if not token:
        return None
    if not _SAFE_SCOPE_TOKEN_RE.fullmatch(token) or token in {".", ".."}:
        raise ValueError("Invalid project_id.")
    return token
