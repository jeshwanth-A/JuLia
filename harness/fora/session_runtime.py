"""Persist last letter runtime_id + snapshot under JuLia/user."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from system.kernel.paths import USER_ROOT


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
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)
