"""Persist last letter runtime_id + snapshot under JuLia/user."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict

from system.kernel.paths import USER_ROOT

# The exchange thread and the stop path both write a session's snapshot.
_SAVE_LOCK = threading.RLock()


def _runtime_path(project_id: str, session_id: str) -> Path | None:
    project = str(project_id or "").strip()
    session = str(session_id or "").strip()
    if not project or not session:
        return None
    projects_root = (Path(USER_ROOT) / "profiles" / "local" / "projects").resolve()
    path = (
        projects_root
        / project
        / "sessions"
        / session
        / "letter_runtime.json"
    ).resolve()
    if projects_root not in path.parents:
        return None
    return path


def load_session_runtime(project_id: str, session_id: str) -> Dict[str, Any]:
    path = _runtime_path(project_id, session_id)
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_session_runtime(project_id: str, session_id: str, payload: Dict[str, Any]) -> None:
    path = _runtime_path(project_id, session_id)
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload if isinstance(payload, dict) else {}, indent=2)
    with _SAVE_LOCK:
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(path)


def runtime_tokens(runtime: Any) -> int:
    """Total tokens the snapshot's nodes recorded (what token usage shows)."""
    nodes = runtime.get("nodes") if isinstance(runtime, dict) else None
    total = 0
    for node in nodes or []:
        if not isinstance(node, dict):
            continue
        try:
            total += max(0, int(node.get("tokens") or 0))
        except (TypeError, ValueError):
            continue
    return total


def save_session_runtime_if_newer(project_id: str, session_id: str, payload: Dict[str, Any]) -> bool:
    """Save a snapshot from a side channel (the stop reply) unless the stored
    one, for the same tree, already counts more tokens. Keeps irb_count."""
    incoming = payload.get("runtime") if isinstance(payload, dict) else None
    if not isinstance(incoming, dict):
        return False
    with _SAVE_LOCK:
        stored = load_session_runtime(project_id, session_id)
        same_tree = str(stored.get("runtime_id") or "") == str(payload.get("runtime_id") or "")
        if same_tree and runtime_tokens(stored.get("runtime")) > runtime_tokens(incoming):
            return False
        merged = dict(payload)
        merged.setdefault("irb_count", int(stored.get("irb_count") or 0) if same_tree else 0)
        save_session_runtime(project_id, session_id, merged)
    return True
