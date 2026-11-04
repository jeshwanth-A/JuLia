"""Durable storage for authoritative turn_state_v1 records."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import List, Optional

from system.contracts.turn_state_v1 import TurnState, TurnStatus
from system.contracts.visibility import VisibilityTier
from system.kernel.paths import USER_SESSIONS_ROOT, ensure_canonical_roots
from system.storage._recent import newest_paths, read_window


_SAFE_FS_TOKEN_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_fs_token(value: str, *, default: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return default
    token = _SAFE_FS_TOKEN_RE.sub("_", raw).strip("._-") or default
    suffix = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return f"{token}-{suffix}"


def _session_token(session_id: str) -> str:
    return _safe_fs_token(session_id, default="session-anonymous")


def _turn_token(turn_id: str) -> str:
    return _safe_fs_token(turn_id, default="turn-unknown")


class TurnStateStore:
    """Persist and retrieve authoritative per-turn kernel state."""

    def __init__(self, root: Path | None = None) -> None:
        ensure_canonical_roots()
        self.root = Path(root) if root is not None else USER_SESSIONS_ROOT / "kernel"
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, record: TurnState) -> TurnState:
        path = self._turn_path(record.session_id, record.turn_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(record.to_dict(), indent=2, default=str))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        return record

    def get(self, session_id: str, turn_id: str) -> Optional[TurnState]:
        path = self._turn_path(session_id, turn_id)
        if not path.exists():
            return None
        return self._load_path(path)

    def list_for_session(
        self,
        session_id: str,
        *,
        limit: int | None = None,
    ) -> List[TurnState]:
        turns_dir = self._turns_dir(session_id)
        if not turns_dir.exists():
            return []
        paths = list(turns_dir.glob("*.json"))
        if limit is not None and limit >= 0:
            # Parse only the newest files; a long-lived session has thousands.
            paths = newest_paths(paths, read_window(limit))
        rows: List[TurnState] = []
        for path in paths:
            record = self._load_path(path)
            if record is not None:
                rows.append(record)
        rows.sort(key=lambda item: (item.started_at, item.turn_id), reverse=True)
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def get_latest(self, session_id: str) -> Optional[TurnState]:
        rows = self.list_for_session(session_id, limit=1)
        return rows[0] if rows else None

    def list_active(self, session_id: str) -> List[TurnState]:
        return [
            row
            for row in self.list_for_session(session_id)
            if row.status == TurnStatus.ACTIVE
        ]

    def _turns_dir(self, session_id: str) -> Path:
        return self.root / _session_token(session_id) / "turns"

    def _turn_path(self, session_id: str, turn_id: str) -> Path:
        return self._turns_dir(session_id) / f"{_turn_token(turn_id)}.json"

    def _load_path(self, path: Path) -> Optional[TurnState]:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(raw, dict):
            return None
        status_token = str(raw.get("status", TurnStatus.ACTIVE.value) or "").strip()
        visibility_token = str(
            raw.get("visibility", VisibilityTier.BRAIN_VISIBLE.value) or ""
        ).strip()
        try:
            status = TurnStatus(status_token or TurnStatus.ACTIVE.value)
        except ValueError:
            return None
        try:
            visibility = VisibilityTier(
                visibility_token or VisibilityTier.BRAIN_VISIBLE.value
            )
        except ValueError:
            visibility = VisibilityTier.BRAIN_VISIBLE
        return TurnState(
            turn_id=str(raw.get("turn_id", "")).strip(),
            session_id=str(raw.get("session_id", "")).strip(),
            status=status,
            started_at=str(raw.get("started_at", "")).strip(),
            finished_at=(
                str(raw.get("finished_at", "")).strip() or None
                if raw.get("finished_at") is not None
                else None
            ),
            intent_frame=(
                dict(raw.get("intent_frame", {}))
                if isinstance(raw.get("intent_frame"), dict)
                else {}
            ),
            observation_refs=[
                str(item).strip()
                for item in list(raw.get("observation_refs") or [])
                if str(item).strip()
            ],
            proposal_ref=(
                str(raw.get("proposal_ref", "")).strip() or None
                if raw.get("proposal_ref") is not None
                else None
            ),
            execution_scope_ref=(
                str(raw.get("execution_scope_ref", "")).strip() or None
                if raw.get("execution_scope_ref") is not None
                else None
            ),
            visibility=visibility,
        )


__all__ = ["TurnStateStore"]
