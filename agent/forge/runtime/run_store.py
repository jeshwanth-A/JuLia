"""Ephemeral & agent-local persistent Forge runtimes keyed by runtime_id. No Fora context lives here."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any, Dict


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def default_runtime_root() -> Path:
    env_dir = os.environ.get("FORGE_RUNTIME_DIR") or os.environ.get("FORGE_RUN_STORE_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path.home() / ".forge" / "agent" / "runtimes"


def _sanitize_runtime_id(runtime_id: str) -> str:
    token = str(runtime_id or "").strip()
    # Strip any directory path components and allow only safe filename characters
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", token)
    if safe in ("", "_", "__"):
        return ""
    return safe


class RunStore:
    def __init__(self, root: str | Path | None = None) -> None:
        self._runs: Dict[str, Dict[str, Any]] = {}
        self._root: Path | None = Path(root).expanduser().resolve() if root is not None else None

    @property
    def root(self) -> Path | None:
        return self._root

    def _path_for(self, runtime_id: str) -> Path | None:
        if self._root is None:
            return None
        safe = _sanitize_runtime_id(runtime_id)
        if not safe:
            return None
        return self._root / f"{safe}.json"

    def _load_from_disk(self, runtime_id: str) -> Dict[str, Any] | None:
        path = self._path_for(runtime_id)
        if path is None or not path.is_file():
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            return None
        return None

    def _save_to_disk(self, runtime_id: str, run: Dict[str, Any]) -> None:
        path = self._path_for(runtime_id)
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_suffix(f".tmp.{os.getpid()}.{id(run)}")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(run, f, indent=2, ensure_ascii=False)
            tmp_path.replace(path)
        except Exception:
            pass

    def get(self, runtime_id: str) -> Dict[str, Any] | None:
        token = str(runtime_id or "").strip()
        if not token:
            return None
        run = self._runs.get(token)
        if run is None:
            loaded = self._load_from_disk(token)
            if loaded is not None:
                self._runs[token] = loaded
                run = loaded
        return dict(run) if run else None

    def live(self, runtime_id: str) -> Dict[str, Any] | None:
        token = str(runtime_id or "").strip()
        if not token:
            return None
        if token not in self._runs:
            loaded = self._load_from_disk(token)
            if loaded is not None:
                self._runs[token] = loaded
        return self._runs.get(token)

    def save(self, runtime_id: str) -> None:
        token = str(runtime_id or "").strip()
        if not token:
            return
        run = self._runs.get(token)
        if run is not None and self._root is not None:
            self._save_to_disk(token, run)

    def create(self, runtime_id: str, *, mode: str = "child") -> Dict[str, Any]:
        now = _utc_now()
        run = {
            "runtime_id": runtime_id,
            "mode": mode,
            "status": "running",
            "nodes": [],
            "mail": [],
            "activations": [],
            "events": [],
            "created_at": now,
            "updated_at": now,
        }
        self._runs[runtime_id] = run
        if self._root is not None:
            self._save_to_disk(runtime_id, run)
        return dict(run)

    def append_event(self, runtime_id: str, event: Dict[str, Any]) -> Dict[str, Any]:
        run = self.live(runtime_id)
        if run is None:
            raise KeyError(f"Unknown runtime_id: {runtime_id}")
        events = list(run.get("events") or [])
        events.append(dict(event))
        run["events"] = events
        run["updated_at"] = _utc_now()
        if self._root is not None:
            self._save_to_disk(runtime_id, run)
        return dict(run)

    def snapshot(self, runtime_id: str) -> Dict[str, Any]:
        live_run = self.live(runtime_id)
        if live_run is not None and self._root is not None:
            self._save_to_disk(runtime_id, live_run)
        run = live_run or self.get(runtime_id) or {}
        payload = {
            "status": run.get("status") or "running",
            "mode": run.get("mode") or "child",
            "nodes": list(run.get("nodes") or []),
            "activations": list(run.get("activations") or []),
            "mail": list(run.get("mail") or []),
        }
        waiting_id = str(run.get("waiting_id") or "").strip()
        if waiting_id:
            payload["waiting_id"] = waiting_id
        return payload
