"""Durable storage for execution_scope_v1 records."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import List, Optional

from system.contracts.execution_scope_v1 import ExecutionScope
from system.kernel.paths import USER_SESSIONS_ROOT, ensure_canonical_roots
from system.storage._recent import newest_paths
from system.storage.turn_state_store import _safe_fs_token, _session_token


def _scope_token(scope_id: str) -> str:
    return _safe_fs_token(scope_id, default="scope-unknown")


class ExecutionScopeStore:
    """Persist and retrieve authoritative execution scopes."""

    def __init__(self, root: Path | None = None) -> None:
        ensure_canonical_roots()
        self.root = Path(root) if root is not None else USER_SESSIONS_ROOT / "kernel"
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, record: ExecutionScope, *, session_id: str) -> ExecutionScope:
        path = self._scope_path(session_id, record.scope_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(record.to_dict(), indent=2, default=str)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return record

    def get(self, session_id: str, scope_id: str) -> Optional[ExecutionScope]:
        path = self._scope_path(session_id, scope_id)
        if not path.exists():
            return None
        return self._load_path(path)

    def list_for_session(
        self,
        session_id: str,
        *,
        limit: int | None = None,
    ) -> List[ExecutionScope]:
        scopes_dir = self._scopes_dir(session_id)
        if not scopes_dir.exists():
            return []
        rows: List[ExecutionScope] = []
        wanted = limit if limit is not None and limit >= 0 else None
        # Newest first by file time; stop parsing once `limit` rows are found.
        for path in newest_paths(scopes_dir.glob("*.json")):
            if wanted is not None and len(rows) >= wanted:
                break
            record = self._load_path(path)
            if record is not None:
                rows.append(record)
        return rows

    def list_for_turn(
        self,
        session_id: str,
        turn_id: str,
        *,
        limit: int | None = None,
    ) -> List[ExecutionScope]:
        rows = [
            row
            for row in self.list_for_session(session_id)
            if row.turn_id == str(turn_id or "").strip()
        ]
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def get_latest(self, session_id: str) -> Optional[ExecutionScope]:
        rows = self.list_for_session(session_id, limit=1)
        return rows[0] if rows else None

    def _scopes_dir(self, session_id: str) -> Path:
        return self.root / _session_token(session_id) / "scopes"

    def _scope_path(self, session_id: str, scope_id: str) -> Path:
        return self._scopes_dir(session_id) / f"{_scope_token(scope_id)}.json"

    def _load_path(self, path: Path) -> Optional[ExecutionScope]:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict):
            return None
        return ExecutionScope(
            scope_id=str(raw.get("scope_id", "")).strip(),
            turn_id=str(raw.get("turn_id", "")).strip(),
            allowed_tool_ids=[
                str(item).strip()
                for item in list(raw.get("allowed_tool_ids") or [])
                if str(item).strip()
            ],
            allowed_agent_ids=[
                str(item).strip()
                for item in list(raw.get("allowed_agent_ids") or [])
                if str(item).strip()
            ],
            denied_tool_ids=[
                str(item).strip()
                for item in list(raw.get("denied_tool_ids") or [])
                if str(item).strip()
            ],
            source_proposal_id=(
                str(raw.get("source_proposal_id", "")).strip() or None
                if raw.get("source_proposal_id") is not None
                else None
            ),
            enforced=bool(raw.get("enforced", True)),
        )


__all__ = ["ExecutionScopeStore"]
