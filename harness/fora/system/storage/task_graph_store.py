"""Durable storage for task_graph_v1 records."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import List, Optional

from system.contracts.task_graph_v1 import (
    SchedulingPolicy,
    TaskGraph,
    TaskNode,
    TaskNodeStatus,
    TaskNodeType,
)
from system.kernel.paths import USER_SESSIONS_ROOT, ensure_canonical_roots
from system.storage.turn_state_store import _safe_fs_token, _session_token


def _graph_token(graph_id: str) -> str:
    return _safe_fs_token(graph_id, default="graph-unknown")


class TaskGraphStore:
    """Persist and retrieve authoritative task graphs."""

    def __init__(self, root: Path | None = None) -> None:
        ensure_canonical_roots()
        self.root = Path(root) if root is not None else USER_SESSIONS_ROOT / "kernel"
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, record: TaskGraph, *, session_id: str) -> TaskGraph:
        path = self._graph_path(session_id, record.graph_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(record.to_dict(), indent=2, default=str))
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

    def get(self, session_id: str, graph_id: str) -> Optional[TaskGraph]:
        path = self._graph_path(session_id, graph_id)
        if not path.exists():
            return None
        return self._load_path(path)

    def list_for_session(
        self,
        session_id: str,
        *,
        limit: int | None = None,
    ) -> List[TaskGraph]:
        graphs_dir = self._graphs_dir(session_id)
        if not graphs_dir.exists():
            return []
        entries = []
        for path in graphs_dir.glob("*.json"):
            try:
                entries.append((path.stat().st_mtime, path))
            except OSError:
                continue
        entries.sort(key=lambda entry: entry[0], reverse=True)
        rows: List[TaskGraph] = []
        for _, path in entries:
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
    ) -> List[TaskGraph]:
        rows = [
            row
            for row in self.list_for_session(session_id)
            if row.turn_id == str(turn_id or "").strip()
        ]
        if limit is not None and limit >= 0:
            rows = rows[:limit]
        return rows

    def get_latest(self, session_id: str) -> Optional[TaskGraph]:
        rows = self.list_for_session(session_id, limit=1)
        return rows[0] if rows else None

    def _graphs_dir(self, session_id: str) -> Path:
        return self.root / _session_token(session_id) / "task_graphs"

    def _graph_path(self, session_id: str, graph_id: str) -> Path:
        return self._graphs_dir(session_id) / f"{_graph_token(graph_id)}.json"

    def _load_path(self, path: Path) -> Optional[TaskGraph]:
        try:
            return self._load_path_data(path)
        except (OSError, TypeError, ValueError):
            return None

    def _load_path_data(self, path: Path) -> Optional[TaskGraph]:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None

        policy_token = str(
            raw.get("scheduling_policy", SchedulingPolicy.SERIAL.value) or ""
        ).strip()
        try:
            scheduling_policy = SchedulingPolicy(
                policy_token or SchedulingPolicy.SERIAL.value
            )
        except ValueError:
            scheduling_policy = SchedulingPolicy.SERIAL

        raw_nodes = raw.get("nodes") or []
        if not isinstance(raw_nodes, list):
            return None
        nodes: List[TaskNode] = []
        for raw_node in raw_nodes:
            if not isinstance(raw_node, dict):
                continue
            node_type_token = str(
                raw_node.get("node_type", TaskNodeType.TOOL_CALL.value) or ""
            ).strip()
            status_token = str(
                raw_node.get("status", TaskNodeStatus.PENDING.value) or ""
            ).strip()
            try:
                node_type = TaskNodeType(node_type_token or TaskNodeType.TOOL_CALL.value)
            except ValueError:
                node_type = TaskNodeType.TOOL_CALL
            try:
                status = TaskNodeStatus(status_token or TaskNodeStatus.PENDING.value)
            except ValueError:
                status = TaskNodeStatus.PENDING
            nodes.append(
                TaskNode(
                    node_id=str(raw_node.get("node_id", "")).strip(),
                    node_type=node_type,
                    status=status,
                    parent_node_id=(
                        str(raw_node.get("parent_node_id", "")).strip() or None
                        if raw_node.get("parent_node_id") is not None
                        else None
                    ),
                    depends_on=[
                        str(item).strip()
                        for item in list(raw_node.get("depends_on") or [])
                        if str(item).strip()
                    ],
                    scope_ref=(
                        str(raw_node.get("scope_ref", "")).strip() or None
                        if raw_node.get("scope_ref") is not None
                        else None
                    ),
                    observation_refs=[
                        str(item).strip()
                        for item in list(raw_node.get("observation_refs") or [])
                        if str(item).strip()
                    ],
                    metadata=(
                        dict(raw_node.get("metadata", {}))
                        if isinstance(raw_node.get("metadata"), dict)
                        else {}
                    ),
                )
            )

        return TaskGraph(
            graph_id=str(raw.get("graph_id", "")).strip(),
            turn_id=str(raw.get("turn_id", "")).strip(),
            nodes=nodes,
            root_node_id=(
                str(raw.get("root_node_id", "")).strip() or None
                if raw.get("root_node_id") is not None
                else None
            ),
            scheduling_policy=scheduling_policy,
        )


__all__ = ["TaskGraphStore"]
