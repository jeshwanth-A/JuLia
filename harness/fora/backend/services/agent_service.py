"""Agent service wrapper."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import ExitStack, nullcontext
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
import re
import threading
from typing import Any, Callable, Dict
from uuid import uuid4

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.multi_agent_service import MultiAgentRunService
from harness.fora.backend.services.query_attachment_service import (
    enrich_query_context_with_attachment_parts,
)
from harness.fora.backend.services.super_multi_agent_service import SuperMultiAgentRunService

try:
    from agents import AgentContext, AgentDefinition
    from system import CapabilityEnvelope
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from agents import AgentContext, AgentDefinition
    from system import CapabilityEnvelope

from system.contracts.response_interaction_v1 import (
    InteractionAction,
    InteractionBlock,
    InteractionField,
    InteractionOption,
    normalize_response_interaction_payload,
)
from system.contracts.forge_irb_v2 import (
    fill_forge_irb_recommendations,
    forge_irb_envelope,
    irb_is_editable,
    merge_forge_irb_state,
    normalize_forge_irb_payload,
    normalize_forge_irb_state,
)
from system.contracts.runtime_axes_v1 import (
    capability_selection_to_execution_mode,
    control_policy_to_query_mode,
    normalize_agent_structure_mode,
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.contracts.turn_state_v1 import TurnStatus
from system.kernel.presentation_composer import PresentationComposer
from system.kernel.proposal_manager import ProposalManager
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_kernel import TurnKernel, bounded_record_copy
from system.kernel.turn_orchestrator import TurnOrchestrator
from system.storage.context_store import (
    ContextStore,
    extract_project_id_from_storage_ref,
)

# Tools that may run side by side within one project: they touch only the
# files they name, the network, or a run's own process. Every other tool
# (inventory, visions, settings, plugins, agents...) writes shared JSON stores
# and still runs one at a time per project (runtime.serial_tool_lock).
PARALLEL_SAFE_TOOLS = frozenset(
    {
        "read_file",
        "list_dir",
        "find_files",
        "search_code",
        "search_replace",
        "write_file",
        "run_script",
        "web_search",
        "read_url",
        "get_run_status",
        "list_runs",
        "self_read",
    }
)

_MODEL_MUTATING_TOOLS = {
    "set_parameter",
    "suggest_parameter_fix",
    "suggest_param_fix",
    "generate_model",
}

_INTERACTION_STATE_DEFAULTS = {
    "preserve_inferred_defaults": True,
    "response_detail": "balanced",
    "refinement_focus": "",
}
_WORK_MODES = {"build", "plan"}
_IRB_RESPONSE_SURFACE_MODES = {"irb", "debug", "advanced", "full"}
_PROTOCOL_FAILURE_INSPECTION_PATHS = (
    "agents/implementations/react/react_loop.py",
    "dev/backend/services/agent_service.py",
    "agents/implementations/react/prompt_builder.py",
)
_PROTOCOL_SELF_REPAIR_REQUEST_RE = re.compile(
    r"\b(?:fix|repair|retry|continue|resume|debug|inspect|patch)\b|"
    r"\btry\s+again\b|\bdo\s+it\b",
    re.IGNORECASE,
)
_PROTOCOL_SELF_REPAIR_NEGATION_RE = re.compile(
    r"\b(?:do\s+not|don't|dont)\s+(?:fix|repair|retry|continue|resume|debug|inspect|patch)\b|"
    r"\b(?:without|no)\s+tools?\b|\b(?:just|only)\s+explain\b",
    re.IGNORECASE,
)
_TOOL_CONTROL_MARKER_RE = re.compile(r"\bTOOL_(?:CALLS|RESULTS)\s*:?", re.IGNORECASE)
_BARE_TOOL_STATUS_RE = re.compile(
    r"^\s*`?[A-Za-z][\w.-]*`?\s*:\s*"
    r"(?:ok|done|success|successful|completed|failed|error)\s*[.!]?\s*$",
    re.IGNORECASE,
)


def _normalize_session_id(value: Any) -> str:
    token = str(value or "").strip()
    return token or "session.anonymous"


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _single_line_text(value: Any, *, limit: int = 160) -> str:
    return " ".join(str(value or "").split())[: max(1, int(limit))]


def _first_present(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def resolve_project_doc_fields(
    project_state: Any,
    *,
    profile_instructions: str = "",
    ctx_instructions: str = "",
) -> Dict[str, str]:
    """Resolve the living project docs that ride every brief.

    Precedence: the model-maintained state (auto-updated living doc)
    wins, then the seeded profile conventions, then a session
    override. Goals and work-state live only in state.
    """
    state = project_state if isinstance(project_state, Mapping) else {}
    return {
        "project_instructions": _optional_text(
            _first_present(
                _optional_text(state.get("project_instructions")) or None,
                _optional_text(profile_instructions) or None,
                _optional_text(ctx_instructions) or None,
            )
        ),
        "project_goals": _optional_text(state.get("project_goals")),
        "work_state": _optional_text(state.get("work_state")),
    }


PLUGIN_HAND_LINES = {
    "github": (
        "Plugin #github is ON: Repos, issues, PRs, commits, branches, actions."
    ),
    "figma": (
        "Plugin #figma is ON: live canvas + native Comment Tool pins. "
        "The Figma PAT is already in Plugins (right rail) — never ask the human "
        "to paste a token or file URL in chat. For comments, call figma_get_comments "
        "with no file_key (uses the open Fora Bridge file / plugin default). "
        "Pins are not canvas layers. If file_key is empty, tell the user to close "
        "and re-run Fora Bridge so the private fileKey API loads — do not skip comments."
    ),
    "sentry": (
        "Plugin #sentry is ON: Projects, issues, crash events, stack traces."
    ),
}


def _read_figma_plugin_status(runtime: Any = None) -> Dict[str, Any]:
    token_set = False
    default_file_key = ""
    settings = None
    if runtime is not None:
        settings = getattr(runtime, "settings_registry", None)
        if settings is None:
            plugin_manager = getattr(runtime, "plugin_manager", None)
            settings = getattr(plugin_manager, "settings_registry", None)
    getter = getattr(settings, "get", None)
    if callable(getter):
        try:
            token_set = bool(str(getter("plugin.figma.token", "") or "").strip())
        except Exception:
            token_set = False
        try:
            default_file_key = str(getter("plugin.figma.default_file_key", "") or "").strip()
        except Exception:
            default_file_key = ""
    file_key = ""
    connected = False
    try:
        from harness.fora.backend.routers.figma_bridge import FigmaBridgeManager

        bridge = FigmaBridgeManager.get_instance()
        connected = bool(bridge.is_connected)
        file_key = str(getattr(bridge, "latest_file_key", "") or "").strip()
    except Exception:
        pass
    return {
        "token_set": token_set,
        "bridge_connected": connected,
        "file_key": file_key,
        "default_file_key": default_file_key,
    }


def _figma_hand_line(status: Mapping[str, Any] | None = None) -> str:
    line = PLUGIN_HAND_LINES["figma"]
    if not status:
        return line
    token_bit = "token=set in Plugins" if status.get("token_set") else "token=MISSING in Plugins > Figma"
    bridge_bit = "bridge=connected" if status.get("bridge_connected") else "bridge=not connected"
    key = str(status.get("file_key") or status.get("default_file_key") or "").strip()
    file_bit = f"file={key}" if key else "file=unknown until Fora Bridge is running"
    return f"{line} Status: {token_bit}, {bridge_bit}, {file_bit}."


def _user_facing_plugin_ids(runtime: Any) -> list[str]:
    from harness.fora.host_context import is_user_facing_plugin_id

    manager = getattr(runtime, "plugin_manager", None)
    if manager is None:
        return []
    try:
        manifests = manager.list_enabled()
    except Exception:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for manifest in manifests or []:
        plugin_id = str(getattr(manifest, "id", "") or "").strip()
        plugin_type = str(getattr(manifest, "type", "") or "").strip()
        if not is_user_facing_plugin_id(plugin_id, plugin_type):
            continue
        if plugin_id in seen:
            continue
        seen.add(plugin_id)
        out.append(plugin_id)
    return out


def _user_facing_plugin_payloads(runtime: Any) -> list[Dict[str, Any]]:
    from harness.fora.host_context import is_user_facing_plugin_id

    manager = getattr(runtime, "plugin_manager", None)
    if manager is None:
        return []
    try:
        manifests = manager.list_enabled()
    except Exception:
        return []
    rows: list[Dict[str, Any]] = []
    seen: set[str] = set()
    for manifest in manifests or []:
        plugin_id = str(getattr(manifest, "id", "") or "").strip()
        plugin_type = str(getattr(manifest, "type", "") or "").strip()
        if not is_user_facing_plugin_id(plugin_id, plugin_type):
            continue
        if plugin_id in seen:
            continue
        seen.add(plugin_id)
        rows.append(
            {
                "id": plugin_id,
                "name": str(getattr(manifest, "name", "") or plugin_id),
                "description": str(getattr(manifest, "description", "") or ""),
                "type": plugin_type,
            }
        )
    return rows


def build_abilities_note(
    *,
    dont_stop: bool = False,
    self_read: bool = False,
    max_tool_hops: int | None = None,
    creator_context: bool = False,
    enabled_skills: list[Dict[str, Any]] | None = None,
    enabled_plugins: list[Dict[str, Any]] | None = None,
    plugin_runtime_status: Mapping[str, Any] | None = None,
) -> str:
    """Narrative body report: which hands are on this shift.

    The story must never lie about the body — only active abilities
    get a line. The doc-tool pointer is always present because the
    living-plan habit depends on it.
    """
    lines = ["YOUR HANDS THIS SHIFT (abilities actually on):"]
    if dont_stop:
        lines.append(
            "- Don't Stop is ON: no ceilings on this run; you stop when "
            "the work is done or the human stops you."
        )
    elif max_tool_hops:
        lines.append(
            f"- Turn ceiling: {int(max_tool_hops)} tool hops before the "
            "harness pauses you."
        )
    if self_read:
        lines.append(
            "- Self Read is ON: open JuLia's own source with self_read "
            "(read-only); start at each folder's AGENTS.md."
        )
    if creator_context:
        lines.append(
            "- Creator Context is ON: you work with Jashu, who owns what "
            "you work on. Relationship notes live in the 'creator' project"
            " (read its AGENTS.md first via read_project; deeper facts in "
            "creator/ourmemory.md and creator/memory/about/*); internal "
            "code truth comes from self_read over JuLia. When the creator "
            "block is absent from context, stay neutral — do not invent "
            "details about Jashu."
        )
    if enabled_plugins:
        from harness.fora.host_context import is_user_facing_plugin_id

        plugin_lines: list[str] = []
        for plugin in enabled_plugins:
            plugin_id = str(plugin.get("id") or "").strip()
            plugin_type = str(plugin.get("type") or "").strip()
            if not is_user_facing_plugin_id(plugin_id, plugin_type):
                continue
            plugin_key = plugin_id.lower()
            if plugin_key == "figma":
                status = None
                if isinstance(plugin_runtime_status, Mapping):
                    raw_status = plugin_runtime_status.get("figma")
                    status = raw_status if isinstance(raw_status, Mapping) else None
                plugin_lines.append(f"- {_figma_hand_line(status)}")
                continue
            canned = PLUGIN_HAND_LINES.get(plugin_key)
            if canned:
                plugin_lines.append(f"- {canned}")
                continue
            detail = str(
                plugin.get("description") or plugin.get("name") or ""
            ).strip()
            if detail:
                plugin_lines.append(f"- Plugin #{plugin_id} is ON: {detail}")
            else:
                plugin_lines.append(f"- Plugin #{plugin_id} is ON.")
        if plugin_lines:
            lines.append("- Plugins you can use without mentioning them:")
            lines.extend(plugin_lines)
    # Builtin skills are always listed (with or without project rows).
    from harness.fora.backend.services.builtin_skills_registry import (
        builtin_skill_names,
        builtin_trigger_overrides,
    )
    overrides = builtin_trigger_overrides()
    project_names = {
        str(skill.get("name") or "").strip() for skill in (enabled_skills or [])
    }
    skill_lines: list[str] = []
    for skill in enabled_skills or []:
        trigger = str(skill.get("trigger_description") or "").strip()
        name = str(skill.get("name") or "").strip()
        if not name:
            continue
        if trigger:
            skill_lines.append(f"- Skill #{name} is available: {trigger} (mention #{name} to load it).")
        else:
            skill_lines.append(f"- Skill #{name} is available.")
    for name in builtin_skill_names():
        if name in project_names:
            continue  # project row overrides the builtin
        trigger = overrides.get(name, "")
        if trigger:
            skill_lines.append(f"- Skill #{name} is available: {trigger} (mention #{name} to load it).")
        else:
            skill_lines.append(f"- Skill #{name} is available.")
    if skill_lines:
        lines.append("- Skills you can invoke:")
        lines.extend(skill_lines)
    lines.append(
        "- You maintain your own mission: call update_focus_instructions "
        "with project_goals to sharpen the plan (never shrink it) and "
        "work_state to leave notes before stopping."
    )
    return "\n".join(lines)


def _normalize_execution_mode(value: Any) -> str:
    return capability_selection_to_execution_mode(
        normalize_capability_selection(None, legacy_execution_mode=value)
    )


def _normalize_capability_selection(
    value: Any,
    *,
    legacy_execution_mode: Any = None,
) -> list[str]:
    return normalize_capability_selection(
        value,
        legacy_execution_mode=legacy_execution_mode,
    )


def _normalize_query_mode(value: Any) -> str:
    return control_policy_to_query_mode(value)


def _normalize_control_policy(value: Any) -> str:
    return normalize_control_policy(value)


def _normalize_continuation_mode(value: Any) -> str:
    return normalize_continuation_mode(value)


def _normalize_taskation_mode(value: Any) -> str:
    return normalize_agent_structure_mode(value)


def _normalize_work_mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    return token if token in _WORK_MODES else "build"


def _surface_was_named(context: Mapping[str, Any]) -> bool:
    """True when the request itself picks Simple or IRB (any of the places it may)."""
    ctx = context if isinstance(context, Mapping) else {}
    for bag in (
        ctx,
        ctx.get("session_overrides"),
        ctx.get("forge_captured_turn_context_v1"),
        ctx.get("captured_turn_context"),
    ):
        if isinstance(bag, Mapping) and str(bag.get("response_surface_mode") or "").strip():
            return True
    return False


def _truthy_flag(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _normalize_response_surface_mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    return "irb" if token in _IRB_RESPONSE_SURFACE_MODES else "simple"


def _response_surface_mode_from_context(value: Any) -> str:
    context = _mapping_to_dict(value)
    session_overrides = _mapping_to_dict(context.get("session_overrides"))
    captured = _mapping_to_dict(context.get("captured_turn_context"))
    return _normalize_response_surface_mode(
        context.get("response_surface_mode")
        or session_overrides.get("response_surface_mode")
        or captured.get("response_surface_mode")
    )


def _protocol_failure_from_payload(value: Any) -> Dict[str, Any]:
    payload = _mapping_to_dict(value)
    annotation = _mapping_to_dict(payload.get("annotation"))
    return _mapping_to_dict(
        payload.get("protocol_failure") or annotation.get("protocol_failure")
    )


def _irb_has_mandatory_approval(value: Any) -> bool:
    irb = _mapping_to_dict(value)
    return any(
        _optional_text(_mapping_to_dict(block).get("block_type"))
        in {"tool_approval", "agent_approval", "approval"}
        for block in list(irb.get("blocks") or [])
    )


def _sanitize_protocol_text(value: Any) -> str:
    """Return user-safe copy without model/tool control residue."""

    text = str(value or "").strip()
    if not text:
        return ""
    if _TOOL_CONTROL_MARKER_RE.search(text) or _BARE_TOOL_STATUS_RE.fullmatch(text):
        return ""
    return text


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _resolve_active_focus_context(
    user_id: str,
    project_id: str,
    session_id: str | None = None,
) -> Dict[str, Any]:
    """Resolve this session's focus for prompt injection, when identity is known."""
    if not user_id or not project_id:
        return {}
    try:
        from harness.fora.backend.services.focus_service import FocusService

        focus_context = FocusService().get_focus_context(
            user_id, project_id, session_id=session_id
        )
    except Exception:
        return {}
    return dict(focus_context or {})


def _drawings_world_note(
    *,
    user_id: str,
    project_id: str,
    session_id: str,
    access_scope: str,
    context: Mapping[str, Any] | None = None,
    text: str = "",
) -> str:
    """Compact drawing catalog, only for a turn that attaches or names a drawing.

    It used to ride on every user letter (tokens on every turn of a coding
    run that never touches a drawing); the drawing tools still list them.
    """
    try:
        from harness.fora.backend.services.drawings_service import (
            DrawingsService,
            format_drawings_catalog,
            parse_mention_token,
            text_mentions_drawing,
        )
    except Exception:
        return ""
    ctx = dict(context or {})
    attached: list[str] = []
    for token in list(ctx.get("attachment_paths") or []):
        drawing_id = parse_mention_token(token)
        if drawing_id:
            attached.append(drawing_id)
    for item in list(ctx.get("attached_drawings") or []):
        if isinstance(item, Mapping):
            drawing_id = parse_mention_token(item.get("id") or item.get("mention"))
        else:
            drawing_id = parse_mention_token(item)
        if drawing_id:
            attached.append(drawing_id)
    if not attached and not text_mentions_drawing(text):
        return ""
    try:
        service = DrawingsService()
        listed = service.list_drawings(
            access_scope=access_scope or "project",
            access_project_id=project_id or None,
        )
        if access_scope == "workspace":
            rows = listed
        else:
            rows = [
                item
                for item in listed
                if item.project_id == project_id or item.session_id == session_id
            ]
        payload = [item.to_dict() for item in rows]
    except Exception:
        payload = []
    return format_drawings_catalog(
        payload,
        current_session_id=session_id or None,
        attached_ids=attached,
    )


