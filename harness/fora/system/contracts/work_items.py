"""Work item, item, view, and action-log runtime contracts."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .core import ProvenanceMetadata, RUNTIME_SCHEMA_NAMES_V1, _utc_now


@dataclass
class WorkItemRecord:
    """Durable workspace/chat product object contract."""

    work_item_id: str
    kind: str
    title: str
    status: str = "completed"
    query_text: str = ""
    content: str = ""
    tags: List[str] = field(default_factory=list)
    clarifying_questions: List[str] = field(default_factory=list)
    test_proposals: List[Dict[str, Any]] = field(default_factory=list)
    custom_tests: List[Dict[str, Any]] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    related_vision_ids: List[str] = field(default_factory=list)
    related_file_ids: List[str] = field(default_factory=list)
    related_tool_ids: List[str] = field(default_factory=list)
    related_action_ids: List[str] = field(default_factory=list)
    task: Dict[str, Any] = field(default_factory=dict)
    response_interaction: Dict[str, Any] = field(default_factory=dict)
    project_id: Optional[str] = None
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="agent.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["work_item_record"],
            "work_item_id": self.work_item_id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "query_text": self.query_text,
            "content": self.content,
            "tags": list(self.tags),
            "clarifying_questions": list(self.clarifying_questions),
            "test_proposals": list(self.test_proposals),
            "custom_tests": list(self.custom_tests),
            "steps": list(self.steps),
            "related_vision_ids": list(self.related_vision_ids),
            "related_file_ids": list(self.related_file_ids),
            "related_tool_ids": list(self.related_tool_ids),
            "related_action_ids": list(self.related_action_ids),
            "task": deepcopy(self.task),
            "response_interaction": deepcopy(self.response_interaction),
            "project_id": self.project_id,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class ActionLogRecord:
    """Durable action log contract for inspectable runtime activity."""

    action_id: str
    action_type: str = "tool_execution"
    status: str = "succeeded"
    tool_name: str = ""
    input_summary: Dict[str, Any] = field(default_factory=dict)
    input_payload: Dict[str, Any] = field(default_factory=dict)
    output: Dict[str, Any] = field(default_factory=dict)
    error: str = ""
    cost: Dict[str, Any] = field(default_factory=dict)
    confirmation: Dict[str, Any] = field(default_factory=dict)
    job_id: str = ""
    checkpoint_id: str = ""
    budget_snapshot: Dict[str, Any] = field(default_factory=dict)
    risk: Dict[str, Any] = field(default_factory=dict)
    approval_request: Dict[str, Any] = field(default_factory=dict)
    related_action_id: str = ""
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    completed_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="tools.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["action_log"],
            "action_id": self.action_id,
            "action_type": self.action_type,
            "status": self.status,
            "tool_name": self.tool_name,
            "input_summary": dict(self.input_summary),
            "input_payload": deepcopy(self.input_payload),
            "output": dict(self.output),
            "error": self.error,
            "cost": dict(self.cost),
            "confirmation": dict(self.confirmation),
            "job_id": self.job_id,
            "checkpoint_id": self.checkpoint_id,
            "budget_snapshot": deepcopy(self.budget_snapshot),
            "risk": deepcopy(self.risk),
            "approval_request": deepcopy(self.approval_request),
            "related_action_id": self.related_action_id,
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class SavedViewRecord:
    """Durable saved-view contract for persistent runtime view state."""

    view_id: str
    name: str
    description: str = ""
    view_type: str = "PERSPECTIVE"
    state: Dict[str, Any] = field(default_factory=dict)
    settings_snapshot: Dict[str, Any] = field(default_factory=dict)
    persistence_scope: Dict[str, Any] = field(default_factory=dict)
    is_placeholder: bool = False
    storage_ref: str = ""
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="views.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["saved_view"],
            "view_id": self.view_id,
            "name": self.name,
            "description": self.description,
            "view_type": self.view_type,
            "state": deepcopy(self.state),
            "settings_snapshot": deepcopy(self.settings_snapshot),
            "persistence_scope": deepcopy(self.persistence_scope),
            "is_placeholder": bool(self.is_placeholder),
            "storage_ref": self.storage_ref,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class ItemRecord:
    """Ephemeral session-scoped runtime item that can be promoted to a vision."""

    item_id: str
    kind: str
    content: str
    title: str = ""
    media_type: str = ""
    data_ref: str = ""
    tags: List[str] = field(default_factory=list)
    related_vision_ids: List[str] = field(default_factory=list)
    related_tool_ids: List[str] = field(default_factory=list)
    session_id: str = ""
    promoted_to_vision_id: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="agent.runtime")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["item_record"],
            "item_id": self.item_id,
            "kind": self.kind,
            "content": self.content,
            "title": self.title,
            "media_type": self.media_type,
            "data_ref": self.data_ref,
            "tags": list(self.tags),
            "related_vision_ids": list(self.related_vision_ids),
            "related_tool_ids": list(self.related_tool_ids),
            "session_id": self.session_id,
            "promoted_to_vision_id": self.promoted_to_vision_id,
            "created_at": self.created_at,
            "provenance": self.provenance.to_dict(),
        }


@dataclass
class RunRecord:
    """Named command run configuration."""

    run_id: str
    name: str
    command: str
    launch_type: str = "terminal"  # retained for compatibility; runs are terminal commands
    setup: str = ""
    on_setup: str = "auto"  # ask | auto | never  (`fora` is stored as auto)
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": "forge_run_v1",
            "run_id": self.run_id,
            "name": self.name,
            "command": self.command,
            "launch_type": self.launch_type,
            "setup": self.setup,
            "on_setup": self.on_setup,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

__all__ = [
    "ActionLogRecord",
    "ItemRecord",
    "RunRecord",
    "SavedViewRecord",
    "WorkItemRecord",
]
