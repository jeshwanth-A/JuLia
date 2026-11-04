"""
Persistent runtime storage for the unified JuLia workflow.

This module stores:
- query/response turns
- vagueness capture items (clarifying questions + answers)
- vision assets and durable `vision_record_v1` sidecars
- session-scoped `item_record_v1` files
- durable `work_item_record_v1` files
- durable `action_log_v1` files
- durable `saved_view_v1` files

By default, context turns remain in `user/profiles/local/sessions/context.json`.
When `project_id` is provided, runtime records are isolated under
`user/profiles/local/projects/{project_id}/...`.
"""

from __future__ import annotations

# ruff: noqa: E402,F811 - compatibility facade patches extracted mixins at EOF.

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import mimetypes
import re
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional
import uuid

from system import (
    ActionLogRecord,
    FileRecord,
    ItemRecord,
    ProvenanceMetadata,
    RunRecord,
    SavedViewRecord,
    VisionRecord,
    WorkItemRecord,
)
from system.kernel.audit import summarize_for_audit
from system.kernel.paths import (
    LOCAL_PROFILE_ROOT,
    USER_ACTION_LOGS_ROOT,
    USER_ARTIFACTS_ROOT,
    USER_FILES_ROOT,
    USER_SESSIONS_ROOT,
    USER_STATE_ROOT,
    USER_VIEWS_ROOT,
    USER_VISIONS_ROOT,
    ensure_canonical_roots,
)
from system.kernel.scope_tokens import normalize_project_scope_token


def _utc_now() -> str:
    """Return an ISO timestamp in UTC."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _new_id(prefix: str) -> str:
    """Create a compact unique identifier."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


_SAFE_RECORD_ID_RE = re.compile(r"[A-Za-z0-9_\-]{1,128}")


def _normalize_tags(values: Any) -> List[str]:
    if values is None:
        return []
    if isinstance(values, str):
        candidates = values.split(",")
    elif isinstance(values, (list, tuple, set)):
        candidates = list(values)
    else:
        candidates = [values]
    deduped = {str(item).strip() for item in candidates if str(item).strip()}
    return sorted(deduped)


def _normalize_tokens(values: Any) -> List[str]:
    if values is None:
        return []
    if isinstance(values, str):
        candidates = [values]
    elif isinstance(values, (list, tuple, set)):
        candidates = list(values)
    else:
        candidates = [values]
    deduped = {str(item).strip() for item in candidates if str(item).strip()}
    return sorted(deduped)


def extract_project_id_from_storage_ref(value: Any) -> Optional[str]:
    storage_ref = str(value or "").replace("\\", "/").strip()
    if not storage_ref:
        return None
    parts = [part for part in storage_ref.split("/") if part]
    for index, token in enumerate(parts):
        if token != "projects" or index + 3 >= len(parts):
            continue
        project_id = str(parts[index + 1]).strip()
        if not project_id:
            continue
        if parts[index + 2] != "state":
            continue
        if parts[index + 3] not in {"artifacts", "work_items"}:
            continue
        return project_id
    return None


def _normalize_optional_token(value: Any) -> Optional[str]:
    if value in (None, ""):
        return None
    token = str(value).strip()
    return token or None


def _normalize_task_timeline(values: Any) -> List[Dict[str, Any]]:
    if not isinstance(values, (list, tuple)):
        return []
    rows: List[Dict[str, Any]] = []
    for raw in values:
        if not isinstance(raw, dict):
            continue
        entry: Dict[str, Any] = {}
        for key in (
            "event_id",
            "event_type",
            "status",
            "title",
            "detail",
            "heading",
            "model_token",
            "task_graph_id",
            "parent_work_item_id",
            "child_work_item_id",
            "agent_id",
            "timestamp",
        ):
            token = str(raw.get(key, "") or "").strip()
            if token:
                entry[key] = token
        metadata = raw.get("metadata")
        if isinstance(metadata, dict) and metadata:
            entry["metadata"] = deepcopy(metadata)
        if entry:
            rows.append(entry)
    return rows


def _normalize_task_payload(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    has_task_signal = bool(
        value.get("is_task")
        or value.get("task_heading")
        or value.get("task_graph_id")
        or value.get("selected_model_token")
        or value.get("parent_work_item_id")
        or value.get("delegation_timeline")
    )
    if not has_task_signal:
        return {}
    task_status = str(value.get("task_status", "") or "").strip().lower()
    if task_status not in {
        "pending",
        "waiting",
        "in_progress",
        "running",
        "completed",
        "failed",
    }:
        task_status = "in_progress" if bool(value.get("is_task")) else ""
    normalized = {
        "is_task": bool(value.get("is_task", True)),
        "task_status": task_status,
        "task_heading": str(value.get("task_heading", "") or "").strip(),
        "selected_model_token": str(
            value.get("selected_model_token", "") or ""
        ).strip(),
        "task_graph_id": _normalize_optional_token(value.get("task_graph_id")),
        "parent_work_item_id": _normalize_optional_token(
            value.get("parent_work_item_id")
        ),
        "delegation_timeline": _normalize_task_timeline(
            value.get("delegation_timeline")
        ),
    }
    return normalized


def _normalize_audit_actor(actor: str | None) -> str:
    token = str(actor or "user").strip().lower()
    if token in {"agent", "system"}:
        return token
    return "user"


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


@dataclass
class VisionAsset:
    """A media/context asset used as vision input for queries."""

    id: str
    kind: str
    title: str
    source: str
    location: str
    preview: str = ""
    description: str = ""
    notes: str = ""
    role: str = "reference"
    thumbnail_ref: str = ""
    tags: List[str] = field(default_factory=list)
    favorite: bool = False
    archived: bool = False
    query_id: Optional[str] = None
    parent_vision_id: Optional[str] = None
    source_file_id: Optional[str] = None
    source_tool_name: str = ""
    project_id: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="context_store")
    )

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["provenance"] = self.provenance.to_dict()
        return payload


@dataclass
class VaguenessItem:
    """A clarifying question and optional user answer."""

    id: str
    query_id: str
    question: str
    answer: str = ""
    resolved: bool = False
    linked_vision_ids: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)
    resolved_at: str = ""


@dataclass
class QueryTurn:
    """A single user query + agent response turn."""

    id: str
    query: str
    response: str
    vision_ids: List[str] = field(default_factory=list)
    vagueness_ids: List[str] = field(default_factory=list)
    test_proposals: List[dict] = field(default_factory=list)
    custom_tests: List[dict] = field(default_factory=list)
    agent_steps: List[dict] = field(default_factory=list)
    attachment_paths: List[str] = field(default_factory=list)
    context_preview: str = ""
    created_at: str = field(default_factory=_utc_now)


