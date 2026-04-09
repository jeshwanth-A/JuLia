"""Response-interaction canvas contract for post-action steering."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional


SCHEMA_NAME = "response_interaction_v1"
RESPONSE_BAR_VIEW_SCHEMA_NAME = "response_bar_view_v1"

RESPONSE_INTERACTION_BLOCK_TYPES_V1: Dict[str, str] = {
    "choice_group": "Single-select or multi-select steering choices.",
    "toggle": "Boolean steering control for lightweight runtime preferences.",
    "config_form": "Small schema-driven configuration form.",
    "image": "Image/media preview block.",
    "model_preview": "3D or model preview block.",
    "video": "Video or time-based media preview block.",
    "workspace_preview": "Workspace-state preview block.",
    "file_preview": "File preview block.",
    "artifact_preview": "Generic work-item, vision, or artifact preview block.",
    "card": "Constrained presentation card.",
    "section": "Section container for grouping blocks.",
    "container": "Layout container for constrained response-bar composition.",
    "tool_approval": "Tool approval block with per-tool approve/deny controls.",
    "text_block": "Rich text block for inline AI explanations.",
    "program_preview": "Program preview block with run/execute semantics.",
}

RESPONSE_INTERACTION_ACTION_TYPES_V1: Dict[str, str] = {
    "continue_with_selection": "Resume JuLia with the current interaction state.",
    "apply_default": "Apply the default interaction state without respecifying the turn.",
    "apply_selection": "Persist a user steering change without resuming the turn yet.",
    "approve_tools": "Approve the listed tools and continue execution.",
    "deny_tools": "Deny the listed tools and continue without them.",
    "submit_with_recommendations": "Submit form with AI-recommended defaults for all unfilled fields.",
}

RESPONSE_INTERACTION_FIELD_TYPES_V1: Dict[str, str] = {
    "string": "Free-form string field.",
    "number": "Numeric field.",
    "boolean": "Boolean field.",
    "choice": "Single-select field.",
    "multi_choice": "Multi-select field.",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _string_list(value: Any) -> List[str]:
    rows: List[str] = []
    if not isinstance(value, list):
        return rows
    seen: set[str] = set()
    for item in value:
        token = str(item or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _deepcopyish(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _deepcopyish(raw) for key, raw in value.items()}
    if isinstance(value, list):
        return [_deepcopyish(item) for item in value]
    return value


@dataclass(frozen=True)
class InteractionOption:
    option_id: str
    label: str
    value: Any = None
    description: str = ""
    selected: bool = False
    disabled: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "option_id": str(self.option_id or "").strip(),
            "label": str(self.label or "").strip(),
            "value": _deepcopyish(self.value),
            "description": str(self.description or ""),
            "selected": bool(self.selected),
            "disabled": bool(self.disabled),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "InteractionOption":
        source = dict(payload or {})
        return cls(
            option_id=str(source.get("option_id", "") or "").strip(),
            label=str(source.get("label", "") or "").strip(),
            value=_deepcopyish(source.get("value")),
            description=str(source.get("description", "") or ""),
            selected=bool(source.get("selected", False)),
            disabled=bool(source.get("disabled", False)),
            metadata=_mapping_to_dict(source.get("metadata")),
        )


@dataclass(frozen=True)
class InteractionField:
    field_id: str
    label: str
    field_type: str = "string"
    value: Any = None
    default: Any = None
    recommendation: Any = None
    required: bool = False
    description: str = ""
    placeholder: str = ""
    options: List[InteractionOption] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "field_id": str(self.field_id or "").strip(),
            "label": str(self.label or "").strip(),
            "field_type": str(self.field_type or "string"),
            "value": _deepcopyish(self.value),
            "default": _deepcopyish(self.default),
            "recommendation": _deepcopyish(self.recommendation),
            "required": bool(self.required),
            "description": str(self.description or ""),
            "placeholder": str(self.placeholder or ""),
            "options": [item.to_dict() for item in self.options],
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "InteractionField":
        source = dict(payload or {})
        return cls(
            field_id=str(source.get("field_id", "") or "").strip(),
            label=str(source.get("label", "") or "").strip(),
            field_type=str(source.get("field_type", "string") or "string"),
            value=_deepcopyish(source.get("value")),
            default=_deepcopyish(source.get("default")),
            recommendation=_deepcopyish(source.get("recommendation")),
            required=bool(source.get("required", False)),
            description=str(source.get("description", "") or ""),
            placeholder=str(source.get("placeholder", "") or ""),
            options=[
                InteractionOption.from_dict(item)
                for item in list(source.get("options") or [])
                if isinstance(item, Mapping)
            ],
            metadata=_mapping_to_dict(source.get("metadata")),
        )


@dataclass(frozen=True)
class InteractionAction:
    action_id: str
    label: str
    action_type: str = "continue_with_selection"
    prompt: str = ""
    state_patch: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_id": str(self.action_id or "").strip(),
            "label": str(self.label or "").strip(),
            "action_type": str(self.action_type or "continue_with_selection"),
            "prompt": str(self.prompt or ""),
            "state_patch": _mapping_to_dict(self.state_patch),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "InteractionAction":
        source = dict(payload or {})
        return cls(
            action_id=str(source.get("action_id", "") or "").strip(),
            label=str(source.get("label", "") or "").strip(),
            action_type=str(
                source.get("action_type", "continue_with_selection")
                or "continue_with_selection"
            ),
            prompt=str(source.get("prompt", "") or ""),
            state_patch=_mapping_to_dict(source.get("state_patch")),
            metadata=_mapping_to_dict(source.get("metadata")),
        )


@dataclass(frozen=True)
class InteractionBlock:
    block_id: str
    block_type: str
    label: str = ""
    description: str = ""
    state_key: Optional[str] = None
    mode: str = ""
    value: Any = None
    options: List[InteractionOption] = field(default_factory=list)
    fields: List[InteractionField] = field(default_factory=list)
    media: Dict[str, Any] = field(default_factory=dict)
    children: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "block_id": str(self.block_id or "").strip(),
            "block_type": str(self.block_type or "").strip(),
            "label": str(self.label or ""),
            "description": str(self.description or ""),
            "state_key": str(self.state_key or "").strip() or None,
            "mode": str(self.mode or ""),
            "value": _deepcopyish(self.value),
            "options": [item.to_dict() for item in self.options],
            "fields": [item.to_dict() for item in self.fields],
            "media": dict(self.media),
            "children": list(self.children),
            "metadata": dict(self.metadata),
        }
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "InteractionBlock":
        source = dict(payload or {})
        return cls(
            block_id=str(source.get("block_id", "") or "").strip(),
            block_type=str(source.get("block_type", "") or "").strip(),
            label=str(source.get("label", "") or ""),
            description=str(source.get("description", "") or ""),
            state_key=(
                str(source.get("state_key", "") or "").strip() or None
                if source.get("state_key") is not None
                else None
            ),
            mode=str(source.get("mode", "") or ""),
            value=_deepcopyish(source.get("value")),
            options=[
                InteractionOption.from_dict(item)
                for item in list(source.get("options") or [])
                if isinstance(item, Mapping)
            ],
            fields=[
                InteractionField.from_dict(item)
                for item in list(source.get("fields") or [])
                if isinstance(item, Mapping)
            ],
            media=_mapping_to_dict(source.get("media")),
            children=_string_list(source.get("children")),
            metadata=_mapping_to_dict(source.get("metadata")),
        )


@dataclass(frozen=True)
class ResponseBarView:
    region: str = "response_bar"
    layout: List[Dict[str, Any]] = field(default_factory=list)
    workspace_state_refs: List[str] = field(default_factory=list)
    workspace_preview_refs: List[str] = field(default_factory=list)
    saved_view_refs: List[str] = field(default_factory=list)
    viewport_preview_refs: List[str] = field(default_factory=list)
    reload_behavior: str = "rehydrate"
    relaunch_behavior: str = "rehydrate"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RESPONSE_BAR_VIEW_SCHEMA_NAME,
            "region": str(self.region or "response_bar"),
            "layout": [_deepcopyish(item) for item in self.layout],
            "workspace_state_refs": list(self.workspace_state_refs),
            "workspace_preview_refs": list(self.workspace_preview_refs),
            "saved_view_refs": list(self.saved_view_refs),
            "viewport_preview_refs": list(self.viewport_preview_refs),
            "reload_behavior": str(self.reload_behavior or "rehydrate"),
            "relaunch_behavior": str(self.relaunch_behavior or "rehydrate"),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseBarView":
        source = dict(payload or {})
        layout = source.get("layout")
        return cls(
            region=str(source.get("region", "response_bar") or "response_bar"),
            layout=[
                _mapping_to_dict(item)
                for item in list(layout or [])
                if isinstance(item, Mapping)
            ],
            workspace_state_refs=_string_list(source.get("workspace_state_refs")),
            workspace_preview_refs=_string_list(source.get("workspace_preview_refs")),
            saved_view_refs=_string_list(source.get("saved_view_refs")),
            viewport_preview_refs=_string_list(source.get("viewport_preview_refs")),
            reload_behavior=str(
                source.get("reload_behavior", "rehydrate") or "rehydrate"
            ),
            relaunch_behavior=str(
                source.get("relaunch_behavior", "rehydrate") or "rehydrate"
            ),
            metadata=_mapping_to_dict(source.get("metadata")),
        )


@dataclass(frozen=True)
class ResponseInteractionCanvas:
    canvas_id: str
    session_id: str = ""
    turn_id: str = ""
    work_item_id: Optional[str] = None
    work_item_ref: Optional[str] = None
    status: str = "ready"
    title: str = ""
    subtitle: str = ""
    blocks: List[InteractionBlock] = field(default_factory=list)
    actions: List[InteractionAction] = field(default_factory=list)
    state: Dict[str, Any] = field(default_factory=dict)
    recommended_state: Dict[str, Any] = field(default_factory=dict)
    response_bar: ResponseBarView = field(default_factory=ResponseBarView)
    interaction_phase: str = "continuation"
    metadata: Dict[str, Any] = field(default_factory=dict)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "canvas_id": str(self.canvas_id or "").strip(),
            "session_id": str(self.session_id or ""),
            "turn_id": str(self.turn_id or ""),
            "work_item_id": (
                str(self.work_item_id or "").strip() or None
                if self.work_item_id is not None
                else None
            ),
            "work_item_ref": (
                str(self.work_item_ref or "").strip() or None
                if self.work_item_ref is not None
                else None
            ),
            "status": str(self.status or "ready"),
            "title": str(self.title or ""),
            "subtitle": str(self.subtitle or ""),
            "blocks": [item.to_dict() for item in self.blocks],
            "actions": [item.to_dict() for item in self.actions],
            "state": _mapping_to_dict(self.state),
            "recommended_state": _mapping_to_dict(self.recommended_state),
            "response_bar": self.response_bar.to_dict(),
            "interaction_phase": str(self.interaction_phase or "continuation"),
            "rehydrate": {
                "canvas_id": str(self.canvas_id or "").strip(),
                "session_id": str(self.session_id or ""),
                "turn_id": str(self.turn_id or ""),
                "work_item_id": (
                    str(self.work_item_id or "").strip() or None
                    if self.work_item_id is not None
                    else None
                ),
                "work_item_ref": (
                    str(self.work_item_ref or "").strip() or None
                    if self.work_item_ref is not None
                    else None
                ),
                "mode": "reload_and_relaunch",
            },
            "metadata": dict(self.metadata),
            "updated_at": str(self.updated_at or _utc_now()),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ResponseInteractionCanvas":
        source = dict(payload or {})
        turn_id = str(source.get("turn_id", "") or "").strip()
        session_id = str(source.get("session_id", "") or "").strip()
        work_item_id = str(source.get("work_item_id", "") or "").strip() or None
        work_item_ref = str(source.get("work_item_ref", "") or "").strip() or None
        raw_rehydrate = source.get("rehydrate")
        rehydrate = dict(raw_rehydrate) if isinstance(raw_rehydrate, Mapping) else {}
        if not session_id:
            session_id = _optional_text(rehydrate.get("session_id"))
        if not turn_id:
            turn_id = _optional_text(rehydrate.get("turn_id"))
        if not work_item_id:
            work_item_id = _optional_text(rehydrate.get("work_item_id")) or None
        if not work_item_ref:
            work_item_ref = _optional_text(rehydrate.get("work_item_ref")) or None
        canvas_id = str(source.get("canvas_id", "") or "").strip()
        if not canvas_id:
            canvas_id = _optional_text(rehydrate.get("canvas_id"))
        if not canvas_id:
            basis = (
                work_item_id or work_item_ref or turn_id or session_id or "response_bar"
            )
            canvas_id = f"canvas.{basis}"
        raw_response_bar = source.get("response_bar")
        return cls(
            canvas_id=canvas_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
            status=str(source.get("status", "ready") or "ready"),
            title=str(source.get("title", "") or ""),
            subtitle=str(source.get("subtitle", "") or ""),
            blocks=[
                InteractionBlock.from_dict(item)
                for item in list(source.get("blocks") or [])
                if isinstance(item, Mapping)
            ],
            actions=[
                InteractionAction.from_dict(item)
                for item in list(source.get("actions") or [])
                if isinstance(item, Mapping)
            ],
            state=_mapping_to_dict(source.get("state")),
            recommended_state=_mapping_to_dict(source.get("recommended_state")),
            response_bar=(
                ResponseBarView.from_dict(raw_response_bar)
                if isinstance(raw_response_bar, Mapping)
                else ResponseBarView()
            ),
            interaction_phase=str(
                source.get("interaction_phase", "continuation") or "continuation"
            ),
            metadata=_mapping_to_dict(source.get("metadata")),
            updated_at=str(source.get("updated_at", "") or _utc_now()),
        )


def normalize_response_interaction_payload(
    value: Any,
    *,
    session_id: str = "",
    turn_id: str = "",
    work_item_id: str | None = None,
    work_item_ref: str | None = None,
) -> Dict[str, Any]:
    """Normalize arbitrary values into the frozen response-interaction shape."""

    if value is None:
        return {}
    payload = value.to_dict() if hasattr(value, "to_dict") else _mapping_to_dict(value)
    if not payload:
        return {}
    canvas = ResponseInteractionCanvas.from_dict(payload)
    if session_id and not canvas.session_id:
        payload["session_id"] = session_id
    if turn_id and not canvas.turn_id:
        payload["turn_id"] = turn_id
    if work_item_id and not canvas.work_item_id:
        payload["work_item_id"] = work_item_id
    if work_item_ref and not canvas.work_item_ref:
        payload["work_item_ref"] = work_item_ref
    if not payload.get("canvas_id"):
        basis = work_item_id or work_item_ref or turn_id or session_id or "response_bar"
        payload["canvas_id"] = f"canvas.{basis}"
    return ResponseInteractionCanvas.from_dict(payload).to_dict()


__all__ = [
    "InteractionAction",
    "InteractionBlock",
    "InteractionField",
    "InteractionOption",
    "RESPONSE_BAR_VIEW_SCHEMA_NAME",
    "RESPONSE_INTERACTION_ACTION_TYPES_V1",
    "RESPONSE_INTERACTION_BLOCK_TYPES_V1",
    "RESPONSE_INTERACTION_FIELD_TYPES_V1",
    "ResponseBarView",
    "ResponseInteractionCanvas",
    "SCHEMA_NAME",
    "normalize_response_interaction_payload",
]
