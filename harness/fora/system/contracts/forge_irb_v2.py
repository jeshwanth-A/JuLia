"""Forge IRB v2 contract helpers.

The IRB v2 surface replaces the older response-interaction canvas for new
turns while the persistence layer still stores the active canvas in the legacy
work-item field until the later cleanup phase.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, Mapping


SCHEMA_NAME = "forge_irb_v2"
ENVELOPE_SCHEMA_NAME = "forge_irb_envelope_v1"

# Control policy on the human layer ABOVE hierarchy (not agent roles).
IRB_MODES = {"forge_chooses", "i_choose"}

# Artifact lifecycle. "auto_submitted" = Forge chooses filled+sent; still editable.
IRB_STATUSES = {
    "waiting",        # I choose: open, needs first submit
    "open",           # alias of waiting
    "filled",         # recommendations applied, not yet submitted (I choose)
    "auto_submitted", # Forge chooses: filled + auto-sent; visible + editable
    "submitted",      # user (or resubmit) sent answer to top of hierarchy
    "continued",      # hierarchy continued after submit (compat)
    "blocked",        # mandatory gate (e.g. tool approval)
    "paused",
    "nonstop_active",
}

# Primary decision field types the LLM should use for form shape.
IRB_PRIMARY_FIELD_TYPES = {"choose", "configuration", "toggle"}

IRB_BLOCK_TYPES = {
    "text",
    "resource",
    "choose",          # options
    "toggle",          # on/off
    "configuration",   # enter value(s)
    "tool_approval",   # special-case decision ask
    "action_truth",
    "continuation",
    "capability_resolution",
}
IRB_ACTION_TYPES = {
    "apply_state",
    "fill_with_recommendations",
    "submit_and_continue",
    "continue",
    "open_resource",
    "approve_tools",
    "deny_tools",
    "pause",
    "stop",
    "retry",
    "verify",
    "start_nonstop",
    "switch_agent_mode",
    "configure",
    "create_tool",
    "search_store",
    "adjust_capabilities",
    "use_tool",
}
IRB_RESOURCE_KINDS = {"file", "tool", "runnable_file", "option"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    rows: list[str] = []
    seen: set[str] = set()
    for item in value:
        token = str(item or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _deepcopyish(value: Any) -> Any:
    return deepcopy(value)


def _mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    aliases = {
        "agent_choose": "forge_chooses",
        "forge_choose": "forge_chooses",
        "user_choose": "i_choose",
    }
    token = aliases.get(token, token)
    return token if token in IRB_MODES else "forge_chooses"


def _status(value: Any, *, fallback: str = "waiting") -> str:
    token = str(value or "").strip().lower()
    if token == "ready":
        token = "filled"
    if token == "open":
        token = "waiting"
    return token if token in IRB_STATUSES else fallback


def _positive_int(value: Any, *, default: int = 0) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def irb_is_editable(status: Any) -> bool:
    """Artifacts stay editable after auto-submit / submit so user can revise."""
    token = _status(status, fallback="waiting")
    return token not in {"paused"}  # only hard-paused freezes; everything else editable


def _block_type(value: Any) -> str:
    token = str(value or "").strip().lower()
    return token if token in IRB_BLOCK_TYPES else "text"


def _action_type(value: Any) -> str:
    token = str(value or "").strip().lower()
    aliases = {
        "continue_with_selection": "submit_and_continue",
        "apply_selection": "apply_state",
        "apply_default": "fill_with_recommendations",
        "submit_with_recommendations": "fill_with_recommendations",
    }
    token = aliases.get(token, token)
    return token if token in IRB_ACTION_TYPES else "apply_state"


def normalize_forge_irb_state(value: Any) -> Dict[str, Any]:
    source = _mapping_to_dict(value)
    configuration = _mapping_to_dict(source.get("configuration"))
    choices = _mapping_to_dict(source.get("choices"))
    toggles = {
        str(key): bool(raw)
        for key, raw in _mapping_to_dict(source.get("toggles")).items()
    }
    approvals = {
        str(key): (
            str(raw).strip().lower()
            if str(raw).strip().lower() in {"approved", "denied", "pending"}
            else "pending"
        )
        for key, raw in _mapping_to_dict(source.get("tool_approvals")).items()
    }

    for key in (
        "selected_route_id",
        "next_move",
        "response_detail",
        "refinement_focus",
        "capability_selection",
        "continuation_mode",
        "control_policy",
        "preserve_inferred_defaults",
    ):
        if key in source and key not in configuration:
            configuration[key] = _deepcopyish(source.get(key))

    runnable_refs = _string_list(source.get("selected_runnable_file_refs"))
    legacy_program_refs = _string_list(source.get("selected_program_refs"))
    if not runnable_refs:
        runnable_refs = legacy_program_refs

    selected_model_token = _optional_text(source.get("selected_model_token")) or None
    return {
        "selected_file_refs": _string_list(source.get("selected_file_refs")),
        "selected_tool_ids": _string_list(source.get("selected_tool_ids")),
        "selected_runnable_file_refs": runnable_refs,
        "selected_program_refs": legacy_program_refs or runnable_refs,
        "selected_resource_ids": _string_list(source.get("selected_resource_ids")),
        "selected_model_token": selected_model_token,
        "choices": {
            str(key): _deepcopyish(raw) for key, raw in choices.items()
        },
        "toggles": toggles,
        "configuration": {
            str(key): _deepcopyish(raw) for key, raw in configuration.items()
        },
        "tool_approvals": approvals,
        "user_note": str(source.get("user_note", "") or ""),
    }


def merge_forge_irb_state(
    base: Mapping[str, Any] | None,
    *patches: Mapping[str, Any] | None,
) -> Dict[str, Any]:
    state = normalize_forge_irb_state(base)
    for raw_patch in patches:
        raw = _mapping_to_dict(raw_patch)
        patch = normalize_forge_irb_state(raw_patch)
        for key in (
            "selected_file_refs",
            "selected_tool_ids",
            "selected_runnable_file_refs",
            "selected_program_refs",
            "selected_resource_ids",
        ):
            # Explicit empty lists in the raw patch must clear the field
            # (e.g. protocol "Retry as text" clears selected tools).
            if key in raw:
                state[key] = list(patch.get(key) or [])
            elif patch.get(key):
                state[key] = list(patch[key])
        if "selected_model_token" in raw or patch.get("selected_model_token"):
            state["selected_model_token"] = patch.get("selected_model_token")
        for key in ("choices", "toggles", "configuration", "tool_approvals"):
            state[key] = {**_mapping_to_dict(state.get(key)), **patch.get(key, {})}
        if "user_note" in raw or patch.get("user_note"):
            state["user_note"] = str(patch.get("user_note") or "")
    return normalize_forge_irb_state(state)


def fill_forge_irb_recommendations(
    state: Mapping[str, Any] | None,
    recommended_state: Mapping[str, Any] | None,
) -> Dict[str, Any]:
    current = normalize_forge_irb_state(state)
    recommended = normalize_forge_irb_state(recommended_state)
    filled = normalize_forge_irb_state(current)
    for key in (
        "selected_file_refs",
        "selected_tool_ids",
        "selected_runnable_file_refs",
        "selected_program_refs",
        "selected_resource_ids",
    ):
        if not filled.get(key) and recommended.get(key):
            filled[key] = list(recommended[key])
    if not filled.get("selected_model_token") and recommended.get(
        "selected_model_token"
    ):
        filled["selected_model_token"] = recommended["selected_model_token"]
    for key in ("choices", "toggles", "configuration", "tool_approvals"):
        current_section = _mapping_to_dict(filled.get(key))
        for item_key, item_value in _mapping_to_dict(recommended.get(key)).items():
            if item_key not in current_section or current_section.get(item_key) in (
                "",
                None,
                [],
                {},
            ):
                current_section[item_key] = _deepcopyish(item_value)
        filled[key] = current_section
    if not filled.get("user_note") and recommended.get("user_note"):
        filled["user_note"] = str(recommended["user_note"])
    return normalize_forge_irb_state(filled)


def normalize_forge_irb_block(value: Any) -> Dict[str, Any]:
    source = _mapping_to_dict(value)
    block_type = _block_type(source.get("block_type"))
    payload: Dict[str, Any] = {
        "block_id": _optional_text(source.get("block_id")) or f"block.{block_type}",
        "block_type": block_type,
        "label": str(source.get("label", "") or ""),
        "description": str(source.get("description", "") or ""),
        "state_key": _optional_text(source.get("state_key")) or None,
        "required": bool(source.get("required", False)),
        "disabled": bool(source.get("disabled", False)),
        "metadata": _mapping_to_dict(source.get("metadata")),
    }
    for key in (
        "text",
        "tone",
        "resource_ids",
        "display",
        "allowed_kinds",
        "empty_text",
        "selection",
        "options",
        "default_value",
        "recommendation",
        "fields",
        "approval_id",
        "tools",
        "policy",
        "allow_partial_approval",
    ):
        if key in source:
            payload[key] = _deepcopyish(source[key])
    if block_type == "resource":
        payload["resource_ids"] = _string_list(payload.get("resource_ids"))
        payload["display"] = str(payload.get("display") or "chips")
    if block_type == "choose":
        payload["selection"] = str(payload.get("selection") or "single")
        payload["options"] = [
            _mapping_to_dict(item)
            for item in list(payload.get("options") or [])
            if isinstance(item, Mapping)
        ]
    if block_type == "configuration":
        payload["fields"] = [
            _mapping_to_dict(item)
            for item in list(payload.get("fields") or [])
            if isinstance(item, Mapping)
        ]
    if block_type == "tool_approval":
        payload["tools"] = [
            _mapping_to_dict(item)
            for item in list(payload.get("tools") or [])
            if isinstance(item, Mapping)
        ]
        payload["policy"] = _mapping_to_dict(payload.get("policy"))
        payload["allow_partial_approval"] = bool(
            payload.get("allow_partial_approval", False)
        )
    return payload


def normalize_forge_irb_action(value: Any) -> Dict[str, Any]:
    source = _mapping_to_dict(value)
    action_type = _action_type(source.get("action_type"))
    return {
        "action_id": _optional_text(source.get("action_id"))
        or f"action.{action_type}",
        "action_type": action_type,
        "label": str(source.get("label", "") or action_type.replace("_", " ").title()),
        "disabled": bool(source.get("disabled", False)),
        "primary": bool(source.get("primary", False)),
        "state_patch": normalize_forge_irb_state(source.get("state_patch"))
        if isinstance(source.get("state_patch"), Mapping)
        else {},
        "resource_id": _optional_text(source.get("resource_id")) or None,
        "metadata": _mapping_to_dict(source.get("metadata")),
    }


def normalize_forge_irb_resource(value: Any) -> Dict[str, Any]:
    source = _mapping_to_dict(value)
    kind = str(source.get("kind", "") or "").strip()
    if kind not in IRB_RESOURCE_KINDS:
        kind = "file"
    resource_id = _optional_text(source.get("resource_id")) or f"{kind}.unknown"
    payload: Dict[str, Any] = {
        "resource_id": resource_id,
        "kind": kind,
        "project_id": _optional_text(source.get("project_id")),
        "label": str(source.get("label", "") or resource_id),
        "subtitle": str(source.get("subtitle", "") or ""),
        "description": str(source.get("description", "") or ""),
        "status": str(source.get("status", "") or "available"),
        "preview": str(source.get("preview", "") or ""),
        "tags": _string_list(source.get("tags")),
        "open": _mapping_to_dict(source.get("open")),
        "metadata": _mapping_to_dict(source.get("metadata")),
    }
    if kind in source and isinstance(source.get(kind), Mapping):
        payload[kind] = _mapping_to_dict(source.get(kind))
    elif kind == "runnable_file" and isinstance(source.get("runnable_file"), Mapping):
        payload["runnable_file"] = _mapping_to_dict(source.get("runnable_file"))
    elif kind == "file" and isinstance(source.get("file"), Mapping):
        payload["file"] = _mapping_to_dict(source.get("file"))
    elif kind == "tool" and isinstance(source.get("tool"), Mapping):
        payload["tool"] = _mapping_to_dict(source.get("tool"))
    return payload


def normalize_forge_irb_payload(
    value: Any,
    *,
    project_id: str = "",
    session_id: str = "",
    turn_id: str = "",
    work_item_id: str | None = None,
    work_item_ref: str | None = None,
) -> Dict[str, Any]:
    if value is None:
        return {}
    payload = value.to_dict() if hasattr(value, "to_dict") else _mapping_to_dict(value)
    if not payload:
        return {}

    source = dict(payload)
    metadata = _mapping_to_dict(source.get("metadata"))
    legacy_rehydrate = _mapping_to_dict(source.get("rehydrate"))
    now = _utc_now()
    effective_project_id = (
        _optional_text(project_id)
        or _optional_text(source.get("project_id"))
        or _optional_text(metadata.get("project_id"))
    )
    effective_session_id = (
        _optional_text(session_id)
        or _optional_text(source.get("session_id"))
        or _optional_text(legacy_rehydrate.get("session_id"))
    )
    effective_turn_id = (
        _optional_text(turn_id)
        or _optional_text(source.get("turn_id"))
        or _optional_text(legacy_rehydrate.get("turn_id"))
    )
    effective_work_item_id = (
        _optional_text(work_item_id)
        or _optional_text(source.get("work_item_id"))
        or _optional_text(legacy_rehydrate.get("work_item_id"))
        or None
    )
    effective_work_item_ref = (
        _optional_text(work_item_ref)
        or _optional_text(source.get("work_item_ref"))
        or _optional_text(legacy_rehydrate.get("work_item_ref"))
        or None
    )
    irb_id = (
        _optional_text(source.get("irb_id"))
        or _optional_text(source.get("canvas_id"))
        or _optional_text(legacy_rehydrate.get("canvas_id"))
        or f"irb.{effective_work_item_id or effective_turn_id or effective_session_id or 'current'}"
    )
    mode = _mode(source.get("mode") or metadata.get("query_mode"))
    state = normalize_forge_irb_state(source.get("state"))
    recommended_state = normalize_forge_irb_state(source.get("recommended_state"))
    continuity = {
        "project_id": effective_project_id,
        "session_id": effective_session_id,
        "turn_id": effective_turn_id or None,
        "work_item_id": effective_work_item_id,
        "work_item_ref": effective_work_item_ref,
        "selected_model_token": state.get("selected_model_token")
        or recommended_state.get("selected_model_token"),
        "selected_file_refs": list(state.get("selected_file_refs") or []),
        "selected_tool_ids": list(state.get("selected_tool_ids") or []),
        "selected_runnable_file_refs": list(
            state.get("selected_runnable_file_refs") or []
        ),
        "action_id": _optional_text(source.get("action_id")) or None,
        "source_irb_id": _optional_text(source.get("source_irb_id")) or None,
        "source_turn_id": _optional_text(source.get("source_turn_id")) or None,
        "source_message_id": _optional_text(source.get("source_message_id")) or None,
        "canvas_source": str(source.get("canvas_source", "") or "turn"),
    }
    continuity.update(_mapping_to_dict(source.get("continuity")))
    continuity["project_id"] = _optional_text(continuity.get("project_id")) or effective_project_id
    continuity["session_id"] = _optional_text(continuity.get("session_id")) or effective_session_id
    continuity["turn_id"] = _optional_text(continuity.get("turn_id")) or effective_turn_id or None
    continuity["work_item_id"] = _optional_text(continuity.get("work_item_id")) or effective_work_item_id
    continuity["work_item_ref"] = _optional_text(continuity.get("work_item_ref")) or effective_work_item_ref
    continuity["selected_file_refs"] = _string_list(continuity.get("selected_file_refs"))
    continuity["selected_tool_ids"] = _string_list(continuity.get("selected_tool_ids"))
    continuity["selected_runnable_file_refs"] = _string_list(
        continuity.get("selected_runnable_file_refs")
    )

    status = _status(source.get("status"), fallback="waiting")
    sequence = _positive_int(
        source.get("sequence")
        or source.get("session_index")
        or metadata.get("irb_sequence")
        or metadata.get("session_index"),
        default=0,
    )
    revision = max(
        0,
        _positive_int(source.get("revision") or metadata.get("irb_revision"), default=0),
    )
    # Target of submit is always top of hierarchy (human layer re-enters root).
    target = _optional_text(source.get("target") or metadata.get("target")) or "hierarchy_top"

    if sequence and not metadata.get("irb_sequence"):
        metadata = {**metadata, "irb_sequence": sequence}
    if revision and not metadata.get("irb_revision"):
        metadata = {**metadata, "irb_revision": revision}
    metadata = {
        **metadata,
        "artifact_kind": "irb",
        "editable": irb_is_editable(status),
        "target": target,
    }

    return {
        "schema": SCHEMA_NAME,
        "irb_id": irb_id,
        "project_id": effective_project_id,
        "session_id": effective_session_id,
        "turn_id": effective_turn_id or None,
        "work_item_id": effective_work_item_id,
        "work_item_ref": effective_work_item_ref,
        # Session artifact number: IRB #1, #2, … (0 means unassigned/legacy)
        "sequence": sequence,
        "session_index": sequence,
        "revision": revision,
        "target": target,
        "mode": mode,
        "status": status,
        "title": str(source.get("title", "") or ""),
        "summary": str(source.get("summary") or source.get("subtitle") or ""),
        "blocks": [
            normalize_forge_irb_block(item)
            for item in list(source.get("blocks") or [])
            if isinstance(item, Mapping)
        ],
        "actions": [
            normalize_forge_irb_action(item)
            for item in list(source.get("actions") or [])
            if isinstance(item, Mapping)
        ],
        "state": state,
        "recommended_state": recommended_state,
        "resources": [
            normalize_forge_irb_resource(item)
            for item in list(source.get("resources") or [])
            if isinstance(item, Mapping)
        ],
        "continuity": continuity,
        "governance": (
            _mapping_to_dict(source.get("governance"))
            if isinstance(source.get("governance"), Mapping)
            else None
        ),
        "source": {
            "kind": str(_mapping_to_dict(source.get("source")).get("kind") or "turn"),
            "source_id": str(
                _mapping_to_dict(source.get("source")).get("source_id")
                or effective_turn_id
                or ""
            ),
            "metadata": _mapping_to_dict(
                _mapping_to_dict(source.get("source")).get("metadata")
            ),
        },
        "created_at": str(source.get("created_at", "") or now),
        "updated_at": str(source.get("updated_at", "") or now),
        "metadata": metadata,
    }


def forge_irb_envelope(
    *,
    irb: Mapping[str, Any] | None,
    project_id: str = "",
    session_id: str = "",
    turn_id: str | None = None,
    work_item_id: str | None = None,
    work_item_ref: str | None = None,
    action_id: str | None = None,
    continuation: Mapping[str, Any] | None = None,
    error: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    normalized_irb = normalize_forge_irb_payload(
        irb,
        project_id=project_id,
        session_id=session_id,
        turn_id=turn_id or "",
        work_item_id=work_item_id,
        work_item_ref=work_item_ref,
    )
    effective_project_id = (
        _optional_text(project_id)
        or _optional_text(normalized_irb.get("project_id"))
    )
    effective_session_id = (
        _optional_text(session_id)
        or _optional_text(normalized_irb.get("session_id"))
    )
    return {
        "schema": ENVELOPE_SCHEMA_NAME,
        "project_id": effective_project_id,
        "session_id": effective_session_id,
        "turn_id": _optional_text(turn_id) or normalized_irb.get("turn_id") or None,
        "work_item_id": _optional_text(work_item_id)
        or normalized_irb.get("work_item_id")
        or None,
        "work_item_ref": _optional_text(work_item_ref)
        or normalized_irb.get("work_item_ref")
        or None,
        "action_id": _optional_text(action_id) or None,
        "irb": normalized_irb or None,
        "continuation": dict(continuation or {}) if continuation else None,
        "error": dict(error or {}) if error else None,
    }


__all__ = [
    "ENVELOPE_SCHEMA_NAME",
    "IRB_ACTION_TYPES",
    "IRB_BLOCK_TYPES",
    "IRB_MODES",
    "IRB_PRIMARY_FIELD_TYPES",
    "IRB_RESOURCE_KINDS",
    "IRB_STATUSES",
    "SCHEMA_NAME",
    "fill_forge_irb_recommendations",
    "forge_irb_envelope",
    "irb_is_editable",
    "merge_forge_irb_state",
    "normalize_forge_irb_action",
    "normalize_forge_irb_block",
    "normalize_forge_irb_payload",
    "normalize_forge_irb_resource",
    "normalize_forge_irb_state",
]