class ContextStore:
    """Handles persistence and indexing for turns, visions, and vagueness."""

    TEXT_PREVIEW_SUFFIXES = {
        ".txt",
        ".md",
        ".json",
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".html",
        ".css",
        ".csv",
        ".obj",
        ".stl",
        ".step",
        ".stp",
        ".log",
    }

    IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".ppm"}

    def __init__(self, root: Optional[Path] = None, project_id: Optional[str] = None):
        self.project_id = normalize_project_scope_token(project_id)
        if root is not None:
            self.root = Path(root)
        else:
            ensure_canonical_roots()
            self.root = LOCAL_PROFILE_ROOT
        self._configure_paths(use_canonical_roots=root is None)

        self.turns: List[QueryTurn] = []
        self.files: List[FileRecord] = []
        self.visions: List[VisionAsset] = []
        self.vagueness: List[VaguenessItem] = []
        self.items: List[ItemRecord] = []
        self.work_items: List[WorkItemRecord] = []
        self.action_logs: List[ActionLogRecord] = []
        self._action_logs_loaded = False
        self.saved_views: List[SavedViewRecord] = []
        self.job_checkpoints: List[Dict[str, Any]] = []
        self.runs: List[RunRecord] = []

        self._ensure_paths()
        self._load()

    def _configure_paths(self, *, use_canonical_roots: bool) -> None:
        self.project_root = (
            self.root / "projects" / self.project_id
            if self.project_id is not None
            else self.root
        )
        self.storage_root = (
            self.project_root if self.project_id is not None else self.root
        )

        if self.project_id is not None:
            self.files_dir = self.project_root / "files"
            self.file_records_dir = self.files_dir / "_records"
            self.media_dir = self.project_root / "visions"
            self.items_dir = self.project_root / "sessions" / "items"
            self.index_file = self.project_root / "sessions" / "context.json"
            self.work_items_dir = self.project_root / "state" / "artifacts"
            self.saved_views_dir = self.project_root / "state" / "views"
            self.action_logs_dir = self.project_root / "logs" / "actions"
            self.checkpoints_dir = self.project_root / "state" / "checkpoints"
            self.runs_dir = self.project_root / "state" / "runs"
            return

        if use_canonical_roots:
            self.files_dir = USER_FILES_ROOT
            self.file_records_dir = self.files_dir / "_records"
            self.media_dir = USER_VISIONS_ROOT
            self.items_dir = USER_SESSIONS_ROOT / "items"
            self.index_file = USER_SESSIONS_ROOT / "context.json"
            self.work_items_dir = USER_ARTIFACTS_ROOT
            self.saved_views_dir = USER_VIEWS_ROOT
            self.action_logs_dir = USER_ACTION_LOGS_ROOT
            self.checkpoints_dir = USER_STATE_ROOT / "checkpoints"
            self.runs_dir = USER_ARTIFACTS_ROOT.parent / "runs"
            return

        self.files_dir = self.root / "files"
        self.file_records_dir = self.files_dir / "_records"
        self.media_dir = self.root / "visions"
        self.items_dir = self.root / "items"
        self.index_file = self.root / "context.json"
        self.work_items_dir = self.root / "artifacts"
        self.saved_views_dir = self.root / "views"
        self.action_logs_dir = self.root / "logs" / "actions"
        self.checkpoints_dir = self.root / "checkpoints"
        self.runs_dir = self.root / "runs"

    def _ensure_paths(self):
        self.root.mkdir(parents=True, exist_ok=True)
        self.project_root.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.file_records_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.items_dir.mkdir(parents=True, exist_ok=True)
        self.index_file.parent.mkdir(parents=True, exist_ok=True)
        self.work_items_dir.mkdir(parents=True, exist_ok=True)
        self.saved_views_dir.mkdir(parents=True, exist_ok=True)
        self.action_logs_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoints_dir.mkdir(parents=True, exist_ok=True)
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    def _load(self):
        if not self.index_file.exists():
            self._save()
            payload = {}
        else:
            try:
                payload = json.loads(self.index_file.read_text(encoding="utf-8"))
            except Exception:
                payload = {}

        self.turns = []
        self.files = self._load_file_records()
        self.visions = []
        self.vagueness = []
        self.items = self._load_items()
        self.work_items = self._load_work_items()
        self.action_logs = []
        self._action_logs_loaded = False
        self.saved_views = self._load_saved_views()
        self.job_checkpoints = self._load_job_checkpoints()
        self.runs = self._load_runs()

        for raw in payload.get("turns", []):
            try:
                self.turns.append(QueryTurn(**raw))
            except TypeError:
                continue

        for raw in payload.get("visions", []):
            try:
                if isinstance(raw, dict) and "favorite" not in raw:
                    tags = raw.get("tags", [])
                    raw = {
                        **raw,
                        "favorite": isinstance(tags, list) and "favorite" in tags,
                    }
                if isinstance(raw, dict):
                    provenance = raw.get("provenance")
                    if isinstance(provenance, dict):
                        raw = {
                            **raw,
                            "provenance": self._parse_provenance(provenance),
                        }
                    else:
                        raw = {
                            **raw,
                            "provenance": self._default_provenance_for_vision(raw),
                        }
                    if "updated_at" not in raw:
                        raw = {
                            **raw,
                            "updated_at": str(raw.get("created_at", "") or _utc_now()),
                        }
                    if "project_id" not in raw and self.project_id is not None:
                        raw = {
                            **raw,
                            "project_id": self.project_id,
                        }
                self.visions.append(VisionAsset(**raw))
            except TypeError:
                continue

        for raw in payload.get("vagueness", []):
            try:
                self.vagueness.append(VaguenessItem(**raw))
            except TypeError:
                continue

        self._sync_vision_records()

    def _save(self):
        payload = {
            "version": 6,
            "updated_at": _utc_now(),
            "turns": [asdict(turn) for turn in self.turns],
            "visions": [asset.to_dict() for asset in self.visions],
            "vagueness": [asdict(item) for item in self.vagueness],
        }
        self.index_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _parse_provenance(self, payload: dict) -> ProvenanceMetadata:
        return ProvenanceMetadata(
            created_by=str(
                payload.get("created_by", "context_store") or "context_store"
            ),
            parent_id=(
                str(payload.get("parent_id")).strip()
                if payload.get("parent_id") not in (None, "")
                else None
            ),
            source=str(payload.get("source", "local") or "local"),
            version=str(payload.get("version", "1.0.0") or "1.0.0"),
        )

    def _created_by_for_source(
        self,
        source: str,
        *,
        default: str = "context_store",
        tool_name: str = "",
    ) -> str:
        source_token = str(source or "local").strip().lower() or "local"
        if source_token == "upload":
            return "user.upload"
        if source_token in {"fetch", "reference"} or source_token.startswith("http"):
            return "web.fetch"
        if source_token in {"generate", "generated"}:
            return "tools.vision"
        if source_token in {"write_file", "export", "export_model"} or tool_name:
            return "tools.runtime"
        return default

    def _default_provenance_for_vision(self, payload: dict) -> ProvenanceMetadata:
        parent_id = payload.get("parent_vision_id")
        return ProvenanceMetadata(
            created_by=self._created_by_for_source(
                str(payload.get("source", "local") or "local")
            ),
            parent_id=str(parent_id).strip() if parent_id else None,
            source=str(payload.get("source", "local") or "local"),
            version="1.0.0",
        )

    def _default_provenance_for_file(self, payload: dict) -> ProvenanceMetadata:
        return ProvenanceMetadata(
            created_by=self._created_by_for_source(
                str(payload.get("source", "local") or "local"),
                default="system.storage",
                tool_name=str(payload.get("source_tool_name", "") or ""),
            ),
            source=str(payload.get("source", "local") or "local"),
            version="1.0.0",
        )

    def _parse_optional_text(self, value: object) -> Optional[str]:
        return _normalize_optional_token(value)

    def _effective_project_id(self, project_id: Optional[str] = None) -> Optional[str]:
        token = _normalize_optional_token(project_id)
        if token is not None:
            return token
        return self.project_id

    def _matches_project_id(
        self,
        record_project_id: Optional[str],
        project_id: Optional[str] = None,
    ) -> bool:
        expected = self._effective_project_id(project_id)
        if expected is None:
            return True
        actual = _normalize_optional_token(record_project_id)
        if actual is None:
            return self.project_id == expected
        return actual == expected

    def _record_storage_ref(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def _record_path(self, directory: Path, record_id: str) -> Path:
        return directory / f"{record_id}.json"

    def _file_record_path(self, file_id: str) -> Path:
        return self.file_records_dir / f"{file_id}.record.json"

    def _vision_record_path(self, vision_id: str) -> Path:
        return self.media_dir / f"{vision_id}.record.json"

    def _item_record_path(self, item_id: str) -> Path:
        return self.items_dir / f"{item_id}.json"

    def _checkpoint_record_path(self, checkpoint_id: str) -> Path:
        return self._record_path(self.checkpoints_dir, checkpoint_id)

    def _resolve_store_path(self, raw_path: Path) -> Path:
        path = Path(raw_path).expanduser()
        if path.is_absolute():
            return path.resolve()
        return (self.storage_root / path).resolve()

    def _write_record(self, path: Path, payload: Dict[str, object]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load_json_records(self, directory: Path) -> List[dict]:
        rows: List[dict] = []
        if not directory.exists():
            return rows
        for file_path in sorted(directory.glob("*.json")):
            try:
                payload = json.loads(file_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
        return rows

    def _load_file_records(self) -> List[FileRecord]:
        rows: List[FileRecord] = []
        for raw in self._load_json_records(self.file_records_dir):
            try:
                provenance = raw.get("provenance")
                file_id = str(raw.get("file_id", "")).strip()
                location = str(raw.get("location", "") or "").strip()
                if not file_id or not location:
                    continue
                rows.append(
                    FileRecord(
                        file_id=file_id,
                        title=str(raw.get("title", "") or "").strip() or file_id,
                        location=location,
                        source=str(raw.get("source", "local") or "local"),
                        role=str(raw.get("role", "file") or "file"),
                        description=str(raw.get("description", "") or ""),
                        notes=str(raw.get("notes", "") or ""),
                        preview=str(raw.get("preview", "") or ""),
                        tags=list(raw.get("tags", []) or []),
                        favorite=bool(raw.get("favorite", False)),
                        archived=bool(raw.get("archived", False)),
                        media_type=str(raw.get("media_type", "") or ""),
                        size_bytes=int(raw.get("size_bytes", 0) or 0),
                        query_id=self._parse_optional_text(raw.get("query_id")),
                        related_vision_ids=list(
                            raw.get("related_vision_ids", []) or []
                        ),
                        source_tool_name=str(raw.get("source_tool_name", "") or ""),
                        project_id=self._parse_optional_text(raw.get("project_id"))
                        or self.project_id,
                        storage_mode=str(
                            raw.get("storage_mode", "managed") or "managed"
                        ),
                        storage_ref=(
                            str(raw.get("storage_ref", "") or "")
                            or self._record_storage_ref(self._file_record_path(file_id))
                        ),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        updated_at=(
                            str(raw.get("updated_at", "") or "")
                            or str(raw.get("created_at", "") or _utc_now())
                        ),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else self._default_provenance_for_file(raw)
                        ),
                    )
                )
            except (TypeError, ValueError):
                continue
        return rows

    def _load_work_items(self) -> List[WorkItemRecord]:
        rows: List[WorkItemRecord] = []
        for raw in self._load_json_records(self.work_items_dir):
            try:
                provenance = raw.get("provenance")
                storage_ref = str(raw.get("storage_ref", "") or "")
                rows.append(
                    WorkItemRecord(
                        work_item_id=str(raw.get("work_item_id", "")).strip(),
                        kind=str(raw.get("kind", "response") or "response"),
                        title=str(raw.get("title", "") or "").strip(),
                        status=str(raw.get("status", "completed") or "completed"),
                        query_text=str(raw.get("query_text", "") or ""),
                        content=str(raw.get("content", "") or ""),
                        tags=list(raw.get("tags", []) or []),
                        clarifying_questions=list(
                            raw.get("clarifying_questions", []) or []
                        ),
                        test_proposals=list(raw.get("test_proposals", []) or []),
                        custom_tests=list(raw.get("custom_tests", []) or []),
                        steps=list(raw.get("steps", []) or []),
                        related_vision_ids=list(
                            raw.get("related_vision_ids", []) or []
                        ),
                        related_file_ids=list(raw.get("related_file_ids", []) or []),
                        related_tool_ids=list(raw.get("related_tool_ids", []) or []),
                        related_action_ids=list(
                            raw.get("related_action_ids", []) or []
                        ),
                        task=_normalize_task_payload(raw.get("task")),
                        response_interaction=(
                            dict(raw.get("response_interaction") or {})
                            if isinstance(raw.get("response_interaction"), dict)
                            else {}
                        ),
                        project_id=(
                            self._parse_optional_text(raw.get("project_id"))
                            or self.project_id
                            or extract_project_id_from_storage_ref(storage_ref)
                        ),
                        storage_ref=storage_ref,
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        updated_at=str(raw.get("updated_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="agent.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _load_items(self) -> List[ItemRecord]:
        rows: List[ItemRecord] = []
        for raw in self._load_json_records(self.items_dir):
            try:
                provenance = raw.get("provenance")
                item_id = str(raw.get("item_id", "") or "").strip()
                kind = str(raw.get("kind", "response") or "response").strip()
                if not item_id or not kind:
                    continue
                rows.append(
                    ItemRecord(
                        item_id=item_id,
                        kind=kind,
                        content=str(raw.get("content", "") or ""),
                        title=str(raw.get("title", "") or ""),
                        media_type=str(raw.get("media_type", "") or ""),
                        data_ref=str(raw.get("data_ref", "") or ""),
                        tags=list(raw.get("tags", []) or []),
                        related_vision_ids=list(
                            raw.get("related_vision_ids", []) or []
                        ),
                        related_tool_ids=list(raw.get("related_tool_ids", []) or []),
                        session_id=str(raw.get("session_id", "") or ""),
                        promoted_to_vision_id=self._parse_optional_text(
                            raw.get("promoted_to_vision_id")
                        ),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="agent.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _load_action_logs(self) -> List[ActionLogRecord]:
        rows: List[ActionLogRecord] = []
        for raw in self._load_json_records(self.action_logs_dir):
            try:
                provenance = raw.get("provenance")
                rows.append(
                    ActionLogRecord(
                        action_id=str(raw.get("action_id", "")).strip(),
                        action_type=str(
                            raw.get("action_type", "tool_execution") or "tool_execution"
                        ),
                        status=str(raw.get("status", "succeeded") or "succeeded"),
                        tool_name=str(raw.get("tool_name", "") or "").strip(),
                        input_summary=dict(raw.get("input_summary", {}) or {}),
                        input_payload=deepcopy(
                            dict(raw.get("input_payload", {}) or {})
                        ),
                        output=dict(raw.get("output", {}) or {}),
                        error=str(raw.get("error", "") or ""),
                        cost=dict(raw.get("cost", {}) or {}),
                        confirmation=dict(raw.get("confirmation", {}) or {}),
                        job_id=str(raw.get("job_id", "") or "").strip(),
                        checkpoint_id=str(raw.get("checkpoint_id", "") or "").strip(),
                        budget_snapshot=deepcopy(
                            dict(raw.get("budget_snapshot", {}) or {})
                        ),
                        risk=deepcopy(dict(raw.get("risk", {}) or {})),
                        approval_request=deepcopy(
                            dict(raw.get("approval_request", {}) or {})
                        ),
                        related_action_id=str(
                            raw.get("related_action_id", "") or ""
                        ).strip(),
                        storage_ref=str(raw.get("storage_ref", "") or ""),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        completed_at=str(raw.get("completed_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="tools.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _ensure_action_logs_loaded(self) -> None:
        if self._action_logs_loaded:
            return
        self.action_logs = self._load_action_logs()
        self._action_logs_loaded = True

    def _load_job_checkpoints(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for raw in self._load_json_records(self.checkpoints_dir):
            if not isinstance(raw, dict):
                continue
            checkpoint_id = str(raw.get("checkpoint_id", "") or "").strip()
            job_id = str(raw.get("job_id", "") or "").strip()
            if not checkpoint_id or not job_id:
                continue
            rows.append(
                {
                    "checkpoint_id": checkpoint_id,
                    "job_id": job_id,
                    "status": str(raw.get("status", "paused") or "paused"),
                    "state": deepcopy(dict(raw.get("state", {}) or {})),
                    "view_state": deepcopy(dict(raw.get("view_state", {}) or {})),
                    "metadata": deepcopy(dict(raw.get("metadata", {}) or {})),
                    "created_at": str(raw.get("created_at", "") or _utc_now()),
                    "storage_ref": str(raw.get("storage_ref", "") or ""),
                }
            )
        rows.sort(key=lambda item: str(item.get("created_at", "")))
        return rows

    def _load_saved_views(self) -> List[SavedViewRecord]:
        rows: List[SavedViewRecord] = []
        for raw in self._load_json_records(self.saved_views_dir):
            try:
                provenance = raw.get("provenance")
                state_payload = raw.get("state", {})
                if not isinstance(state_payload, dict):
                    state_payload = {}
                rows.append(
                    SavedViewRecord(
                        view_id=str(raw.get("view_id", "")).strip(),
                        name=str(raw.get("name", "") or "").strip(),
                        description=str(raw.get("description", "") or ""),
                        view_type=str(
                            raw.get(
                                "view_type",
                                state_payload.get("view_type", "PERSPECTIVE"),
                            )
                            or "PERSPECTIVE"
                        ),
                        state=deepcopy(dict(state_payload or {})),
                        settings_snapshot=deepcopy(
                            dict(raw.get("settings_snapshot", {}) or {})
                        ),
                        persistence_scope=deepcopy(
                            dict(raw.get("persistence_scope", {}) or {})
                        ),
                        is_placeholder=bool(raw.get("is_placeholder", False)),
                        storage_ref=str(raw.get("storage_ref", "") or ""),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        updated_at=str(raw.get("updated_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="views.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _load_runs(self) -> List[RunRecord]:
        rows: List[RunRecord] = []
        for raw in self._load_json_records(self.runs_dir):
            try:
                run_id = str(raw.get("run_id", "") or "").strip()
                name = str(raw.get("name", "") or "").strip()
                if not run_id or not name:
                    continue
                rows.append(
                    RunRecord(
                        run_id=run_id,
                        name=name,
                        command=str(raw.get("command", "") or ""),
                        # Runs are terminal commands. Normalize legacy web/gui
                        # records while loading them.
                        launch_type="terminal",
                        setup=str(raw.get("setup", "") or ""),
                        on_setup=str(raw.get("on_setup", "") or "auto") or "auto",
                        created_at=str(raw.get("created_at", "") or ""),
                        updated_at=str(raw.get("updated_at", "") or ""),
                    )
                )
            except Exception:
                continue
        return rows

    def _build_vision_record(self, asset: VisionAsset) -> VisionRecord:
        record_path = self._vision_record_path(asset.id)
        return VisionRecord(
            vision_id=asset.id,
            kind=asset.kind,
            title=asset.title,
            source=asset.source,
            location=asset.location,
            preview=asset.preview,
            description=asset.description,
            notes=asset.notes,
            role=asset.role,
            thumbnail_ref=asset.thumbnail_ref,
            tags=list(asset.tags),
            favorite=bool(getattr(asset, "favorite", False)),
            archived=bool(getattr(asset, "archived", False)),
            query_id=asset.query_id,
            parent_vision_id=asset.parent_vision_id,
            source_file_id=asset.source_file_id,
            source_tool_name=asset.source_tool_name,
            project_id=asset.project_id,
            storage_ref=self._record_storage_ref(record_path),
            created_at=asset.created_at,
            updated_at=asset.updated_at,
            provenance=asset.provenance,
        )

    def _write_file_record(self, record: FileRecord) -> FileRecord:
        record.storage_ref = self._record_storage_ref(
            self._file_record_path(record.file_id)
        )
        self.files = [item for item in self.files if item.file_id != record.file_id]
        self.files.append(record)
        self._write_record(self._file_record_path(record.file_id), record.to_dict())
        return record

    def _write_vision_record(self, asset: VisionAsset) -> VisionRecord:
        record = self._build_vision_record(asset)
        self._write_record(self._vision_record_path(asset.id), record.to_dict())
        return record

    def _write_item_record(self, record: ItemRecord) -> ItemRecord:
        self.items = [item for item in self.items if item.item_id != record.item_id]
        self.items.append(record)
        self._write_record(self._item_record_path(record.item_id), record.to_dict())
        return record

    def _run_record_path(self, run_id: str) -> Path:
        return self.runs_dir / f"{run_id}.json"

    def _write_run_record(self, record: RunRecord) -> RunRecord:
        self.runs = [r for r in self.runs if r.run_id != record.run_id]
        self.runs.append(record)
        self._write_record(self._run_record_path(record.run_id), record.to_dict())
        return record

    def _audit_runtime_crud(
        self,
        *,
        resource: str,
        operation: str,
        resource_id: str,
        before: Any = None,
        after: Any = None,
        actor: str = "user",
        actor_id: Optional[str] = None,
    ) -> None:
        actor_token = _normalize_audit_actor(actor)
        audit_actor_id = _normalize_optional_token(actor_id)
        self.create_action_log(
            action_type="runtime_crud",
            status="succeeded",
            tool_name=f"{resource}.{operation}",
            input_summary={
                "resource": resource,
                "operation": operation,
                "resource_id": str(resource_id or "").strip(),
                "actor": actor_token,
                "actor_id": audit_actor_id,
                "project_id": self.project_id,
            },
            input_payload={
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            output={
                "resource": resource,
                "operation": operation,
                "resource_id": str(resource_id or "").strip(),
                "actor": actor_token,
                "actor_id": audit_actor_id,
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            provenance=ProvenanceMetadata(
                created_by="system.storage",
                parent_id=audit_actor_id,
                source=actor_token,
            ),
        )

    def _sync_vision_records(self) -> None:
        for asset in self.visions:
            self._write_vision_record(asset)

    def _infer_file_role(self, file_path: Path) -> str:
        suffix = file_path.suffix.lower()
        if suffix in {".stl", ".obj", ".step", ".stp"}:
            return "export"
        if suffix in {".py", ".js", ".ts", ".tsx", ".html", ".css"}:
            return "code"
        if suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}:
            return "config"
        if suffix in {".md", ".txt", ".csv"}:
            return "document"
        if suffix == ".pdf":
            return "report"
        if suffix in self.IMAGE_SUFFIXES:
            return "image"
        return "file"

    def _storage_mode_for_path(self, file_path: Path) -> str:
        return "managed" if _is_relative_to(file_path, self.files_dir) else "external"

    def _allocate_managed_file_path(
        self,
        source_path: Path,
        *,
        preferred_name: str = "",
    ) -> Path:
        file_name = Path(
            preferred_name or source_path.name or f"{_new_id('file')}.bin"
        ).name
        candidate = self.files_dir / file_name
        if not candidate.exists():
            return candidate
        return (
            self.files_dir
            / f"{candidate.stem}_{uuid.uuid4().hex[:8]}{candidate.suffix}"
        )

    def _link_file_to_vision(self, file_id: str, vision_id: str) -> None:
        record = self.get_file_record(file_id)
        if record is None:
            return
        if vision_id in record.related_vision_ids:
            return
        record.related_vision_ids = sorted({*record.related_vision_ids, vision_id})
        record.updated_at = _utc_now()
        self._write_file_record(record)

    def _unlink_file_from_vision(self, file_id: str, vision_id: str) -> None:
        record = self.get_file_record(file_id)
        if record is None or vision_id not in record.related_vision_ids:
            return
        record.related_vision_ids = [
            related for related in record.related_vision_ids if related != vision_id
        ]
        record.updated_at = _utc_now()
        self._write_file_record(record)

    def reset(self):
        """Clear all stored context and remove saved media files."""
        for file_path in self.files_dir.rglob("*"):
            if file_path.is_file():
                file_path.unlink(missing_ok=True)
        for file_path in self.media_dir.glob("*"):
            if file_path.is_file():
                file_path.unlink(missing_ok=True)

        for directory in (
            self.work_items_dir,
            self.items_dir,
            self.saved_views_dir,
            self.action_logs_dir,
            self.checkpoints_dir,
        ):
            for file_path in directory.rglob("*"):
                if file_path.is_file():
                    file_path.unlink(missing_ok=True)

        self.turns.clear()
        self.files.clear()
        self.visions.clear()
        self.vagueness.clear()
        self.items.clear()
        self.work_items.clear()
        self.action_logs.clear()
        self._action_logs_loaded = True
        self.saved_views.clear()
        self.job_checkpoints.clear()
        self._save()

    def get_turns(self, limit: Optional[int] = None) -> List[QueryTurn]:
        turns = list(self.turns)
        if limit is not None and limit >= 0:
            turns = turns[-limit:]
        return turns

    def get_turn(self, turn_id: str) -> Optional[QueryTurn]:
        return next((turn for turn in self.turns if turn.id == turn_id), None)

    def get_files(self) -> List[FileRecord]:
        return list(self.files)

    def get_file_record(self, file_id: str) -> Optional[FileRecord]:
        return next(
            (record for record in self.files if record.file_id == file_id), None
        )

    def get_file_record_by_location(self, location: str) -> Optional[FileRecord]:
        token = str(location or "").strip()
        if not token:
            return None
        return next((record for record in self.files if record.location == token), None)

    def list_file_records(
        self,
        *,
        limit: Optional[int] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
    ) -> List[FileRecord]:
        items = list(self.files)
        if role is not None and str(role).strip():
            expected = str(role).strip().lower()
            items = [
                item for item in items if str(item.role).strip().lower() == expected
            ]
        if favorite is not None:
            items = [item for item in items if bool(item.favorite) == bool(favorite)]
        items.sort(key=lambda item: item.updated_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_visions(self, project_id: Optional[str] = None) -> List[VisionAsset]:
        return [
            asset
            for asset in self.visions
            if self._matches_project_id(asset.project_id, project_id)
        ]

    def get_vision(
        self,
        vision_id: str,
        *,
        project_id: Optional[str] = None,
    ) -> Optional[VisionAsset]:
        return next(
            (
                asset
                for asset in self.visions
                if asset.id == vision_id
                and self._matches_project_id(asset.project_id, project_id)
            ),
            None,
        )

    def list_vision_records(
        self,
        *,
        limit: Optional[int] = None,
        kind: Optional[str] = None,
        favorite: Optional[bool] = None,
        project_id: Optional[str] = None,
    ) -> List[VisionRecord]:
        items = [
            asset
            for asset in self.visions
            if self._matches_project_id(asset.project_id, project_id)
        ]
        if kind is not None and str(kind).strip():
            expected = str(kind).strip().lower()
            items = [
                asset for asset in items if str(asset.kind).strip().lower() == expected
            ]
        if favorite is not None:
            items = [
                asset
                for asset in items
                if bool(getattr(asset, "favorite", False)) == bool(favorite)
            ]
        records = [self._build_vision_record(asset) for asset in items]
        records.sort(key=lambda item: item.updated_at, reverse=True)
        if limit is not None and limit >= 0:
            records = records[:limit]
        return records

    def get_vision_record(
        self,
        vision_id: str,
        *,
        project_id: Optional[str] = None,
    ) -> Optional[VisionRecord]:
        asset = self.get_vision(vision_id, project_id=project_id)
        if asset is None:
            return None
        return self._build_vision_record(asset)

    def list_items(
        self,
        *,
        limit: Optional[int] = None,
        kind: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[ItemRecord]:
        items = list(self.items)
        if kind is not None and str(kind).strip():
            expected_kind = str(kind).strip().lower()
            items = [
                item for item in items if item.kind.strip().lower() == expected_kind
            ]
        if session_id is not None and str(session_id).strip():
            expected_session_id = str(session_id).strip()
            items = [
                item for item in items if item.session_id.strip() == expected_session_id
            ]
        items.sort(key=lambda item: item.created_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_item(self, item_id: str) -> Optional[ItemRecord]:
        return next((item for item in self.items if item.item_id == item_id), None)

    def create_item(
        self,
        *,
        kind: str = "response",
        content: str,
        title: str = "",
        media_type: str = "",
        data_ref: str = "",
        tags: Optional[List[str]] = None,
        related_vision_ids: Optional[List[str]] = None,
        related_tool_ids: Optional[List[str]] = None,
        session_id: str = "",
        provenance: Optional[ProvenanceMetadata] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> ItemRecord:
        record = ItemRecord(
            item_id=_new_id("item"),
            kind=str(kind or "response").strip() or "response",
            content=str(content or ""),
            title=str(title or "").strip(),
            media_type=str(media_type or "").strip(),
            data_ref=str(data_ref or "").strip(),
            tags=_normalize_tags(tags),
            related_vision_ids=_normalize_tokens(related_vision_ids),
            related_tool_ids=_normalize_tokens(related_tool_ids),
            session_id=str(session_id or "").strip(),
            provenance=provenance
            or ProvenanceMetadata(created_by="agent.runtime", source="local"),
        )
        written = self._write_item_record(record)
        self._audit_runtime_crud(
            resource="items",
            operation="create",
            resource_id=written.item_id,
            before=None,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_item(
        self,
        item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
        **updates: Any,
    ) -> Optional[ItemRecord]:
        record = self.get_item(item_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        for field_name, value in updates.items():
            if field_name == "provenance":
                if isinstance(value, ProvenanceMetadata):
                    record.provenance = value
                elif isinstance(value, dict):
                    record.provenance = self._parse_provenance(value)
                continue
            if field_name == "kind" and value is not None:
                token = str(value).strip()
                if token:
                    record.kind = token
                continue
            if field_name == "content" and value is not None:
                record.content = str(value)
                continue
            if field_name in {"title", "media_type", "data_ref", "session_id"}:
                if value is not None:
                    setattr(record, field_name, str(value).strip())
                continue
            if field_name == "tags" and value is not None:
                record.tags = _normalize_tags(value)
                continue
            if (
                field_name in {"related_vision_ids", "related_tool_ids"}
                and value is not None
            ):
                setattr(record, field_name, _normalize_tokens(value))
                continue
            if field_name == "promoted_to_vision_id":
                record.promoted_to_vision_id = self._parse_optional_text(value)
        written = self._write_item_record(record)
        self._audit_runtime_crud(
            resource="items",
            operation="update",
            resource_id=written.item_id,
            before=before_payload,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def delete_item(
        self,
        item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_item(item_id)
        if record is None:
            return False
        before_payload = record.to_dict()
        self.items = [item for item in self.items if item.item_id != item_id]
        self._item_record_path(item_id).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="items",
            operation="delete",
            resource_id=item_id,
            before=before_payload,
            after={"item_id": item_id, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def list_runs(self, *, limit: Optional[int] = None) -> List[RunRecord]:
        runs = sorted(self.runs, key=lambda r: r.updated_at, reverse=True)
        if limit is not None and limit > 0:
            runs = runs[:limit]
        return runs

    def get_run(self, run_id: str) -> Optional[RunRecord]:
        return next((r for r in self.runs if r.run_id == run_id), None)

    def create_run(
        self,
        *,
        name: str,
        command: str,
        launch_type: str = "terminal",
        setup: str = "",
        on_setup: str = "auto",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> RunRecord:
        record = RunRecord(
            run_id=_new_id("run"),
            name=str(name or "").strip(),
            command=str(command or ""),
            # Keep the argument for storage/API compatibility, but all runs
            # execute as terminal commands.
            launch_type="terminal",
            setup=str(setup or ""),
            on_setup=str(on_setup or "auto").strip() or "auto",
        )
        written = self._write_run_record(record)
        self._audit_runtime_crud(
            resource="runs",
            operation="create",
            resource_id=written.run_id,
            before=None,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_run(
        self,
        run_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
        **updates: Any,
    ) -> Optional[RunRecord]:
        record = self.get_run(run_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        if "name" in updates and updates["name"] is not None:
            record.name = str(updates["name"]).strip()
        if "command" in updates and updates["command"] is not None:
            record.command = str(updates["command"])
        if "setup" in updates and updates["setup"] is not None:
            record.setup = str(updates["setup"])
        if "on_setup" in updates and updates["on_setup"] is not None:
            record.on_setup = str(updates["on_setup"]).strip() or "auto"
        record.launch_type = "terminal"
        record.updated_at = _utc_now()
        written = self._write_run_record(record)
        self._audit_runtime_crud(
            resource="runs",
            operation="update",
            resource_id=written.run_id,
            before=before_payload,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def delete_run(
        self,
        run_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_run(run_id)
        if record is None:
            return False
        before_payload = record.to_dict()
        self.runs = [r for r in self.runs if r.run_id != run_id]
        self._run_record_path(run_id).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="runs",
            operation="delete",
            resource_id=run_id,
            before=before_payload,
            after={"run_id": run_id, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def promote_item_to_vision(
        self,
        item_id: str,
        *,
        kind: Optional[str] = None,
        title: str = "",
        source: str = "item",
        description: str = "",
        notes: str = "",
        tags: Optional[List[str]] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionRecord:
        item = self.get_item(item_id)
        if item is None:
            raise KeyError(f"Unknown item: {item_id}")

        promoted_id = self._parse_optional_text(item.promoted_to_vision_id)
        if promoted_id:
            existing = self.get_vision_record(promoted_id)
            if existing is not None:
                return existing

        location = str(item.data_ref or "").strip()
        if not location:
            extension = (
                mimetypes.guess_extension(str(item.media_type or "").strip()) or ".txt"
            )
            target = self.media_dir / f"{item.item_id}{extension}"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.content, encoding="utf-8")
            location = self._to_stored_location(target)

        merged_tags = sorted({*item.tags, *_normalize_tags(tags)})
        asset = self.create_vision(
            kind=str(kind or item.kind).strip() or "item",
            title=str(title or item.title).strip() or item.item_id,
            source=str(source or "item").strip() or "item",
            location=location,
            preview=item.content,
            tags=merged_tags,
            description=str(description or ""),
            notes=str(notes or ""),
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
        updated = self.update_item(
            item_id,
            promoted_to_vision_id=asset.id,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
        if updated is None:
            raise RuntimeError(f"Failed to persist promoted item: {item_id}")
        record = self.get_vision_record(asset.id)
        if record is None:
            raise RuntimeError(f"Failed to build promoted vision record: {asset.id}")
        return record

    def list_work_items(
        self,
        *,
        limit: Optional[int] = None,
        status: Optional[str] = None,
        kind: Optional[str] = None,
    ) -> List[WorkItemRecord]:
        items = list(self.work_items)
        if status is not None and str(status).strip():
            expected_status = str(status).strip().lower()
            items = [
                item
                for item in items
                if str(item.status).strip().lower() == expected_status
            ]
        if kind is not None and str(kind).strip():
            expected_kind = str(kind).strip().lower()
            items = [
                item
                for item in items
                if str(item.kind).strip().lower() == expected_kind
            ]
        items.sort(key=lambda item: item.created_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_work_item(self, work_item_id: str) -> Optional[WorkItemRecord]:
        return next(
            (item for item in self.work_items if item.work_item_id == work_item_id),
            None,
        )

    def update_work_item(
        self,
        work_item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
        **updates: Any,
    ) -> Optional[WorkItemRecord]:
        record = self.get_work_item(work_item_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        for field_name, value in updates.items():
            if field_name == "provenance":
                if isinstance(value, ProvenanceMetadata):
                    record.provenance = value
                elif isinstance(value, dict):
                    record.provenance = self._parse_provenance(value)
                continue
            if field_name in {"kind", "title", "status"} and value is not None:
                token = str(value).strip()
                if token:
                    setattr(record, field_name, token)
                continue
            if field_name in {"query_text", "content"} and value is not None:
                setattr(record, field_name, str(value))
                continue
            if field_name == "tags" and value is not None:
                record.tags = _normalize_tags(value)
                continue
            if (
                field_name
                in {
                    "related_vision_ids",
                    "related_file_ids",
                    "related_tool_ids",
                    "related_action_ids",
                }
                and value is not None
            ):
                setattr(record, field_name, _normalize_tokens(value))
                continue
            if field_name == "task":
                record.task = _normalize_task_payload(value)
                continue
            if field_name == "response_interaction" and value is not None:
                if isinstance(value, dict):
                    record.response_interaction = deepcopy(value)
                continue
            if field_name == "clarifying_questions" and value is not None:
                if isinstance(value, str):
                    record.clarifying_questions = [value] if value.strip() else []
                elif isinstance(value, (list, tuple, set)):
                    record.clarifying_questions = [
                        str(item).strip() for item in value if str(item).strip()
                    ]
                continue
            if (
                field_name in {"test_proposals", "custom_tests", "steps"}
                and value is not None
            ):
                if isinstance(value, (list, tuple)):
                    setattr(record, field_name, deepcopy(list(value)))
                continue
        record.updated_at = _utc_now()
        record_path = self._record_path(self.work_items_dir, work_item_id)
        self._write_record(record_path, record.to_dict())
        self._audit_runtime_crud(
            resource="work_items",
            operation="update",
            resource_id=record.work_item_id,
            before=before_payload,
            after=record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return record

    def delete_work_item(
        self,
        work_item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_work_item(work_item_id)
        if record is None:
            return False
        before_payload = record.to_dict()
        self.work_items = [
            item for item in self.work_items if item.work_item_id != work_item_id
        ]
        self._record_path(self.work_items_dir, work_item_id).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="work_items",
            operation="delete",
            resource_id=work_item_id,
            before=before_payload,
            after={"work_item_id": work_item_id, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def list_action_logs(
        self,
        *,
        limit: Optional[int] = None,
        tool_name: Optional[str] = None,
        status: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> List[ActionLogRecord]:
        self._ensure_action_logs_loaded()
        items = list(self.action_logs)
        if tool_name is not None and str(tool_name).strip():
            expected_tool = str(tool_name).strip().lower()
            items = [
                item
                for item in items
                if str(item.tool_name).strip().lower() == expected_tool
            ]
        if status is not None and str(status).strip():
            expected_status = str(status).strip().lower()
            items = [
                item
                for item in items
                if str(item.status).strip().lower() == expected_status
            ]
        if job_id is not None and str(job_id).strip():
            expected_job_id = str(job_id).strip()
            items = [
                item for item in items if str(item.job_id).strip() == expected_job_id
            ]
        items.sort(key=lambda item: item.created_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_action_log(self, action_id: str) -> Optional[ActionLogRecord]:
        self._ensure_action_logs_loaded()
        return next(
            (item for item in self.action_logs if item.action_id == action_id),
            None,
        )

    def update_action_log(
        self, action_id: str, **updates: Any
    ) -> Optional[ActionLogRecord]:
        self._ensure_action_logs_loaded()
        record = self.get_action_log(action_id)
        if record is None:
            return None

        dict_fields = {
            "input_summary",
            "input_payload",
            "output",
            "cost",
            "confirmation",
            "budget_snapshot",
            "risk",
            "approval_request",
        }
        scalar_fields = {
            "action_type",
            "status",
            "tool_name",
            "error",
            "job_id",
            "checkpoint_id",
            "related_action_id",
            "storage_ref",
            "created_at",
            "completed_at",
        }

        for field_name, value in updates.items():
            if field_name == "provenance":
                if isinstance(value, ProvenanceMetadata):
                    record.provenance = value
                elif isinstance(value, dict):
                    record.provenance = self._parse_provenance(value)
                continue
            if field_name in dict_fields and value is not None:
                setattr(record, field_name, deepcopy(dict(value)))
                continue
            if field_name in scalar_fields and value is not None:
                setattr(
                    record,
                    field_name,
                    str(value) if field_name != "status" else str(value),
                )

        if "status" in updates and "completed_at" not in updates:
            record.completed_at = _utc_now()
        self.action_logs = [
            item if item.action_id != action_id else record for item in self.action_logs
        ]
        self._write_record(
            self._record_path(self.action_logs_dir, action_id), record.to_dict()
        )
        return record

    def list_job_checkpoints(
        self,
        job_id: str,
        *,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        items = [
            deepcopy(item)
            for item in self.job_checkpoints
            if str(item.get("job_id", "")).strip() == token
        ]
        items.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_job_checkpoint(self, checkpoint_id: str) -> Optional[Dict[str, Any]]:
        token = str(checkpoint_id).strip()
        if not token:
            return None
        for item in self.job_checkpoints:
            if str(item.get("checkpoint_id", "")).strip() == token:
                return deepcopy(item)
        return None

    def list_saved_views(self, *, limit: Optional[int] = None) -> List[SavedViewRecord]:
        items = list(self.saved_views)
        items.sort(key=lambda item: item.updated_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_saved_view(self, view_id: str) -> Optional[SavedViewRecord]:
        return next(
            (item for item in self.saved_views if item.view_id == view_id), None
        )

    def get_vagueness(self) -> List[VaguenessItem]:
        return list(self.vagueness)

    def get_vagueness_item(self, vagueness_id: str) -> Optional[VaguenessItem]:
        return next((item for item in self.vagueness if item.id == vagueness_id), None)

    def get_unresolved_vagueness(
        self, limit: Optional[int] = None
    ) -> List[VaguenessItem]:
        items = [item for item in self.vagueness if not item.resolved]
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_visions_for_turn(self, turn_id: str) -> List[VisionAsset]:
        turn = self.get_turn(turn_id)
        if turn is None:
            return []
        return [asset for asset in self.visions if asset.id in turn.vision_ids]

    def get_vagueness_for_turn(self, turn_id: str) -> List[VaguenessItem]:
        turn = self.get_turn(turn_id)
        if turn is None:
            return []
        return [item for item in self.vagueness if item.id in turn.vagueness_ids]

    def resolve_file_location(self, record: FileRecord) -> Optional[Path]:
        if record.location.startswith("http://") or record.location.startswith(
            "https://"
        ):
            return None
        path = Path(record.location)
        if path.is_absolute():
            return path
        return self.storage_root / path

    def register_file(
        self,
        file_path: Path,
        *,
        title: str = "",
        source: str = "local",
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        query_id: Optional[str] = None,
        related_vision_ids: Optional[List[str]] = None,
        source_tool_name: str = "",
        copy_into_files_root: bool = False,
        preferred_name: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> FileRecord:
        source_path = self._resolve_store_path(Path(file_path))
        if not source_path.exists() or not source_path.is_file():
            raise FileNotFoundError(f"Cannot register missing file: {source_path}")

        target_path = source_path
        if copy_into_files_root and not _is_relative_to(source_path, self.files_dir):
            target_path = self._allocate_managed_file_path(
                source_path,
                preferred_name=preferred_name,
            )
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)

        location = self._to_stored_location(target_path)
        existing = self.get_file_record_by_location(location)
        title_token = str(
            title or (existing.title if existing is not None else "")
        ).strip()
        if not title_token:
            title_token = target_path.name

        merged_tags = set(existing.tags if existing is not None else [])
        merged_tags.update(_normalize_tags(tags))
        related_ids = set(existing.related_vision_ids if existing is not None else [])
        related_ids.update(
            str(item).strip()
            for item in (related_vision_ids or [])
            if str(item).strip()
        )
        favorite_flag = (
            bool(favorite)
            if favorite is not None
            else (existing.favorite if existing is not None else False)
        )
        if favorite_flag:
            merged_tags.add("favorite")
        else:
            merged_tags.discard("favorite")

        media_type, _encoding = mimetypes.guess_type(str(target_path))
        role_token = str(
            role
            or (existing.role if existing is not None else "")
            or self._infer_file_role(target_path)
        ).strip() or self._infer_file_role(target_path)
        record = FileRecord(
            file_id=existing.file_id if existing is not None else _new_id("file"),
            title=title_token,
            location=location,
            source=str(
                source or (existing.source if existing is not None else "local")
            ),
            role=role_token,
            description=(
                str(description)
                if description is not None
                else (existing.description if existing is not None else "")
            ),
            notes=(
                str(notes)
                if notes is not None
                else (existing.notes if existing is not None else "")
            ),
            preview=self._preview_from_file(target_path),
            tags=sorted(merged_tags),
            favorite=favorite_flag,
            archived=(
                bool(archived)
                if archived is not None
                else (existing.archived if existing is not None else False)
            ),
            media_type=str(
                media_type or (existing.media_type if existing is not None else "")
            ),
            size_bytes=int(target_path.stat().st_size),
            query_id=query_id or (existing.query_id if existing is not None else None),
            related_vision_ids=sorted(related_ids),
            source_tool_name=(
                str(source_tool_name or "").strip()
                or (existing.source_tool_name if existing is not None else "")
            ),
            project_id=(
                existing.project_id if existing is not None else self.project_id
            ),
            storage_mode=self._storage_mode_for_path(target_path),
            storage_ref=existing.storage_ref if existing is not None else "",
            created_at=existing.created_at if existing is not None else _utc_now(),
            updated_at=_utc_now(),
            provenance=(
                existing.provenance
                if existing is not None
                else ProvenanceMetadata(
                    created_by=self._created_by_for_source(
                        str(source or "local"),
                        default="system.storage",
                        tool_name=str(source_tool_name or ""),
                    ),
                    source=str(source or "local"),
                )
            ),
        )
        written = self._write_file_record(record)
        self._audit_runtime_crud(
            resource="files",
            operation="update" if existing is not None else "create",
            resource_id=written.file_id,
            before=existing.to_dict() if existing is not None else None,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_file(
        self,
        file_id: str,
        *,
        path: Optional[Path | str] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Optional[FileRecord]:
        record = self.get_file_record(file_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        resolved_path: Optional[Path] = None
        if path is not None:
            path_token = str(path).strip()
            if not path_token:
                raise ValueError("path must not be blank")
            resolved_path = self._resolve_store_path(Path(path_token))
            if not resolved_path.exists() or not resolved_path.is_file():
                raise FileNotFoundError(
                    f"Cannot register missing file: {resolved_path}"
                )
            location = self._to_stored_location(resolved_path)
            existing = self.get_file_record_by_location(location)
            if existing is not None and existing.file_id != record.file_id:
                raise ValueError(
                    f"File location is already registered to '{existing.file_id}'"
                )
            record.location = location
        if title is not None:
            token = str(title).strip()
            if token:
                record.title = token
        if description is not None:
            record.description = str(description)
        if notes is not None:
            record.notes = str(notes)
        if tags is not None:
            normalized_tags = _normalize_tags(tags)
            if record.favorite:
                normalized_tags = sorted({*normalized_tags, "favorite"})
            else:
                normalized_tags = [tag for tag in normalized_tags if tag != "favorite"]
            record.tags = normalized_tags
        if role is not None:
            token = str(role).strip()
            if token:
                record.role = token
        if favorite is not None:
            record.favorite = bool(favorite)
            tag_set = set(record.tags)
            if record.favorite:
                tag_set.add("favorite")
            else:
                tag_set.discard("favorite")
            record.tags = sorted(tag_set)
        if archived is not None:
            record.archived = bool(archived)
        resolved_path = resolved_path or self.resolve_file_location(record)
        if (
            resolved_path is not None
            and resolved_path.exists()
            and resolved_path.is_file()
        ):
            media_type, _encoding = mimetypes.guess_type(str(resolved_path))
            record.media_type = str(media_type or record.media_type)
            record.size_bytes = int(resolved_path.stat().st_size)
            record.preview = self._preview_from_file(resolved_path)
            record.storage_mode = self._storage_mode_for_path(resolved_path)
        record.updated_at = _utc_now()
        written = self._write_file_record(record)
        for asset in self.visions:
            if asset.source_file_id != file_id:
                continue
            asset.location = written.location
            asset.updated_at = written.updated_at
            self._write_vision_record(asset)
        self._audit_runtime_crud(
            resource="files",
            operation="update",
            resource_id=written.file_id,
            before=before_payload,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_file_metadata(
        self,
        file_id: str,
        *,
        title: Optional[str] = None,
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Optional[FileRecord]:
        return self.update_file(
            file_id,
            title=title,
            description=description,
            notes=notes,
            tags=tags,
            role=role,
            favorite=favorite,
            archived=archived,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def set_file_favorite(
        self,
        file_id: str,
        favorite: bool = True,
        *,
        audit_actor: str = "user",
    ) -> bool:
        updated = self.update_file_metadata(
            file_id,
            favorite=favorite,
            audit_actor=audit_actor,
        )
        return updated is not None

    def delete_file(
        self,
        file_id: str,
        delete_file: bool = True,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_file_record(file_id)
        if record is None:
            return False
        before_payload = record.to_dict()

        for vision_id in list(record.related_vision_ids):
            asset = self.get_vision(vision_id)
            if asset is None:
                continue
            asset.source_file_id = None
            asset.updated_at = _utc_now()
            self._write_vision_record(asset)

        if delete_file:
            local_path = self.resolve_file_location(record)
            if local_path and local_path.exists() and local_path.is_file():
                try:
                    local_path.relative_to(self.root)
                    local_path.unlink(missing_ok=True)
                except ValueError:
                    pass
                except OSError:
                    pass

        self.files = [item for item in self.files if item.file_id != file_id]
        self._file_record_path(file_id).unlink(missing_ok=True)
        self._save()
        self._audit_runtime_crud(
            resource="files",
            operation="delete",
            resource_id=file_id,
            before=before_payload,
            after={
                "file_id": file_id,
                "deleted": True,
                "delete_file": bool(delete_file),
            },
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def set_vision_favorite(
        self,
        vision_id: str,
        favorite: bool = True,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        """Add or remove the `favorite` tag for a vision asset."""
        asset = self.get_vision(vision_id)
        if asset is None:
            return False
        before_payload = self._build_vision_record(asset).to_dict()

        tags = set(asset.tags)
        original = set(tags)
        if favorite:
            tags.add("favorite")
        else:
            tags.discard("favorite")

        if tags == original:
            if bool(asset.favorite) == bool(favorite):
                return False

        asset.tags = sorted(tags)
        asset.favorite = bool(favorite)
        asset.updated_at = _utc_now()
        self._save()
        updated_record = self._write_vision_record(asset)
        self._audit_runtime_crud(
            resource="visions",
            operation="update",
            resource_id=vision_id,
            before=before_payload,
            after=updated_record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def update_vision_metadata(
        self,
        vision_id: str,
        *,
        title: Optional[str] = None,
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        preview: Optional[str] = None,
        thumbnail_ref: Optional[str] = None,
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Optional[VisionRecord]:
        asset = self.get_vision(vision_id)
        if asset is None:
            return None
        before_payload = self._build_vision_record(asset).to_dict()
        if title is not None:
            token = str(title).strip()
            if token:
                asset.title = token
        if description is not None:
            asset.description = str(description)
        if notes is not None:
            asset.notes = str(notes)
        if tags is not None:
            normalized_tags = _normalize_tags(tags)
            if asset.favorite:
                normalized_tags = sorted({*normalized_tags, "favorite"})
            else:
                normalized_tags = [tag for tag in normalized_tags if tag != "favorite"]
            asset.tags = normalized_tags
        if role is not None:
            token = str(role).strip()
            if token:
                asset.role = token
        if preview is not None:
            asset.preview = str(preview)
        if thumbnail_ref is not None:
            asset.thumbnail_ref = str(thumbnail_ref)
        if favorite is not None:
            tag_set = set(asset.tags)
            if bool(favorite):
                tag_set.add("favorite")
            else:
                tag_set.discard("favorite")
            asset.tags = sorted(tag_set)
            asset.favorite = bool(favorite)
        if archived is not None:
            asset.archived = bool(archived)
        asset.updated_at = _utc_now()
        self._save()
        updated_record = self._write_vision_record(asset)
        self._audit_runtime_crud(
            resource="visions",
            operation="update",
            resource_id=vision_id,
            before=before_payload,
            after=updated_record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return updated_record

    def favorite_asset(
        self,
        asset_id: str,
        favorite: bool,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        return self.set_vision_favorite(
            asset_id,
            favorite=favorite,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def delete_vision(
        self,
        vision_id: str,
        delete_file: bool = True,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        """Delete a vision and remove references from turns and vagueness items."""
        index = next(
            (i for i, asset in enumerate(self.visions) if asset.id == vision_id), -1
        )
        if index < 0:
            return False

        before_payload = self.get_vision_record(vision_id)
        asset = self.visions.pop(index)

        for turn in self.turns:
            if vision_id in turn.vision_ids:
                turn.vision_ids = [
                    item for item in turn.vision_ids if item != vision_id
                ]

        for item in self.vagueness:
            if vision_id in item.linked_vision_ids:
                item.linked_vision_ids = [
                    linked for linked in item.linked_vision_ids if linked != vision_id
                ]

        if asset.source_file_id:
            self._unlink_file_from_vision(asset.source_file_id, vision_id)

        file_backed = bool(
            asset.source_file_id
            and self.get_file_record(asset.source_file_id) is not None
        )
        if delete_file and not file_backed:
            local_path = self.resolve_location(asset)
            if local_path and local_path.exists() and local_path.is_file():
                try:
                    local_path.relative_to(self.root)
                    local_path.unlink(missing_ok=True)
                except ValueError:
                    pass
                except OSError:
                    pass

        self._vision_record_path(vision_id).unlink(missing_ok=True)

        self._save()
        self._audit_runtime_crud(
            resource="visions",
            operation="delete",
            resource_id=vision_id,
            before=before_payload.to_dict() if before_payload is not None else None,
            after={
                "vision_id": vision_id,
                "deleted": True,
                "delete_file": bool(delete_file),
            },
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def delete_asset(
        self,
        asset_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        return self.delete_vision(
            asset_id,
            delete_file=True,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def delete_vagueness(self, vagueness_id: str) -> bool:
        """Delete a vagueness item and unlink it from turns."""
        index = next(
            (i for i, item in enumerate(self.vagueness) if item.id == vagueness_id), -1
        )
        if index < 0:
            return False

        self.vagueness.pop(index)
        for turn in self.turns:
            if vagueness_id in turn.vagueness_ids:
                turn.vagueness_ids = [
                    item for item in turn.vagueness_ids if item != vagueness_id
                ]

        self._save()
        return True

    def link_vagueness_to_vision(self, vagueness_id: str, vision_id: str) -> bool:
        """Associate a vagueness item with a vision asset."""
        vagueness = self.get_vagueness_item(vagueness_id)
        vision = self.get_vision(vision_id)
        if vagueness is None or vision is None:
            return False

        if vision_id in vagueness.linked_vision_ids:
            return False

        vagueness.linked_vision_ids.append(vision_id)
        self._save()
        return True

    def create_turn(
        self,
        query: str,
        response: str,
        vision_ids: Optional[List[str]] = None,
        vagueness_ids: Optional[List[str]] = None,
        test_proposals: Optional[List[dict]] = None,
        custom_tests: Optional[List[dict]] = None,
        agent_steps: Optional[List[dict]] = None,
        attachment_paths: Optional[List[str]] = None,
        context_preview: str = "",
    ) -> QueryTurn:
        turn = QueryTurn(
            id=_new_id("turn"),
            query=query,
            response=response,
            vision_ids=list(vision_ids or []),
            vagueness_ids=list(vagueness_ids or []),
            test_proposals=list(test_proposals or []),
            custom_tests=list(custom_tests or []),
            agent_steps=list(agent_steps or []),
            attachment_paths=list(attachment_paths or []),
            context_preview=context_preview,
        )
        self.turns.append(turn)

        for vision_id in turn.vision_ids:
            asset = self.get_vision(vision_id)
            if asset is not None and not asset.query_id:
                asset.query_id = turn.id
                asset.updated_at = _utc_now()

        self._save()
        return turn

    def link_vagueness_to_turn(self, turn_id: str, vagueness_ids: List[str]):
        turn = self.get_turn(turn_id)
        if turn is None:
            return

        for vagueness_id in vagueness_ids:
            if vagueness_id not in turn.vagueness_ids:
                turn.vagueness_ids.append(vagueness_id)

        self._save()

    def create_work_item(
        self,
        *,
        title: str,
        kind: str = "response",
        status: str = "completed",
        query_text: str = "",
        content: str = "",
        tags: Optional[List[str]] = None,
        clarifying_questions: Optional[List[str]] = None,
        test_proposals: Optional[List[dict]] = None,
        custom_tests: Optional[List[dict]] = None,
        steps: Optional[List[dict]] = None,
        related_vision_ids: Optional[List[str]] = None,
        related_file_ids: Optional[List[str]] = None,
        related_tool_ids: Optional[List[str]] = None,
        related_action_ids: Optional[List[str]] = None,
        task: Optional[Dict[str, Any]] = None,
        response_interaction: Optional[Dict[str, Any]] = None,
        provenance: Optional[ProvenanceMetadata] = None,
    ) -> WorkItemRecord:
        work_item_id = _new_id("work_item")
        record_path = self._record_path(self.work_items_dir, work_item_id)
        record = WorkItemRecord(
            work_item_id=work_item_id,
            kind=str(kind or "response"),
            title=str(title or work_item_id).strip() or work_item_id,
            status=str(status or "completed"),
            query_text=str(query_text or ""),
            content=str(content or ""),
            tags=list(tags or []),
            clarifying_questions=list(clarifying_questions or []),
            test_proposals=list(test_proposals or []),
            custom_tests=list(custom_tests or []),
            steps=list(steps or []),
            related_vision_ids=list(related_vision_ids or []),
            related_file_ids=list(related_file_ids or []),
            related_tool_ids=list(related_tool_ids or []),
            related_action_ids=list(related_action_ids or []),
            task=_normalize_task_payload(task),
            response_interaction=dict(response_interaction or {}),
            project_id=self.project_id,
            storage_ref=self._record_storage_ref(record_path),
            provenance=provenance
            or ProvenanceMetadata(created_by="agent.runtime", source="local"),
        )
        self.work_items.append(record)
        self._write_record(record_path, record.to_dict())
        return record

    def create_action_log(
        self,
        *,
        action_type: str = "tool_execution",
        status: str = "succeeded",
        tool_name: str = "",
        input_summary: Optional[Dict[str, object]] = None,
        input_payload: Optional[Dict[str, object]] = None,
        output: Optional[Dict[str, object]] = None,
        error: str = "",
        cost: Optional[Dict[str, object]] = None,
        confirmation: Optional[Dict[str, object]] = None,
        job_id: str = "",
        checkpoint_id: str = "",
        budget_snapshot: Optional[Dict[str, object]] = None,
        risk: Optional[Dict[str, object]] = None,
        approval_request: Optional[Dict[str, object]] = None,
        related_action_id: str = "",
        provenance: Optional[ProvenanceMetadata] = None,
    ) -> ActionLogRecord:
        action_id = _new_id("action")
        record_path = self._record_path(self.action_logs_dir, action_id)
        record = ActionLogRecord(
            action_id=action_id,
            action_type=str(action_type or "tool_execution"),
            status=str(status or "succeeded"),
            tool_name=str(tool_name or "").strip(),
            input_summary=dict(input_summary or {}),
            input_payload=deepcopy(dict(input_payload or {})),
            output=dict(output or {}),
            error=str(error or ""),
            cost=dict(cost or {}),
            confirmation=dict(confirmation or {}),
            job_id=str(job_id or "").strip(),
            checkpoint_id=str(checkpoint_id or "").strip(),
            budget_snapshot=deepcopy(dict(budget_snapshot or {})),
            risk=deepcopy(dict(risk or {})),
            approval_request=deepcopy(dict(approval_request or {})),
            related_action_id=str(related_action_id or "").strip(),
            storage_ref=self._record_storage_ref(record_path),
            provenance=provenance
            or ProvenanceMetadata(created_by="tools.runtime", source="local"),
        )
        if self._action_logs_loaded:
            self.action_logs.append(record)
        self._write_record(record_path, record.to_dict())
        return record

    def create_job_checkpoint(
        self,
        *,
        job_id: str,
        state: Optional[Dict[str, object]] = None,
        view_state: Optional[Dict[str, object]] = None,
        metadata: Optional[Dict[str, object]] = None,
        checkpoint_id: Optional[str] = None,
        status: str = "paused",
    ) -> Dict[str, Any]:
        job_token = str(job_id).strip()
        if not job_token:
            raise ValueError("job_id is required.")
        token = str(checkpoint_id or _new_id("checkpoint")).strip() or _new_id(
            "checkpoint"
        )
        if not _SAFE_RECORD_ID_RE.fullmatch(token):
            raise ValueError("Invalid checkpoint_id.")
        record_path = self._checkpoint_record_path(token)
        payload = {
            "checkpoint_id": token,
            "job_id": job_token,
            "status": str(status or "paused"),
            "state": deepcopy(dict(state or {})),
            "view_state": deepcopy(dict(view_state or {})),
            "metadata": deepcopy(dict(metadata or {})),
            "created_at": _utc_now(),
            "storage_ref": self._record_storage_ref(record_path),
        }
        self.job_checkpoints = [
            item
            for item in self.job_checkpoints
            if str(item.get("checkpoint_id", "")).strip() != token
        ]
        self.job_checkpoints.append(deepcopy(payload))
        self._write_record(record_path, payload)
        return deepcopy(payload)

    def restore_job_checkpoint(self, checkpoint_id: str) -> Dict[str, Any]:
        checkpoint = self.get_job_checkpoint(checkpoint_id)
        if checkpoint is None:
            raise KeyError(f"Unknown checkpoint '{checkpoint_id}'")
        return checkpoint

    def save_view(
        self,
        *,
        name: str,
        state: Optional[Dict[str, object]] = None,
        description: str = "",
        view_id: Optional[str] = None,
        view_type: str = "PERSPECTIVE",
        settings_snapshot: Optional[Dict[str, object]] = None,
        persistence_scope: Optional[Dict[str, object]] = None,
        is_placeholder: bool = False,
        provenance: Optional[ProvenanceMetadata] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> SavedViewRecord:
        token = str(view_id or _new_id("view")).strip() or _new_id("view")
        if not _SAFE_RECORD_ID_RE.fullmatch(token):
            raise ValueError("Invalid view_id.")
        existing = self.get_saved_view(token)
        before_payload = existing.to_dict() if existing is not None else None
        created_at = existing.created_at if existing is not None else _utc_now()
        record_path = self._record_path(self.saved_views_dir, token)
        record = SavedViewRecord(
            view_id=token,
            name=str(name or token).strip() or token,
            description=str(description or ""),
            view_type=str(view_type or "PERSPECTIVE").strip() or "PERSPECTIVE",
            state=deepcopy(dict(state or {})),
            settings_snapshot=deepcopy(dict(settings_snapshot or {})),
            persistence_scope=deepcopy(dict(persistence_scope or {})),
            is_placeholder=bool(is_placeholder),
            storage_ref=self._record_storage_ref(record_path),
            created_at=created_at,
            updated_at=_utc_now(),
            provenance=provenance
            or (
                existing.provenance
                if existing is not None
                else ProvenanceMetadata(created_by="views.runtime", source="local")
            ),
        )
        self.saved_views = [
            item for item in self.saved_views if item.view_id != record.view_id
        ]
        self.saved_views.append(record)
        self._write_record(record_path, record.to_dict())
        self._audit_runtime_crud(
            resource="saved_views",
            operation="update" if existing is not None else "create",
            resource_id=record.view_id,
            before=before_payload,
            after=record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return record

    def delete_saved_view(
        self,
        view_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        token = str(view_id).strip()
        if not token:
            raise ValueError("view_id is required.")
        if not _SAFE_RECORD_ID_RE.fullmatch(token):
            raise ValueError("Invalid view_id.")
        existing = self.get_saved_view(token)
        if existing is None:
            return False
        before_payload = existing.to_dict()
        self.saved_views = [item for item in self.saved_views if item.view_id != token]
        self._record_path(self.saved_views_dir, token).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="saved_views",
            operation="delete",
            resource_id=token,
            before=before_payload,
            after={"view_id": token, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def create_vagueness(
        self,
        query_id: str,
        question: str,
        answer: str = "",
        linked_vision_ids: Optional[List[str]] = None,
    ) -> VaguenessItem:
        item = VaguenessItem(
            id=_new_id("vague"),
            query_id=query_id,
            question=question,
            answer=answer,
            resolved=bool(answer.strip()),
            linked_vision_ids=list(linked_vision_ids or []),
            resolved_at=_utc_now() if answer.strip() else "",
        )
        self.vagueness.append(item)
        self._save()
        return item

    def resolve_vagueness(self, vagueness_id: str, answer: str):
        item = self.get_vagueness_item(vagueness_id)
        if item is None:
            return

        item.answer = answer
        item.resolved = bool(answer.strip())
        item.resolved_at = _utc_now() if item.resolved else ""
        self._save()

    def create_vision(
        self,
        kind: str,
        title: str,
        source: str,
        location: str,
        preview: str = "",
        tags: Optional[List[str]] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        description: str = "",
        notes: str = "",
        role: str = "reference",
        thumbnail_ref: str = "",
        favorite: bool = False,
        archived: bool = False,
        source_file_id: Optional[str] = None,
        source_tool_name: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        source_token = str(source or "local").strip() or "local"
        kind_token = str(kind or "").strip()
        if not kind_token:
            kind_token = self._infer_kind_from_suffix(Path(location).suffix.lower())
        title_token = (
            str(title or "").strip() or Path(location).name or _new_id("vision")
        )
        tag_list = _normalize_tags(tags)
        if favorite and "favorite" not in tag_list:
            tag_list.append("favorite")
            tag_list = sorted(tag_list)

        asset = VisionAsset(
            id=_new_id("vision"),
            kind=kind_token,
            title=title_token,
            source=source_token,
            location=location,
            preview=preview,
            description=str(description or ""),
            notes=str(notes or ""),
            role=str(role or "reference").strip() or "reference",
            thumbnail_ref=str(thumbnail_ref or ""),
            tags=tag_list,
            favorite=bool(favorite),
            archived=bool(archived),
            query_id=query_id,
            parent_vision_id=parent_vision_id,
            source_file_id=self._parse_optional_text(source_file_id),
            source_tool_name=str(source_tool_name or "").strip(),
            project_id=self.project_id,
            provenance=ProvenanceMetadata(
                created_by=self._created_by_for_source(
                    source_token,
                    tool_name=str(source_tool_name or ""),
                ),
                parent_id=parent_vision_id,
                source=source_token,
                version="1.0.0",
            ),
        )
        self.visions.append(asset)
        self._save()
        record = self._write_vision_record(asset)
        if asset.source_file_id:
            self._link_file_to_vision(asset.source_file_id, asset.id)
        self._audit_runtime_crud(
            resource="visions",
            operation="create",
            resource_id=asset.id,
            before=None,
            after=record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return asset

    def register_existing_file(
        self,
        file_path: Path,
        kind: Optional[str] = None,
        source: str = "local",
        title: str = "",
        tags: Optional[List[str]] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        description: str = "",
        notes: str = "",
        role: Optional[str] = None,
        source_tool_name: str = "",
        favorite: bool = False,
        archived: bool = False,
        thumbnail_ref: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        resolved_path = self._resolve_store_path(Path(file_path))
        suffix = resolved_path.suffix.lower()

        if not title:
            title = resolved_path.name

        if kind is None:
            kind = self._infer_kind_from_suffix(suffix)

        file_record = self.register_file(
            resolved_path,
            title=title,
            source=source,
            description=description or None,
            notes=notes or None,
            tags=tags,
            role=role,
            favorite=favorite,
            archived=archived,
            query_id=query_id,
            source_tool_name=source_tool_name,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
        return self.create_vision(
            kind=kind or self._infer_kind_from_suffix(suffix),
            title=file_record.title,
            source=source,
            location=file_record.location,
            preview=file_record.preview,
            tags=sorted({*file_record.tags, *(_normalize_tags(tags))}),
            query_id=query_id,
            parent_vision_id=parent_vision_id,
            description=description or file_record.description,
            notes=notes or file_record.notes,
            role=str(role or "reference").strip() or "reference",
            thumbnail_ref=(
                str(thumbnail_ref or "")
                or (
                    file_record.location
                    if (kind or self._infer_kind_from_suffix(suffix)) == "image"
                    else ""
                )
            ),
            favorite=favorite,
            archived=archived,
            source_file_id=file_record.file_id,
            source_tool_name=source_tool_name or file_record.source_tool_name,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def import_file(
        self,
        file_path: Path,
        kind: Optional[str] = None,
        source: str = "upload",
        title: str = "",
        tags: Optional[List[str]] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        description: str = "",
        notes: str = "",
        role: Optional[str] = None,
        source_tool_name: str = "",
        favorite: bool = False,
        archived: bool = False,
        thumbnail_ref: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        src = Path(file_path)
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Cannot import missing file: {src}")

        suffix = src.suffix.lower()
        dest = self.media_dir / f"{_new_id('file')}{suffix}"
        shutil.copy2(src, dest)

        return self.register_existing_file(
            dest,
            kind=kind,
            source=source,
            title=title or src.name,
            tags=tags,
            query_id=query_id,
            parent_vision_id=parent_vision_id,
            description=description,
            notes=notes,
            role=role,
            source_tool_name=source_tool_name,
            favorite=favorite,
            archived=archived,
            thumbnail_ref=thumbnail_ref,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def create_file(
        self,
        *,
        filename: str,
        content: str,
        source: str = "local",
        title: str = "",
        description: str = "",
        notes: str = "",
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        source_tool_name: str = "",
        audit_actor: str = "user",
    ) -> FileRecord:
        seed_path = Path(filename or f"{_new_id('file')}.txt")
        target = self._allocate_managed_file_path(seed_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content or ""), encoding="utf-8")
        return self.register_file(
            target,
            title=title or target.name,
            source=source,
            description=description or None,
            notes=notes or None,
            tags=tags,
            role=role,
            source_tool_name=source_tool_name,
            audit_actor=audit_actor,
        )

    def promote_file_to_vision(
        self,
        file_id: str,
        *,
        kind: Optional[str] = None,
        title: str = "",
        source: str = "",
        description: Optional[str] = None,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        role: Optional[str] = None,
        query_id: Optional[str] = None,
        parent_vision_id: Optional[str] = None,
        thumbnail_ref: str = "",
        favorite: Optional[bool] = None,
        archived: Optional[bool] = None,
        source_tool_name: str = "",
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionAsset:
        record = self.get_file_record(file_id)
        if record is None:
            raise KeyError(f"Unknown file: {file_id}")

        for related_id in record.related_vision_ids:
            existing_asset = self.get_vision(related_id)
            if existing_asset is None or existing_asset.source_file_id != file_id:
                continue
            self.update_vision_metadata(
                related_id,
                title=title or None,
                description=description,
                notes=notes,
                tags=(
                    sorted({*record.tags, *(_normalize_tags(tags))})
                    if tags is not None
                    else None
                ),
                role=role,
                thumbnail_ref=thumbnail_ref or None,
                favorite=favorite,
                archived=archived,
                audit_actor=audit_actor,
                audit_actor_id=audit_actor_id,
            )
            return self.get_vision(related_id) or existing_asset

        resolved_path = self.resolve_file_location(record)
        suffix = (
            resolved_path.suffix.lower()
            if resolved_path is not None
            else Path(record.location).suffix.lower()
        )
        kind_token = str(kind or "").strip() or self._infer_kind_from_suffix(suffix)
        return self.create_vision(
            kind=kind_token,
            title=title or record.title,
            source=str(source or record.source or "promote"),
            location=record.location,
            preview=record.preview,
            tags=sorted({*record.tags, *(_normalize_tags(tags))}),
            query_id=query_id or record.query_id,
            parent_vision_id=parent_vision_id,
            description=(
                str(description) if description is not None else record.description
            ),
            notes=str(notes) if notes is not None else record.notes,
            role=str(role or "reference").strip() or "reference",
            thumbnail_ref=(
                str(thumbnail_ref or "")
                or (record.location if kind_token == "image" else "")
            ),
            favorite=record.favorite if favorite is None else bool(favorite),
            archived=bool(archived) if archived is not None else False,
            source_file_id=record.file_id,
            source_tool_name=source_tool_name or record.source_tool_name,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def resolve_location(self, asset: VisionAsset) -> Optional[Path]:
        if asset.location.startswith("http://") or asset.location.startswith(
            "https://"
        ):
            return None

        path = Path(asset.location)
        if path.is_absolute():
            return path
        return self.storage_root / path

    def _to_stored_location(self, file_path: Path) -> str:
        try:
            return file_path.relative_to(self.storage_root).as_posix()
        except ValueError:
            return str(file_path)

    def _infer_kind_from_suffix(self, suffix: str) -> str:
        if suffix in self.IMAGE_SUFFIXES:
            return "image"
        if suffix in {".stl", ".obj", ".step", ".stp"}:
            return "model"
        if suffix in self.TEXT_PREVIEW_SUFFIXES:
            return "text"
        return "media"

    def _preview_from_file(self, file_path: Path, max_chars: int = 500) -> str:
        if file_path.suffix.lower() not in self.TEXT_PREVIEW_SUFFIXES:
            return ""

        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""

        compact = "\n".join(line.rstrip() for line in content.splitlines()[:12]).strip()
        if len(compact) > max_chars:
            return compact[: max_chars - 3] + "..."
        return compact


from .context_store_assets import ContextStoreAssetsMixin as _ContextStoreAssetsMixin
from .context_store_core import ContextStoreCoreMixin as _ContextStoreCoreMixin
from .context_store_models import VisionAsset as _ExtractedVisionAsset
from .context_store_records import ContextStoreRecordsMixin as _ContextStoreRecordsMixin

# Re-export the extracted model so callers keep the public import path while
# inspect/getsourcefile resolves to the extracted module.
VisionAsset = _ExtractedVisionAsset
ContextStore._configure_paths = _ContextStoreCoreMixin.__dict__["_configure_paths"]
ContextStore.create_item = _ContextStoreRecordsMixin.__dict__["create_item"]
ContextStore.register_file = _ContextStoreAssetsMixin.__dict__["register_file"]
