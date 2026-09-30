"""Ephemeral & agent-local persistent Forge runtimes keyed by runtime_id. No Fora context lives here."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
from typing import Any, Dict


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def default_runtime_root() -> Path:
    env_dir = os.environ.get("FORGE_RUNTIME_DIR") or os.environ.get("FORGE_RUN_STORE_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path.home() / ".forge" / "agent" / "runtimes"


EVENT_OUTPUT_CAP = 4000


def _cap_output(value: Any) -> Any:
    if isinstance(value, str):
        if len(value) <= EVENT_OUTPUT_CAP:
            return value
        return value[:EVENT_OUTPUT_CAP] + f"… [{len(value) - EVENT_OUTPUT_CAP} chars dropped]"
    try:
        blob = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        blob = str(value)
    if len(blob) <= EVENT_OUTPUT_CAP:
        return value
    return blob[:EVENT_OUTPUT_CAP] + f"… [{len(blob) - EVENT_OUTPUT_CAP} chars dropped]"


def compact_event(event: Dict[str, Any]) -> Dict[str, Any]:
    """Event log copy with tool outputs capped.

    Events are an audit trail, not a tool archive. One raw `grep` over a
    build dir once put 121 MB of stdout into an event, and the whole run is
    rewritten on every hop (a 288 MB runtime file).
    """
    item = dict(event or {})
    body = item.get("body")
    if not isinstance(body, dict):
        return item
    body = dict(body)
    if "output" in body:
        body["output"] = _cap_output(body.get("output"))
    results = body.get("results")
    if isinstance(results, list):
        body["results"] = [
            {**row, "output": _cap_output(row.get("output"))} if isinstance(row, dict) else row
            for row in results
        ]
    item["body"] = body
    return item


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
        except Exception:
            return
        tmp_path = path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        # A parked letter on another HTTP thread can mutate the run mid-dump
        # ("dictionary changed size during iteration"); retry instead of
        # silently skipping the save.
        for _attempt in range(3):
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(run, f, ensure_ascii=False)
                tmp_path.replace(path)
                return
            except RuntimeError:
                continue
            except Exception:
                break
        try:
            tmp_path.unlink()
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

    def create(self, runtime_id: str, *, mode: str = "single") -> Dict[str, Any]:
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
        events.append(compact_event(event))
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
            "mode": run.get("mode") or "single",
            "nodes": list(run.get("nodes") or []),
            "activations": list(run.get("activations") or []),
            "mail": list(run.get("mail") or []),
        }
        waiting_id = str(run.get("waiting_id") or "").strip()
        if waiting_id:
            payload["waiting_id"] = waiting_id
        waiting_ids = [str(item) for item in list(run.get("waiting_ids") or []) if str(item)]
        if waiting_ids:
            payload["waiting_ids"] = waiting_ids
        trains = run.get("trains") if isinstance(run.get("trains"), dict) else {}
        if trains:
            payload["trains"] = {
                str(key): [
                    dict(item)
                    for item in list(rows or [])
                    if isinstance(item, dict)
                ]
                for key, rows in trains.items()
                if rows
            }
        inbox = run.get("inbox_this_pulse") if isinstance(run.get("inbox_this_pulse"), dict) else {}
        if inbox:
            payload["inbox_this_pulse"] = {
                str(key): [dict(item) for item in list(rows or []) if isinstance(item, dict)]
                for key, rows in inbox.items()
                if rows
            }
        inflight = [
            dict(item)
            for item in list(run.get("inflight_tools") or [])
            if isinstance(item, dict)
        ]
        if inflight:
            payload["inflight_tools"] = inflight
        return payload
