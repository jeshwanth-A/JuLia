"""Durable storage for proposal_selection_v1 records."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import List, Optional

from system.contracts.proposal_selection_v1 import ProposalSelection, ProposalState
from system.kernel.paths import USER_SESSIONS_ROOT, ensure_canonical_roots
from system.storage.turn_state_store import _safe_fs_token, _session_token


def _proposal_token(proposal_id: str) -> str:
    return _safe_fs_token(proposal_id, default="proposal-unknown")


class ProposalStore:
    """Persist and retrieve authoritative tool and agent selections."""

    def __init__(self, root: Path | None = None) -> None:
        ensure_canonical_roots()
        self.root = Path(root) if root is not None else USER_SESSIONS_ROOT / "kernel"
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, record: ProposalSelection, *, session_id: str) -> ProposalSelection:
        path = self._proposal_path(session_id, record.proposal_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        tmp_path.write_text(
            json.dumps(record.to_dict(), indent=2, default=str),
            encoding="utf-8",
        )
        os.replace(tmp_path, path)
        return record

    def get(self, session_id: str, proposal_id: str) -> Optional[ProposalSelection]:
        path = self._proposal_path(session_id, proposal_id)
        if not path.exists():
            return None
        return self._load_path(path)

    def list_for_session(
        self,
        session_id: str,
        *,
        limit: int | None = None,
    ) -> List[ProposalSelection]:
        proposals_dir = self._proposals_dir(session_id)
        if not proposals_dir.exists():
            return []
        entries: List[tuple[float, Path]] = []
        for path in proposals_dir.glob("*.json"):
            try:
                entries.append((path.stat().st_mtime, path))
            except OSError:
                continue
        rows: List[ProposalSelection] = []
        for _mtime, path in sorted(entries, key=lambda item: item[0], reverse=True):
            record = self._load_path(path)
            if record is not None:
                rows.append(record)
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def list_for_turn(
        self,
        session_id: str,
        turn_id: str,
        *,
        limit: int | None = None,
    ) -> List[ProposalSelection]:
        rows = [
            row
            for row in self.list_for_session(session_id)
            if row.turn_id == str(turn_id or "").strip()
        ]
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def get_latest(self, session_id: str) -> Optional[ProposalSelection]:
        rows = self.list_for_session(session_id, limit=1)
        return rows[0] if rows else None

    def _proposals_dir(self, session_id: str) -> Path:
        return self.root / _session_token(session_id) / "proposals"

    def _proposal_path(self, session_id: str, proposal_id: str) -> Path:
        return self._proposals_dir(session_id) / f"{_proposal_token(proposal_id)}.json"

    def _load_path(self, path: Path) -> Optional[ProposalSelection]:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(raw, dict):
            return None
        state_token = str(raw.get("state", ProposalState.DISCOVER.value) or "").strip()
        try:
            state = ProposalState(state_token or ProposalState.DISCOVER.value)
        except ValueError:
            state = ProposalState.DISCOVER
        return ProposalSelection(
            proposal_id=str(raw.get("proposal_id", "")).strip(),
            turn_id=str(raw.get("turn_id", "")).strip(),
            state=state,
            proposed_tool_ids=[
                str(item).strip()
                for item in list(raw.get("proposed_tool_ids") or [])
                if str(item).strip()
            ],
            proposed_agent_ids=[
                str(item).strip()
                for item in list(raw.get("proposed_agent_ids") or [])
                if str(item).strip()
            ],
            approved_tool_ids=[
                str(item).strip()
                for item in list(raw.get("approved_tool_ids") or [])
                if str(item).strip()
            ],
            approved_agent_ids=[
                str(item).strip()
                for item in list(raw.get("approved_agent_ids") or [])
                if str(item).strip()
            ],
            locked_at=(
                str(raw.get("locked_at", "")).strip() or None
                if raw.get("locked_at") is not None
                else None
            ),
            approved_by=(
                str(raw.get("approved_by", "")).strip() or None
                if raw.get("approved_by") is not None
                else None
            ),
        )


__all__ = ["ProposalStore"]
