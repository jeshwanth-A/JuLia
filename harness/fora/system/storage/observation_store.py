"""Durable storage for authoritative observation_record_v1 records."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import List, Optional

from system.contracts.observation_record_v1 import (
    Completeness,
    ObservationRecord,
)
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


def _observation_token(observation_id: str) -> str:
    return _safe_fs_token(observation_id, default="observation-unknown")


class ObservationStore:
    """Persist and retrieve authoritative tool-execution observations."""

    def __init__(self, root: Path | None = None) -> None:
        ensure_canonical_roots()
        self.root = Path(root) if root is not None else USER_SESSIONS_ROOT / "kernel"
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, record: ObservationRecord, *, session_id: str) -> ObservationRecord:
        path = self._observation_path(session_id, record.turn_id, record.observation_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(record.to_dict(), indent=2, default=str),
            encoding="utf-8",
        )
        return record

    def get(
        self,
        session_id: str,
        turn_id: str,
        observation_id: str,
    ) -> Optional[ObservationRecord]:
        path = self._observation_path(session_id, turn_id, observation_id)
        if not path.exists():
            return None
        return self._load_path(path)

    def list_for_turn(
        self,
        session_id: str,
        turn_id: str,
        *,
        limit: int | None = None,
    ) -> List[ObservationRecord]:
        observations_dir = self._observations_dir(session_id, turn_id)
        if not observations_dir.exists():
            return []
        rows: List[ObservationRecord] = []
        for path in observations_dir.glob("*.json"):
            record = self._load_path(path)
            if record is not None:
                rows.append(record)
        rows.sort(key=lambda item: (item.timestamp, item.observation_id))
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def list_for_session(
        self,
        session_id: str,
        *,
        limit: int | None = None,
    ) -> List[ObservationRecord]:
        session_root = self.root / _session_token(session_id) / "observations"
        if not session_root.exists():
            return []
        paths = list(session_root.glob("*/*.json"))
        if limit is not None and limit >= 0:
            # Each file holds a whole tool result; parse only the newest.
            paths = newest_paths(paths, read_window(limit))
        rows: List[ObservationRecord] = []
        for path in paths:
            record = self._load_path(path)
            if record is not None:
                rows.append(record)
        rows.sort(key=lambda item: (item.timestamp, item.observation_id), reverse=True)
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def find_by_observation_id(
        self,
        session_id: str,
        observation_id: str,
    ) -> Optional[ObservationRecord]:
        token = str(observation_id or "").strip()
        if not token:
            return None
        # The file name is derived from the id, so look it up directly before
        # falling back to a full scan (records written under another name).
        session_root = self.root / _session_token(session_id) / "observations"
        if session_root.exists():
            for path in session_root.glob(f"*/{_observation_token(token)}.json"):
                record = self._load_path(path)
                if record is not None and record.observation_id == token:
                    return record
        for record in self.list_for_session(session_id):
            if record.observation_id == token:
                return record
        return None

    def _observations_dir(self, session_id: str, turn_id: str) -> Path:
        return self.root / _session_token(session_id) / "observations" / _turn_token(
            turn_id
        )

    def _observation_path(
        self,
        session_id: str,
        turn_id: str,
        observation_id: str,
    ) -> Path:
        return self._observations_dir(session_id, turn_id) / (
            f"{_observation_token(observation_id)}.json"
        )

    def _load_path(self, path: Path) -> Optional[ObservationRecord]:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict):
            return None
        completeness_token = str(
            raw.get("completeness", Completeness.COMPLETE.value) or ""
        ).strip()
        visibility_token = str(
            raw.get("visibility", VisibilityTier.BRAIN_VISIBLE.value) or ""
        ).strip()
        try:
            completeness = Completeness(
                completeness_token or Completeness.COMPLETE.value
            )
        except ValueError:
            completeness = Completeness.COMPLETE
        try:
            visibility = VisibilityTier(
                visibility_token or VisibilityTier.BRAIN_VISIBLE.value
            )
        except ValueError:
            visibility = VisibilityTier.BRAIN_VISIBLE
        return ObservationRecord(
            observation_id=str(raw.get("observation_id", "")).strip(),
            turn_id=str(raw.get("turn_id", "")).strip(),
            tool_name=str(raw.get("tool_name", "")).strip(),
            timestamp=str(raw.get("timestamp", "")).strip(),
            input_summary=(
                dict(raw.get("input_summary", {}))
                if isinstance(raw.get("input_summary"), dict)
                else {}
            ),
            output_summary=(
                dict(raw.get("output_summary", {}))
                if isinstance(raw.get("output_summary"), dict)
                else {}
            ),
            raw_output=(
                dict(raw.get("raw_output", {}))
                if isinstance(raw.get("raw_output"), dict)
                else {}
            ),
            completeness=completeness,
            cursor=(
                str(raw.get("cursor", "")).strip() or None
                if raw.get("cursor") is not None
                else None
            ),
            visibility=visibility,
        )


__all__ = ["ObservationStore"]
