"""Core shared system contract primitives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


RUNTIME_CONTRACT_VOCABULARY_V1: Dict[str, str] = {
    "vision": "primary JuLia content/data object",
    "item": (
        "ephemeral runtime object (response, plan draft, sub-result, or "
        "clarification) that is session-scoped and promotable to a vision"
    ),
    "work_item": (
        "agent-written workspace/chat object that can contain or reference "
        "visions, files, tools, actions, clarifications, or results"
    ),
    "view": (
        "workspace presentation/state layer, including layout, camera, panels, "
        "overlays, selection, and related frontend state"
    ),
    "file": "path-backed object on disk",
    "tool": "executable capability or action surface",
    "response": (
        "transport/message envelope for delivering work; the product object is "
        "usually a work item"
    ),
    "preview": "temporary display surface inside a view",
}

RUNTIME_SCHEMA_NAMES_V1: Dict[str, str] = {
    "capability_matrix": "capability_matrix_v1",
    "confirmation_policy": "confirmation_policy_v1",
    "file_record": "file_record_v1",
    "item_record": "item_record_v1",
    "work_item_record": "work_item_record_v1",
    "vision_record": "vision_record_v1",
    "action_log": "action_log_v1",
    "saved_view": "saved_view_v1",
    "crud_matrix": "crud_matrix_v1",
    "ownership_rules": "ownership_rules_v1",
    "run_record": "run_record_v1",
}

@dataclass(frozen=True)
class ProvenanceMetadata:
    """Provenance metadata shared across runtime contracts."""

    created_by: str = "system"
    parent_id: Optional[str] = None
    source: str = "local"
    version: str = "1.0.0"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "created_by": self.created_by,
            "parent_id": self.parent_id,
            "source": self.source,
            "version": self.version,
        }

DEFAULT_STORAGE_OWNERSHIP: Dict[str, str] = {
    "settings": "user/profiles/local/settings/settings.json",
    "context": "user/profiles/local/projects/{project_id}/sessions/context.json",
    "files": "user/profiles/local/projects/{project_id}/files",
    "visions": "user/profiles/local/projects/{project_id}/visions",
    "views": "user/profiles/local/projects/{project_id}/state/views",
    "work_items": "user/profiles/local/projects/{project_id}/state/artifacts",
    "action_logs": "user/profiles/local/projects/{project_id}/logs/actions",
    "dynamic_tools": "user/profiles/local/state/projects/{project_id}/dynamic_tools",
    "plugin_store": "user/profiles/local/state/store",
}


def _normalize_project_id(project_id: Optional[str]) -> Optional[str]:
    token = str(project_id or "").strip()
    return token or None


def resolve_storage_ownership(
    project_id: Optional[str] = None,
    *,
    storage_ownership: Optional[Mapping[str, str]] = None,
) -> Dict[str, str]:
    resolved: Dict[str, str] = {}
    token = _normalize_project_id(project_id)
    for key, raw_value in dict(storage_ownership or DEFAULT_STORAGE_OWNERSHIP).items():
        path = str(raw_value or "").strip()
        if "{project_id}" not in path:
            resolved[str(key)] = path
            continue
        resolved[str(key)] = (
            path.format(project_id=token)
            if token is not None
            else path.replace("projects/{project_id}/", "")
        )
    return resolved

__all__ = [
    "DEFAULT_STORAGE_OWNERSHIP",
    "ProvenanceMetadata",
    "RUNTIME_CONTRACT_VOCABULARY_V1",
    "RUNTIME_SCHEMA_NAMES_V1",
    "resolve_storage_ownership",
]