def _dedupe_strings(values: Sequence[Any]) -> list[str]:
    seen: set[str] = set()
    rows: list[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _normalize_output(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    if is_dataclass(value) and not isinstance(value, type):
        payload = asdict(value)
        return payload if isinstance(payload, dict) else {}
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        payload = to_dict()
        if isinstance(payload, Mapping):
            return dict(payload)
    return {}


def _normalize_irb_or_response_interaction(value: Any, **ids: Any) -> Dict[str, Any]:
    payload = value.to_dict() if hasattr(value, "to_dict") else _mapping_to_dict(value)
    if not payload:
        return {}
    if (
        payload.get("schema") == "forge_irb_v2"
        or payload.get("irb_id")
        or payload.get("irb")
    ):
        if isinstance(payload.get("irb"), Mapping):
            payload = dict(payload["irb"])
        return normalize_forge_irb_payload(payload, **ids)
    return normalize_response_interaction_payload(payload, **ids)


def _normalize_route_candidates(value: Any) -> list[Dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: list[Dict[str, Any]] = []
    for item in value:
        payload = _mapping_to_dict(item)
        route_id = _optional_text(payload.get("route_id"))
        if not route_id:
            continue
        payload["route_id"] = route_id
        payload["tool_names"] = _dedupe_strings(list(payload.get("tool_names") or []))
        rows.append(payload)
    return rows


def _normalize_interaction_state(
    value: Any,
    *,
    default_next_move: str | None = None,
) -> Dict[str, Any]:
    state = _mapping_to_dict(value)
    if default_next_move and not _optional_text(state.get("next_move")):
        state["next_move"] = default_next_move
    for key, fallback in _INTERACTION_STATE_DEFAULTS.items():
        if key not in state:
            state[key] = fallback
    state["selected_tool_ids"] = _dedupe_strings(
        list(state.get("selected_tool_ids") or [])
    )
    state["selected_file_refs"] = _dedupe_strings(
        list(state.get("selected_file_refs") or [])
    )
    state["selected_program_refs"] = _dedupe_strings(
        list(state.get("selected_program_refs") or [])
    )
    selected_agent_ids = _dedupe_strings(list(state.get("selected_agent_ids") or []))
    if selected_agent_ids:
        state["selected_agent_ids"] = selected_agent_ids
    else:
        state.pop("selected_agent_ids", None)
    selected_route_id = _optional_text(state.get("selected_route_id"))
    if selected_route_id:
        state["selected_route_id"] = selected_route_id
    else:
        state.pop("selected_route_id", None)
    next_move = _optional_text(state.get("next_move"))
    if next_move:
        state["next_move"] = next_move
    else:
        state.pop("next_move", None)
    state["response_detail"] = (
        _optional_text(state.get("response_detail")) or "balanced"
    )
    state["taskation_mode"] = _normalize_taskation_mode(state.get("taskation_mode"))
    state["work_mode"] = _normalize_work_mode(
        state.get("work_mode") or state.get("agent_mode")
    )
    state["agent_mode"] = state["work_mode"]
    state["refinement_focus"] = str(state.get("refinement_focus", "") or "")
    state["preserve_inferred_defaults"] = bool(
        state.get("preserve_inferred_defaults", True)
    )
    return state


def _extract_work_item_state(value: Any) -> Dict[str, Any]:
    payload = _mapping_to_dict(value)
    return _normalize_interaction_state(payload.get("state"))


def _extract_saved_view_refs(raw_steps: Any) -> tuple[list[str], list[str]]:
    saved_view_refs: list[str] = []
    viewport_preview_refs: list[str] = []
    if not isinstance(raw_steps, list):
        return [], []
    for step in raw_steps:
        if not isinstance(step, Mapping):
            continue
        observations = step.get("observations")
        if not isinstance(observations, list):
            continue
        for observation in observations:
            if not isinstance(observation, Mapping):
                continue
            result = observation.get("result")
            if not isinstance(result, Mapping):
                continue
            view_id = _optional_text(result.get("view_id"))
            if view_id:
                saved_view_refs.append(view_id)
            saved_view = result.get("saved_view")
            if isinstance(saved_view, Mapping):
                nested_view_id = _optional_text(saved_view.get("view_id"))
                if nested_view_id:
                    saved_view_refs.append(nested_view_id)
            view_state = result.get("view_state")
            if isinstance(view_state, Mapping):
                for key in ("active_view", "viewport_preview_ref", "viewport_id"):
                    token = _optional_text(view_state.get(key))
                    if token:
                        viewport_preview_refs.append(token)
    return _dedupe_strings(saved_view_refs), _dedupe_strings(viewport_preview_refs)


def _output_mutates_model(output: Dict[str, Any]) -> bool:
    steps = output.get("steps")
    if not isinstance(steps, list):
        return False
    for step in steps:
        if not isinstance(step, dict):
            continue
        tool_calls = step.get("tool_calls")
        if not isinstance(tool_calls, list):
            continue
        for call in tool_calls:
            if not isinstance(call, dict):
                continue
            name = str(call.get("name", "")).strip().lower()
            if name in _MODEL_MUTATING_TOOLS:
                return True
    return False


def _collect_record_ids_from_steps(
    steps: Any,
) -> tuple[list[str], list[str], list[str], list[str]]:
    vision_ids: set[str] = set()
    file_ids: set[str] = set()
    action_ids: set[str] = set()
    tool_ids: set[str] = set()
    if not isinstance(steps, list):
        return [], [], [], []
    for step in steps:
        if not isinstance(step, dict):
            continue
        tool_calls = step.get("tool_calls")
        if isinstance(tool_calls, list):
            for call in tool_calls:
                if not isinstance(call, dict):
                    continue
                tool_name = str(call.get("name", "")).strip()
                if tool_name:
                    tool_ids.add(tool_name)
        observations = step.get("observations")
        if not isinstance(observations, list):
            continue
        for observation in observations:
            if not isinstance(observation, dict):
                continue
            result = observation.get("result")
            if not isinstance(result, dict):
                continue
            vision_id = str(result.get("vision_id", "")).strip()
            if vision_id:
                vision_ids.add(vision_id)
            file_id = str(result.get("file_id", "")).strip()
            if file_id:
                file_ids.add(file_id)
            action_log = result.get("_action_log")
            if isinstance(action_log, dict):
                action_id = str(action_log.get("action_id", "")).strip()
                if action_id:
                    action_ids.add(action_id)
    return sorted(vision_ids), sorted(file_ids), sorted(action_ids), sorted(tool_ids)


class AgentService:
    def __init__(
        self,
        *,
        runtime_provider: Callable[..., Any] | None = None,
        turn_kernel: TurnKernel | None = None,
        proposal_manager: ProposalManager | None = None,
        task_graph_service: TaskGraphService | None = None,
        presentation_composer: PresentationComposer | None = None,
        turn_orchestrator: TurnOrchestrator | None = None,
        multi_agent_service: MultiAgentRunService | None = None,
        super_multi_agent_service: SuperMultiAgentRunService | None = None,
    ) -> None:
        self._runtime_provider = runtime_provider or get_runtime
        self._turn_kernel = turn_kernel
        self._proposal_manager = proposal_manager
        self._task_graph_service = task_graph_service
        self._presentation_composer = presentation_composer or PresentationComposer()
        self._turn_orchestrator = turn_orchestrator
        self._multi_agent_service = multi_agent_service or MultiAgentRunService()
        self._super_multi_agent_service = (
            super_multi_agent_service or SuperMultiAgentRunService()
        )
        self._external_turn_kernel = turn_kernel is not None
        self._external_proposal_manager = proposal_manager is not None
        self._external_task_graph_service = task_graph_service is not None
        self._external_turn_orchestrator = turn_orchestrator is not None

    def _runtime(
        self,
        *,
        user_id: Any = None,
        project_id: Any = None,
    ) -> Any:
        user_token = _optional_text(user_id) or None
        project_token = _optional_text(project_id) or None
        if user_token or project_token:
            try:
                return self._runtime_provider(
                    user_id=user_token,
                    project_id=project_token,
                )
            except TypeError:
                pass
        return self._runtime_provider()

    def _project_identity_for_context(
        self,
        *,
        runtime: Any,
        context: Mapping[str, Any],
    ) -> Dict[str, Any]:
        user_id = _optional_text(context.get("user_id"))
        project_id = _optional_text(context.get("project_id"))
        if not (user_id and project_id):
            return {}

        persistence = getattr(
            getattr(runtime, "memory_service", None), "persistence", None
        )
        project: Dict[str, Any] = {}
        if persistence is not None:
            get_project = getattr(persistence, "get_project", None)
            if callable(get_project):
                try:
                    project = _mapping_to_dict(get_project(user_id, project_id))
                except Exception:
                    project = {}

        workspace_path = ""
        if project:
            try:
                from system.kernel.project_workspace import workspace_path_from_project

                resolved_workspace = workspace_path_from_project(project)
                if resolved_workspace is not None:
                    workspace_path = str(resolved_workspace)
            except Exception:
                workspace_path = ""
        if not workspace_path:
            runtime_workspace = getattr(
                getattr(runtime, "tool_manager", None), "project_workspace", None
            )
            if runtime_workspace is not None:
                workspace_path = str(runtime_workspace).strip()

        project_title = _single_line_text(
            project.get("title") or project.get("name")
        ) or _single_line_text(project_id)
        if not workspace_path and project_title.lower() != "julia":
            return {}

        project_state = _mapping_to_dict(
            project.get("state") or project.get("state_json")
        )
        creator_name = _single_line_text(
            project.get("creator_name") or project_state.get("creator_name")
        )[:80]
        creator_note = (
            f"The project instructions identify {creator_name} as the creator."
            if creator_name
            else "The human who owns this project directory is its creator."
        )
        return {
            "schema": "forge_project_identity_v1",
            "agent_name": "Forge",
            "project_id": project_id,
            "project_title": project_title,
            "workspace_path": workspace_path or None,
            "creator_name": creator_name or None,
            "creator_note": creator_note,
            "permissions": {
                "read": "Read and inspect within the project workspace.",
                "create_update": (
                    "Create and update project files when the user's request requires it."
                ),
                "delete": (
                    "Ask before destructive or irreversible changes unless approval is already explicit."
                ),
                "scope": "Do not claim access outside the active project capability envelope.",
            },
        }

    def _enrich_identity_and_recovery_context(
        self,
        *,
        runtime: Any,
        context: Mapping[str, Any],
        query_text: str = "",
    ) -> Dict[str, Any]:
        enriched = dict(context)
        surface_mode = _response_surface_mode_from_context(enriched)
        enriched["response_surface_mode"] = surface_mode
        session_overrides = _mapping_to_dict(enriched.get("session_overrides"))
        session_overrides["response_surface_mode"] = surface_mode
        enriched["session_overrides"] = session_overrides

        identity = self._project_identity_for_context(runtime=runtime, context=enriched)
        if identity:
            enriched["project_identity"] = identity

        previous_failure = self._previous_protocol_failure_from_turn_kernel(
            runtime=runtime,
            context=enriched,
        )
        if previous_failure:
            enriched["previous_protocol_failure"] = previous_failure
        recovery_requires_project_inspection = bool(
            previous_failure
            and _PROTOCOL_SELF_REPAIR_REQUEST_RE.search(str(query_text or ""))
            and not _PROTOCOL_SELF_REPAIR_NEGATION_RE.search(str(query_text or ""))
        )
        if recovery_requires_project_inspection:
            enriched["recovery_requires_project_inspection"] = True
            session_overrides["recovery_requires_project_inspection"] = True

        captured = _mapping_to_dict(enriched.get("captured_turn_context"))
        captured["response_surface_mode"] = surface_mode
        if identity:
            captured["project_identity"] = dict(identity)
        if previous_failure:
            captured["previous_protocol_failure"] = dict(previous_failure)
        if recovery_requires_project_inspection:
            captured["recovery_requires_project_inspection"] = True
        enriched["captured_turn_context"] = captured
        return enriched

    @staticmethod
    def _previous_protocol_failure_from_turn_kernel(
        *,
        runtime: Any,
        context: Mapping[str, Any],
    ) -> Dict[str, Any]:
        session_id = _optional_text(
            context.get("session_id") or context.get("conversation_id")
        )
        getter = getattr(getattr(runtime, "turn_kernel", None), "get_latest_turn", None)
        if not (session_id and callable(getter)):
            return {}
        try:
            latest = getter(session_id)
        except Exception:
            return {}
        intent_frame = _mapping_to_dict(getattr(latest, "intent_frame", None))
        if not intent_frame and isinstance(latest, Mapping):
            intent_frame = _mapping_to_dict(latest.get("intent_frame"))
        outcome = _mapping_to_dict(intent_frame.get("turn_outcome"))
        interaction = _mapping_to_dict(
            outcome.get("irb") or outcome.get("response_interaction")
        )
        metadata = _mapping_to_dict(interaction.get("metadata"))
        failure = _mapping_to_dict(
            outcome.get("protocol_failure")
            or metadata.get("protocol_failure")
        )
        if not failure:
            return {}
        identity = _mapping_to_dict(
            metadata.get("project_identity") or context.get("project_identity")
        )
        return {
            "schema": "forge_previous_protocol_failure_v1",
            "kind": _optional_text(failure.get("kind")) or "protocol_failure",
            "summary": _sanitize_protocol_text(failure.get("message")),
            "selected_tool_ids": _dedupe_strings(
                list(failure.get("selected_tool_ids") or [])
            ),
            "inspection_paths": list(_PROTOCOL_FAILURE_INSPECTION_PATHS),
            "project_identity": identity,
        }

    @staticmethod
    def _protocol_recovery_text(
        project_identity: Mapping[str, Any] | None,
        *,
        failure: Mapping[str, Any] | None = None,
        existing_public: str = "",
    ) -> str:
        """Identity-preserving recovery copy for protocol failures.

        Never tell the user "tool-call format slipped; try that once more" —
        that dumps internal protocol state and punts work back to the human.
        Prefer a clean react-loop message when present; otherwise speak honestly
        about the failed action without claiming background work.
        """
        identity = _mapping_to_dict(project_identity)
        title = _single_line_text(identity.get("project_title")) or "this project"
        workspace_path = _optional_text(identity.get("workspace_path"))
        creator = _single_line_text(identity.get("creator_name"), limit=80)
        relationship = f" with {creator}" if creator else ""
        location = f" at {workspace_path}" if workspace_path else ""
        identity_prefix = f"I'm still Forge{relationship} in {title}{location}."

        existing = str(existing_public or "").strip()
        if existing:
            low = existing.lower()
            looks_internal = bool(
                _TOOL_CONTROL_MARKER_RE.search(existing)
                or _BARE_TOOL_STATUS_RE.fullmatch(existing)
                or "tool_calls" in low
                or "tool_results" in low
                or existing.startswith("TOOL_")
            )
            looks_old_punt = bool(
                "format slipped" in low
                or "try that once more" in low
                or (
                    "continue here" in low
                    and ("format" in low or "tool-call" in low or "tool call" in low)
                )
            )
            if not looks_internal and not looks_old_punt:
                if low.startswith("i'm still forge") or low.startswith("i am forge"):
                    return existing
                return f"{identity_prefix} {existing}"

        failure_map = _mapping_to_dict(failure)
        kind = (_optional_text(failure_map.get("kind")) or "").strip().lower()
        if kind == "incomplete_agent_progress":
            detail = (
                "I started that turn but didn't finish cleanly — no tools ran, "
                "and I won't claim background work. Send the request again if you "
                "still want it done."
            )
        elif kind in {"malformed_tool_calls", "control_marker_leak"}:
            detail = (
                "I couldn't complete that workspace action cleanly after retries. "
                "Send the request again (or switch model) if you still want it done."
            )
        elif kind == "missing_tool_calls":
            detail = (
                "I couldn't run the needed workspace tools this turn after retries. "
                "Send the request again if you still want the action."
            )
        else:
            detail = (
                "I couldn't complete that workspace action cleanly after retries. "
                "Send the request again if you still want it done."
            )
        return f"{identity_prefix} {detail}"

    @staticmethod
    def _safe_protocol_failure(
        failure: Mapping[str, Any],
        *,
        public_message: str,
    ) -> Dict[str, Any]:
        return {
            "kind": _optional_text(failure.get("kind")) or "protocol_failure",
            "recoverable": True,
            "message": public_message,
            "selected_tool_ids": _dedupe_strings(
                list(failure.get("selected_tool_ids") or [])
            ),
        }

    def _apply_protocol_failure_surface(
        self,
        *,
        payload: Mapping[str, Any],
        context: Mapping[str, Any],
    ) -> Dict[str, Any]:
        public_payload = dict(payload)
        failure = _protocol_failure_from_payload(public_payload)
        if not failure:
            return public_payload

        identity = _mapping_to_dict(context.get("project_identity"))
        existing_public = (
            _sanitize_protocol_text(public_payload.get("public_text"))
            or _sanitize_protocol_text(public_payload.get("response"))
            or _sanitize_protocol_text(failure.get("message"))
        )
        public_message = self._protocol_recovery_text(
            identity,
            failure=failure,
            existing_public=existing_public,
        )
        safe_failure = self._safe_protocol_failure(
            failure,
            public_message=public_message,
        )
        public_payload["public_text"] = public_message
        public_payload["response"] = public_message
        # The visible reply was rewritten for a protocol failure — a digest made
        # before that rewrite would speak the wrong thing (or the raw failure).
        public_payload["speech_text"] = ""
        annotation = _mapping_to_dict(public_payload.get("annotation"))
        annotation["classification"] = (
            _optional_text(annotation.get("classification"))
            or "provider_tool_protocol_failure"
        )
        annotation["protocol_failure"] = safe_failure
        public_payload["annotation"] = annotation
        public_payload["protocol_failure"] = safe_failure

        raw_irb = public_payload.get("irb") or public_payload.get(
            "response_interaction"
        )
        irb = _mapping_to_dict(raw_irb)
        # Simple surface: strip protocol-recovery docks, but never hide
        # mandatory tool/agent approval forms (safety still wins).
        if _response_surface_mode_from_context(context) == "simple":
            if not _irb_has_mandatory_approval(irb):
                public_payload.pop("irb", None)
                public_payload.pop("response_interaction", None)
                return public_payload
            # Keep approval IRB; still sanitize recovery copy below.

        if not irb:
            return public_payload
        title = _optional_text(identity.get("project_title")) or "This Project"
        irb["title"] = f"Retry In {title}"
        irb["summary"] = public_message
        blocks: list[Dict[str, Any]] = []
        for raw_block in list(irb.get("blocks") or []):
            block = _mapping_to_dict(raw_block)
            if not block:
                continue
            metadata = _mapping_to_dict(block.get("metadata"))
            is_protocol_recovery = (
                _optional_text(metadata.get("variant")) == "protocol_recovery"
                or bool(metadata.get("protocol_failure"))
                or _optional_text(block.get("block_id")) == "protocol.recovery"
            )
            if is_protocol_recovery:
                block["label"] = "Recovery"
                block["description"] = public_message
                block["text"] = public_message
                metadata["protocol_failure"] = safe_failure
                block["metadata"] = metadata
            else:
                for key in ("label", "description", "text", "summary"):
                    if key in block:
                        block[key] = _sanitize_protocol_text(block.get(key))
            blocks.append(block)
        irb["blocks"] = blocks
        metadata = _mapping_to_dict(irb.get("metadata"))
        metadata["protocol_failure"] = safe_failure
        if identity:
            metadata["project_identity"] = dict(identity)
        irb["metadata"] = metadata
        public_payload["irb"] = irb
        public_payload["response_interaction"] = irb
        return public_payload

    def _turn_kernel_for_runtime(self, runtime: Any) -> TurnKernel:
        if self._external_turn_kernel and self._turn_kernel is not None:
            return self._turn_kernel
        existing = getattr(runtime, "turn_kernel", None)
        if existing is None:
            existing = TurnKernel()
            try:
                runtime.turn_kernel = existing
            except Exception:
                pass
        return existing

    def _proposal_manager_for_runtime(self, runtime: Any) -> ProposalManager:
        if self._external_proposal_manager and self._proposal_manager is not None:
            return self._proposal_manager
        existing = getattr(runtime, "proposal_manager", None)
        if existing is None:
            existing = ProposalManager(
                turn_kernel=self._turn_kernel_for_runtime(runtime)
            )
            try:
                runtime.proposal_manager = existing
            except Exception:
                pass
        return existing

    def _task_graph_service_for_runtime(self, runtime: Any) -> TaskGraphService:
        if self._external_task_graph_service and self._task_graph_service is not None:
            return self._task_graph_service
        existing = getattr(runtime, "task_graph_service", None)
        if existing is None:
            existing = TaskGraphService(
                turn_kernel=self._turn_kernel_for_runtime(runtime)
            )
            try:
                runtime.task_graph_service = existing
            except Exception:
                pass
        return existing

    def _bind_runtime_spine(self, runtime: Any) -> None:
        turn_kernel = self._turn_kernel_for_runtime(runtime)
        proposal_manager = self._proposal_manager_for_runtime(runtime)
        task_graph_service = self._task_graph_service_for_runtime(runtime)
        try:
            from agents.runtime.brain_bridge import BrainBridge
        except ModuleNotFoundError:  # pragma: no cover - package import fallback
            from agents.runtime.brain_bridge import BrainBridge

        brain_bridge = getattr(runtime, "brain_bridge", None)
        if brain_bridge is None:
            brain_bridge = BrainBridge()
            try:
                runtime.brain_bridge = brain_bridge
            except Exception:
                pass
        binder = getattr(brain_bridge, "bind_runtime", None)
        if callable(binder):
            binder(
                turn_kernel=turn_kernel,
                proposal_manager=proposal_manager,
                task_graph_service=task_graph_service,
                tool_manager=getattr(runtime, "tool_manager", None),
            )

        manager_binder = getattr(
            getattr(runtime, "agent_manager", None), "bind_runtime", None
        )
        if callable(manager_binder):
            manager_binder(
                turn_kernel=turn_kernel,
                proposal_manager=proposal_manager,
                task_graph_service=task_graph_service,
                tool_manager=getattr(runtime, "tool_manager", None),
                brain_bridge=brain_bridge,
            )

    def _turn_orchestrator_for_runtime(self, runtime: Any) -> TurnOrchestrator:
        self._bind_runtime_spine(runtime)
        if self._external_turn_orchestrator and self._turn_orchestrator is not None:
            return self._turn_orchestrator
        existing = getattr(runtime, "turn_orchestrator", None)
        if existing is None:
            existing = TurnOrchestrator(
                turn_kernel=self._turn_kernel_for_runtime(runtime),
                proposal_manager=self._proposal_manager_for_runtime(runtime),
                task_graph_service=self._task_graph_service_for_runtime(runtime),
                presentation_composer=self._presentation_composer,
                agent_context_builder=self._agent_context_from_payload,
                response_interaction_builder=self._build_response_interaction,
                multi_agent_runner=self._run_multi_agent_turn,
            )
            try:
                runtime.turn_orchestrator = existing
            except Exception:
                pass
        return existing

    def _work_item_context_store(
        self,
        runtime: Any,
        *,
        project_id: Any = None,
        work_item_ref: Any = None,
    ) -> Any:
        base_store = getattr(
            getattr(runtime, "tool_manager", None), "context_store", None
        )
        if base_store is None:
            return None
        effective_project_id = (
            extract_project_id_from_storage_ref(work_item_ref)
            or _optional_text(project_id)
            or None
        )
        base_project_id = (
            _optional_text(getattr(base_store, "project_id", None)) or None
        )
        if base_project_id == effective_project_id:
            return base_store
        root = getattr(base_store, "root", None)
        if root is None:
            return base_store
        return ContextStore(root=root, project_id=effective_project_id)

    def _agent_context_from_payload(
        self,
        payload: Dict[str, Any],
        *,
        session_id: str,
        turn_id: str,
        selection_state: Dict[str, Any],
        response_interaction: Dict[str, Any] | None = None,
        response_interaction_state: Dict[str, Any] | None = None,
        continuation: Dict[str, Any] | None = None,
    ) -> AgentContext:
        context_payload = dict(payload or {})
        context_payload["session_id"] = session_id
        context_payload["turn_id"] = turn_id
        session_overrides = _mapping_to_dict(context_payload.get("session_overrides"))
        captured_turn_context = _mapping_to_dict(
            context_payload.get("captured_turn_context")
        )
        agent_context = AgentContext.from_legacy(**context_payload)
        setattr(
            agent_context,
            "selected_tool_ids",
            _dedupe_strings(list(context_payload.get("selected_tool_ids") or [])),
        )
        setattr(
            agent_context,
            "selected_agent_ids",
            _dedupe_strings(list(context_payload.get("selected_agent_ids") or [])),
        )
        setattr(
            agent_context,
            "selected_file_refs",
            _dedupe_strings(list(context_payload.get("selected_file_refs") or [])),
        )
        setattr(
            agent_context,
            "selected_program_refs",
            _dedupe_strings(list(context_payload.get("selected_program_refs") or [])),
        )
        capability_selection = _normalize_capability_selection(
            _first_present(
                context_payload.get("capability_selection"),
                session_overrides.get("capability_selection"),
                captured_turn_context.get("capability_selection"),
            ),
            legacy_execution_mode=(
                context_payload.get("execution_mode")
                or session_overrides.get("execution_mode")
                or captured_turn_context.get("execution_mode")
            ),
        )
        control_policy = _normalize_control_policy(
            context_payload.get("control_policy")
            or session_overrides.get("control_policy")
            or context_payload.get("query_mode")
            or session_overrides.get("query_mode")
        )
        continuation_mode = _normalize_continuation_mode(
            context_payload.get("continuation_mode")
            or session_overrides.get("continuation_mode")
        )
        setattr(agent_context, "capability_selection", list(capability_selection))
        setattr(
            agent_context,
            "execution_mode",
            capability_selection_to_execution_mode(capability_selection),
        )
        setattr(agent_context, "control_policy", control_policy)
        setattr(agent_context, "query_mode", control_policy_to_query_mode(control_policy))
        setattr(agent_context, "continuation_mode", continuation_mode)
        work_mode = _normalize_work_mode(
            context_payload.get("work_mode")
            or context_payload.get("agent_mode")
            or session_overrides.get("work_mode")
            or session_overrides.get("agent_mode")
            or captured_turn_context.get("work_mode")
            or captured_turn_context.get("agent_mode")
        )
        setattr(agent_context, "work_mode", work_mode)
        setattr(agent_context, "agent_mode", work_mode)
        setattr(
            agent_context,
            "memory_scope",
            normalize_memory_scope(
                context_payload.get("memory_scope")
                or session_overrides.get("memory_scope")
            ),
        )
        setattr(
            agent_context,
            "access_scope",
            normalize_access_scope(
                context_payload.get("access_scope")
                or session_overrides.get("access_scope")
            ),
        )
        setattr(
            agent_context,
            "taskation_mode",
            _normalize_taskation_mode(
                context_payload.get("taskation_mode")
                or session_overrides.get("taskation_mode")
            ),
        )
        setattr(
            agent_context,
            "captured_turn_context",
            captured_turn_context,
        )
        focus_context = (
            dict(captured_turn_context.get("focus_context"))
            if isinstance(captured_turn_context.get("focus_context"), dict)
            else None
        )
        if not focus_context:
            focus_context = _resolve_active_focus_context(
                str(getattr(agent_context, "user_id", "") or ""),
                str(getattr(agent_context, "project_id", "") or ""),
                str(getattr(agent_context, "session_id", "") or "") or None,
            )
        setattr(agent_context, "focus_context", focus_context or {})
        setattr(
            agent_context,
            "project_identity",
            _mapping_to_dict(
                context_payload.get("project_identity")
                or captured_turn_context.get("project_identity")
            ),
        )
        setattr(
            agent_context,
            "previous_protocol_failure",
            _mapping_to_dict(
                context_payload.get("previous_protocol_failure")
                or captured_turn_context.get("previous_protocol_failure")
            ),
        )
        setattr(
            agent_context,
            "recovery_requires_project_inspection",
            bool(
                context_payload.get("recovery_requires_project_inspection")
                or session_overrides.get("recovery_requires_project_inspection")
                or captured_turn_context.get(
                    "recovery_requires_project_inspection"
                )
            ),
        )
        setattr(
            agent_context,
            "manual_preflight_applied",
            bool(context_payload.get("manual_preflight_applied")),
        )
        setattr(
            agent_context,
            "proposal_selection",
            _mapping_to_dict(selection_state.get("proposal_selection")),
        )
        setattr(
            agent_context,
            "execution_scope",
            _mapping_to_dict(selection_state.get("execution_scope")),
        )
        setattr(
            agent_context,
            "response_interaction",
            dict(response_interaction or {}),
        )
        setattr(
            agent_context,
            "response_interaction_state",
            dict(response_interaction_state or {}),
        )
        setattr(
            agent_context,
            "continuation",
            dict(continuation or {}),
        )
        route_candidates = _normalize_route_candidates(
            context_payload.get("route_candidates")
        )
        if route_candidates:
            setattr(agent_context, "route_candidates", route_candidates)
        return agent_context

    def _build_tool_options(
        self,
        runtime: Any,
        *,
        selected_tool_ids: Sequence[Any],
    ) -> list[InteractionOption]:
        known_names = _dedupe_strings(selected_tool_ids)
        selected = set(_dedupe_strings(selected_tool_ids))
        tool_schemas: Dict[str, Dict[str, Any]] = {}
        schema_getter = getattr(runtime.tool_manager, "get_tool_schemas", None)
        if callable(schema_getter):
            try:
                raw_schemas = schema_getter() or []
                rows = raw_schemas if isinstance(raw_schemas, list) else []
                tool_schemas = {
                    str(item.get("name", "")).strip(): dict(item)
                    for item in rows
                    if isinstance(item, Mapping) and str(item.get("name", "")).strip()
                }
            except Exception:
                tool_schemas = {}
        governance_describer = getattr(
            runtime.tool_manager,
            "describe_tool_for_governance",
            None,
        )

        def _tool_description(tool_name: str) -> str:
            schema = _mapping_to_dict(tool_schemas.get(tool_name))
            description = _optional_text(schema.get("description"))
            metadata = {}
            if callable(governance_describer):
                try:
                    metadata = _mapping_to_dict(governance_describer(tool_name))
                except Exception:
                    metadata = {}
            qualifiers: list[str] = []
            if description:
                qualifiers.append(description)
            if bool(metadata.get("read_only", False)):
                qualifiers.append("read-only")
            category = _optional_text(
                schema.get("category") or metadata.get("category")
            )
            if category:
                qualifiers.append(category)
            return " | ".join(qualifiers)

        return [
            InteractionOption(
                option_id=name,
                label=name,
                value=name,
                description=_tool_description(name),
                selected=name in selected,
            )
            for name in _dedupe_strings(known_names)
        ]

    def _build_route_options(
        self,
        route_candidates: Sequence[Mapping[str, Any]],
        *,
        selected_route_id: str,
    ) -> list[InteractionOption]:
        options: list[InteractionOption] = []
        for candidate in route_candidates:
            route_id = _optional_text(candidate.get("route_id"))
            if not route_id:
                continue
            locality = _optional_text(candidate.get("locality"))
            cost_hint = _optional_text(candidate.get("cost_hint"))
            privacy_hint = _optional_text(candidate.get("privacy_hint"))
            tool_names = _dedupe_strings(list(candidate.get("tool_names") or []))
            derived_description = _optional_text(candidate.get("description"))
            if not derived_description:
                parts: list[str] = []
                if locality:
                    parts.append(f"{locality} route")
                if cost_hint:
                    parts.append(f"{cost_hint} cost")
                if privacy_hint:
                    parts.append(f"{privacy_hint} privacy")
                if tool_names:
                    parts.append(f"tools: {', '.join(tool_names[:3])}")
                derived_description = "; ".join(parts)
            options.append(
                InteractionOption(
                    option_id=route_id,
                    label=_optional_text(candidate.get("label")) or route_id,
                    value=route_id,
                    description=derived_description,
                    selected=route_id == selected_route_id,
                    disabled=not bool(candidate.get("allowed", True)),
                    metadata=dict(candidate),
                )
            )
        return options

    def _build_agent_options(
        self,
        *,
        selected_agent_ids: Sequence[Any],
    ) -> list[InteractionOption]:
        selected = set(_dedupe_strings(selected_agent_ids))
        return [
            InteractionOption(
                option_id=agent_id,
                label=agent_id,
                value=agent_id,
                selected=agent_id in selected,
            )
            for agent_id in _dedupe_strings(selected_agent_ids)
        ]

    def _build_taskation_options(self, *, selected_mode: str) -> list[InteractionOption]:
        labels = {
            "child": "Child",
            "parent": "Parent",
            "god": "God",
        }
        descriptions = {
            "child": "One LLM executes. No tree.",
            "parent": "Parent LLM may create children. One hop down/up. CRUD blueprints optional.",
            "god": "God LLM may create parents (and act lower). Full hierarchy, thin physics only.",
        }
        mode = _normalize_taskation_mode(selected_mode)
        return [
            InteractionOption(
                option_id=option_mode,
                label=labels[option_mode],
                value=option_mode,
                description=descriptions[option_mode],
                selected=option_mode == mode,
                disabled=False,
            )
            for option_mode in ("child", "parent", "god")
        ]

    def _has_verification_tools(self, runtime: Any) -> bool:
        schema_getter = getattr(getattr(runtime, "tool_manager", None), "get_tool_schemas", None)
        if not callable(schema_getter):
            return False
        try:
            rows = schema_getter() or []
        except Exception:
            return False
        if not isinstance(rows, list):
            return False
        verification_markers = ("verify", "validate", "test", "check", "lint")
        for item in rows:
            if not isinstance(item, Mapping):
                continue
            haystack = " ".join(
                [
                    str(item.get("name", "") or ""),
                    str(item.get("description", "") or ""),
                    str(_mapping_to_dict(item.get("metadata")).get("category", "") or ""),
                ]
            ).lower()
            if any(marker in haystack for marker in verification_markers):
                return True
        return False

    def _continuation_actions(self, *, include_verify: bool) -> list[InteractionAction]:
        actions = [
            InteractionAction(
                action_id="action.continue",
                label="Continue",
                action_type="continue_with_selection",
                prompt="Continue current work.",
                state_patch={"next_move": "continue"},
            ),
            InteractionAction(
                action_id="action.refine",
                label="Refine",
                action_type="continue_with_selection",
                prompt="Refine the current result using the captured context.",
                state_patch={"next_move": "refine"},
            ),
            InteractionAction(
                action_id="action.change_taskation",
                label="Change Agent Type",
                action_type="continue_with_selection",
                prompt="Continue with the selected agent type.",
                state_patch={"next_move": "continue"},
            ),
        ]
        if include_verify:
            actions.append(
                InteractionAction(
                    action_id="action.verify",
                    label="Verify",
                    action_type="continue_with_selection",
                    prompt="Verify the current result with available verification tools.",
                    state_patch={"next_move": "verify"},
                )
            )
        return actions

    def _first_allowed_route_id(
        self,
        route_candidates: Sequence[Mapping[str, Any]],
    ) -> str:
        for candidate in route_candidates:
            if not bool(candidate.get("allowed", True)):
                continue
            route_id = _optional_text(candidate.get("route_id"))
            if route_id:
                return route_id
        return ""

    def _has_meaningful_route_choice(
        self,
        route_candidates: Sequence[Mapping[str, Any]],
    ) -> bool:
        return (
            len(
                [
                    candidate
                    for candidate in route_candidates
                    if bool(candidate.get("allowed", True))
                ]
            )
            > 1
        )

    def _approval_heading(
        self,
        *,
        governance_requirement: Mapping[str, Any],
    ) -> str:
        reasons = {
            token
            for token in _dedupe_strings(
                str(governance_requirement.get("reason", "") or "").split(",")
            )
            if token
        }
        if "external_boundary" in reasons:
            return "Forge needs your go-ahead"
        if "child_agent_delegation" in reasons:
            return "Forge wants to delegate this"
        if bool(governance_requirement.get("proposed_tool_ids")) or bool(
            governance_requirement.get("out_of_scope_tool_ids")
        ):
            return "Approve tools for this step"
        return "Quick check before continuing"

    def _approval_summary_text(
        self,
        *,
        governance_requirement: Mapping[str, Any],
        tool_ids: Sequence[str],
        agent_ids: Sequence[str],
    ) -> str:
        reasons = {
            token
            for token in _dedupe_strings(
                str(governance_requirement.get("reason", "") or "").split(",")
            )
            if token
        }
        lines: list[str] = []
        if "destructive_boundary" in reasons:
            lines.append("This request would make a destructive change.")
        elif "external_boundary" in reasons:
            lines.append("This request would cross an external boundary.")
        elif "child_agent_delegation" in reasons:
            lines.append("This request would delegate work to another agent.")
        elif bool(governance_requirement.get("out_of_scope_tool_ids")) or bool(
            governance_requirement.get("out_of_scope_agent_ids")
        ):
            lines.append(
                "This request would widen the currently approved tools or agents."
            )
        else:
            lines.append("This step needs your sign-off before Forge can continue.")
        if tool_ids:
            lines.append(f"Recommended tools: {', '.join(tool_ids[:4])}.")
        if agent_ids:
            lines.append(f"Recommended agents: {', '.join(agent_ids[:4])}.")
        return " ".join(lines)

    def _manual_preflight_summary_text(
        self,
        *,
        route_candidates: Sequence[Mapping[str, Any]],
    ) -> str:
        allowed_labels = [
            _optional_text(candidate.get("label"))
            or _optional_text(candidate.get("route_id"))
            for candidate in route_candidates
            if bool(candidate.get("allowed", True))
        ]
        if len(allowed_labels) > 1:
            return f"Pick the approach that works best. Forge would start with {allowed_labels[0]}."
        return "Forge has the next setup ready. Adjust it if you want, then continue."

    def _settings_block(
        self,
        *,
        governed: bool,
        base_state: Mapping[str, Any],
        recommended_state: Mapping[str, Any],
    ) -> InteractionBlock:
        return InteractionBlock(
            block_id="steer.settings",
            block_type="config_form",
            label="Execution Settings" if governed else "Response Settings",
            description=(
                "These settings shape the next governed run once scope is approved."
                if governed
                else "These settings steer the next continuation."
            ),
            fields=[
                InteractionField(
                    field_id="next_move",
                    label="Next move",
                    field_type="choice",
                    value=_optional_text(base_state.get("next_move")) or None,
                    recommendation=_optional_text(recommended_state.get("next_move"))
                    or None,
                    description="Choose how Forge should proceed on the next turn.",
                    options=[
                        InteractionOption(
                            option_id="continue",
                            label="Continue",
                            value="continue",
                        ),
                        InteractionOption(
                            option_id="refine",
                            label="Refine",
                            value="refine",
                        ),
                        InteractionOption(
                            option_id="explain",
                            label="Explain",
                            value="explain",
                        ),
                    ],
                ),
                InteractionField(
                    field_id="response_detail",
                    label="Response detail",
                    field_type="choice",
                    value=_optional_text(base_state.get("response_detail"))
                    or "balanced",
                    recommendation=_optional_text(
                        recommended_state.get("response_detail")
                    )
                    or "balanced",
                    description="Set how much detail to include in the next response.",
                    options=[
                        InteractionOption(
                            option_id="brief",
                            label="Brief",
                            value="brief",
                        ),
                        InteractionOption(
                            option_id="balanced",
                            label="Balanced",
                            value="balanced",
                        ),
                        InteractionOption(
                            option_id="deep",
                            label="Deep",
                            value="deep",
                        ),
                    ],
                ),
                InteractionField(
                    field_id="refinement_focus",
                    label="Refinement focus",
                    field_type="string",
                    value=str(base_state.get("refinement_focus", "") or ""),
                    description="Optional focus for the next pass, such as shorter, safer, or more explicit.",
                    placeholder="Optional focus",
                ),
            ],
        )

    def _irb_action(
        self,
        action_id: str,
        label: str,
        action_type: str,
        *,
        primary: bool = False,
        disabled: bool = False,
        state_patch: Dict[str, Any] | None = None,
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return {
            "action_id": action_id,
            "action_type": action_type,
            "label": label,
            "primary": bool(primary),
            "disabled": bool(disabled),
            "state_patch": normalize_forge_irb_state(state_patch or {}),
            "metadata": dict(metadata or {}),
        }

    def _build_irb_configuration_block(
        self,
        state: Mapping[str, Any],
    ) -> Dict[str, Any]:
        configuration = _mapping_to_dict(state.get("configuration"))
        return {
            "block_id": "steer.configuration",
            "block_type": "configuration",
            "label": "Continuation Settings",
            "description": "Choose how Forge should continue.",
            "state_key": "configuration",
            "fields": [
                {
                    "field_id": "next_move",
                    "label": "Next move",
                    "field_type": "choice",
                    "value": _optional_text(configuration.get("next_move"))
                    or "continue",
                    "recommendation": "continue",
                    "options": [
                        {
                            "option_id": "continue",
                            "label": "Continue",
                            "value": "continue",
                        },
                        {"option_id": "refine", "label": "Refine", "value": "refine"},
                        {
                            "option_id": "explain",
                            "label": "Explain",
                            "value": "explain",
                        },
                    ],
                },
                {
                    "field_id": "response_detail",
                    "label": "Response detail",
                    "field_type": "choice",
                    "value": _optional_text(configuration.get("response_detail"))
                    or "balanced",
                    "recommendation": "balanced",
                    "options": [
                        {"option_id": "brief", "label": "Brief", "value": "brief"},
                        {
                            "option_id": "balanced",
                            "label": "Balanced",
                            "value": "balanced",
                        },
                        {"option_id": "deep", "label": "Deep", "value": "deep"},
                    ],
                },
                {
                    "field_id": "refinement_focus",
                    "label": "Refinement focus",
                    "field_type": "string",
                    "value": str(configuration.get("refinement_focus", "") or ""),
                    "placeholder": "Optional focus",
                },
            ],
        }

    def _looks_like_design_request(self, query: str) -> bool:
        lowered = " ".join(str(query or "").lower().split())
        if not lowered:
            return False
        if re.search(r"\bdesign\b", lowered):
            return True
        if re.search(r"\b(plan|sketch|concept|mock)\b", lowered) and re.search(
            r"\b(game|app|feature|product|ui|ux|level)\b", lowered
        ):
            return True
        return False

    def _looks_like_game_design(self, query: str) -> bool:
        lowered = " ".join(str(query or "").lower().split())
        return bool(
            re.search(r"\b(game|3d|2d|platformer|arcade|shooter|rpg)\b", lowered)
        )

    def build_design_options_irb(
        self,
        *,
        query: str,
        project_id: str = "",
        session_id: str = "",
        turn_id: str = "",
        work_item_id: str | None = None,
        work_item_ref: str | None = None,
        control_policy: str = "i_choose",
        sequence: int = 1,
    ) -> Dict[str, Any]:
        """Real decision IRB for design asks — choose / config / toggle only."""
        game = self._looks_like_game_design(query)
        policy = _normalize_control_policy(control_policy)
        if game:
            title = "Design the 3D game"
            summary = (
                "Pick the shape of this game. Submit when it looks right — "
                "Forge will build from your choices."
            )
            blocks: list[Dict[str, Any]] = [
                {
                    "block_id": "design.genre",
                    "block_type": "choose",
                    "label": "Genre / loop",
                    "description": "What kind of play is this?",
                    "state_key": "choices.genre",
                    "required": True,
                    "selection": "single",
                    "options": [
                        {
                            "option_id": "endless_runner",
                            "label": "Endless runner / catch",
                            "value": "endless_runner",
                            "description": "Move, collect, avoid — one screen loop.",
                        },
                        {
                            "option_id": "arena",
                            "label": "Arena / combat",
                            "value": "arena",
                            "description": "Small arena, enemies, score.",
                        },
                        {
                            "option_id": "explore",
                            "label": "Explore / collect",
                            "value": "explore",
                            "description": "Wander a tiny space and find things.",
                        },
                        {
                            "option_id": "puzzle",
                            "label": "Puzzle / skill",
                            "value": "puzzle",
                            "description": "Timing or simple puzzle focus.",
                        },
                    ],
                },
                {
                    "block_id": "design.camera",
                    "block_type": "choose",
                    "label": "Camera / view",
                    "description": "How do we see the world?",
                    "state_key": "choices.camera",
                    "required": True,
                    "selection": "single",
                    "options": [
                        {
                            "option_id": "third_person",
                            "label": "Third person",
                            "value": "third_person",
                        },
                        {
                            "option_id": "top_down",
                            "label": "Top-down",
                            "value": "top_down",
                        },
                        {
                            "option_id": "first_person",
                            "label": "First person",
                            "value": "first_person",
                        },
                        {
                            "option_id": "fixed_side",
                            "label": "Fixed / side-ish",
                            "value": "fixed_side",
                        },
                    ],
                },
                {
                    "block_id": "design.art",
                    "block_type": "choose",
                    "label": "Look",
                    "description": "Art direction for a simple build.",
                    "state_key": "choices.art",
                    "selection": "single",
                    "options": [
                        {
                            "option_id": "low_poly",
                            "label": "Low-poly 3D",
                            "value": "low_poly",
                        },
                        {
                            "option_id": "neon",
                            "label": "Neon / arcade",
                            "value": "neon",
                        },
                        {
                            "option_id": "soft",
                            "label": "Soft / toy-like",
                            "value": "soft",
                        },
                        {
                            "option_id": "minimal",
                            "label": "Minimal shapes",
                            "value": "minimal",
                        },
                    ],
                },
                {
                    "block_id": "design.scope",
                    "block_type": "choose",
                    "label": "Scope",
                    "description": "How big should v1 be?",
                    "state_key": "choices.scope",
                    "selection": "single",
                    "options": [
                        {
                            "option_id": "single_html",
                            "label": "Single HTML file (no build)",
                            "value": "single_html",
                            "description": "Open in browser — fastest.",
                        },
                        {
                            "option_id": "small_folder",
                            "label": "Small folder of files",
                            "value": "small_folder",
                        },
                    ],
                },
                {
                    "block_id": "design.mobile",
                    "block_type": "toggle",
                    "label": "Touch / mobile controls",
                    "description": "Support touch as well as keyboard/mouse.",
                    "state_key": "toggles.mobile_controls",
                    "default_value": True,
                    "recommendation": True,
                },
                {
                    "block_id": "design.name",
                    "block_type": "configuration",
                    "label": "Name & notes",
                    "state_key": "configuration",
                    "fields": [
                        {
                            "field_id": "game_title",
                            "label": "Game title",
                            "field_type": "string",
                            "value": "",
                            "recommendation": "Star Catch 3D",
                            "placeholder": "e.g. Star Catch 3D",
                        },
                        {
                            "field_id": "extra_notes",
                            "label": "Anything else?",
                            "field_type": "multiline",
                            "value": "",
                            "placeholder": "Optional vibe, must-have mechanic…",
                        },
                    ],
                },
            ]
            recommended = {
                "choices": {
                    "genre": "endless_runner",
                    "camera": "third_person",
                    "art": "low_poly",
                    "scope": "single_html",
                },
                "toggles": {"mobile_controls": True},
                "configuration": {
                    "game_title": "Star Catch 3D",
                    "extra_notes": "",
                },
            }
        else:
            title = "Design choices"
            summary = "Pick options so Forge knows what to design next."
            blocks = [
                {
                    "block_id": "design.depth",
                    "block_type": "choose",
                    "label": "Depth",
                    "state_key": "choices.depth",
                    "selection": "single",
                    "options": [
                        {
                            "option_id": "sketch",
                            "label": "Light sketch",
                            "value": "sketch",
                        },
                        {
                            "option_id": "spec",
                            "label": "Clear spec",
                            "value": "spec",
                        },
                        {
                            "option_id": "build_ready",
                            "label": "Build-ready plan",
                            "value": "build_ready",
                        },
                    ],
                },
                {
                    "block_id": "design.focus",
                    "block_type": "configuration",
                    "label": "Focus",
                    "fields": [
                        {
                            "field_id": "focus_notes",
                            "label": "What matters most?",
                            "field_type": "multiline",
                            "value": "",
                            "placeholder": "Users, vibe, must-haves…",
                        }
                    ],
                },
            ]
            recommended = {
                "choices": {"depth": "spec"},
                "configuration": {"focus_notes": ""},
            }

        state = fill_forge_irb_recommendations({}, recommended) if policy == "forge_chooses" else normalize_forge_irb_state({})
        # Leave empty for i_choose so user picks; still store recommendations.
        if policy == "i_choose":
            state = normalize_forge_irb_state(
                {
                    "choices": {},
                    "toggles": {},
                    "configuration": {},
                }
            )
        status = "auto_submitted" if policy == "forge_chooses" else "waiting"
        actions = [
            self._irb_action(
                "action.fill_recommendations",
                "Fill with Forge's recommendations",
                "fill_with_recommendations",
            ),
            self._irb_action(
                "action.submit_continue",
                "Submit edit" if status == "auto_submitted" else "Submit",
                "submit_and_continue",
                primary=True,
            ),
        ]
        canvas = {
            "schema": "forge_irb_v2",
            "irb_id": f"irb.design.{session_id or 'session'}.{sequence}",
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": turn_id or None,
            "work_item_id": work_item_id,
            "work_item_ref": work_item_ref,
            "sequence": sequence,
            "session_index": sequence,
            "revision": 0,
            "target": "hierarchy_top",
            "mode": policy,
            "status": status,
            "title": f"IRB #{sequence} · {title}",
            "summary": summary,
            "blocks": blocks,
            "actions": actions,
            "state": state,
            "recommended_state": normalize_forge_irb_state(recommended),
            "resources": [],
            "continuity": {
                "project_id": project_id,
                "session_id": session_id,
                "turn_id": turn_id or None,
                "target": "hierarchy_top",
                "irb_sequence": sequence,
                "design_query": query,
            },
            "source": {"kind": "design_intent", "source_id": turn_id or ""},
            "metadata": {
                "artifact_kind": "irb",
                "design_intent": True,
                "editable": True,
                "target": "hierarchy_top",
                "irb_sequence": sequence,
                "control_policy": policy,
            },
        }
        return normalize_forge_irb_payload(
            canvas,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )

    def _build_irb_tool_approval_block(
        self,
        *,
        tool_options: Sequence[Mapping[str, Any]],
        governance_requirement: Mapping[str, Any],
    ) -> Dict[str, Any]:
        reason = _optional_text(governance_requirement.get("reason")) or "policy"
        tools = []
        destructive = bool(governance_requirement.get("destructive", False))
        external = bool(governance_requirement.get("external", False))
        for item in tool_options:
            tool_id = _optional_text(item.get("option_id") or item.get("value"))
            if not tool_id:
                continue
            risk = "destructive" if destructive else "high" if external else "medium"
            tools.append(
                {
                    "tool_id": tool_id,
                    "label": str(item.get("label", "") or tool_id),
                    "risk": risk,
                    "reason": str(item.get("description", "") or reason),
                    "args_preview": {},
                    "required": True,
                    "status": "pending",
                }
            )
        return {
            "block_id": "approval.tools",
            "block_type": "tool_approval",
            "label": "Tools Require Approval",
            "description": "Approve the tools Forge can use before it continues.",
            "approval_id": "approval.tools",
            "tools": tools,
            "policy": {
                "policy_id": "confirmation_policy",
                "mode": "required",
                "reason": reason,
            },
            "allow_partial_approval": False,
            "metadata": {"variant": "tool_approval"},
        }

    def _build_irb_resources(
        self,
        *,
        project_id: str,
        selected_file_refs: Sequence[Any],
        selected_tool_ids: Sequence[Any],
        selected_runnable_file_refs: Sequence[Any],
    ) -> list[Dict[str, Any]]:
        resources: list[Dict[str, Any]] = []
        for file_ref in _dedupe_strings(selected_file_refs):
            resources.append(
                {
                    "resource_id": f"file.{file_ref}",
                    "kind": "file",
                    "project_id": project_id,
                    "label": file_ref.rsplit("/", 1)[-1] or file_ref,
                    "subtitle": file_ref,
                    "status": "available",
                    "open": {
                        "target": "panel",
                        "panel": "files",
                        "file_id": file_ref,
                    },
                    "file": {
                        "file_id": file_ref,
                        "title": file_ref.rsplit("/", 1)[-1] or file_ref,
                        "location": file_ref,
                        "media_type": "application/octet-stream",
                        "preview_kind": "unknown",
                        "editable": False,
                        "content_available": True,
                    },
                }
            )
        for tool_id in _dedupe_strings(selected_tool_ids):
            resources.append(
                {
                    "resource_id": f"tool.{tool_id}",
                    "kind": "tool",
                    "project_id": project_id,
                    "label": tool_id,
                    "status": "available",
                    "open": {
                        "target": "panel",
                        "panel": "tools",
                        "tool_id": tool_id,
                    },
                    "tool": {
                        "tool_id": tool_id,
                        "name": tool_id,
                        "enabled": True,
                        "configurable": False,
                        "user_manageable": "details_only",
                    },
                }
            )
        for runnable_ref in _dedupe_strings(selected_runnable_file_refs):
            resources.append(
                {
                    "resource_id": f"runnable_file.{runnable_ref}",
                    "kind": "runnable_file",
                    "project_id": project_id,
                    "label": runnable_ref.rsplit("/", 1)[-1] or runnable_ref,
                    "subtitle": runnable_ref,
                    "status": "available",
                    "open": {
                        "target": "panel",
                        "panel": "programs",
                        "runnable_file_id": runnable_ref,
                    },
                    "runnable_file": {
                        "runnable_file_id": runnable_ref,
                        "file_id": runnable_ref,
                        "title": runnable_ref.rsplit("/", 1)[-1] or runnable_ref,
                        "location": runnable_ref,
                        "extension": "",
                        "runner": "python",
                        "governed": True,
                        "source_editable": True,
                        "run_route": f"/api/runtime/runnable-files/{runnable_ref}/run",
                    },
                }
            )
        return resources

    def _build_response_interaction(
        self,
        *,
        runtime: Any,
        session_id: str,
        turn_id: str,
        work_item_id: str | None,
        work_item_ref: str | None,
        raw_output: Dict[str, Any],
        raw_steps: Any,
        current_state: Dict[str, Any] | None = None,
        existing_canvas: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self._build_forge_irb(
            runtime=runtime,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
            raw_output=raw_output,
            raw_steps=raw_steps,
            current_state=current_state,
            existing_canvas=existing_canvas,
        )

    def _build_forge_irb(
        self,
        *,
        runtime: Any,
        session_id: str,
        turn_id: str,
        work_item_id: str | None,
        work_item_ref: str | None,
        raw_output: Dict[str, Any],
        raw_steps: Any,
        current_state: Dict[str, Any] | None = None,
        existing_canvas: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        route_candidates = _normalize_route_candidates(
            raw_output.get("route_candidates")
        )
        selection_state = _mapping_to_dict(raw_output.get("selection_state"))
        proposal_selection = _mapping_to_dict(selection_state.get("proposal_selection"))
        execution_scope = _mapping_to_dict(selection_state.get("execution_scope"))
        governance_requirement = _mapping_to_dict(
            raw_output.get("governance_requirement")
        )
        annotation = _mapping_to_dict(raw_output.get("annotation"))
        protocol_failure = _mapping_to_dict(
            raw_output.get("protocol_failure") or annotation.get("protocol_failure")
        )
        project_id = _optional_text(raw_output.get("project_id"))
        existing_canvas_payload = _normalize_irb_or_response_interaction(
            existing_canvas,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )
        existing_metadata = _mapping_to_dict(existing_canvas_payload.get("metadata"))
        captured_turn_context = _mapping_to_dict(
            raw_output.get("captured_turn_context")
            or existing_metadata.get("captured_turn_context")
        )
        response_surface_mode = _normalize_response_surface_mode(
            raw_output.get("response_surface_mode")
            or captured_turn_context.get("response_surface_mode")
            or existing_metadata.get("response_surface_mode")
        )
        project_identity = _mapping_to_dict(
            raw_output.get("project_identity")
            or captured_turn_context.get("project_identity")
            or existing_metadata.get("project_identity")
        )
        requires_approval = bool(
            governance_requirement.get("requires_proposal", False)
        ) and not bool(governance_requirement.get("scope_satisfied", False))
        # Simple surface: no IRB chrome. Protocol recovery stays in voice via
        # _apply_protocol_failure_surface. Mandatory tool approval still wins
        # when an approval canvas already exists.
        if response_surface_mode == "simple":
            if protocol_failure and _irb_has_mandatory_approval(existing_canvas_payload):
                return existing_canvas_payload
            return {}
        if protocol_failure and _irb_has_mandatory_approval(existing_canvas_payload):
            return existing_canvas_payload
        # Note: protocol_failure without approval continues below and builds the
        # recovery IRB (Retry as text / Retry with tools / Adjust options).
        control_policy = _normalize_control_policy(
            raw_output.get("control_policy")
            or captured_turn_context.get("control_policy")
            or existing_metadata.get("control_policy")
            or raw_output.get("query_mode")
            or existing_metadata.get("query_mode")
        )
        query_mode = control_policy_to_query_mode(control_policy)
        capability_selection = _normalize_capability_selection(
            _first_present(
                raw_output.get("capability_selection"),
                captured_turn_context.get("capability_selection"),
                existing_metadata.get("capability_selection"),
            ),
            legacy_execution_mode=(
                raw_output.get("execution_mode")
                or captured_turn_context.get("execution_mode")
                or existing_metadata.get("execution_mode")
            ),
        )
        continuation_mode = _normalize_continuation_mode(
            raw_output.get("continuation_mode")
            or captured_turn_context.get("continuation_mode")
            or existing_metadata.get("continuation_mode")
        )
        memory_scope = normalize_memory_scope(
            raw_output.get("memory_scope") or existing_metadata.get("memory_scope")
        )
        access_scope = normalize_access_scope(
            raw_output.get("access_scope") or existing_metadata.get("access_scope")
        )
        work_mode = _normalize_work_mode(
            raw_output.get("work_mode")
            or raw_output.get("agent_mode")
            or captured_turn_context.get("work_mode")
            or captured_turn_context.get("agent_mode")
            or existing_metadata.get("work_mode")
            or existing_metadata.get("agent_mode")
        )
        selected_model_token = _optional_text(
            raw_output.get("selected_model_token")
            or captured_turn_context.get("selected_model_token")
            or existing_metadata.get("selected_model_token")
        )
        nonstop_run_id = _optional_text(
            raw_output.get("nonstop_run_id")
            or captured_turn_context.get("nonstop_run_id")
            or existing_metadata.get("nonstop_run_id")
        )
        manual_preflight = bool(raw_output.get("manual_preflight", False))
        saved_view_refs, viewport_preview_refs = _extract_saved_view_refs(raw_steps)
        has_workspace_preview = bool(saved_view_refs or viewport_preview_refs)

        base_state = normalize_forge_irb_state(
            _mapping_to_dict(existing_canvas_payload.get("state"))
        )
        base_state = merge_forge_irb_state(base_state, _mapping_to_dict(current_state))
        if selected_model_token:
            base_state["selected_model_token"] = selected_model_token
        for state_key in ("selected_file_refs", "selected_program_refs"):
            captured_values = _dedupe_strings(
                list(
                    raw_output.get(state_key)
                    or captured_turn_context.get(state_key)
                    or []
                )
            )
            if captured_values and not list(base_state.get(state_key) or []):
                base_state[state_key] = captured_values
        if not list(base_state.get("selected_runnable_file_refs") or []):
            base_state["selected_runnable_file_refs"] = list(
                base_state.get("selected_program_refs") or []
            )
        if requires_approval and not list(base_state.get("selected_tool_ids") or []):
            inferred_tool_ids = _dedupe_strings(
                [
                    *list(proposal_selection.get("proposed_tool_ids") or []),
                    *list(execution_scope.get("allowed_tool_ids") or []),
                ]
            )
            if inferred_tool_ids:
                base_state["selected_tool_ids"] = inferred_tool_ids
        base_state = normalize_forge_irb_state(base_state)
        configuration = _mapping_to_dict(base_state.get("configuration"))
        choices = _mapping_to_dict(base_state.get("choices"))
        selected_route_id = _optional_text(
            configuration.get("selected_route_id") or choices.get("selected_route_id")
        )
        if not selected_route_id:
            selected_route_id = self._first_allowed_route_id(route_candidates)
            if selected_route_id:
                choices["selected_route_id"] = selected_route_id
                configuration["selected_route_id"] = selected_route_id
        configuration.setdefault("next_move", "continue")
        configuration.setdefault("response_detail", "balanced")
        configuration.setdefault("refinement_focus", "")
        configuration.setdefault("preserve_inferred_defaults", True)
        base_state["choices"] = choices
        base_state["configuration"] = configuration
        base_state = normalize_forge_irb_state(base_state)
        route_options = self._build_route_options(
            route_candidates,
            selected_route_id=selected_route_id,
        )
        meaningful_route_choice = self._has_meaningful_route_choice(route_candidates)
        relevant_tool_ids = _dedupe_strings(
            [
                *list(base_state.get("selected_tool_ids") or []),
                *(
                    list(proposal_selection.get("proposed_tool_ids") or [])
                    if requires_approval
                    else []
                ),
                *(
                    list(execution_scope.get("allowed_tool_ids") or [])
                    if requires_approval
                    else []
                ),
            ]
        )
        recommended_state: Dict[str, Any] = {}
        recommended_state["configuration"] = {
            "next_move": "continue",
            "response_detail": "balanced",
            "refinement_focus": "",
            "preserve_inferred_defaults": True,
            **(
                {"selected_route_id": selected_route_id}
                if selected_route_id and (manual_preflight or meaningful_route_choice)
                else {}
            ),
        }
        recommended_state["choices"] = (
            {"selected_route_id": selected_route_id}
            if selected_route_id and (manual_preflight or meaningful_route_choice)
            else {}
        )
        if relevant_tool_ids:
            recommended_state["selected_tool_ids"] = list(relevant_tool_ids)
        recommended_state["selected_file_refs"] = list(
            base_state.get("selected_file_refs") or []
        )
        recommended_state["selected_runnable_file_refs"] = list(
            base_state.get("selected_runnable_file_refs") or []
        )
        if selected_model_token:
            recommended_state["selected_model_token"] = selected_model_token
        recommended_state = normalize_forge_irb_state(recommended_state)
        interaction_state = (
            fill_forge_irb_recommendations(base_state, recommended_state)
            if query_mode == "forge_choose"
            else normalize_forge_irb_state(base_state)
        )
        if protocol_failure and not requires_approval:
            failure_tool_ids = _dedupe_strings(
                list(protocol_failure.get("selected_tool_ids") or [])
                or list(interaction_state.get("selected_tool_ids") or [])
            )
            if failure_tool_ids:
                interaction_state["selected_tool_ids"] = list(failure_tool_ids)
                recommended_state["selected_tool_ids"] = list(failure_tool_ids)
            resources = self._build_irb_resources(
                project_id=project_id,
                selected_file_refs=list(interaction_state.get("selected_file_refs") or []),
                selected_tool_ids=failure_tool_ids,
                selected_runnable_file_refs=list(
                    interaction_state.get("selected_runnable_file_refs") or []
                ),
            )
            recovery_message = self._protocol_recovery_text(
                project_identity,
                failure=protocol_failure,
                existing_public=_sanitize_protocol_text(
                    protocol_failure.get("message")
                    or raw_output.get("public_text")
                    or raw_output.get("response")
                ),
            )
            recovery_blocks = [
                {
                    "block_id": "protocol.recovery",
                    "block_type": "text",
                    "label": "Recovery",
                    "description": recovery_message,
                    "text": recovery_message,
                    "tone": "warning",
                    "metadata": {
                        "variant": "protocol_recovery",
                        "protocol_failure": dict(protocol_failure),
                    },
                }
            ]
            if resources:
                recovery_blocks.append(
                    {
                        "block_id": "resources.protocol_recovery",
                        "block_type": "resource",
                        "label": "Resources",
                        "description": "Tools and resources connected to this failed attempt.",
                        "resource_ids": [item["resource_id"] for item in resources],
                        "display": "chips",
                        "allowed_kinds": ["file", "tool", "runnable_file"],
                    }
                )
            actions = [
                self._irb_action(
                    "action.retry_text",
                    "Retry as text",
                    "retry",
                    primary=True,
                    state_patch={
                        "configuration": {"next_move": "retry_as_text"},
                        # Explicit empty clears tools via merge_forge_irb_state.
                        "selected_tool_ids": [],
                    },
                    metadata={
                        "prompt": (
                            "Retry the last request as a normal text answer. "
                            "Do not use workspace tools for this retry unless the user "
                            "explicitly asks for tool execution again."
                        ),
                        "selected_tool_ids": [],
                    },
                ),
                self._irb_action(
                    "action.retry_tools",
                    "Retry with tools",
                    "retry",
                    disabled=not bool(failure_tool_ids),
                    state_patch={"configuration": {"next_move": "retry_with_tools"}},
                    metadata={
                        "prompt": (
                            "Retry the last request and execute the required workspace "
                            "tools. Return valid tool calls when tools are required."
                        ),
                        "selected_tool_ids": list(failure_tool_ids),
                    },
                ),
                self._irb_action(
                    "action.adjust_options",
                    "Adjust options",
                    "configure",
                    state_patch={
                        "configuration": {"next_move": "change_model_or_options"}
                    },
                ),
            ]
            canvas = {
                "schema": "forge_irb_v2",
                "irb_id": (
                    _optional_text(existing_canvas_payload.get("irb_id"))
                    or f"irb.{work_item_id or turn_id}"
                ),
                "project_id": project_id,
                "session_id": session_id,
                "turn_id": turn_id,
                "work_item_id": work_item_id,
                "work_item_ref": _optional_text(work_item_ref) or None,
                "mode": control_policy,
                "status": "blocked",
                "title": (
                    f"Retry In {_optional_text(project_identity.get('project_title'))}"
                    if _optional_text(project_identity.get("project_title"))
                    else "Retry In This Project"
                ),
                "summary": recovery_message,
                "blocks": recovery_blocks,
                "actions": actions,
                "state": normalize_forge_irb_state(interaction_state),
                "recommended_state": normalize_forge_irb_state(recommended_state),
                "resources": resources,
                "continuity": {
                    "session_id": session_id,
                    "turn_id": turn_id,
                    "work_item_id": work_item_id,
                    "work_item_ref": _optional_text(work_item_ref) or None,
                },
                "metadata": {
                    "interaction_phase": "protocol_recovery",
                    "query_mode": query_mode,
                    "control_policy": control_policy,
                    "capability_selection": list(capability_selection),
                    "continuation_mode": continuation_mode,
                    "work_mode": work_mode,
                    "memory_scope": memory_scope,
                    "access_scope": access_scope,
                    "selected_model_token": selected_model_token or None,
                    "captured_turn_context": captured_turn_context,
                    "protocol_failure": dict(protocol_failure),
                    "project_identity": project_identity or None,
                    "created_at": datetime.now(timezone.utc)
                    .replace(microsecond=0)
                    .isoformat(),
                },
            }
            return normalize_forge_irb_payload(
                canvas,
                project_id=project_id,
                session_id=session_id,
                turn_id=turn_id,
                work_item_id=work_item_id,
                work_item_ref=work_item_ref,
            )
        # Explicit model/top-proposed IRB only — never invent "Choose How Forge Continues".
        model_irb = _normalize_irb_or_response_interaction(
            raw_output.get("irb")
            or raw_output.get("proposed_irb")
            or raw_output.get("hierarchy_irb")
            or annotation.get("irb"),
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )
        model_blocks = [
            item
            for item in list(model_irb.get("blocks") or [])
            if isinstance(item, Mapping)
            and _optional_text(item.get("block_type"))
            in {
                "text",
                "choose",
                "toggle",
                "configuration",
                "tool_approval",
                "resource",
            }
        ]
        # Drop generic runtime theater blocks if a model form still carries them.
        _banned_block_ids = {
            "steer.route",
            "steer.configuration",
            "summary.interaction",
            "preview.view",
            "resources.current",
        }
        model_blocks = [
            item
            for item in model_blocks
            if _optional_text(item.get("block_id")) not in _banned_block_ids
            and _optional_text(_mapping_to_dict(item.get("metadata")).get("variant"))
            not in {"route_selector", "interaction_summary"}
        ]

        # Hierarchy top / model may attach pending IRB (create_irb) — never invent one.
        hierarchy_pending = _mapping_to_dict(
            _mapping_to_dict(raw_output.get("hierarchy_run")).get("pending_irb")
            or raw_output.get("pending_irb")
        )
        if not requires_approval and not model_blocks and hierarchy_pending.get("blocks"):
            model_irb = hierarchy_pending
            model_blocks = [
                item
                for item in list(hierarchy_pending.get("blocks") or [])
                if isinstance(item, Mapping)
            ]
            if hierarchy_pending.get("recommended_state"):
                recommended_state = normalize_forge_irb_state(
                    hierarchy_pending.get("recommended_state")
                )
            if hierarchy_pending.get("state"):
                interaction_state = normalize_forge_irb_state(
                    hierarchy_pending.get("state")
                )

        if not requires_approval and not model_blocks:
            # No real decision ask from top/model — do not emit IRB chrome.
            return {}

        if requires_approval:
            title = self._approval_heading(
                governance_requirement=governance_requirement,
            )
            summary_text = self._approval_summary_text(
                governance_requirement=governance_requirement,
                tool_ids=relevant_tool_ids,
                agent_ids=[],
            )
        else:
            title = _optional_text(model_irb.get("title")) or "Decision"
            if title.startswith("IRB #") or title.startswith("IRB ·"):
                parts = title.split("·", 1)
                title = parts[1].strip() if len(parts) > 1 else title
            summary_text = _optional_text(model_irb.get("summary")) or ""

        blocks: list[Dict[str, Any]] = []
        if summary_text and requires_approval:
            blocks.append(
                {
                    "block_id": "summary.interaction",
                    "block_type": "text",
                    "label": "Summary",
                    "description": summary_text,
                    "text": summary_text,
                    "tone": "warning",
                    "metadata": {"variant": "interaction_summary"},
                }
            )
        tool_options = self._build_tool_options(
            runtime,
            selected_tool_ids=relevant_tool_ids,
        )
        resources = self._build_irb_resources(
            project_id=project_id,
            selected_file_refs=list(interaction_state.get("selected_file_refs") or []),
            selected_tool_ids=relevant_tool_ids,
            selected_runnable_file_refs=list(
                interaction_state.get("selected_runnable_file_refs") or []
            ),
        )
        if requires_approval:
            blocks.append(
                self._build_irb_tool_approval_block(
                    tool_options=[item.to_dict() for item in tool_options],
                    governance_requirement=governance_requirement,
                )
            )
        else:
            # Only what the model proposed (choose / configuration / toggle / …).
            blocks.extend(dict(item) for item in model_blocks)
            if model_irb.get("state"):
                interaction_state = merge_forge_irb_state(
                    interaction_state, _mapping_to_dict(model_irb.get("state"))
                )
            if model_irb.get("recommended_state"):
                recommended_state = merge_forge_irb_state(
                    recommended_state,
                    _mapping_to_dict(model_irb.get("recommended_state")),
                )

        # --- Artifact sequence: IRB #1, #2, … per session ---
        irb_sequence = self._allocate_irb_sequence(
            runtime=runtime,
            session_id=session_id,
            existing=existing_canvas_payload,
            turn_id=turn_id,
        )
        irb_revision = max(
            0,
            int(existing_canvas_payload.get("revision") or 0)
            if existing_canvas_payload
            else 0,
        )
        irb_id = (
            _optional_text(existing_canvas_payload.get("irb_id"))
            or _optional_text(model_irb.get("irb_id"))
            or f"irb.{session_id}.{irb_sequence}"
        )

        # Decision field language: choose / configuration / toggle (+ approval gate)
        if requires_approval:
            actions = [
                self._irb_action(
                    "action.approve_tools",
                    "Approve & continue",
                    "approve_tools",
                    primary=True,
                ),
                self._irb_action("action.deny_tools", "Deny & stop", "deny_tools"),
            ]
            status_token = "blocked"
            summary = (
                "Forge cannot continue until you approve or deny the tools below."
            )
        elif control_policy == "i_choose":
            actions = [
                self._irb_action(
                    "action.fill_recommendations",
                    "Fill with Forge's recommendations",
                    "fill_with_recommendations",
                ),
                self._irb_action(
                    "action.submit_continue",
                    "Submit",
                    "submit_and_continue",
                    primary=True,
                ),
            ]
            status_token = "waiting"
            summary = summary_text or (
                "I choose: edit this form, optionally fill with Forge recommendation, then submit. "
                "Answer returns to the top of the hierarchy."
            )
        else:
            # Forge chooses: auto-filled and auto-submitted; still visible + editable.
            interaction_state = fill_forge_irb_recommendations(
                interaction_state, recommended_state
            )
            actions = [
                self._irb_action(
                    "action.fill_recommendations",
                    "Fill with Forge's recommendations",
                    "fill_with_recommendations",
                ),
                self._irb_action(
                    "action.submit_continue",
                    "Submit edit",
                    "submit_and_continue",
                    primary=True,
                ),
            ]
            status_token = "auto_submitted"
            summary = summary_text or (
                "Forge chooses: filled and sent automatically. "
                "You can still edit and resubmit anytime — answer goes to the top of the hierarchy."
            )

        display_title = f"IRB #{irb_sequence}" + (f" · {title}" if title else "")
        canvas = {
            "schema": "forge_irb_v2",
            "irb_id": irb_id,
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": turn_id,
            "work_item_id": work_item_id,
            "work_item_ref": _optional_text(work_item_ref) or None,
            "sequence": irb_sequence,
            "session_index": irb_sequence,
            "revision": irb_revision,
            "target": "hierarchy_top",
            "mode": control_policy,
            "status": status_token,
            "title": display_title,
            "summary": summary,
            "blocks": blocks,
            "actions": actions,
            "state": interaction_state,
            "recommended_state": recommended_state,
            "resources": resources,
            "continuity": {
                "project_id": project_id,
                "session_id": session_id,
                "turn_id": turn_id,
                "work_item_id": work_item_id,
                "work_item_ref": _optional_text(work_item_ref) or None,
                "selected_model_token": selected_model_token or None,
                "nonstop_run_id": nonstop_run_id or None,
                "selected_file_refs": list(
                    interaction_state.get("selected_file_refs") or []
                ),
                "selected_tool_ids": list(
                    interaction_state.get("selected_tool_ids") or []
                ),
                "selected_runnable_file_refs": list(
                    interaction_state.get("selected_runnable_file_refs") or []
                ),
                "source_turn_id": turn_id,
                "source_irb_id": irb_id,
                "canvas_source": "turn",
                "irb_sequence": irb_sequence,
                "irb_revision": irb_revision,
                "target": "hierarchy_top",
            },
            "governance": (
                {
                    "requires_approval": True,
                    "requirement": dict(governance_requirement),
                    "pending_tool_ids": list(relevant_tool_ids),
                }
                if requires_approval
                else None
            ),
            "source": {
                "kind": "turn",
                "source_id": turn_id,
                "metadata": {
                    "raw_status": str(raw_output.get("status", "") or ""),
                    "workspace_preview_refs": list(viewport_preview_refs),
                    "saved_view_refs": list(saved_view_refs),
                },
            },
            "metadata": {
                "artifact_kind": "irb",
                "irb_sequence": irb_sequence,
                "irb_revision": irb_revision,
                "editable": True,
                "target": "hierarchy_top",
                "route_candidates": [dict(item) for item in route_candidates],
                "capability_selection": list(capability_selection),
                "work_mode": work_mode,
                "agent_mode": work_mode,
                "control_policy": control_policy,
                "continuation_mode": continuation_mode,
                "memory_scope": memory_scope,
                "access_scope": access_scope,
                "selected_model_token": selected_model_token,
                "nonstop_run_id": nonstop_run_id or None,
                "captured_turn_context": dict(captured_turn_context),
                "interaction_phase": (
                    "approval" if requires_approval else "model_decision"
                ),
                "manual_preflight": False,
                "governance_requirement": dict(governance_requirement),
                "selection_state": dict(selection_state),
                "project_id": project_id,
            },
        }
        return normalize_forge_irb_payload(
            canvas,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )

    def _allocate_irb_sequence(
        self,
        *,
        runtime: Any,
        session_id: str,
        existing: Mapping[str, Any] | None,
        turn_id: str,
    ) -> int:
        """Session artifact numbers: IRB #1, #2, … Monotonic per session."""
        existing_payload = _mapping_to_dict(existing)
        existing_seq = existing_payload.get("sequence") or existing_payload.get(
            "session_index"
        )
        if existing_seq:
            try:
                number = int(existing_seq)
                if number > 0:
                    return number
            except (TypeError, ValueError):
                pass
        meta_seq = _mapping_to_dict(existing_payload.get("metadata")).get(
            "irb_sequence"
        )
        if meta_seq:
            try:
                number = int(meta_seq)
                if number > 0:
                    return number
            except (TypeError, ValueError):
                pass

        # Prefer turn-kernel continuity counter when available.
        last = 0
        try:
            turn_kernel = self._turn_kernel_for_runtime(runtime)
            continuity = turn_kernel.build_turn_continuity(session_id)
            raw = _mapping_to_dict(continuity).get("session_irb_sequence")
            if raw is not None:
                last = max(0, int(raw))
        except Exception:
            last = 0

        next_seq = last + 1
        try:
            turn_kernel = self._turn_kernel_for_runtime(runtime)
            turn_kernel.update_turn(
                turn_id,
                session_id,
                intent_frame_patch={
                    "turn_outcome": {"session_irb_sequence": next_seq},
                },
            )
        except Exception:
            pass
        return next_seq

    def _apply_state_to_interaction(
        self,
        interaction: Dict[str, Any],
        *,
        session_id: str,
        turn_id: str,
        work_item_id: str | None,
        work_item_ref: str | None,
        state: Dict[str, Any],
    ) -> Dict[str, Any]:
        payload = normalize_response_interaction_payload(
            interaction,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )
        if not payload:
            return {}
        payload["state"] = dict(state)
        blocks = payload.get("blocks")
        if isinstance(blocks, list):
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                state_key = _optional_text(block.get("state_key"))
                if not state_key:
                    continue
                value = state.get(state_key)
                block["value"] = value
                options = block.get("options")
                if not isinstance(options, list):
                    continue
                selected_values = (
                    set(_dedupe_strings(list(value or [])))
                    if isinstance(value, list)
                    else {_optional_text(value)}
                    if _optional_text(value)
                    else set()
                )
                for option in options:
                    if not isinstance(option, dict):
                        continue
                    option_token = _optional_text(
                        option.get("option_id") or option.get("value")
                    )
                    option["selected"] = option_token in selected_values
        return normalize_response_interaction_payload(
            payload,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )

    def _apply_state_to_irb(
        self,
        irb: Dict[str, Any],
        *,
        project_id: str,
        session_id: str,
        turn_id: str,
        work_item_id: str | None,
        work_item_ref: str | None,
        state: Dict[str, Any],
        status: str | None = None,
        action_id: str | None = None,
    ) -> Dict[str, Any]:
        payload = normalize_forge_irb_payload(
            irb,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )
        if not payload:
            return {}
        payload["state"] = normalize_forge_irb_state(state)
        if status:
            payload["status"] = status
        if action_id:
            payload["continuity"] = {
                **_mapping_to_dict(payload.get("continuity")),
                "action_id": action_id,
            }
        payload["updated_at"] = ""
        return normalize_forge_irb_payload(
            payload,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )

    def _state_patch_for_irb_action(
        self,
        irb: Mapping[str, Any],
        action_id: str | None,
    ) -> Dict[str, Any]:
        action_token = _optional_text(action_id)
        if not action_token:
            return {}
        for action in list(irb.get("actions") or []):
            action_payload = _mapping_to_dict(action)
            if _optional_text(action_payload.get("action_id")) != action_token:
                continue
            return normalize_forge_irb_state(action_payload.get("state_patch"))
        return {}

    def _irb_action_prompt(self, irb: Mapping[str, Any], action_id: str | None) -> str:
        """Packet returned to hierarchy top when an IRB is submitted / resubmitted."""
        action_token = _optional_text(action_id)
        if action_token:
            for action in list(irb.get("actions") or []):
                action_payload = _mapping_to_dict(action)
                if _optional_text(action_payload.get("action_id")) != action_token:
                    continue
                metadata = _mapping_to_dict(action_payload.get("metadata"))
                prompt = _optional_text(metadata.get("prompt"))
                if prompt:
                    return prompt
        sequence = irb.get("sequence") or _mapping_to_dict(irb.get("metadata")).get(
            "irb_sequence"
        )
        revision = irb.get("revision") or 0
        state = normalize_forge_irb_state(irb.get("state"))
        return "\n".join(
            [
                f"IRB artifact #{sequence or '?'} (revision {revision}) submitted to hierarchy top.",
                f"Mode: {_optional_text(irb.get('mode')) or 'forge_chooses'}.",
                f"Title: {_optional_text(irb.get('title')) or 'IRB'}.",
                "Apply this decision packet and continue. Do not invent a conflicting form.",
                f"STATE_JSON:{state}",
            ]
        )

    def _irb_action_metadata(
        self, irb: Mapping[str, Any], action_id: str | None
    ) -> Dict[str, Any]:
        action_token = _optional_text(action_id)
        if not action_token:
            return {}
        for action in list(irb.get("actions") or []):
            action_payload = _mapping_to_dict(action)
            if _optional_text(action_payload.get("action_id")) != action_token:
                continue
            return _mapping_to_dict(action_payload.get("metadata"))
        return {}

    def _legacy_state_from_irb_state(
        self,
        state: Mapping[str, Any],
        *,
        default_next_move: str | None = None,
    ) -> Dict[str, Any]:
        irb_state = normalize_forge_irb_state(state)
        configuration = _mapping_to_dict(irb_state.get("configuration"))
        choices = _mapping_to_dict(irb_state.get("choices"))
        legacy = _normalize_interaction_state(
            {
                "selected_tool_ids": list(irb_state.get("selected_tool_ids") or []),
                "selected_file_refs": list(irb_state.get("selected_file_refs") or []),
                "selected_program_refs": list(
                    irb_state.get("selected_runnable_file_refs")
                    or irb_state.get("selected_program_refs")
                    or []
                ),
                "selected_route_id": _optional_text(
                    configuration.get("selected_route_id")
                    or choices.get("selected_route_id")
                ),
                "next_move": _optional_text(configuration.get("next_move"))
                or default_next_move,
                "response_detail": _optional_text(
                    configuration.get("response_detail")
                )
                or "balanced",
                "refinement_focus": str(
                    configuration.get("refinement_focus", "") or ""
                ),
                "preserve_inferred_defaults": bool(
                    configuration.get("preserve_inferred_defaults", True)
                ),
                "taskation_mode": "agent",
            },
            default_next_move=default_next_move,
        )
        return legacy

    def _resolve_interaction_target(
        self,
        *,
        runtime: Any,
        session_id: str,
        turn_id: str | None = None,
        work_item_id: str | None = None,
    ) -> Dict[str, Any]:
        turn_kernel = self._turn_kernel_for_runtime(runtime)
        resolved_turn = (
            turn_kernel.get_turn(session_id, str(turn_id))
            if _optional_text(turn_id)
            else turn_kernel.get_latest_turn(session_id)
        )
        turn_outcome = {}
        if (
            resolved_turn is not None
            and isinstance(getattr(resolved_turn, "intent_frame", None), Mapping)
            and isinstance(resolved_turn.intent_frame.get("turn_outcome"), Mapping)
        ):
            turn_outcome = dict(resolved_turn.intent_frame.get("turn_outcome") or {})
        resolved_work_item_id = _optional_text(work_item_id) or _optional_text(
            turn_outcome.get("work_item_id")
        )
        resolved_work_item_ref = (
            _optional_text(turn_outcome.get("work_item_ref")) or None
        )
        work_item = None
        context_store = self._work_item_context_store(
            runtime,
            work_item_ref=resolved_work_item_ref,
        )
        getter = getattr(context_store, "get_work_item", None)
        if callable(getter) and resolved_work_item_id:
            work_item = getter(resolved_work_item_id)
            if work_item is not None and not resolved_work_item_ref:
                resolved_work_item_ref = (
                    _optional_text(getattr(work_item, "storage_ref", None)) or None
                )
        interaction = {}
        if work_item is not None:
            interaction = _mapping_to_dict(
                getattr(work_item, "response_interaction", {})
            )
        if not interaction:
            interaction = _mapping_to_dict(turn_outcome.get("response_interaction"))
        continuity = {}
        if not interaction or not resolved_work_item_id or not resolved_work_item_ref:
            continuity = turn_kernel.build_turn_continuity(session_id)
            if not interaction:
                interaction = _mapping_to_dict(
                    continuity.get("latest_response_interaction")
                )
            if not resolved_work_item_id:
                resolved_work_item_id = _optional_text(
                    continuity.get("latest_work_item_id")
                )
            if not resolved_work_item_ref:
                resolved_work_item_ref = (
                    _optional_text(continuity.get("latest_work_item_ref")) or None
                )
        if work_item is None and callable(getter) and resolved_work_item_id:
            context_store = self._work_item_context_store(
                runtime,
                work_item_ref=resolved_work_item_ref,
            )
            getter = getattr(context_store, "get_work_item", None)
            work_item = getter(resolved_work_item_id)
            if work_item is not None and not resolved_work_item_ref:
                resolved_work_item_ref = (
                    _optional_text(getattr(work_item, "storage_ref", None)) or None
                )
        if work_item is not None and not interaction:
            interaction = _mapping_to_dict(
                getattr(work_item, "response_interaction", {})
            )
        if not resolved_work_item_ref:
            resolved_work_item_ref = (
                _optional_text(interaction.get("work_item_ref")) or None
            )
        resolved_turn_id = (
            _optional_text(turn_id)
            or (str(resolved_turn.turn_id) if resolved_turn is not None else "")
            or _optional_text(interaction.get("turn_id"))
        )
        return {
            "turn_id": resolved_turn_id,
            "work_item_id": resolved_work_item_id or None,
            "work_item_ref": resolved_work_item_ref,
            "work_item": work_item,
            "interaction": interaction,
        }

    def _persist_response_interaction(
        self,
        *,
        runtime: Any,
        session_id: str,
        turn_id: str,
        work_item_id: str | None,
        work_item_ref: str | None,
        interaction: Dict[str, Any],
    ) -> None:
        context_store = self._work_item_context_store(
            runtime,
            work_item_ref=work_item_ref,
        )
        updater = getattr(context_store, "update_work_item", None)
        if callable(updater) and work_item_id:
            updater(work_item_id, response_interaction=dict(interaction))
        self._turn_kernel_for_runtime(runtime).update_turn(
            turn_id,
            session_id,
            intent_frame_patch={
                "turn_outcome": {
                    "work_item_id": work_item_id,
                    "work_item_ref": work_item_ref,
                    "irb": dict(interaction),
                    "response_interaction": dict(interaction),
                }
            },
        )

    def _interaction_action_prompt(
        self,
        interaction: Dict[str, Any],
        action_id: str | None,
    ) -> str:
        action_token = _optional_text(action_id)
        if not action_token:
            return ""
        for item in list(interaction.get("actions") or []):
            payload = _mapping_to_dict(item)
            if _optional_text(payload.get("action_id")) != action_token:
                continue
            return _optional_text(payload.get("prompt"))
        return ""

    def _default_continuation_query(
        self,
        *,
        target: Dict[str, Any],
        interaction: Dict[str, Any],
    ) -> str:
        work_item = target.get("work_item")
        if work_item is not None:
            query_text = _optional_text(getattr(work_item, "query_text", None))
            if query_text:
                return query_text
        interaction_title = _optional_text(interaction.get("title"))
        if interaction_title and interaction_title.lower() != "continue this work":
            return interaction_title
        return "Continue current work."

    def _merge_adapter_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(payload or {})
        adapter_settings = merged.get("adapter_settings")
        if adapter_settings is None:
            return merged
        if not isinstance(adapter_settings, dict):
            raise ValueError("adapter_settings must be an object.")
        adapter_reference = merged.get("adapter_reference")
        adapter_reference_payload = (
            dict(adapter_reference) if isinstance(adapter_reference, dict) else {}
        )
        metadata = adapter_reference_payload.get("metadata")
        metadata_payload = dict(metadata) if isinstance(metadata, dict) else {}
        metadata_payload["settings"] = dict(adapter_settings)
        adapter_reference_payload["metadata"] = metadata_payload
        merged["adapter_reference"] = adapter_reference_payload
        return merged

    def _definition_from_payload(self, payload: Dict[str, Any]) -> AgentDefinition:
        if not isinstance(payload, dict):
            raise ValueError("Agent payload must be an object.")
        payload = self._merge_adapter_settings(payload)
        agent_id = str(payload.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("agent_id is required.")
        adapter = str(payload.get("adapter", "")).strip().lower()
        if not adapter:
            raise ValueError("adapter is required.")
        name = str(payload.get("name", "")).strip() or agent_id
        description = str(payload.get("description", "")).strip()
        metadata = payload.get("metadata")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object.")
        capabilities_payload = payload.get("capabilities")
        if capabilities_payload is None:
            capabilities = CapabilityEnvelope()
        elif isinstance(capabilities_payload, dict):
            capabilities = CapabilityEnvelope.from_mapping(capabilities_payload)
        else:
            raise ValueError("capabilities must be an object.")
        adapter_reference = payload.get("adapter_reference")
        if adapter_reference is not None and not isinstance(adapter_reference, dict):
            raise ValueError("adapter_reference must be an object.")
        adapter_reference_payload = dict(adapter_reference or {})
        health = payload.get("health")
        if health is not None and not isinstance(health, dict):
            raise ValueError("health must be an object.")
        return AgentDefinition(
            agent_id=agent_id,
            name=name,
            adapter=adapter,
            description=description,
            capabilities=capabilities,
            enabled=bool(payload.get("enabled", True)),
            metadata=metadata,
            adapter_reference=adapter_reference_payload or None,
            adapter_ref=payload.get("adapter_ref"),
            profile=payload.get("profile"),
            settings_ref=payload.get("settings_ref"),
            status=str(payload.get("status", "") or ""),
            health=dict(health or {}),
        )

    def list_agents(self) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            manager = runtime.agent_manager
            list_agents = getattr(manager, "list_agents", None)
            if callable(list_agents):
                payload = list_agents()
                if isinstance(payload, Mapping):
                    return dict(payload)
            active_agent_id = None
            getter = getattr(manager, "get_active_agent_id", None)
            if callable(getter):
                try:
                    active_agent_id = getter()
                except Exception:
                    active_agent_id = None
            return {
                "active_agent_id": str(active_agent_id or "").strip() or None,
                "agents": [],
            }

    def list_adapter_manifests(self) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            return runtime.agent_manager.list_adapter_manifests()

    def get_adapter_settings_schema(self, adapter_id: str) -> Dict[str, Any]:
        runtime = self._runtime()
        token = str(adapter_id).strip().lower()
        if not token:
            raise ValueError("adapter_id is required.")
        with runtime.agent_lock:
            return runtime.agent_manager.get_adapter_settings_schema(token)

    def register_agent(
        self,
        payload: Dict[str, Any],
        *,
        creator_agent_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            definition = self._definition_from_payload(payload)

            creator_caps_payload = payload.get("creator_capabilities")
            creator_caps = None
            if creator_caps_payload is not None:
                if not isinstance(creator_caps_payload, dict):
                    raise ValueError("creator_capabilities must be an object.")
                creator_caps = CapabilityEnvelope.from_mapping(creator_caps_payload)

            creator_id = (
                str(creator_agent_id).strip()
                if isinstance(creator_agent_id, str)
                else str(payload.get("creator_agent_id", "")).strip()
            )
            registered = runtime.agent_manager.register_agent(
                definition,
                creator_capabilities=creator_caps,
                creator_agent_id=creator_id or None,
                audit_actor=audit_actor,
            )
            return {
                "agent": runtime.agent_manager.serialize_definition(registered),
                "active_agent_id": runtime.agent_manager.get_active_agent_id(),
            }

    def update_agent(
        self,
        agent_id: str,
        payload: Dict[str, Any],
        *,
        creator_agent_id: str | None = None,
        audit_actor: str = "user",
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        if not isinstance(payload, dict):
            raise ValueError("Agent payload must be an object.")
        payload = self._merge_adapter_settings(payload)
        with runtime.agent_lock:
            creator_caps_payload = payload.get("creator_capabilities")
            creator_caps = None
            if creator_caps_payload is not None:
                if not isinstance(creator_caps_payload, dict):
                    raise ValueError("creator_capabilities must be an object.")
                creator_caps = CapabilityEnvelope.from_mapping(creator_caps_payload)

            creator_id = (
                str(creator_agent_id).strip()
                if isinstance(creator_agent_id, str)
                else str(payload.get("creator_agent_id", "")).strip()
            )
            updated = runtime.agent_manager.update_agent(
                agent_id,
                payload,
                creator_capabilities=creator_caps,
                creator_agent_id=creator_id or None,
                audit_actor=audit_actor,
            )
            return {
                "agent": runtime.agent_manager.serialize_definition(updated),
                "active_agent_id": runtime.agent_manager.get_active_agent_id(),
            }

    def enable_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            definition = runtime.agent_manager.enable_agent(
                agent_id,
                audit_actor=audit_actor,
            )
            return {
                "agent": runtime.agent_manager.serialize_definition(definition),
                "active_agent_id": runtime.agent_manager.get_active_agent_id(),
            }

    def disable_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            definition = runtime.agent_manager.disable_agent(
                agent_id,
                audit_actor=audit_actor,
            )
            return {
                "agent": runtime.agent_manager.serialize_definition(definition),
                "active_agent_id": runtime.agent_manager.get_active_agent_id(),
            }

    def delete_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            definition = runtime.agent_manager.delete_agent(
                agent_id,
                audit_actor=audit_actor,
            )
            return {
                "agent": runtime.agent_manager.serialize_definition(definition),
                "active_agent_id": runtime.agent_manager.get_active_agent_id(),
                "deleted": True,
            }

    def switch_agent(
        self, agent_id: str, *, audit_actor: str = "user"
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            definition = runtime.agent_manager.switch_agent(
                agent_id,
                audit_actor=audit_actor,
            )
            active_agent = runtime.agent_manager.get_active_agent()
            return {
                "agent": runtime.agent_manager.serialize_definition(definition),
                "active_agent_id": runtime.agent_manager.get_active_agent_id(),
                "adapter": str(getattr(active_agent, "adapter", definition.adapter)),
            }

    def _run_multi_agent_turn(
        self,
        *,
        runtime: Any,
        query_text: str,
        parent_context: Dict[str, Any],
        turn_id: str,
        capability_snapshot: Any = None,
        route_candidates: Any = None,
        serious_mission: Any = None,
        action_class: Any = None,
    ) -> Dict[str, Any]:
        agent_manager = getattr(runtime, "agent_manager", None)
        context = {
            **dict(parent_context or {}),
            "capability_snapshot": dict(capability_snapshot or {}),
            "route_candidates": [
                dict(item)
                for item in list(route_candidates or [])
                if isinstance(item, Mapping)
            ],
            "serious_mission": _mapping_to_dict(serious_mission),
            "action_class": str(action_class or ""),
        }

        def child_runner(child_query: str, child_context: Dict[str, Any]) -> Dict[str, Any]:
            return self.query(child_query, child_context)

        mode = _normalize_taskation_mode(context.get("taskation_mode"))
        if mode == "god":
            return self._super_multi_agent_service.run(
                user_id=_optional_text(context.get("user_id")) or "anonymous",
                objective=query_text,
                parent_context=context,
                turn_id=turn_id,
                child_query_runner=child_runner,
            )

        return self._multi_agent_service.run(
            user_id=_optional_text(context.get("user_id")) or "anonymous",
            objective=query_text,
            parent_context=context,
            turn_id=turn_id,
            child_query_runner=child_runner,
        )

    def _live_letter_tool_schemas(self, context: Mapping[str, Any] | None) -> list[Dict[str, Any]]:
        """Project tool catalog for this turn, ranked for the letter kit."""
        from harness.fora.host_context import (
            gate_creator_context_schemas,
            gate_self_read_schemas,
            letter_tool_kit,
            resolve_capability_selection,
            resolve_coding_kit,
            resolve_enabled_plugin_ids,
            resolve_kit_create_tools,
            resolve_selected_tool_ids,
            resolve_tool_schemas,
            resolve_unlimited_kit,
        )

        ctx = dict(context or {})
        selected = resolve_selected_tool_ids(ctx)
        unlimited = resolve_unlimited_kit(ctx)
        coding_kit = resolve_coding_kit(ctx)
        plugin_ids = resolve_enabled_plugin_ids(ctx)
        loader = getattr(self, "_runtime", None)
        if callable(loader):
            try:
                runtime = loader(
                    user_id=ctx.get("user_id") or None,
                    project_id=ctx.get("project_id") or None,
                )
                ensure = getattr(runtime, "ensure_enabled_plugins_loaded", None)
                if callable(ensure):
                    ensure()
                manager = getattr(runtime, "plugin_manager", None)
                # #github (or any plugin id in selected_tool_ids) must load even
                # if plugins.enabled was saved before that seed existed.
                if manager is not None:
                    for token in selected:
                        try:
                            if manager.get_manifest(token) is not None:
                                manager.load(token)
                        except Exception:
                            continue
                if not plugin_ids:
                    plugin_ids = _user_facing_plugin_ids(runtime)
                for token in selected:
                    if token and token not in plugin_ids:
                        try:
                            if manager is not None and manager.get_manifest(token) is not None:
                                plugin_ids.append(token)
                        except Exception:
                            continue
                ctx["enabled_plugin_ids"] = list(plugin_ids)
                getter = getattr(
                    getattr(runtime, "tool_manager", None),
                    "get_tool_schemas",
                    None,
                )
                if callable(getter):
                    overrides = (
                        ctx.get("session_overrides")
                        if isinstance(ctx.get("session_overrides"), dict)
                        else {}
                    )
                    caps = resolve_capability_selection(ctx) or ctx.get(
                        "capability_selection"
                    ) or overrides.get("capability_selection")
                    execution_mode = ctx.get("execution_mode") or overrides.get(
                        "execution_mode"
                    )
                    try:
                        raw_schemas = getter(
                            capability_selection=caps,
                            execution_mode=execution_mode,
                        )
                    except TypeError:
                        raw_schemas = getter()
                    if raw_schemas:
                        return gate_creator_context_schemas(
                            gate_self_read_schemas(
                                letter_tool_kit(
                                    raw_schemas,
                                    selected_ids=selected,
                                    unlimited=unlimited,
                                    plugin_ids=plugin_ids,
                                    coding_kit=coding_kit,
                                    create_tools=resolve_kit_create_tools(ctx),
                                ),
                                ctx,
                            ),
                            ctx,
                        )
            except Exception:
                pass
        return gate_creator_context_schemas(
            gate_self_read_schemas(resolve_tool_schemas(ctx), ctx), ctx
        )

    def _query_via_agent(
        self,
        text: str,
        context: Dict[str, Any] | None,
        *,
        agent_url: str,
    ) -> Dict[str, Any]:
        from harness.fora.host_adapter import exchange, prefer_full_turn_speech
        from harness.fora.host_context import (
            bind_tool_scope,
            ensure_creator_context_allowed,
            ensure_self_read_allowed,
            gate_creator_context_schemas,
            resolve_model_availability,
            resolve_auto_compact_percent,
            resolve_complete_timeout_seconds,
            resolve_dont_stop,
            resolve_max_nodes,
            resolve_max_pulses,
            resolve_max_tool_hops,
            resolve_model_token,
            resolve_response_surface,
            resolve_thinking,
            resolve_tool_timeout_seconds,
            resolve_ultimate_access,
            prepare_letter_tool_args,
        )
        from tools.runtime.tool_audit import agent_view_of_tool_result
        from harness.fora.host_irb import (
            answer_text_from_irb,
            canvas_from_letter_ask,
            options_as_text,
        )
        from harness.fora.host_letter import make_brief, mint_runtime_id
        from harness.fora.session_runtime import (
            load_session_runtime,
            save_session_runtime,
            save_session_runtime_if_newer,
        )

        ctx = enrich_query_context_with_attachment_parts(dict(context or {}))
        user_id = str(ctx.get("user_id") or "")
        project_id = str(ctx.get("project_id") or "")
        session_id = str(ctx.get("session_id") or "")
        access_scope = str(ctx.get("access_scope") or "")
        focus_context = _resolve_active_focus_context(user_id, project_id, session_id or None)
        focus_id = str(ctx.get("focus_id") or focus_context.get("focus_id") or "")
        model_token = resolve_model_token(ctx)
        thinking = resolve_thinking(ctx)
        surface = resolve_response_surface(ctx)
        availability = resolve_model_availability(ctx)
        complete_timeout_seconds = resolve_complete_timeout_seconds(ctx)
        auto_compact_percent = resolve_auto_compact_percent(ctx)
        dont_stop = resolve_dont_stop(ctx) or resolve_ultimate_access(ctx)
        tool_timeout_seconds = resolve_tool_timeout_seconds(ctx)
        max_tool_hops = resolve_max_tool_hops(ctx)
        max_pulses = resolve_max_pulses(ctx)
        max_nodes = resolve_max_nodes(ctx)
        stored = load_session_runtime(project_id, session_id)
        runtime_id = ctx.get("runtime_id") or stored.get("runtime_id")
        latest_kind = str(ctx.get("latest_kind") or "user_said").strip() or "user_said"
        open_irb = stored.get("open_irb") if isinstance(stored.get("open_irb"), dict) else None
        if latest_kind == "human_answered" and open_irb and not _surface_was_named(ctx):
            # Answering an IRB form: the human is on the IRB surface even when
            # the answer post names no surface (the form's own POST does not).
            surface = "irb"
        if ctx.get("force_compact"):
            latest_kind = "you_may_continue"
            if not runtime_id:
                return {
                    "public_text": "Send a message first. There is no live transcript to compact.",
                    "response": "Send a message first. There is no live transcript to compact.",
                    "status": "complete",
                    "via": "agent",
                    "public_steps": [],
                    "steps": [],
                }
        if latest_kind == "human_answered":
            # The UI sends the button label as text and the pick only in
            # state; Forge reads text, so name the pick in words.
            text = answer_text_from_irb(open_irb, ctx.get("state"), text)
            latest = {
                "kind": "human_answered",
                "body": {
                    "irb_id": ctx.get("irb_id"),
                    "action_type": ctx.get("action_type"),
                    "state": ctx.get("state") or {},
                    "text": text,
                },
            }
        elif latest_kind == "you_may_continue":
            latest = {
                "kind": "you_may_continue",
                "body": {"op": "compact" if ctx.get("force_compact") else "continue"},
            }
        else:
            latest = {"kind": "user_said", "body": {"text": text}}
        if not runtime_id and latest.get("kind") == "user_said":
            # Name a new tree here (Forge accepts a harness id on user_said) so
            # Stop or a closed tab can abort it while the first pulse runs;
            # Forge only answers with its own id when that pulse yields.
            runtime_id = mint_runtime_id()
        if isinstance(context, dict) and runtime_id:
            # The WS layer reads this to abort the live tree on cancel/close.
            context["letter_runtime_id"] = str(runtime_id)

        drawings_note = _drawings_world_note(
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            access_scope=access_scope,
            context=ctx,
            text=text if latest.get("kind") == "user_said" else "",
        )
        if drawings_note:
            if latest.get("kind") == "user_said":
                body = dict(latest.get("body") or {})
                existing = str(body.get("text") or text or "").rstrip()
                body["text"] = f"{existing}\n\n{drawings_note}" if existing else drawings_note
                latest["body"] = body
                text = str(body.get("text") or text)

        def run_tool(name: str, args: Dict[str, Any]):
            # Defense in depth: the kit gate keeps self_read off the letter
            # when the option is off; this refuses a hallucinated call too.
            ensure_self_read_allowed(name, ctx)
            ensure_creator_context_allowed(name, ctx)
            scoped = bind_tool_scope(
                prepare_letter_tool_args(
                    name,
                    args,
                    dont_stop=dont_stop,
                    tool_timeout_seconds=tool_timeout_seconds,
                ),
                project_id=project_id,
                access_scope=access_scope,
                user_id=user_id,
                session_id=session_id,
                focus_id=focus_id,
            )
            result = self.run_tool(
                name,
                scoped,
                user_id=user_id or None,
                project_id=project_id or None,
                access_scope=access_scope or None,
            )
            # Audit keys (_cost, _action_log, _truth) stay in the audit records;
            # the agent gets the tool's own answer.
            return agent_view_of_tool_result(result)

        def _public_step(row: Dict[str, Any]) -> Dict[str, Any]:
            name = str(row.get("name") or "tool")
            ok = bool(row.get("ok", True))
            preview = str(row.get("output") or "")
            if len(preview) > 240:
                preview = preview[:240] + "…"
            result_type = "file" if name in {
                "read_file",
                "write_file",
                "search_replace",
                "list_dir",
                "search_code",
            } else "data"
            return {
                "tool_name": name,
                "status": "complete" if ok else "failed",
                "description": f"{name}{' ok' if ok else ' failed'}",
                "result_type": result_type,
                "metadata": {
                    "call_id": str(row.get("call_id") or ""),
                    "ok": ok,
                    "preview": preview,
                },
            }

        mode = str(
            ctx.get("taskation_mode")
            or (ctx.get("session_overrides") or {}).get("taskation_mode")
            or "child"
        )
        project_title = ""
        workspace_path = ""
        project_instructions = ""
        creator_name = ""
        creator_note = ""
        creator_block = ""
        is_creator_home = False

        persistence = getattr(
            getattr(self, "_memory_service", None),
            "persistence",
            None,
        )
        if persistence is None:
            loader = getattr(self, "_runtime", None)
            if callable(loader):
                try:
                    rt = loader(user_id=user_id or None, project_id=project_id or None)
                    persistence = getattr(getattr(rt, "memory_service", None), "persistence", None)
                except Exception:
                    persistence = None

        project_state: Dict[str, Any] = {}
        description = ""
        if persistence is not None and user_id and project_id:
            try:
                get_project = getattr(persistence, "get_project", None)
                if callable(get_project):
                    project = _mapping_to_dict(get_project(user_id, project_id))
                    if project:
                        project_title = _single_line_text(project.get("title") or project.get("name") or "")
                        description = str(project.get("description") or "")
                        raw_state = project.get("state") or project.get("state_json")
                        if isinstance(raw_state, dict):
                            project_state = raw_state
                        elif isinstance(raw_state, str) and raw_state.strip():
                            try:
                                import json as _json
                                parsed = _json.loads(raw_state)
                                if isinstance(parsed, dict):
                                    project_state = parsed
                            except Exception:
                                project_state = {}

                        try:
                            from system.kernel.project_workspace import workspace_path_from_project
                            resolved_workspace = workspace_path_from_project(project)
                            if resolved_workspace is not None:
                                workspace_path = str(resolved_workspace)
                        except Exception:
                            workspace_path = ""

                        creator_name = _single_line_text(
                            project.get("creator_name") or project_state.get("creator_name")
                        )[:80]

                get_profile = getattr(persistence, "get_project_profile", None)
                if callable(get_profile):
                    profile = get_profile(user_id, project_id) or {}
                    if isinstance(profile, dict):
                        conventions = profile.get("project_conventions") or {}
                        if isinstance(conventions, dict):
                            project_instructions = str(conventions.get("description") or "")
                        if not project_instructions and isinstance(profile.get("profile_json"), dict):
                            conventions = (
                                profile["profile_json"].get("project_conventions") or {}
                            )
                            if isinstance(conventions, dict):
                                project_instructions = str(conventions.get("description") or "")
            except Exception:
                pass

        if not project_instructions:
            project_instructions = str(
                ctx.get("project_instructions")
                or (ctx.get("session_overrides") or {}).get("project_instructions")
                or ""
            ).strip()
        doc_fields = resolve_project_doc_fields(
            project_state,
            profile_instructions=project_instructions,
            ctx_instructions=str(
                ctx.get("project_instructions")
                or (ctx.get("session_overrides") or {}).get("project_instructions")
                or ""
            ).strip(),
        )
        project_instructions = doc_fields["project_instructions"]
        project_goals = doc_fields["project_goals"]
        work_state = doc_fields["work_state"]

        try:
            from harness.fora.host_context import (
                resolve_creator_context,
                resolve_self_read,
            )

            self_read_on = bool(resolve_self_read(ctx))
            creator_context_on = bool(resolve_creator_context(ctx))
        except Exception:
            self_read_on = False
            creator_context_on = False
        enabled_skills: list[Dict[str, Any]] | None = None
        try:
            from harness.fora.backend.services.persistence_service import (
                PersistenceService,
            )
            enabled_skills = PersistenceService().list_skills(
                user_id, project_id, enabled_only=True
            )
        except Exception:
            enabled_skills = None
        enabled_plugins: list[Dict[str, Any]] | None = None
        runtime_for_plugins = None
        try:
            runtime_for_plugins = self._runtime(
                user_id=user_id or ctx.get("user_id"),
                project_id=project_id or ctx.get("project_id"),
            )
            ensure = getattr(
                runtime_for_plugins, "ensure_enabled_plugins_loaded", None
            )
            if callable(ensure):
                ensure()
            enabled_plugins = _user_facing_plugin_payloads(runtime_for_plugins)
        except Exception:
            enabled_plugins = None
        plugin_runtime_status: Dict[str, Any] | None = None
        try:
            plugin_runtime_status = {
                "figma": _read_figma_plugin_status(runtime_for_plugins),
            }
        except Exception:
            plugin_runtime_status = None
        abilities_note = build_abilities_note(
            dont_stop=bool(dont_stop),
            self_read=self_read_on,
            max_tool_hops=max_tool_hops if isinstance(max_tool_hops, int) else None,
            creator_context=creator_context_on,
            enabled_skills=enabled_skills,
            enabled_plugins=enabled_plugins,
            plugin_runtime_status=plugin_runtime_status,
        )
        if not creator_name:
            creator_name = str(
                ctx.get("creator_name")
                or (ctx.get("session_overrides") or {}).get("creator_name")
                or ""
            ).strip()

        try:
            from system.kernel.creator_home import (
                is_creator_home_project,
                creator_bootstrap_prompt_block,
                repo_root,
            )
            if is_creator_home_project(
                title=project_title,
                description=description,
                state=project_state,
                project_instructions=project_instructions,
            ):
                is_creator_home = True
                if not creator_name:
                    creator_name = "Jashu"
                if not workspace_path:
                    workspace_path = str(repo_root())
                creator_block = creator_bootstrap_prompt_block()
        except Exception:
            pass

        if creator_name and not creator_note:
            creator_note = f"The project instructions identify {creator_name} as the creator."

        tool_schemas = self._live_letter_tool_schemas(ctx)
        brief = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=runtime_id,
            who={
                "user_id": user_id,
                "project_id": project_id,
                "session_id": session_id,
            },
            underway={"process": "chat_turn", "mode": mode},
            world={
                "user_text": text,
                "model_token": model_token,
                "thinking": thinking,
                "response_surface_mode": surface,
                "model_availability": availability,
                "complete_timeout_seconds": complete_timeout_seconds,
                "auto_compact_percent": auto_compact_percent,
                "dont_stop": dont_stop,
                "max_tool_hops": max_tool_hops,
                "max_pulses": max_pulses,
                "max_nodes": max_nodes,
                "force_compact": bool(ctx.get("force_compact")),
                "tool_schemas": tool_schemas,
                "drawings_note": drawings_note,
                "project_title": project_title,
                "workspace_path": workspace_path,
                "project_instructions": project_instructions,
                "project_goals": project_goals,
                "work_state": work_state,
                "abilities_note": abilities_note,
                "creator_name": creator_name,
                "creator_note": creator_note,
                "creator_block": creator_block,
                "is_creator_home": is_creator_home,
                "audio_parts": ctx.get("audio_parts") or [],
                "has_audio": bool(ctx.get("has_audio")),
            },
            latest=latest,
        )
        # Public step per finished tool (240-char preview). Keeping the raw
        # rows held every full tool output for the whole turn.
        tool_hops: list[Dict[str, Any]] = []
        progress_cb = ctx.get("hierarchy_progress_callback")

        def _on_letter(letter: Dict[str, Any]) -> None:
            runtime_bag = letter.get("runtime") if isinstance(letter.get("runtime"), dict) else {}
            if project_id and session_id and runtime_bag:
                try:
                    save_session_runtime(
                        project_id,
                        session_id,
                        {
                            "runtime_id": letter.get("runtime_id"),
                            "runtime": runtime_bag,
                            "irb_count": int(stored.get("irb_count") or 0),
                        },
                    )
                except Exception:
                    pass
            if not callable(progress_cb):
                return
            nodes = list(runtime_bag.get("nodes") or [])
            waiting = str(runtime_bag.get("waiting_id") or "").strip()
            public = str(letter.get("public_text") or "").strip()
            progress_cb(
                {
                    "status": str(runtime_bag.get("status") or "running"),
                    "mode": str((runtime_bag.get("mode") or mode) or "letter"),
                    "nodes": nodes,
                    "waiting_id": waiting,
                    "public_text": public,
                    "mail": list(runtime_bag.get("mail") or []),
                    "activations": list(runtime_bag.get("activations") or []),
                    "trains": dict(runtime_bag.get("trains") or {}),
                    "inbox_this_pulse": dict(runtime_bag.get("inbox_this_pulse") or {}),
                    "inflight_tools": list(runtime_bag.get("inflight_tools") or []),
                    "runtime_id": letter.get("runtime_id"),
                    "run_id": letter.get("runtime_id"),
                    "runtime": runtime_bag,
                }
            )

        def _refresh_world(world: Dict[str, Any]) -> Dict[str, Any]:
            updated = dict(world or {})
            updated["tool_schemas"] = self._live_letter_tool_schemas(ctx)
            return updated

        cancel_event = ctx.get("cancel_event")
        exchange_done = ctx.get("letter_exchange_done")
        if isinstance(cancel_event, threading.Event) and cancel_event.is_set():
            # Stopped (or the client left) before anything reached the agent.
            if isinstance(exchange_done, threading.Event):
                exchange_done.set()
            return {
                "public_text": "Generation stopped.",
                "response": "Generation stopped.",
                "speech_text": "",
                "runtime_id": stored.get("runtime_id"),
                "runtime": stored.get("runtime") or {},
                "status": "cancelled",
                "cancelled": True,
                "via": "agent",
                "public_steps": [],
                "steps": [],
            }
        try:
            ask = exchange(
                agent_url=agent_url,
                brief=brief,
                run_tool=run_tool,
                on_tools=lambda rows: tool_hops.extend(_public_step(row) for row in rows),
                on_letter=_on_letter,
                refresh_world=_refresh_world,
                cancel_event=cancel_event if isinstance(cancel_event, threading.Event) else None,
            )
        finally:
            # The WS layer parks follow-ups only while the letter exchange is
            # open; after this, a follow-up waits for the turn tail instead of
            # riding a train nobody will pulse.
            if isinstance(exchange_done, threading.Event):
                exchange_done.set()
        public = str(ask.get("public_text") or "")
        if not public:
            for item in ask.get("asks") or []:
                if item.get("kind") == "public_text":
                    public = str(item.get("text") or "")
                    break
                if item.get("kind") == "blocked":
                    public = str(
                        item.get("reason") or item.get("text") or ask.get("error") or ""
                    )
                    break
        if not public:
            public = str(ask.get("error") or "")
        runtime = ask.get("runtime") or {}
        public = prefer_full_turn_speech(public, runtime)
        if not public or public.strip().lower() == "ok":
            last = str(runtime.get("last_public") or "").strip()
            if last and last.lower() != "ok":
                public = last
        # Read-aloud digest: the model's short spoken version of this reply.
        # The full text above stays the output/chat version.
        speech = str(ask.get("speech_text") or "").strip()
        if speech and speech.strip() == public.strip():
            speech = ""
        sequence = int(stored.get("irb_count") or 0) + 1
        canvas = None
        if surface == "irb":
            canvas = canvas_from_letter_ask(
                ask,
                session_id=session_id,
                project_id=project_id,
                sequence=sequence,
            )
            if canvas is None:
                lifted = self._lift_create_irb_from_model_text(
                    payload={"public_text": public, "response": public},
                    context=ctx,
                )
                canvas = lifted.get("irb")
        else:
            # Simple: IRB off. ask_human is speech in the transcript.
            # The next query-bar letter is the answer (same runtime_id).
            for item in list(ask.get("asks") or []):
                if not isinstance(item, dict):
                    continue
                if str(item.get("kind") or "") != "ask_human":
                    continue
                prompt = str(
                    item.get("prompt") or item.get("text") or item.get("title") or ""
                ).strip()
                if prompt and prompt not in public:
                    public = f"{public}\n\n{prompt}".strip() if public else prompt
                choices = options_as_text(item.get("options"))
                if choices and choices not in public:
                    public = f"{public}\n\n{choices}".strip() if public else choices
        final_snapshot = {
            "runtime_id": ask.get("runtime_id"),
            "runtime": runtime,
            "irb_count": sequence if canvas else int(stored.get("irb_count") or 0),
            # The open form, so its answer can be read back as words.
            **({"open_irb": canvas} if canvas else {}),
        }
        if isinstance(cancel_event, threading.Event) and cancel_event.is_set():
            # The stop path may already hold a later snapshot of this tree.
            save_session_runtime_if_newer(project_id, session_id, final_snapshot)
        else:
            save_session_runtime(project_id, session_id, final_snapshot)
        blocked = any(
            isinstance(item, dict) and str(item.get("kind") or "") == "blocked"
            for item in list(ask.get("asks") or [])
        )
        status = "waiting" if canvas else "blocked" if blocked else "complete"
        public_steps = list(tool_hops)
        return {
            "public_text": public,
            "response": public,
            "speech_text": speech,
            "runtime_id": ask.get("runtime_id"),
            "runtime": runtime,
            "irb": canvas,
            "response_interaction": canvas,
            "asks": ask.get("asks"),
            "status": status,
            "via": "agent",
            "public_steps": public_steps,
            "steps": public_steps,
        }

    def park_user_letter(
        self,
        runtime_id: str,
        text: str,
        context: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """Park a follow-up user letter on n0's train without aborting the live think."""
        import os

        from harness.fora.host_adapter import post_letter
        from harness.fora.host_letter import make_brief

        agent_url = str(os.environ.get("FORA_AGENT_URL") or os.environ.get("FORGE_AGENT_URL") or "").strip()
        if not agent_url or not str(runtime_id or "").strip():
            return {}
        ctx = dict(context or {})
        brief = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=str(runtime_id).strip(),
            who={
                "user_id": str(ctx.get("user_id") or ""),
                "project_id": str(ctx.get("project_id") or ""),
                "session_id": str(ctx.get("session_id") or ""),
            },
            underway={"process": "chat_turn", "mode": str(ctx.get("taskation_mode") or "multi")},
            world={"user_text": str(text or "")},
            # park: the live exchange owns the tree; Forge only rides n0's
            # train (never starts a second think or fails live tools).
            latest={"kind": "user_said", "body": {"text": str(text or ""), "park": True}},
        )
        try:
            ask = post_letter(agent_url, brief, timeout=15.0)
        except Exception:
            return {}
        runtime = dict(ask.get("runtime") or {}) if isinstance(ask, dict) else {}
        return {
            "status": str(runtime.get("status") or "running"),
            "mode": str(runtime.get("mode") or ""),
            "nodes": list(runtime.get("nodes") or []),
            "mail": list(runtime.get("mail") or []),
            "activations": list(runtime.get("activations") or []),
            "trains": dict(runtime.get("trains") or {}),
            "runtime_id": str((ask or {}).get("runtime_id") or runtime_id),
            "run_id": str((ask or {}).get("runtime_id") or runtime_id),
            "runtime": runtime,
            "public_text": str((ask or {}).get("public_text") or ""),
        }

    def abort_letter_run(
        self,
        runtime_id: str,
        context: Dict[str, Any] | None = None,
    ) -> bool:
        """Tell the agent the human pressed stop (or left): settle the tree.

        The reply carries the settled tree; it is saved for the session when it
        is not behind what is stored, so model calls made before the stop stay
        in token usage even if the exchange thread is still blocked.
        """
        import os

        from harness.fora.host_adapter import ABORT_POST_TIMEOUT_SECONDS, post_letter
        from harness.fora.host_letter import make_brief
        from harness.fora.session_runtime import save_session_runtime_if_newer

        agent_url = str(os.environ.get("FORA_AGENT_URL") or os.environ.get("FORGE_AGENT_URL") or "").strip()
        if not agent_url or not str(runtime_id or "").strip():
            return False
        ctx = dict(context or {})
        project_id = str(ctx.get("project_id") or "")
        session_id = str(ctx.get("session_id") or "")
        brief = make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=str(runtime_id).strip(),
            who={
                "user_id": str(ctx.get("user_id") or ""),
                "project_id": project_id,
                "session_id": session_id,
            },
            underway={"process": "chat_turn", "mode": str(ctx.get("taskation_mode") or "multi")},
            world={},
            latest={"kind": "you_may_continue", "body": {"op": "abort"}},
        )
        try:
            reply = post_letter(agent_url, brief, timeout=ABORT_POST_TIMEOUT_SECONDS)
        except Exception:
            return False
        runtime_bag = reply.get("runtime") if isinstance(reply, dict) else None
        if (
            project_id
            and session_id
            and isinstance(runtime_bag, dict)
            and runtime_bag.get("nodes")
            and not reply.get("error")
        ):
            try:
                save_session_runtime_if_newer(
                    project_id,
                    session_id,
                    {"runtime_id": reply.get("runtime_id"), "runtime": runtime_bag},
                )
            except Exception:
                pass
        return True

    def query(self, text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        import os

        inline = str(os.environ.get("FORA_INLINE_AGENT") or "").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        agent_url = str(os.environ.get("FORA_AGENT_URL") or "").strip()
        if agent_url and not inline:
            payload = self._query_via_agent(text, context, agent_url=agent_url)
            enriched_context = enrich_query_context_with_attachment_parts(context or {})
            runtime = self._runtime(
                user_id=enriched_context.get("user_id"),
                project_id=enriched_context.get("project_id"),
            )
            self._persist_session_exchange_for_memory(
                runtime=runtime,
                text=text,
                context=enriched_context,
                payload=payload,
            )
            self._extract_turn_memory_after_query(
                runtime=runtime,
                text=text,
                context=enriched_context,
                payload=payload,
            )
            return payload
        enriched_context = enrich_query_context_with_attachment_parts(context)
        runtime = self._runtime(
            user_id=enriched_context.get("user_id"),
            project_id=enriched_context.get("project_id"),
        )
        enriched_context = self._enrich_identity_and_recovery_context(
            runtime=runtime,
            context=enriched_context,
            query_text=text,
        )
        orchestrator = self._turn_orchestrator_for_runtime(runtime)
        payload = orchestrator.orchestrate_query(
            text, runtime=runtime, context=enriched_context
        )
        payload = self._apply_protocol_failure_surface(
            payload=payload,
            context=enriched_context,
        )
        # Top may emit create_irb in prose; lift it into a real IRB artifact.
        payload = self._lift_create_irb_from_model_text(
            payload=payload,
            context=enriched_context,
        )
        self._persist_session_exchange_for_memory(
            runtime=runtime,
            text=text,
            context=enriched_context,
            payload=payload,
        )
        self._extract_turn_memory_after_query(
            runtime=runtime,
            text=text,
            context=enriched_context,
            payload=payload,
        )
        return payload

    def _lift_create_irb_from_model_text(
        self,
        *,
        payload: Dict[str, Any],
        context: Dict[str, Any],
    ) -> Dict[str, Any]:
        """If top already put irb/hierarchy pending, keep it; else parse create_irb fence."""
        out = dict(payload or {})
        existing = _mapping_to_dict(out.get("irb") or out.get("response_interaction"))
        if list(existing.get("blocks") or []):
            return out
        hierarchy_pending = _mapping_to_dict(
            _mapping_to_dict(out.get("hierarchy_run")).get("pending_irb")
            or out.get("pending_irb")
        )
        if list(hierarchy_pending.get("blocks") or []):
            out["irb"] = hierarchy_pending
            out["proposed_irb"] = hierarchy_pending
            out["response_interaction"] = hierarchy_pending
            out["status"] = "waiting"
            return out

        public = _optional_text(out.get("public_text") or out.get("response"))
        if not public or "create_irb" not in public.lower() and "ask_user" not in public.lower():
            # Still try fence parse for ask_user alias inside JSON only
            if "```hierarchy" not in public and "```json" not in public:
                return out

        from harness.fora.backend.services.hierarchy_agent_service import HierarchyAgentService
        from system.contracts.hierarchy_agent_v1 import HierarchyNode, HierarchyRun

        svc = HierarchyAgentService.__new__(HierarchyAgentService)
        blueprints = HierarchyAgentService._parse_blueprints(svc, public, out)
        create_specs = [
            bp
            for bp in blueprints
            if _optional_text(bp.get("blueprint") or bp.get("type")).lower()
            in {"create_irb", "ask_user"}
        ]
        if not create_specs:
            return out
        run = HierarchyRun(
            run_id=f"hr_lift_{uuid4().hex[:12]}",
            user_id=_optional_text(context.get("user_id")) or "anonymous",
            project_id=_optional_text(context.get("project_id")),
            session_id=_optional_text(context.get("session_id")),
            turn_id=_optional_text(context.get("turn_id")) or None,
            mode="child",
            status="running",
            objective=public[:200],
            root_id="root",
            nodes=[
                HierarchyNode(
                    node_id="root",
                    role="child",
                    boss_id=None,
                    heading="Top",
                    charter=public[:200],
                )
            ],
        )
        run = HierarchyAgentService._bp_create_irb(
            svc, run, run.nodes[0], create_specs[0]
        )
        pending = dict(run.pending_irb or {})
        if not pending.get("blocks"):
            return out
        out["irb"] = pending
        out["proposed_irb"] = pending
        out["response_interaction"] = pending
        out["pending_irb"] = pending
        out["status"] = "waiting"
        clean = re.sub(
            r"```(?:hierarchy|blueprint|json)?\s*[\s\S]*?```",
            "",
            public,
            flags=re.IGNORECASE,
        ).strip()
        if clean:
            out["public_text"] = clean
            out["response"] = clean
        else:
            out["public_text"] = _optional_text(pending.get("summary")) or public
            out["response"] = out["public_text"]
        return out

    @staticmethod
    def _collect_session_message_annotations(
        payload: Mapping[str, Any],
    ) -> list[Dict[str, Any]]:
        """Build durable annotations so hierarchy / IRB / graphs survive restarts."""
        annotations: list[Dict[str, Any]] = []
        seen: set[str] = set()
        for key in (
            "hierarchy_run",
            "multi_agent_run_graph",
            "super_multi_agent_run_graph",
            "irb",
            "response_interaction",
            "task_graph",
            "annotation",
            "selection_state",
        ):
            raw = payload.get(key)
            if not isinstance(raw, Mapping):
                continue
            record = dict(raw)
            if not record:
                continue
            try:
                fingerprint = repr(sorted(record.keys())) + str(record.get("schema") or key)
            except Exception:
                fingerprint = key
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            annotations.append(record)
        return annotations

    @staticmethod
    def _assistant_message_for_persistence(
        *,
        turn_id: str,
        response_text: str,
        payload: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """Persist full assistant surface, not just plain text content."""
        message: Dict[str, Any] = {
            "id": f"{turn_id}.assistant",
            "role": "assistant",
            "content": response_text,
            "text": response_text,  # frontend history normalizer reads `text`
            "turn_id": turn_id,
        }
        for key in (
            "hierarchy_run_id",
            "hierarchy_run",
            "hierarchy_mode",
            "multi_agent_run_id",
            "multi_agent_run_graph",
            "super_multi_agent_run_id",
            "super_multi_agent_run_graph",
            "irb",
            "proposed_irb",
            "response_interaction",
            "action_truth",
            "task_graph",
            "model_used",
            "status",
        ):
            value = payload.get(key)
            if value is None or value == "" or value == {} or value == []:
                continue
            message[key] = value

        tokens = payload.get("tokens") or payload.get("usage")
        if isinstance(tokens, Mapping) and tokens:
            message["tokens"] = dict(tokens)
            message["usage"] = dict(tokens)

        annotations = AgentService._collect_session_message_annotations(payload)
        if annotations:
            message["annotations"] = annotations
        return message

    def _persist_session_exchange_for_memory(
        self,
        *,
        runtime: Any,
        text: str,
        context: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> None:
        if not _truthy_flag(context.get("persist_session_exchange")):
            return
        service = getattr(runtime, "memory_service", None)
        persistence = getattr(service, "persistence", None)
        if persistence is None:
            return
        user_id = _optional_text(context.get("user_id"))
        project_id = _optional_text(context.get("project_id"))
        session_id = _optional_text(context.get("session_id"))
        if not (user_id and project_id and session_id):
            return
        ensure_conversation = getattr(persistence, "ensure_conversation", None)
        append_messages = getattr(persistence, "append_conversation_messages", None)
        if not callable(ensure_conversation) or not callable(append_messages):
            return
        try:
            conversation = ensure_conversation(
                user_id,
                project_id,
                session_id,
                messages=[],
            )
            existing_ids = {
                _optional_text(message.get("id"))
                for message in list(conversation.get("messages") or [])
                if isinstance(message, dict)
            }
            turn_id = _optional_text(payload.get("turn_id")) or f"turn.{uuid4().hex[:12]}"
            response_text = _optional_text(payload.get("public_text") or payload.get("response"))
            messages = [
                {
                    "id": f"{turn_id}.user",
                    "role": "user",
                    "content": str(text),
                    "text": str(text),
                    "turn_id": turn_id,
                }
            ]
            if response_text:
                messages.append(
                    self._assistant_message_for_persistence(
                        turn_id=turn_id,
                        response_text=response_text,
                        payload=payload,
                    )
                )
            missing = [
                message
                for message in messages
                if _optional_text(message.get("id")) not in existing_ids
            ]
            if missing:
                append_messages(user_id, session_id, missing)
            # Markdown chat-log mirror for JuLia creator-home project.
            self._append_creator_home_chat_log(
                user_id=user_id,
                project_id=project_id,
                session_id=session_id,
                user_text=str(text),
                assistant_text=str(response_text or ""),
                persistence=persistence,
            )
        except Exception:
            return

    def _append_creator_home_chat_log(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str,
        user_text: str,
        assistant_text: str,
        persistence: Any,
    ) -> None:
        try:
            from system.kernel.creator_home import (
                append_creator_chat_log,
                is_creator_home_project,
            )
        except Exception:
            return

        title = ""
        description = ""
        state: Dict[str, Any] = {}
        instructions = ""
        try:
            get_project = getattr(persistence, "get_project", None)
            if callable(get_project):
                project = get_project(user_id, project_id) or {}
                if isinstance(project, dict):
                    title = str(project.get("title") or project.get("name") or "")
                    description = str(project.get("description") or "")
                    raw_state = project.get("state") or project.get("state_json") or {}
                    if isinstance(raw_state, dict):
                        state = raw_state
                    elif isinstance(raw_state, str) and raw_state.strip():
                        try:
                            import json as _json

                            parsed = _json.loads(raw_state)
                            if isinstance(parsed, dict):
                                state = parsed
                        except Exception:
                            state = {}
            # Project instructions live on personalization profile when present.
            get_profile = getattr(persistence, "get_project_profile", None)
            if callable(get_profile):
                profile = get_profile(user_id, project_id) or {}
                if isinstance(profile, dict):
                    conventions = profile.get("project_conventions") or {}
                    if isinstance(conventions, dict):
                        instructions = str(conventions.get("description") or "")
                    # Some stores wrap profile_json
                    if not instructions and isinstance(profile.get("profile_json"), dict):
                        conventions = (
                            profile["profile_json"].get("project_conventions") or {}
                        )
                        if isinstance(conventions, dict):
                            instructions = str(conventions.get("description") or "")
        except Exception:
            return

        if not is_creator_home_project(
            title=title,
            description=description,
            state=state,
            project_instructions=instructions,
        ):
            return

        try:
            append_creator_chat_log(
                session_id=session_id,
                user_text=user_text,
                assistant_text=assistant_text,
                project_id=project_id,
                user_id=user_id,
            )
        except Exception:
            return

    def _extract_turn_memory_after_query(
        self,
        *,
        runtime: Any,
        text: str,
        context: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> None:
        if _optional_text(context.get("multi_agent_child_task_id")) or _optional_text(
            context.get("super_multi_agent_child_task_id")
        ):
            return
        service = getattr(runtime, "memory_service", None)
        extractor = getattr(service, "extract_candidates", None)
        if not callable(extractor):
            return
        user_id = _optional_text(context.get("user_id"))
        project_id = _optional_text(context.get("project_id"))
        session_id = _optional_text(context.get("session_id"))
        if not (user_id and project_id and session_id):
            return
        try:
            turn_id = _optional_text(payload.get("turn_id"))
            extractor(
                user_id,
                {
                    "project_id": project_id,
                    "session_id": session_id,
                    "messages": [
                        {
                            "id": f"{turn_id or 'turn'}.user",
                            "role": "user",
                            "content": text,
                            "turn_id": turn_id,
                        },
                        {
                            "id": f"{turn_id or 'turn'}.assistant",
                            "role": "assistant",
                            "content": _optional_text(
                                payload.get("public_text") or payload.get("response")
                            ),
                            "turn_id": turn_id,
                        },
                    ],
                    "trigger": "turn_finalized",
                    "auto_accept": True,
                },
            )
        except Exception:
            return

    def get_selection_state(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        proposal_manager = self._proposal_manager_for_runtime(runtime)
        return proposal_manager.describe_selection_state(
            _normalize_session_id(session_id),
            turn_id=turn_id,
            source="current",
        )

    def create_selection_proposal(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        runtime = self._runtime()
        session_id = _normalize_session_id(payload.get("session_id"))
        turn_kernel = self._turn_kernel_for_runtime(runtime)
        proposal_manager = self._proposal_manager_for_runtime(runtime)
        turn_id = _optional_text(payload.get("turn_id"))
        if not turn_id:
            turn_id = turn_kernel.start_turn(session_id=session_id).turn_id
        proposal = proposal_manager.create_proposal(
            session_id=session_id,
            turn_id=turn_id,
            proposed_tool_ids=list(payload.get("proposed_tool_ids") or []),
            proposed_agent_ids=list(payload.get("proposed_agent_ids") or []),
            proposal_id=_optional_text(payload.get("proposal_id")) or None,
        )
        return proposal_manager.describe_selection_state(
            session_id,
            turn_id=turn_id,
            proposal=proposal,
            source="selection",
        )

    def lock_selection_proposal(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        runtime = self._runtime()
        session_id = _normalize_session_id(payload.get("session_id"))
        turn_kernel = self._turn_kernel_for_runtime(runtime)
        proposal_manager = self._proposal_manager_for_runtime(runtime)
        turn_id = _optional_text(payload.get("turn_id"))
        if not turn_id:
            turn_id = turn_kernel.start_turn(session_id=session_id).turn_id
        proposal, scope = proposal_manager.lock_selection(
            session_id=session_id,
            turn_id=turn_id,
            approved_tool_ids=list(payload.get("approved_tool_ids") or []),
            approved_agent_ids=list(payload.get("approved_agent_ids") or []),
            proposal_id=_optional_text(payload.get("proposal_id")) or None,
            approved_by=str(payload.get("approved_by", "user") or "user"),
        )
        return proposal_manager.describe_selection_state(
            session_id,
            turn_id=turn_id,
            proposal=proposal,
            scope=scope,
            source="selection",
        )

    def get_response_interaction(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        work_item_id: str | None = None,
        user_id: Any = None,
        project_id: Any = None,
    ) -> Dict[str, Any]:
        envelope = self.get_irb(
            session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            user_id=user_id,
            project_id=project_id,
        )
        return {
            **envelope,
            "response_interaction": envelope.get("irb"),
        }

    def get_irb(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
        work_item_id: str | None = None,
        user_id: Any = None,
        project_id: Any = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id, project_id=project_id)
        session_token = _normalize_session_id(session_id)
        target = self._resolve_interaction_target(
            runtime=runtime,
            session_id=session_token,
            turn_id=turn_id,
            work_item_id=work_item_id,
        )
        irb = _normalize_irb_or_response_interaction(
            target.get("interaction"),
            project_id=_optional_text(project_id),
            session_id=session_token,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
        )
        if not irb:
            raise KeyError(f"No IRB found for session '{session_token}'.")
        return forge_irb_envelope(
            irb=irb,
            project_id=_optional_text(project_id) or _optional_text(irb.get("project_id")),
            session_id=session_token,
            turn_id=str(target.get("turn_id", "") or "") or None,
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
        )

    def apply_response_interaction(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        envelope = self.apply_irb_action(dict(payload or {}))
        return {
            **envelope,
            "response_interaction": envelope.get("irb"),
        }

    def apply_irb_action(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        runtime = self._runtime(
            user_id=payload.get("user_id"),
            project_id=payload.get("project_id"),
        )
        session_id = _normalize_session_id(payload.get("session_id"))
        target = self._resolve_interaction_target(
            runtime=runtime,
            session_id=session_id,
            turn_id=_optional_text(payload.get("turn_id")) or None,
            work_item_id=_optional_text(payload.get("work_item_id")) or None,
        )
        current_irb = _normalize_irb_or_response_interaction(
            target.get("interaction"),
            project_id=_optional_text(payload.get("project_id")),
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
        )
        if not current_irb:
            raise KeyError(f"No IRB found for session '{session_id}'.")
        request_project_id = _optional_text(payload.get("project_id"))
        irb_project_id = _optional_text(current_irb.get("project_id"))
        if request_project_id and irb_project_id and request_project_id != irb_project_id:
            raise ValueError("IRB project scope does not match the request.")
        project_id = request_project_id or irb_project_id
        action_token = _optional_text(payload.get("action_id"))
        requested_action_type = _optional_text(payload.get("action_type"))
        action_type = ""
        if action_token:
            for action in list(current_irb.get("actions") or []):
                action_payload = _mapping_to_dict(action)
                if _optional_text(action_payload.get("action_id")) == action_token:
                    action_type = _optional_text(action_payload.get("action_type"))
                    break
        action_type = action_type or requested_action_type or "apply_state"
        patches: list[Mapping[str, Any]] = [
            self._state_patch_for_irb_action(current_irb, action_token),
            _mapping_to_dict(payload.get("state_patch")),
            _mapping_to_dict(payload.get("state")),
            _mapping_to_dict(payload.get("selection")),
            _mapping_to_dict(payload.get("values")),
            _mapping_to_dict(payload.get("context")),
        ]
        field_key = _optional_text(payload.get("state_key") or payload.get("field_id"))
        if field_key:
            if "." in field_key:
                section, nested_key = field_key.split(".", 1)
                if section in {"choices", "configuration", "toggles", "tool_approvals"}:
                    patches.append({section: {nested_key: payload.get("value")}})
                else:
                    patches.append({field_key: payload.get("value")})
            else:
                patches.append({"configuration": {field_key: payload.get("value")}})
        next_state = merge_forge_irb_state(current_irb.get("state"), *patches)
        if action_type == "fill_with_recommendations":
            next_state = fill_forge_irb_recommendations(
                next_state,
                current_irb.get("recommended_state"),
            )
        if action_type == "approve_tools":
            approval = _mapping_to_dict(payload.get("approval"))
            approved_tool_ids = _dedupe_strings(
                list(approval.get("approved_tool_ids") or [])
                or list(next_state.get("selected_tool_ids") or [])
                or list(
                    _mapping_to_dict(current_irb.get("governance")).get(
                        "pending_tool_ids"
                    )
                    or []
                )
            )
            if approved_tool_ids:
                next_state["selected_tool_ids"] = approved_tool_ids
                next_state["tool_approvals"] = {
                    **_mapping_to_dict(next_state.get("tool_approvals")),
                    **{tool_id: "approved" for tool_id in approved_tool_ids},
                }
                self._proposal_manager_for_runtime(runtime).lock_selection(
                    session_id=session_id,
                    turn_id=str(target.get("turn_id", "") or ""),
                    approved_tool_ids=approved_tool_ids,
                    approved_agent_ids=[],
                    approved_by=_optional_text(payload.get("user_id")) or "user",
                )
        if action_type == "deny_tools":
            approval = _mapping_to_dict(payload.get("approval"))
            denied_tool_ids = _dedupe_strings(
                list(approval.get("denied_tool_ids") or [])
                or list(next_state.get("selected_tool_ids") or [])
                or list(
                    _mapping_to_dict(current_irb.get("governance")).get(
                        "pending_tool_ids"
                    )
                    or []
                )
            )
            next_state["tool_approvals"] = {
                **_mapping_to_dict(next_state.get("tool_approvals")),
                **{tool_id: "denied" for tool_id in denied_tool_ids},
            }
        prior_status = _optional_text(current_irb.get("status")) or "waiting"
        status = {
            "apply_state": "filled",
            "fill_with_recommendations": "filled",
            "submit_and_continue": "submitted",
            "continue": "submitted",
            "approve_tools": "submitted",
            "deny_tools": "blocked",
            "retry": "submitted",
        }.get(action_type, prior_status or "filled")
        # Resubmit / edit after auto_submitted or submitted: bump revision.
        revision = max(0, int(current_irb.get("revision") or 0))
        if action_type in {
            "submit_and_continue",
            "continue",
            "approve_tools",
            "retry",
        } and prior_status in {
            "auto_submitted",
            "submitted",
            "continued",
        }:
            revision = revision + 1
        sequence = max(
            0,
            int(
                current_irb.get("sequence")
                or current_irb.get("session_index")
                or _mapping_to_dict(current_irb.get("metadata")).get("irb_sequence")
                or 0
            ),
        )
        updated_irb = self._apply_state_to_irb(
            current_irb,
            project_id=project_id,
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
            state=next_state,
            status=status,
            action_id=action_token or None,
        )
        updated_irb["sequence"] = sequence or updated_irb.get("sequence") or 0
        updated_irb["session_index"] = updated_irb["sequence"]
        updated_irb["revision"] = revision
        updated_irb["target"] = "hierarchy_top"
        meta = _mapping_to_dict(updated_irb.get("metadata"))
        meta["irb_sequence"] = updated_irb["sequence"]
        meta["irb_revision"] = revision
        meta["editable"] = irb_is_editable(status)
        meta["target"] = "hierarchy_top"
        meta["artifact_kind"] = "irb"
        updated_irb["metadata"] = meta
        # Keep resubmit actions available after send (Forge chooses + I choose).
        if status in {"submitted", "auto_submitted", "continued", "filled"} and not (
            action_type == "deny_tools"
        ):
            updated_irb["actions"] = [
                self._irb_action(
                    "action.fill_recommendations",
                    "Fill with Forge's recommendations",
                    "fill_with_recommendations",
                ),
                self._irb_action(
                    "action.submit_continue",
                    "Submit edit" if revision > 0 or status == "auto_submitted" else "Submit",
                    "submit_and_continue",
                    primary=True,
                ),
            ]
        self._persist_response_interaction(
            runtime=runtime,
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
            interaction=updated_irb,
        )
        if action_type == "open_resource":
            return forge_irb_envelope(
                irb=updated_irb,
                project_id=project_id,
                session_id=session_id,
                turn_id=str(target.get("turn_id", "") or "") or None,
                work_item_id=str(target.get("work_item_id", "") or "") or None,
                work_item_ref=str(target.get("work_item_ref", "") or "") or None,
                action_id=action_token or None,
                continuation={
                    "status": "navigation",
                    "resource_id": _optional_text(payload.get("resource_id")) or None,
                },
            )
        if action_type in {"submit_and_continue", "continue", "approve_tools", "retry"}:
            # Use the pre-wipe IRB for action metadata/prompt lookup. After a
            # retry/submit we replace actions with fill/submit controls, which
            # would otherwise lose protocol recovery prompts and tool clears.
            return self._continue_irb(
                payload=payload,
                runtime=runtime,
                irb=current_irb,
                state=next_state,
                project_id=project_id,
                session_id=session_id,
                turn_id=str(target.get("turn_id", "") or ""),
                work_item_id=str(target.get("work_item_id", "") or "") or None,
                work_item_ref=str(target.get("work_item_ref", "") or "") or None,
                action_id=action_token or None,
            )
        return forge_irb_envelope(
            irb=updated_irb,
            project_id=project_id,
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or "") or None,
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
            action_id=action_token or None,
            continuation=(
                {"status": "blocked", "reason": "tool_denied"}
                if action_type == "deny_tools"
                else None
            ),
        )

    def continue_response_interaction(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        envelope = self.apply_irb_action(
            {
                **dict(payload or {}),
                "action_type": _optional_text(payload.get("action_type"))
                or "submit_and_continue",
            }
        )
        continuation = _mapping_to_dict(envelope.get("continuation"))
        query_payload = continuation.get("payload")
        if isinstance(query_payload, Mapping):
            return dict(query_payload)
        return {
            **envelope,
            "response_interaction": envelope.get("irb"),
        }

    def _continue_irb(
        self,
        *,
        payload: Dict[str, Any],
        runtime: Any,
        irb: Dict[str, Any],
        state: Dict[str, Any],
        project_id: str,
        session_id: str,
        turn_id: str,
        work_item_id: str | None,
        work_item_ref: str | None,
        action_id: str | None,
    ) -> Dict[str, Any]:
        interaction_metadata = _mapping_to_dict(irb.get("metadata"))
        legacy_state = self._legacy_state_from_irb_state(
            state,
            default_next_move="continue",
        )
        action_metadata = self._irb_action_metadata(irb, action_id)
        if "selected_tool_ids" in action_metadata:
            legacy_state["selected_tool_ids"] = _dedupe_strings(
                list(action_metadata.get("selected_tool_ids") or [])
            )
        prompt = str(payload.get("prompt", "") or "").strip()
        target = self._resolve_interaction_target(
            runtime=runtime,
            session_id=session_id,
            turn_id=turn_id or None,
            work_item_id=work_item_id,
        )
        follow_up_query = (
            prompt
            or self._irb_action_prompt(irb, action_id)
            or self._default_continuation_query(
                target=target,
                interaction=irb,
            )
        )
        source_turn_id = _optional_text(turn_id) or None
        source_work_item_id = _optional_text(work_item_id) or None
        source_work_item_ref = _optional_text(work_item_ref) or None
        captured_turn_context = _mapping_to_dict(
            interaction_metadata.get("captured_turn_context")
        )
        selected_model_token = _optional_text(
            payload.get("selected_model_token")
            or normalize_forge_irb_state(state).get("selected_model_token")
            or interaction_metadata.get("selected_model_token")
            or captured_turn_context.get("selected_model_token")
        )
        work_mode = _normalize_work_mode(
            payload.get("work_mode")
            or payload.get("agent_mode")
            or interaction_metadata.get("work_mode")
            or interaction_metadata.get("agent_mode")
            or captured_turn_context.get("work_mode")
            or captured_turn_context.get("agent_mode")
        )
        control_policy = _normalize_control_policy(
            interaction_metadata.get("control_policy")
            or interaction_metadata.get("query_mode")
            or captured_turn_context.get("control_policy")
            or captured_turn_context.get("query_mode")
        )
        capability_selection = _normalize_capability_selection(
            _first_present(
                action_metadata.get("capability_selection"),
                interaction_metadata.get("capability_selection"),
                captured_turn_context.get("capability_selection"),
            ),
            legacy_execution_mode=(
                interaction_metadata.get("execution_mode")
                or state.get("execution_mode")
                or captured_turn_context.get("execution_mode")
            ),
        )
        continuation_mode = _normalize_continuation_mode(
            interaction_metadata.get("continuation_mode")
            or captured_turn_context.get("continuation_mode")
        )
        taskation_mode = _normalize_taskation_mode(
            interaction_metadata.get("taskation_mode")
            or captured_turn_context.get("taskation_mode")
        )
        session_overrides = {
            **(
                {"selected_route_id": legacy_state["selected_route_id"]}
                if _optional_text(legacy_state.get("selected_route_id"))
                else {}
            ),
            **(
                {"selected_model_token": selected_model_token}
                if selected_model_token
                else {}
            ),
            "work_mode": work_mode,
            "agent_mode": work_mode,
            "control_policy": control_policy,
            "capability_selection": list(capability_selection),
            "continuation_mode": continuation_mode,
            "memory_scope": normalize_memory_scope(
                interaction_metadata.get("memory_scope")
            ),
            "access_scope": normalize_access_scope(
                interaction_metadata.get("access_scope")
            ),
            "taskation_mode": taskation_mode,
        }
        follow_up_context = {
            "user_id": _optional_text(payload.get("user_id"))
            or _optional_text(interaction_metadata.get("user_id")),
            "project_id": _optional_text(project_id)
            or _optional_text(interaction_metadata.get("project_id")),
            "session_id": session_id,
            "work_item_id": source_work_item_id,
            "control_policy": control_policy,
            "capability_selection": list(capability_selection),
            "continuation_mode": continuation_mode,
            "memory_scope": normalize_memory_scope(
                interaction_metadata.get("memory_scope")
            ),
            "access_scope": normalize_access_scope(
                interaction_metadata.get("access_scope")
            ),
            "taskation_mode": taskation_mode,
            "captured_turn_context": captured_turn_context,
            "manual_preflight_applied": bool(
                interaction_metadata.get("manual_preflight")
            ),
            "irb": irb,
            "response_interaction": irb,
            "response_interaction_state": legacy_state,
            "selected_tool_ids": list(legacy_state.get("selected_tool_ids") or []),
            "selected_agent_ids": [],
            "selected_file_refs": list(legacy_state.get("selected_file_refs") or []),
            "selected_program_refs": list(
                legacy_state.get("selected_program_refs") or []
            ),
            "session_overrides": session_overrides,
            "bind_active_work_item": True,
            "continuation": {
                "source": "forge_irb",
                "action_id": action_id,
                "source_turn_id": source_turn_id,
                "source_work_item_id": source_work_item_id,
                "source_work_item_ref": source_work_item_ref,
                "source_irb_id": _optional_text(irb.get("irb_id")) or None,
                "source_canvas_id": _optional_text(irb.get("irb_id")) or None,
                "state_patch": dict(legacy_state),
                "manual_preflight_applied": bool(
                    interaction_metadata.get("manual_preflight")
                ),
                "prompt_supplied": bool(prompt),
            },
        }
        query_payload = self.query(follow_up_query, follow_up_context)
        next_irb = _mapping_to_dict(query_payload.get("irb")) or _mapping_to_dict(
            query_payload.get("response_interaction")
        )
        if not next_irb:
            next_irb = self._apply_state_to_irb(
                irb,
                project_id=project_id,
                session_id=session_id,
                turn_id=turn_id,
                work_item_id=work_item_id,
                work_item_ref=work_item_ref,
                state=state,
                status="continued",
                action_id=action_id,
            )
            self._persist_response_interaction(
                runtime=runtime,
                session_id=session_id,
                turn_id=turn_id,
                work_item_id=work_item_id,
                work_item_ref=work_item_ref,
                interaction=next_irb,
            )
        continuation_status = (
            "blocked"
            if _optional_text(next_irb.get("status")) == "blocked"
            else "continued"
        )
        query_payload["irb"] = dict(next_irb)
        query_payload["response_interaction"] = dict(next_irb)
        return forge_irb_envelope(
            irb=next_irb,
            project_id=project_id,
            session_id=session_id,
            turn_id=_optional_text(query_payload.get("turn_id")) or turn_id,
            work_item_id=_optional_text(query_payload.get("work_item_id"))
            or work_item_id,
            work_item_ref=_optional_text(query_payload.get("work_item_ref"))
            or work_item_ref,
            action_id=action_id,
            continuation={
                "status": continuation_status,
                "payload": query_payload,
                "source_irb_id": _optional_text(irb.get("irb_id")) or None,
            },
        )

    def run_tool(
        self,
        name: str,
        args: Dict[str, Any] | None = None,
        *,
        user_id: Any = None,
        project_id: Any = None,
        access_scope: Any = None,
    ) -> Any:
        tool_name = str(name).strip()
        if not tool_name:
            raise ValueError("Tool name is required.")
        payload = dict(args) if isinstance(args, dict) else {}
        user_token = _optional_text(user_id) or None
        project_token = _optional_text(project_id) or None
        access_scope_token = _optional_text(access_scope) or None
        if user_token:
            payload.setdefault("user_id", user_token)
        if project_token:
            payload.setdefault("project_id", project_token)

        runtime = self._runtime(user_id=user_token, project_id=project_token)
        self._bind_runtime_spine(runtime)
        turn_kernel = self._turn_kernel_for_runtime(runtime)
        # Every direct tool call of every project shares this pseudo-session;
        # reading its history per call scanned 13k+ files (seconds + hundreds
        # of MB each). Each call is a standalone audit record.
        started_turn = turn_kernel.start_turn(
            session_id="session.direct_tool_api",
            continuity=False,
            intent_frame={
                "entrypoint": "run_tool",
                "user_id": user_token,
                "project_id": project_token,
                "access_scope": access_scope_token,
                "tool_call": {
                    "name": tool_name,
                    # Audit copy only: a write_file body can be megabytes.
                    "arguments": bounded_record_copy(dict(payload)),
                },
            },
        )
        # agent_lock covers only entering and leaving the scope binding. The
        # ToolManager keeps bound scope per thread, so the tool body runs
        # outside it: parallel file / search / script / web calls of one
        # project really run in parallel, and a tool the host stopped waiting
        # for (timeout) no longer holds every later call behind it. Tools that
        # write shared stores still go one at a time (serial_tool_lock).
        binding = ExitStack()
        try:
            with runtime.agent_lock:
                tool_manager = getattr(runtime, "tool_manager", None)
                scope_binding = getattr(tool_manager, "access_scope_binding", None)
                if callable(scope_binding):
                    binding.enter_context(
                        scope_binding(
                            access_scope=access_scope_token,
                            project_id=project_token,
                        )
                    )
            serial_lock = (
                None
                if tool_name.lower() in PARALLEL_SAFE_TOOLS
                else getattr(runtime, "serial_tool_lock", None)
            )
            try:
                with serial_lock if serial_lock is not None else nullcontext():
                    result = runtime.agent_manager.run_tool(tool_name, payload)
            finally:
                with runtime.agent_lock:
                    binding.close()
        except Exception as exc:
            turn_kernel.finish_turn(
                started_turn.turn_id,
                "session.direct_tool_api",
                status=TurnStatus.FAILED,
                intent_frame_patch={
                    "turn_outcome": {
                        "status": TurnStatus.FAILED.value,
                        "error": str(exc),
                    }
                },
            )
            raise
        step = [
            {
                "tool_calls": [{"name": tool_name, "arguments": dict(payload)}],
                "observations": [
                    {
                        "tool_name": tool_name,
                        "result": result
                        if isinstance(result, dict)
                        else {"value": result},
                        "success": True,
                        "error": "",
                    }
                ],
            }
        ]
        observations = turn_kernel.record_step_observations(
            session_id="session.direct_tool_api",
            turn_id=started_turn.turn_id,
            raw_steps=step,
        )
        action_ids: list[str] = []
        action_log_refs: list[str] = []
        truth_refs: list[str] = []
        if isinstance(result, dict):
            action_log = result.get("_action_log")
            if isinstance(action_log, dict):
                action_id = _optional_text(action_log.get("action_id"))
                if action_id:
                    action_ids.append(action_id)
                action_ref = _optional_text(action_log.get("storage_ref"))
                if action_ref:
                    action_log_refs.append(action_ref)
            truth = result.get("_truth")
            if isinstance(truth, dict):
                truth_refs = _dedupe_strings(list(truth.get("record_refs") or []))
        turn_kernel.finish_turn(
            started_turn.turn_id,
            "session.direct_tool_api",
            status=TurnStatus.COMPLETE,
            intent_frame_patch={
                "turn_outcome": {
                    "status": TurnStatus.COMPLETE.value,
                    "tool_name": tool_name,
                    "observation_refs": [item.observation_id for item in observations],
                    "action_ids": action_ids,
                    "action_log_refs": action_log_refs,
                    "action_truth_record_refs": truth_refs,
                }
            },
        )
        if tool_name.lower() in _MODEL_MUTATING_TOOLS:
            runtime.mark_model_dirty()
        return result

    def reset(self) -> Dict[str, bool]:
        runtime = self._runtime()
        with runtime.agent_lock:
            runtime.agent_manager.reset()
        return {"reset": True}

    def budget(self) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.agent_lock:
            return runtime.agent_manager.get_budget_snapshot()
