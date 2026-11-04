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

# ruff: noqa: F401 - split helper module re-exports names for mixin star imports.

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import mimetypes
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional
import uuid

from system import (
    ActionLogRecord,
    FileRecord,
    ItemRecord,
    ProvenanceMetadata,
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


def _utc_now() -> str:
    """Return an ISO timestamp in UTC."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _new_id(prefix: str) -> str:
    """Create a compact unique identifier."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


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


def _normalize_optional_token(value: Any) -> Optional[str]:
    if value in (None, ""):
        return None
    token = str(value).strip()
    return token or None


def _normalize_audit_actor(actor: str | None) -> str:
    token = str(actor or "user").strip().lower()
    if token in {"agent", "system"}:
        return token
    return "user"


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=False))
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


__all__ = [
    name
    for name in globals()
    if name
    not in {
        "__annotations__",
        "__builtins__",
        "__cached__",
        "__doc__",
        "__file__",
        "__loader__",
        "__name__",
        "__package__",
        "__spec__",
    }
]

