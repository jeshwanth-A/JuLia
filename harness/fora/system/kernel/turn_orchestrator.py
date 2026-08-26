"""Kernel-owned turn orchestrator and action arbitration."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
import re
from typing import Any, Callable, Dict

try:
    from JuLia.agents import AgentContext
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from agents import AgentContext

from system.contracts.execution_scope_v1 import ExecutionScope
from system.contracts.forge_irb_v2 import normalize_forge_irb_payload
from system.contracts.action_truth_v1 import normalize_action_truth_record
from system.contracts.runtime_axes_v1 import (
    capability_selection_to_execution_mode,
    control_policy_to_query_mode,
    normalize_agent_structure_mode,
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.contracts.response_interaction_v1 import (
    normalize_response_interaction_payload,
)
from system.contracts.turn_state_v1 import TurnStatus
from system.kernel.inventory_query_service import (
    InventoryBatchQueryResult,
    InventoryQueryResult,
    InventoryQueryService,
)
from system.kernel.presentation_composer import PresentationComposer
from system.kernel.proposal_manager import GovernanceRequirement, ProposalManager
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_intent_resolver import TurnClass, TurnIntent, TurnIntentResolver
from system.kernel.turn_kernel import TurnKernel
from system.kernel.query_scope import resolve_query_scopes
from system.kernel.action_truth_service import ActionTruthService
from system.kernel.capability_resolver import (
    CapabilityAvailabilityResolver,
    CapabilityAction,
    RESOLUTION_SKIPPED,
)
from system.kernel.serious_mission import SeriousMissionDetector
from system.storage.context_store import (
    ContextStore,
    extract_project_id_from_storage_ref,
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

_FIRST_PARTY_CRUD_PREFIXES = (
    "create_",
    "update_",
    "delete_",
    "list_",
    "get_",
    "save_",
    "apply_",
    "favorite_",
    "promote_",
    "archive_",
)

_CONTINUATION_TRIGGER_PATTERN = re.compile(
    r"^(?:continue|go\s+on|keep\s+going|apply|approve|rerun|run\s+it|do\s+it|"
    r"use\s+(?:that|this|option|route)|option\s+\d+|choice\s+\d+|pick\s+\d+|"
    r"select\s+\d+|same(?:\s+but)?|make\s+it|change\s+it|update\s+it|"
    r"try\s+that|that|this|it|them|those|these)\b",
    re.IGNORECASE,
)
_CONTINUATION_PRONOUN_PATTERN = re.compile(
    r"\b(this|that|it|them|those|these)\b",
    re.IGNORECASE,
)
_CONTINUATION_VERB_PATTERN = re.compile(
    r"\b(apply|continue|use|make|change|update|keep|rerun|run|try|"
    r"widen|wider|narrow|narrower|bigger|smaller|adjust|refine|shift|move)\b",
    re.IGNORECASE,
)
_NAME_MEMORY_PATTERN = re.compile(
    (
        r"\b(?:i am|i'm|my name is|call me|"
        r"user(?:'s)? name is|user name is|"
        r"you told me (?:your|my) name is)\s+"
        r"([A-Za-z][A-Za-z .'-]{0,60})"
    ),
    re.IGNORECASE,
)

_DEFAULT_TASK_ROUTING_HEADINGS = [
    {"name": "Frontend", "default_model": "openai/gpt-5"},
    {"name": "Backend", "default_model": "openai/gpt-5"},
    {"name": "Architecture", "default_model": "openai/gpt-5"},
]

_FRONTEND_HEADING_MARKERS = (
    "front",
    "ui",
    "ux",
    "design",
    "client",
    "web",
)
_BACKEND_HEADING_MARKERS = (
    "back",
    "api",
    "server",
    "data",
    "infra",
    "auth",
)
_ARCHITECTURE_HEADING_MARKERS = (
    "arch",
    "plan",
    "system",
    "research",
    "orchestr",
    "analysis",
)
_FRONTEND_QUERY_HINTS = (
    "ui",
    "ux",
    "css",
    "style",
    "layout",
    "component",
    "page",
    "react",
    "frontend",
    "screen",
)
_BACKEND_QUERY_HINTS = (
    "api",
    "backend",
    "server",
    "database",
    "schema",
    "service",
    "endpoint",
    "auth",
    "store",
    "query",
)
_ARCHITECTURE_QUERY_HINTS = (
    "architecture",
    "plan",
    "refactor",
    "system",
    "workflow",
    "orchestr",
    "design",
    "delegate",
    "agent",
)


def _normalize_session_id(value: Any) -> str:
    token = str(value or "").strip()
    return token or "session.anonymous"


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _first_present(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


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


def _truthy_flag(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _looks_like_continuation_query(query: str) -> bool:
    cleaned = " ".join(str(query or "").split())
    if not cleaned:
        return False
    if _CONTINUATION_TRIGGER_PATTERN.search(cleaned):
        return True
    if len(cleaned) <= 80 and _CONTINUATION_PRONOUN_PATTERN.search(cleaned):
        return bool(_CONTINUATION_VERB_PATTERN.search(cleaned))
    return False


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _normalize_interaction_payload(value: Any, **ids: Any) -> Dict[str, Any]:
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


def _normalize_task_routing_headings(value: Any) -> list[Dict[str, str]]:
    if not isinstance(value, list):
        return [dict(item) for item in _DEFAULT_TASK_ROUTING_HEADINGS]
    rows: list[Dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name", "") or "").strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        row = {
            "name": name,
            "default_model": str(item.get("default_model", "") or "").strip(),
        }
        guidance = str(item.get("guidance", "") or "").strip()
        if guidance:
            row["guidance"] = guidance
        rows.append(row)
    return rows or [dict(item) for item in _DEFAULT_TASK_ROUTING_HEADINGS]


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


def _humanize_token(value: Any) -> str:
    token = str(value or "").strip()
    if not token:
        return ""
    parts = [part for part in re.split(r"[-_./]+", token) if part]
    if not parts:
        return token
    return " ".join(
        part.upper() if len(part) <= 3 else part.capitalize() for part in parts
    )


def _task_routing_headings_from_context(
    context_payload: Mapping[str, Any],
) -> list[Dict[str, str]]:
    session_overrides = _mapping_to_dict(context_payload.get("session_overrides"))
    return _normalize_task_routing_headings(
        context_payload.get("task_routing_headings")
        or session_overrides.get("task_routing_headings")
    )


def _selected_model_token_from_context(context_payload: Mapping[str, Any]) -> str:
    session_overrides = _mapping_to_dict(context_payload.get("session_overrides"))
    return (
        _optional_text(context_payload.get("selected_model_token"))
        or _optional_text(session_overrides.get("selected_model_token"))
        or ""
    )


def _task_heading_keywords(name: str) -> tuple[str, ...]:
    lowered = name.lower()
    if any(marker in lowered for marker in _FRONTEND_HEADING_MARKERS):
        return _FRONTEND_QUERY_HINTS
    if any(marker in lowered for marker in _BACKEND_HEADING_MARKERS):
        return _BACKEND_QUERY_HINTS
    if any(marker in lowered for marker in _ARCHITECTURE_HEADING_MARKERS):
        return _ARCHITECTURE_QUERY_HINTS
    return tuple(part for part in re.split(r"[^a-z0-9]+", lowered) if part)


def _classify_task_heading(
    query: str,
    *,
    action_class: str,
    headings: Sequence[Mapping[str, Any]],
) -> str:
    if not headings:
        return ""
    lowered_query = str(query or "").strip().lower()
    for heading in headings:
        name = str(heading.get("name", "") or "").strip()
        if name and name.lower() in lowered_query:
            return name
    best_name = str(headings[0].get("name", "") or "").strip()
    best_score = -1
    for heading in headings:
        name = str(heading.get("name", "") or "").strip()
        if not name:
            continue
        keywords = _task_heading_keywords(name)
        score = sum(lowered_query.count(keyword) for keyword in keywords if keyword)
        if action_class == TurnActionClass.CHILD_AGENT_TASK and any(
            marker in name.lower() for marker in _ARCHITECTURE_HEADING_MARKERS
        ):
            score += 1
        if score > best_score:
            best_name = name
            best_score = score
    return best_name


def _default_model_for_heading(
    headings: Sequence[Mapping[str, Any]],
    heading_name: str,
    *,
    fallback: str,
) -> str:
    for heading in headings:
        name = str(heading.get("name", "") or "").strip()
        if name != heading_name:
            continue
        token = str(heading.get("default_model", "") or "").strip()
        if token:
            return token
    return fallback


def _normalize_task_status(
    value: Any,
    *,
    waiting: bool = False,
) -> str:
    token = str(value or "").strip().lower()
    if token in {"failed", "error"}:
        return "failed"
    if waiting or token in {"waiting", "pending"}:
        return "waiting"
    if token in {"complete", "completed", "done"}:
        return "completed"
    if token in {"running", "active", "in_progress"}:
        return "in_progress"
    return "in_progress"


def _task_event(
    *,
    event_id: str,
    event_type: str,
    status: str,
    title: str,
    detail: str = "",
    heading: str = "",
    model_token: str = "",
    task_graph_id: str = "",
    parent_work_item_id: str = "",
    child_work_item_id: str = "",
    agent_id: str = "",
    metadata: Mapping[str, Any] | None = None,
    timestamp: str | None = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "event_id": event_id,
        "event_type": event_type,
        "status": status,
        "title": title,
        "detail": detail,
        "heading": heading,
        "model_token": model_token,
        "task_graph_id": task_graph_id,
        "timestamp": timestamp or _utc_now(),
    }
    if parent_work_item_id:
        payload["parent_work_item_id"] = parent_work_item_id
    if child_work_item_id:
        payload["child_work_item_id"] = child_work_item_id
    if agent_id:
        payload["agent_id"] = agent_id
    if metadata:
        payload["metadata"] = dict(metadata)
    return payload


def _task_payload_from_record(record: Any) -> Dict[str, Any]:
    if record is None:
        return {}
    payload = getattr(record, "task", {})
    return dict(payload) if isinstance(payload, Mapping) else {}


def _merge_task_timeline(
    existing: Sequence[Mapping[str, Any]],
    additions: Sequence[Mapping[str, Any]],
) -> list[Dict[str, Any]]:
    rows: list[Dict[str, Any]] = []
    index_by_id: dict[str, int] = {}

    def _ingest(entry: Mapping[str, Any]) -> None:
        payload = dict(entry)
        event_id = _optional_text(payload.get("event_id"))
        if not event_id:
            event_id = f"event.{len(rows) + 1}"
            payload["event_id"] = event_id
        existing_index = index_by_id.get(event_id)
        if existing_index is not None:
            merged = {**rows[existing_index], **payload}
            merged["timestamp"] = rows[existing_index].get("timestamp") or payload.get(
                "timestamp"
            )
            rows[existing_index] = merged
            return
        index_by_id[event_id] = len(rows)
        rows.append(payload)

    for entry in existing:
        if isinstance(entry, Mapping):
            _ingest(entry)
    for entry in additions:
        if isinstance(entry, Mapping):
            _ingest(entry)
    return rows


def _remembered_name_from_session_overrides(
    session_overrides: Mapping[str, Any],
) -> str:
    notes = list(session_overrides.get("chat_memory_notes") or [])
    for note in reversed(notes):
        match = _NAME_MEMORY_PATTERN.search(str(note or "").strip())
        if not match:
            continue
        candidate = re.split(r"[,.!?;]|\s+(?:and|but|because)\b", match.group(1))[0]
        remembered = " ".join(candidate.split()).strip(" .,-")
        if remembered:
            return remembered
    return ""


def _is_personal_knowledge_query(query: str) -> bool:
    lowered = str(query or "").strip().lower()
    return any(
        token in lowered
        for token in (
            "what is my name",
            "what's my name",
            "do you know my name",
            "do u know my name",
            "do you know me",
            "what do you know about me",
            "what do you remember about me",
        )
    )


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
    state["refinement_focus"] = str(state.get("refinement_focus", "") or "")
    state["preserve_inferred_defaults"] = bool(
        state.get("preserve_inferred_defaults", True)
    )
    return state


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
        if not isinstance(step, Mapping):
            continue
        tool_calls = step.get("tool_calls")
        if isinstance(tool_calls, list):
            for call in tool_calls:
                if not isinstance(call, Mapping):
                    continue
                tool_name = str(call.get("name", "")).strip()
                if tool_name:
                    tool_ids.add(tool_name)
        observations = step.get("observations")
        if not isinstance(observations, list):
            continue
        for observation in observations:
            if not isinstance(observation, Mapping):
                continue
            result = observation.get("result")
            if not isinstance(result, Mapping):
                continue
            vision_id = str(result.get("vision_id", "")).strip()
            if vision_id:
                vision_ids.add(vision_id)
            file_id = str(result.get("file_id", "")).strip()
            if file_id:
                file_ids.add(file_id)
            action_log = result.get("_action_log")
            if isinstance(action_log, Mapping):
                action_id = str(action_log.get("action_id", "")).strip()
                if action_id:
                    action_ids.add(action_id)
    return sorted(vision_ids), sorted(file_ids), sorted(action_ids), sorted(tool_ids)


def _collect_action_refs(raw_steps: Any) -> tuple[list[str], list[str], list[str]]:
    action_ids: set[str] = set()
    action_log_refs: set[str] = set()
    truth_refs: set[str] = set()
    if not isinstance(raw_steps, list):
        return [], [], []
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
            action_log = result.get("_action_log")
            if isinstance(action_log, Mapping):
                action_id = _optional_text(action_log.get("action_id"))
                storage_ref = _optional_text(action_log.get("storage_ref"))
                if action_id:
                    action_ids.add(action_id)
                if storage_ref:
                    action_log_refs.add(storage_ref)
            truth = result.get("_truth")
            if isinstance(truth, Mapping):
                truth_refs.update(_dedupe_strings(list(truth.get("record_refs") or [])))
    return sorted(action_ids), sorted(action_log_refs), sorted(truth_refs)


def _output_mutates_model(output: Dict[str, Any]) -> bool:
    steps = output.get("steps")
    if not isinstance(steps, list):
        return False
    for step in steps:
        if not isinstance(step, Mapping):
            continue
        tool_calls = step.get("tool_calls")
        if not isinstance(tool_calls, list):
            continue
        for call in tool_calls:
            if not isinstance(call, Mapping):
                continue
            name = str(call.get("name", "")).strip().lower()
            if name in _MODEL_MUTATING_TOOLS:
                return True
    return False


class TurnActionClass:
    CHAT_ONLY = "chat_only"
    INSPECT_OR_INVENTORY = "inspect_or_inventory"
    FIRST_PARTY_CRUD = "first_party_crud"
    EXECUTABLE_TOOL = "executable_tool"
    PROPOSAL_REQUIRED = "proposal_required"
    CHILD_AGENT_TASK = "child_agent_task"
    GOVERNED_TASK_GRAPH = "governed_task_graph"
    CONTINUATION_ONLY_STATE_PATCH = "continuation_only_state_patch"


@dataclass(frozen=True)
class TurnActionDecision:
    action_class: str
    turn_intent: TurnIntent
    route_candidates: list[Dict[str, Any]]
    capability_snapshot: Dict[str, Any]
    reason: str = ""
    direct_output: Dict[str, Any] | None = None
    meaningful_turn: bool = True
    requires_runtime_dispatch: bool = True

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "action_class": self.action_class,
            "reason": self.reason,
            "meaningful_turn": bool(self.meaningful_turn),
            "requires_runtime_dispatch": bool(self.requires_runtime_dispatch),
            "route_candidates": [dict(item) for item in self.route_candidates],
            "turn_intent": self.turn_intent.to_dict(),
            "capability_snapshot": dict(self.capability_snapshot),
        }
        if self.direct_output is not None:
            payload["direct_output"] = {
                "status": str(
                    self.direct_output.get("status", "complete") or "complete"
                ),
                "model_used": str(
                    self.direct_output.get("model_used", "kernel") or "kernel"
                ),
            }
        return payload


class TurnActionArbiter:
    """Resolve the turn action class before any broad model initiative."""

    def decide(
        self,
        query: str,
        *,
        context_payload: Dict[str, Any],
        tool_manager: Any,
        turn_kernel: TurnKernel,
        current_scope: ExecutionScope | None,
        capability_snapshot: Dict[str, Any],
    ) -> TurnActionDecision:
        agent_context = AgentContext.from_legacy(**dict(context_payload))
        selected_tool_ids = _dedupe_strings(
            list(context_payload.get("selected_tool_ids") or [])
        )
        selected_agent_ids = _dedupe_strings(
            list(context_payload.get("selected_agent_ids") or [])
        )
        selected_file_refs = _dedupe_strings(
            list(context_payload.get("selected_file_refs") or [])
        )
        selected_program_refs = _dedupe_strings(
            list(context_payload.get("selected_program_refs") or [])
        )
        setattr(agent_context, "selected_tool_ids", list(selected_tool_ids))
        setattr(agent_context, "selected_agent_ids", list(selected_agent_ids))
        setattr(agent_context, "selected_file_refs", list(selected_file_refs))
        setattr(agent_context, "selected_program_refs", list(selected_program_refs))
        session_overrides = _mapping_to_dict(context_payload.get("session_overrides"))
        capability_selection = _normalize_capability_selection(
            _first_present(
                context_payload.get("capability_selection"),
                session_overrides.get("capability_selection"),
            ),
            legacy_execution_mode=(
                context_payload.get("execution_mode")
                or session_overrides.get("execution_mode")
            ),
        )
        setattr(agent_context, "capability_selection", list(capability_selection))
        setattr(
            agent_context,
            "execution_mode",
            capability_selection_to_execution_mode(capability_selection),
        )
        setattr(
            agent_context,
            "taskation_mode",
            _normalize_taskation_mode(
                context_payload.get("taskation_mode")
                or session_overrides.get("taskation_mode")
            ),
        )

        resolver = TurnIntentResolver(tool_manager=tool_manager)
        turn_intent = resolver.resolve(query, context=agent_context)
        route_candidates = _normalize_route_candidates(
            list(turn_intent.route_candidates)
        )

        if self._is_continuation_patch(context_payload):
            return TurnActionDecision(
                action_class=TurnActionClass.CONTINUATION_ONLY_STATE_PATCH,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="Continuation state was supplied by the active interaction canvas.",
            )

        if turn_intent.primary_class == TurnClass.META:
            return TurnActionDecision(
                action_class=TurnActionClass.CHAT_ONLY,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="Greeting or meta turn should remain lightweight unless explicit continuation was requested.",
                meaningful_turn=False,
            )

        inventory_service = InventoryQueryService(
            tool_manager=tool_manager,
            turn_kernel=turn_kernel,
        )
        batch_result = inventory_service.handle_batch_query(
            query,
            session_id=str(context_payload.get("session_id", "") or ""),
            turn_id=str(context_payload.get("turn_id", "") or ""),
            user_id=str(context_payload.get("user_id", "") or ""),
            project_id=str(context_payload.get("project_id", "") or ""),
        )
        if batch_result is not None and self._batch_allowed_in_scope(
            batch_result, current_scope
        ):
            return TurnActionDecision(
                action_class=TurnActionClass.INSPECT_OR_INVENTORY,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="Deterministic kernel inventory routing matched a batch inspect turn.",
                direct_output=self._batch_output(batch_result, route_candidates),
                requires_runtime_dispatch=False,
            )

        inventory_result = inventory_service.handle_query(
            query,
            session_id=str(context_payload.get("session_id", "") or ""),
            turn_id=str(context_payload.get("turn_id", "") or ""),
            user_id=str(context_payload.get("user_id", "") or ""),
            project_id=str(context_payload.get("project_id", "") or ""),
        )
        if inventory_result is not None and self._tool_allowed_in_scope(
            inventory_result.tool_name,
            current_scope,
        ):
            return TurnActionDecision(
                action_class=TurnActionClass.INSPECT_OR_INVENTORY,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="Deterministic kernel inventory routing matched the turn.",
                direct_output=self._single_output(inventory_result, route_candidates),
                requires_runtime_dispatch=False,
            )

        if getattr(agent_context, "work_mode", "build") == "plan":
            return TurnActionDecision(
                action_class=TurnActionClass.CHAT_ONLY,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="Plan mode keeps the turn on the non-mutating planning path.",
            )

        if turn_intent.primary_class in {TurnClass.DESTRUCTIVE, TurnClass.EXTERNAL}:
            return TurnActionDecision(
                action_class=TurnActionClass.PROPOSAL_REQUIRED,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="The request crosses a confirmation boundary.",
            )

        if selected_agent_ids:
            return TurnActionDecision(
                action_class=TurnActionClass.CHILD_AGENT_TASK,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="The turn carries an explicit delegated-agent selection.",
            )

        if len(selected_tool_ids) > 1:
            return TurnActionDecision(
                action_class=TurnActionClass.GOVERNED_TASK_GRAPH,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="Multiple approved tools were supplied for the turn.",
            )

        if self._looks_like_first_party_crud(query, selected_tool_ids):
            return TurnActionDecision(
                action_class=TurnActionClass.FIRST_PARTY_CRUD,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="The request aligns with first-party CRUD surfaces.",
            )

        if selected_tool_ids:
            return TurnActionDecision(
                action_class=TurnActionClass.EXECUTABLE_TOOL,
                turn_intent=turn_intent,
                route_candidates=route_candidates,
                capability_snapshot=capability_snapshot,
                reason="A bounded tool subset was supplied for the turn.",
            )

        return TurnActionDecision(
            action_class=TurnActionClass.CHAT_ONLY,
            turn_intent=turn_intent,
            route_candidates=route_candidates,
            capability_snapshot=capability_snapshot,
            reason="No deterministic inspect or bounded tool route pre-empted the turn.",
        )

    def _is_continuation_patch(self, context_payload: Dict[str, Any]) -> bool:
        has_canvas_context = bool(
            _mapping_to_dict(context_payload.get("response_interaction"))
        ) or bool(_mapping_to_dict(context_payload.get("continuation")))
        if not has_canvas_context:
            return False
        interaction_state = _mapping_to_dict(
            context_payload.get("response_interaction_state")
        )
        if interaction_state:
            if _dedupe_strings(list(interaction_state.get("selected_tool_ids") or [])):
                return True
            if _dedupe_strings(list(interaction_state.get("selected_agent_ids") or [])):
                return True
            if _optional_text(interaction_state.get("selected_route_id")):
                return True
            if _optional_text(interaction_state.get("next_move")):
                return True
            if (
                str(interaction_state.get("response_detail", "balanced") or "balanced")
                != "balanced"
            ):
                return True
            if str(interaction_state.get("refinement_focus", "") or ""):
                return True
            if bool(interaction_state.get("preserve_inferred_defaults", True)) is False:
                return True
            remaining = {
                str(key): value
                for key, value in interaction_state.items()
                if str(key)
                not in {
                    "selected_tool_ids",
                    "selected_agent_ids",
                    "selected_route_id",
                    "next_move",
                    "response_detail",
                    "refinement_focus",
                    "preserve_inferred_defaults",
                    "execution_mode",
                    "work_mode",
                    "agent_mode",
                    "taskation_mode",
                    "selected_file_refs",
                    "selected_program_refs",
                }
            }
            if remaining:
                return True
        return bool(_mapping_to_dict(context_payload.get("response_interaction")))

    def _tool_allowed_in_scope(
        self,
        tool_name: str,
        current_scope: ExecutionScope | None,
    ) -> bool:
        if not isinstance(current_scope, ExecutionScope):
            return True
        return current_scope.is_tool_allowed(tool_name)

    def _batch_allowed_in_scope(
        self,
        result: InventoryBatchQueryResult,
        current_scope: ExecutionScope | None,
    ) -> bool:
        return all(
            self._tool_allowed_in_scope(entry.tool_name, current_scope)
            for entry in result.results
        )

    def _single_output(
        self,
        result: InventoryQueryResult,
        route_candidates: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        return {
            "response": result.response_text,
            "status": "complete",
            "steps": [
                {
                    "tool_calls": [
                        {
                            "name": result.tool_name,
                            "arguments": dict(result.tool_arguments),
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": result.tool_name,
                            "result": dict(result.result_payload),
                            "success": True,
                            "error": "",
                        }
                    ],
                    "annotation": {
                        "action_class": TurnActionClass.INSPECT_OR_INVENTORY,
                        "source": result.source,
                    },
                }
            ],
            "tags": ["inventory", result.resource_type],
            "model_used": "kernel.inspect",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": [dict(item) for item in route_candidates],
        }

    def _batch_output(
        self,
        result: InventoryBatchQueryResult,
        route_candidates: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        steps: list[Dict[str, Any]] = []
        tags = ["inventory"]
        for entry in result.results:
            tags.append(entry.resource_type)
            steps.append(
                {
                    "tool_calls": [
                        {
                            "name": entry.tool_name,
                            "arguments": dict(entry.tool_arguments),
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": entry.tool_name,
                            "result": dict(entry.result_payload),
                            "success": True,
                            "error": "",
                        }
                    ],
                    "annotation": {
                        "action_class": TurnActionClass.INSPECT_OR_INVENTORY,
                        "resource_type": entry.resource_type,
                        "source": entry.source,
                    },
                }
            )
        return {
            "response": result.response_text,
            "status": "complete",
            "steps": steps,
            "tags": _dedupe_strings(tags),
            "model_used": "kernel.inspect",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": [dict(item) for item in route_candidates],
        }

    def _looks_like_first_party_crud(
        self,
        query: str,
        selected_tool_ids: Sequence[str],
    ) -> bool:
        if selected_tool_ids and all(
            any(tool_name.startswith(prefix) for prefix in _FIRST_PARTY_CRUD_PREFIXES)
            for tool_name in selected_tool_ids
        ):
            return True
        lowered = str(query or "").lower()
        return any(
            token in lowered
            for token in ("create ", "update ", "save ", "list ", "show ", "open ")
        )


@dataclass(frozen=True)
class WorkAnchor:
    work_item: Any = None
    created_early: bool = False
    existing: bool = False


class TurnOrchestrator:
    """Own the hot path before any broad model initiative."""

    def __init__(
        self,
        *,
        turn_kernel: TurnKernel,
        proposal_manager: ProposalManager,
        task_graph_service: TaskGraphService,
        presentation_composer: PresentationComposer,
        agent_context_builder: Callable[..., AgentContext],
        response_interaction_builder: Callable[..., Dict[str, Any]],
        multi_agent_runner: Callable[..., Dict[str, Any]] | None = None,
    ) -> None:
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.presentation_composer = presentation_composer
        self._agent_context_builder = agent_context_builder
        self._response_interaction_builder = response_interaction_builder
        self._multi_agent_runner = multi_agent_runner
        self.action_arbiter = TurnActionArbiter()
        self.action_truth_service = ActionTruthService()
        self.capability_resolver = CapabilityAvailabilityResolver()
        self.serious_mission_detector = SeriousMissionDetector()

    def _work_item_context_store(
        self,
        *,
        runtime: Any,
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

    def orchestrate_query(
        self,
        text: str,
        *,
        runtime: Any,
        context: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        cleaned = " ".join(str(text).split())
        if not cleaned:
            raise ValueError("Query text cannot be empty.")

        context_payload = dict(context or {}) if isinstance(context, dict) else {}
        session_id = _normalize_session_id(
            context_payload.get("session_id")
            or context_payload.get("conversation_id")
            or context_payload.get("project_id")
        )
        context_payload["session_id"] = session_id
        session_overrides = _mapping_to_dict(context_payload.get("session_overrides"))
        captured_turn_context = _mapping_to_dict(
            context_payload.get("captured_turn_context")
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
            or captured_turn_context.get("control_policy")
            or context_payload.get("query_mode")
            or session_overrides.get("query_mode")
            or captured_turn_context.get("query_mode")
        )
        query_mode = control_policy_to_query_mode(control_policy)
        continuation_mode = _normalize_continuation_mode(
            context_payload.get("continuation_mode")
            or session_overrides.get("continuation_mode")
            or captured_turn_context.get("continuation_mode")
        )
        taskation_mode = _normalize_taskation_mode(
            context_payload.get("taskation_mode")
            or session_overrides.get("taskation_mode")
        )
        work_mode = _normalize_work_mode(
            context_payload.get("work_mode")
            or context_payload.get("agent_mode")
            or session_overrides.get("work_mode")
            or session_overrides.get("agent_mode")
            or captured_turn_context.get("work_mode")
            or captured_turn_context.get("agent_mode")
        )
        memory_scope, access_scope = resolve_query_scopes(
            memory_scope=context_payload.get("memory_scope"),
            access_scope=context_payload.get("access_scope"),
            context=context_payload,
            session_overrides=session_overrides,
        )
        session_overrides["capability_selection"] = list(capability_selection)
        session_overrides["work_mode"] = work_mode
        session_overrides["agent_mode"] = work_mode
        session_overrides["control_policy"] = control_policy
        session_overrides["continuation_mode"] = continuation_mode
        session_overrides["taskation_mode"] = taskation_mode
        session_overrides["memory_scope"] = memory_scope
        session_overrides["access_scope"] = access_scope
        context_payload["capability_selection"] = list(capability_selection)
        context_payload["work_mode"] = work_mode
        context_payload["agent_mode"] = work_mode
        context_payload["control_policy"] = control_policy
        context_payload["continuation_mode"] = continuation_mode
        context_payload["taskation_mode"] = taskation_mode
        context_payload["memory_scope"] = memory_scope
        context_payload["access_scope"] = access_scope
        context_payload["session_overrides"] = session_overrides
        captured_turn_context["work_mode"] = work_mode
        captured_turn_context["agent_mode"] = work_mode
        captured_turn_context["capability_selection"] = list(capability_selection)
        captured_turn_context["control_policy"] = control_policy
        captured_turn_context["continuation_mode"] = continuation_mode
        captured_turn_context["taskation_mode"] = taskation_mode
        context_payload["captured_turn_context"] = captured_turn_context
        firewall = self.presentation_composer.firewall
        continuation = _mapping_to_dict(context_payload.get("continuation"))
        bind_active_work_item = bool(
            context_payload.get("bind_active_work_item")
        ) and _looks_like_continuation_query(cleaned)
        continuity = (
            self.turn_kernel.build_turn_continuity(session_id)
            if continuation or bind_active_work_item
            else {}
        )
        fallback_interaction = (
            _mapping_to_dict(continuity.get("latest_response_interaction"))
            if continuity
            else {}
        )
        raw_interaction = _mapping_to_dict(context_payload.get("response_interaction"))
        if not raw_interaction:
            raw_interaction = fallback_interaction
        existing_interaction = _normalize_interaction_payload(
            raw_interaction,
            session_id=session_id,
            turn_id=(
                _optional_text(context_payload.get("turn_id"))
                or _optional_text(raw_interaction.get("turn_id"))
                or _optional_text(continuity.get("latest_turn_id"))
                or None
            ),
            work_item_id=(
                _optional_text(context_payload.get("work_item_id"))
                or _optional_text(raw_interaction.get("work_item_id"))
                or _optional_text(continuity.get("latest_work_item_id"))
                or None
            ),
            work_item_ref=(
                _optional_text(raw_interaction.get("work_item_ref"))
                or _optional_text(continuity.get("latest_work_item_ref"))
                or None
            ),
        )

        with runtime.agent_lock:
            start_intent_frame = {
                "request": {
                    "text": cleaned,
                    "context_type": str(
                        context_payload.get("context_type", "coding") or "coding"
                    ),
                    "work_mode": work_mode,
                    "control_policy": control_policy,
                    "continuation_mode": continuation_mode,
                    "capability_selection": list(capability_selection),
                    "taskation_mode": taskation_mode,
                    "memory_scope": memory_scope,
                    "access_scope": access_scope,
                }
            }
            if continuation:
                start_intent_frame["continuation"] = dict(continuation)
            started_turn = self.turn_kernel.start_turn(
                session_id=session_id,
                turn_id=_optional_text(context_payload.get("turn_id")) or None,
                intent_frame=start_intent_frame,
            )
            context_payload["turn_id"] = started_turn.turn_id
            response_interaction_state = _normalize_interaction_state(
                context_payload.get("response_interaction_state")
                or existing_interaction.get("state")
            )
            selected_tool_ids = _dedupe_strings(
                list(
                    context_payload.get("selected_tool_ids")
                    or response_interaction_state.get("selected_tool_ids")
                    or []
                )
            )
            selected_agent_ids = _dedupe_strings(
                list(
                    context_payload.get("selected_agent_ids")
                    or response_interaction_state.get("selected_agent_ids")
                    or []
                )
            )
            selected_file_refs = _dedupe_strings(
                list(
                    context_payload.get("selected_file_refs")
                    or response_interaction_state.get("selected_file_refs")
                    or []
                )
            )
            selected_program_refs = _dedupe_strings(
                list(
                    context_payload.get("selected_program_refs")
                    or response_interaction_state.get("selected_program_refs")
                    or []
                )
            )
            if selected_tool_ids and not response_interaction_state.get(
                "selected_tool_ids"
            ):
                response_interaction_state["selected_tool_ids"] = list(
                    selected_tool_ids
                )
            if selected_agent_ids and not response_interaction_state.get(
                "selected_agent_ids"
            ):
                response_interaction_state["selected_agent_ids"] = list(
                    selected_agent_ids
                )
            if selected_file_refs and not response_interaction_state.get(
                "selected_file_refs"
            ):
                response_interaction_state["selected_file_refs"] = list(
                    selected_file_refs
                )
            if selected_program_refs and not response_interaction_state.get(
                "selected_program_refs"
            ):
                response_interaction_state["selected_program_refs"] = list(
                    selected_program_refs
                )
            response_interaction_state["taskation_mode"] = taskation_mode
            response_interaction_state["work_mode"] = work_mode
            response_interaction_state["agent_mode"] = work_mode
            selection_state = self.proposal_manager.ensure_scope_for_turn(
                session_id=session_id,
                turn_id=started_turn.turn_id,
                selected_tool_ids=selected_tool_ids,
                selected_agent_ids=selected_agent_ids,
            )
            current_scope = self.proposal_manager.get_current_execution_scope(
                session_id,
                turn_id=started_turn.turn_id,
            )
            access_binding = getattr(runtime.tool_manager, "access_scope_binding", None)
            decision_access_context = (
                access_binding(
                    access_scope=access_scope,
                    project_id=context_payload.get("project_id"),
                )
                if callable(access_binding)
                else nullcontext()
            )
            with decision_access_context:
                capability_snapshot = self._build_capability_snapshot(
                    runtime=runtime,
                    current_scope=current_scope,
                    selected_tool_ids=selected_tool_ids,
                    selected_agent_ids=selected_agent_ids,
                )
                decision = self.action_arbiter.decide(
                    cleaned,
                    context_payload={
                        **context_payload,
                        "response_interaction": existing_interaction,
                        "response_interaction_state": response_interaction_state,
                        "selected_tool_ids": list(selected_tool_ids),
                        "selected_agent_ids": list(selected_agent_ids),
                        "selected_file_refs": list(selected_file_refs),
                        "selected_program_refs": list(selected_program_refs),
                    },
                    tool_manager=runtime.tool_manager,
                    turn_kernel=self.turn_kernel,
                    current_scope=current_scope,
                    capability_snapshot=capability_snapshot,
                )
                serious_mission_assessment = self.serious_mission_detector.assess(
                    cleaned,
                    turn_intent=decision.turn_intent,
                    context_payload={
                        **context_payload,
                        "selected_file_refs": list(selected_file_refs),
                        "selected_program_refs": list(selected_program_refs),
                    },
                    capability_selection=capability_selection,
                    control_policy=control_policy,
                    continuation_mode=continuation_mode,
                    work_mode=work_mode,
                )
                serious_mission = serious_mission_assessment.to_dict()
                if serious_mission.get("is_serious"):
                    context_payload["serious_mission"] = dict(serious_mission)
                    captured_turn_context["serious_mission"] = dict(
                        serious_mission
                    )
                    context_payload["captured_turn_context"] = captured_turn_context
                effective_action_class = decision.action_class
                if (
                    serious_mission.get("is_serious")
                    and work_mode == "build"
                    and decision.action_class
                    in {
                        TurnActionClass.CHAT_ONLY,
                        TurnActionClass.FIRST_PARTY_CRUD,
                    }
                    and serious_mission.get("status") != "text_only_by_request"
                ):
                    effective_action_class = TurnActionClass.GOVERNED_TASK_GRAPH
                effective_route_candidates = (
                    self.serious_mission_detector.route_candidates(
                        serious_mission_assessment,
                        decision.route_candidates,
                    )
                )
            work_item_store = self._work_item_context_store(
                runtime=runtime,
                project_id=context_payload.get("project_id"),
                work_item_ref=(
                    context_payload.get("work_item_ref")
                    or existing_interaction.get("work_item_ref")
                    or continuity.get("latest_work_item_ref")
                ),
            )
            work_anchor = self._open_or_attach_work_anchor(
                context_store=work_item_store,
                cleaned=cleaned,
                session_id=session_id,
                context_payload=context_payload,
                existing_interaction=existing_interaction,
                action_class=effective_action_class,
            )
            work_item = work_anchor.work_item
            personal_knowledge_query = _is_personal_knowledge_query(cleaned)
            has_direct_personal_answer = bool(
                _remembered_name_from_session_overrides(session_overrides)
            )
            if (
                decision.action_class == TurnActionClass.CHAT_ONLY
                and (not personal_knowledge_query or has_direct_personal_answer)
                and (
                    not decision.meaningful_turn
                    or self._is_instant_meta_chat_query(cleaned)
                    or decision.turn_intent.primary_class == TurnClass.META
                )
            ):
                response = payload_response = _optional_text(
                    _mapping_to_dict(decision.direct_output).get("response")
                )
                if not payload_response:
                    response = self._fallback_chat_only_response(
                        query=cleaned,
                        turn_intent=decision.turn_intent,
                        capability_snapshot=capability_snapshot,
                        session_overrides=session_overrides,
                    )
                payload = {
                    **_mapping_to_dict(decision.direct_output),
                    "response": response,
                    "public_text": response,
                    "status": "complete",
                    "steps": [],
                    "public_steps": [],
                }
                public_text = firewall.sanitize_text(response)
                finalized_work_item = self._finalize_work_item(
                    context_store=work_item_store,
                    existing_work_item=work_item,
                    created_early=work_anchor.created_early,
                    cleaned=cleaned,
                    status=TurnStatus.COMPLETE.value,
                    public_text=public_text,
                    public_steps=[],
                    payload=payload,
                    vision_ids=[],
                    file_ids=[],
                    action_ids=[],
                    tool_ids=[],
                )
                public_payload = {
                    "schema": "response_envelope_v1",
                    "turn_id": started_turn.turn_id,
                    "status": TurnStatus.COMPLETE.value,
                    "public_text": public_text,
                    "public_steps": [],
                    "observations_summary": [],
                    "work_item_id": getattr(finalized_work_item, "work_item_id", None),
                    "work_item_ref": getattr(finalized_work_item, "storage_ref", None),
                    "response_interaction": None,
                    "response": public_text,
                    "steps": [],
                    "tags": list(payload.get("tags", []) or []),
                }
                self.turn_kernel.finish_turn(
                    started_turn.turn_id,
                    session_id,
                    status=TurnStatus.COMPLETE,
                    intent_frame_patch={
                        "turn_decision": decision.to_dict(),
                        "turn_outcome": {
                            "status": TurnStatus.COMPLETE.value,
                            "work_item_id": getattr(
                                finalized_work_item, "work_item_id", None
                            ),
                            "work_item_ref": getattr(
                                finalized_work_item, "storage_ref", None
                            ),
                            "work_mode": work_mode,
                            "agent_mode": work_mode,
                            "capability_selection": list(capability_selection),
                            "control_policy": control_policy,
                            "continuation_mode": continuation_mode,
                            "taskation_mode": taskation_mode,
                            "memory_scope": memory_scope,
                            "access_scope": access_scope,
                        },
                    },
                )
                return public_payload
            selected_route_id = _optional_text(
                response_interaction_state.get("selected_route_id")
            )
            governance_requirement = (
                self.proposal_manager.evaluate_governance_requirement(
                    action_class=effective_action_class,
                    turn_intent=decision.turn_intent.to_dict(),
                    current_scope=current_scope,
                    selected_tool_ids=selected_tool_ids,
                    selected_agent_ids=selected_agent_ids,
                    proposed_tool_ids=self._proposed_tool_ids_for_governance(
                        decision=decision,
                        selected_tool_ids=selected_tool_ids,
                        selected_route_id=selected_route_id,
                    ),
                    proposed_agent_ids=selected_agent_ids,
                    branch_count=self._governance_branch_count(
                        action_class=effective_action_class,
                        route_candidates=effective_route_candidates,
                        selected_route_id=selected_route_id,
                    ),
                    mutable_target_count=self._mutable_target_count(
                        runtime=runtime,
                        selected_tool_ids=selected_tool_ids,
                        selected_agent_ids=selected_agent_ids,
                    ),
                )
            )
            if (
                work_mode == "plan"
                and effective_action_class == TurnActionClass.CHAT_ONLY
            ):
                governance_requirement = GovernanceRequirement(
                    reason="plan_mode_non_mutating"
                )
            continuation_payload = _mapping_to_dict(continuation)
            manual_preflight_applied = bool(
                context_payload.get("manual_preflight_applied")
                or continuation_payload.get("manual_preflight_applied")
            )
            manual_preflight_required = self._should_pause_for_manual_preflight(
                query_mode=query_mode,
                action_class=effective_action_class,
                turn_intent=decision.turn_intent,
                governance_requirement=governance_requirement,
                route_candidates=effective_route_candidates,
                selected_tool_ids=selected_tool_ids,
                selected_agent_ids=selected_agent_ids,
                manual_preflight_applied=manual_preflight_applied,
            )
            if (
                governance_requirement.requires_proposal
                and not governance_requirement.scope_satisfied
            ):
                proposal = self.proposal_manager.ensure_proposal_for_requirement(
                    session_id=session_id,
                    turn_id=started_turn.turn_id,
                    requirement=governance_requirement,
                )
                selection_state = self.proposal_manager.describe_selection_state(
                    session_id,
                    turn_id=started_turn.turn_id,
                    proposal=proposal,
                    scope=current_scope,
                    source="proposal_required",
                )
                if (
                    governance_requirement.proposed_tool_ids
                    and not response_interaction_state.get("selected_tool_ids")
                ):
                    response_interaction_state["selected_tool_ids"] = list(
                        governance_requirement.proposed_tool_ids
                    )
                if (
                    governance_requirement.proposed_agent_ids
                    and not response_interaction_state.get("selected_agent_ids")
                ):
                    response_interaction_state["selected_agent_ids"] = list(
                        governance_requirement.proposed_agent_ids
                    )
            selection_state = {
                **dict(selection_state),
                "governance_requirement": governance_requirement.to_dict(),
            }
            planned_graph = None
            if self._should_plan_governed_graph(
                action_class=effective_action_class,
                governance_requirement=governance_requirement,
                selected_tool_ids=selected_tool_ids,
                selected_agent_ids=selected_agent_ids,
            ):
                tool_metadata_resolver = getattr(
                    runtime.tool_manager,
                    "describe_tool_for_governance",
                    None,
                )
                planned_graph = self.task_graph_service.plan_execution_graph(
                    session_id=session_id,
                    turn_id=started_turn.turn_id,
                    action_class=effective_action_class,
                    selected_tool_ids=(
                        governance_requirement.proposed_tool_ids
                        if (
                            governance_requirement.requires_proposal
                            and not governance_requirement.scope_satisfied
                            and not selected_tool_ids
                        )
                        else selected_tool_ids
                    ),
                    selected_agent_ids=(
                        governance_requirement.proposed_agent_ids
                        if (
                            governance_requirement.requires_proposal
                            and not governance_requirement.scope_satisfied
                            and not selected_agent_ids
                        )
                        else selected_agent_ids
                    ),
                    execution_scope=(
                        current_scope.to_dict() if current_scope is not None else None
                    ),
                    work_item_id=getattr(work_item, "work_item_id", None),
                    work_item_ref=getattr(work_item, "storage_ref", None),
                    tool_metadata_resolver=(
                        tool_metadata_resolver
                        if callable(tool_metadata_resolver)
                        else None
                    ),
                    proposal_required=bool(
                        governance_requirement.requires_proposal
                        and not governance_requirement.scope_satisfied
                    ),
                )
                if (
                    governance_requirement.requires_proposal
                    and governance_requirement.scope_satisfied
                ):
                    self.proposal_manager.mark_turn_executing(
                        session_id,
                        started_turn.turn_id,
                    )

            # --------------------------------------------------------
            # Phase 12: Capability Availability Resolver
            # --------------------------------------------------------
            capability_resolution = self.capability_resolver.resolve(
                turn_intent=decision.turn_intent,
                capability_selection=capability_selection,
                control_policy=control_policy,
                tool_manager=runtime.tool_manager,
                capability_snapshot=capability_snapshot,
                route_candidates=effective_route_candidates,
                action_class=effective_action_class,
            )
            capability_action = self.capability_resolver.apply_control_policy(
                resolution=capability_resolution,
                control_policy=control_policy,
            )

            self.turn_kernel.update_turn(
                started_turn.turn_id,
                session_id,
                intent_frame_patch={
                    "selection_state": selection_state,
                    "turn_intent": decision.turn_intent.to_dict(),
                    "action_arbitration": {
                        **decision.to_dict(),
                        "effective_action_class": effective_action_class,
                    },
                    "capability_snapshot": capability_snapshot,
                    "capability_resolution": capability_resolution.to_dict(),
                    "route_candidates": [
                        dict(item) for item in effective_route_candidates
                    ],
                    "serious_mission": dict(serious_mission),
                    "governance_requirement": governance_requirement.to_dict(),
                    "work_item_anchor": {
                        "work_item_id": getattr(work_item, "work_item_id", None),
                        "work_item_ref": getattr(work_item, "storage_ref", None),
                        "created_early": work_anchor.created_early,
                        "existing": work_anchor.existing,
                    },
                },
            )

            try:
                if manual_preflight_required:
                    payload = self._build_manual_preflight_output(
                        decision=decision,
                    )
                elif (
                    governance_requirement.requires_proposal
                    and not governance_requirement.scope_satisfied
                ):
                    payload = self._build_proposal_required_output(
                        decision=decision,
                        governance_requirement=governance_requirement,
                    )
                elif serious_mission.get("should_pause_before_dispatch"):
                    payload = self._build_serious_mission_halted_output(
                        decision=decision,
                        serious_mission=serious_mission,
                        action_class=effective_action_class,
                        route_candidates=effective_route_candidates,
                    )
                elif not capability_action.proceed:
                    # Phase 12: Capability halted — surface choices or blocked
                    payload = self._build_capability_halted_output(
                        decision=decision,
                        capability_action=capability_action,
                        action_class=effective_action_class,
                        route_candidates=effective_route_candidates,
                    )
                elif taskation_mode in {
                    # Canonical product modes (child is single-agent path above)
                    "parent",
                    "god",
                    # Legacy wire tokens (if anything bypasses normalize)
                    "multi_agent",
                    "super_multi_agent",
                } and callable(self._multi_agent_runner):
                    payload = self._multi_agent_runner(
                        runtime=runtime,
                        query_text=cleaned,
                        parent_context={
                            **context_payload,
                            "route_candidates": [
                                dict(item) for item in effective_route_candidates
                            ],
                            "selected_tool_ids": list(selected_tool_ids),
                            "selected_agent_ids": list(selected_agent_ids),
                            "selected_file_refs": list(selected_file_refs),
                            "selected_program_refs": list(selected_program_refs),
                            "serious_mission": dict(serious_mission),
                            "capability_snapshot": dict(capability_snapshot),
                            "turn_intent": decision.turn_intent.to_dict(),
                            "action_class": str(effective_action_class or ""),
                        },
                        turn_id=started_turn.turn_id,
                        capability_snapshot=capability_snapshot,
                        route_candidates=effective_route_candidates,
                        serious_mission=serious_mission,
                        action_class=effective_action_class,
                    )
                elif decision.direct_output is not None:
                    payload = dict(decision.direct_output)
                else:
                    agent_context = self._agent_context_builder(
                        {
                            **context_payload,
                            "route_candidates": [
                                dict(item) for item in effective_route_candidates
                            ],
                            "selected_tool_ids": list(selected_tool_ids),
                            "selected_agent_ids": list(selected_agent_ids),
                            "serious_mission": dict(serious_mission),
                        },
                        session_id=session_id,
                        turn_id=started_turn.turn_id,
                        selection_state=selection_state,
                        response_interaction=existing_interaction,
                        response_interaction_state=response_interaction_state,
                        continuation=continuation,
                    )
                    setattr(
                        agent_context, "turn_intent", decision.turn_intent.to_dict()
                    )
                    setattr(agent_context, "action_class", effective_action_class)
                    setattr(agent_context, "serious_mission", dict(serious_mission))
                    setattr(
                        agent_context, "capability_snapshot", dict(capability_snapshot)
                    )
                    # Phase 12: Inject capability resolution into agent context
                    if capability_action.agent_context_patch:
                        for key, val in capability_action.agent_context_patch.items():
                            setattr(agent_context, key, val)
                    setattr(
                        agent_context,
                        "capability_resolution",
                        capability_resolution.to_dict(),
                    )
                    setattr(
                        agent_context,
                        "route_candidates",
                        list(effective_route_candidates),
                    )

                    scope_binding = getattr(
                        runtime.tool_manager, "execution_scope_binding", None
                    )
                    scope_context = (
                        scope_binding(current_scope)
                        if callable(scope_binding)
                        and isinstance(current_scope, ExecutionScope)
                        else nullcontext()
                    )
                    access_binding = getattr(
                        runtime.tool_manager, "access_scope_binding", None
                    )
                    access_context = (
                        access_binding(
                            access_scope=access_scope,
                            project_id=context_payload.get("project_id"),
                        )
                        if callable(access_binding)
                        else nullcontext()
                    )
                    responder = getattr(runtime.agent_manager, "respond_bounded", None)
                    with scope_context, access_context:
                        if callable(responder):
                            raw_output = responder(
                                cleaned,
                                agent_context,
                                action_class=effective_action_class,
                                capability_snapshot=capability_snapshot,
                                turn_intent=decision.turn_intent.to_dict(),
                                route_candidates=effective_route_candidates,
                                serious_mission=serious_mission,
                            )
                        else:
                            raw_output = runtime.agent_manager.respond(
                                cleaned,
                                agent_context,
                            )
                        payload = _normalize_output(raw_output)
            except Exception as exc:
                if getattr(work_item, "work_item_id", None):
                    updater = getattr(work_item_store, "update_work_item", None)
                    if callable(updater):
                        updater(
                            work_item.work_item_id,
                            status=TurnStatus.FAILED.value,
                            content=str(exc),
                        )
                self.turn_kernel.finish_turn(
                    started_turn.turn_id,
                    session_id,
                    status=TurnStatus.FAILED,
                    intent_frame_patch={
                        "turn_outcome": {
                            "status": TurnStatus.FAILED.value,
                            "error": str(exc),
                            "work_item_id": getattr(work_item, "work_item_id", None),
                            "work_item_ref": getattr(work_item, "storage_ref", None),
                        }
                    },
                )
                raise

        payload["selection_state"] = dict(selection_state)
        payload["governance_requirement"] = governance_requirement.to_dict()
        payload["action_class"] = str(effective_action_class or "")
        payload["raw_action_class"] = str(decision.action_class or "")
        payload["turn_intent"] = decision.turn_intent.to_dict()
        payload["serious_mission"] = dict(serious_mission)
        payload["work_mode"] = work_mode
        payload["agent_mode"] = work_mode
        payload["capability_selection"] = list(capability_selection)
        payload["control_policy"] = control_policy
        payload["continuation_mode"] = continuation_mode
        payload["taskation_mode"] = taskation_mode
        payload["memory_scope"] = memory_scope
        payload["access_scope"] = access_scope
        payload["project_id"] = _optional_text(context_payload.get("project_id"))
        payload["nonstop_run_id"] = _optional_text(
            context_payload.get("nonstop_run_id")
            or captured_turn_context.get("nonstop_run_id")
        )
        payload["captured_turn_context"] = _mapping_to_dict(
            context_payload.get("captured_turn_context")
        )
        payload["selected_file_refs"] = list(selected_file_refs)
        payload["selected_program_refs"] = list(selected_program_refs)
        payload["manual_preflight"] = bool(manual_preflight_required)
        payload["route_candidates"] = [dict(item) for item in effective_route_candidates]

        raw_steps = payload.get("steps")
        public_steps = [
            step.to_dict() for step in firewall.build_public_steps(raw_steps)
        ]
        compat_steps = firewall.build_safe_compat_steps(raw_steps)
        response_text = payload.get("response", payload.get("public_text", ""))
        public_text = firewall.sanitize_text(response_text)
        annotation_payload = _mapping_to_dict(payload.get("annotation"))
        # Prefer explicit payload status, then annotation status from agent finish gate.
        status = str(
            payload.get("status")
            or annotation_payload.get("status")
            or "complete"
        )
        if not _optional_text(payload.get("status")) and _optional_text(
            annotation_payload.get("status")
        ):
            payload["status"] = str(annotation_payload.get("status"))
        protocol_failure = _mapping_to_dict(
            payload.get("protocol_failure")
            or annotation_payload.get("protocol_failure")
        )
        if protocol_failure and status.lower() in {"", "complete", "ok", "success"}:
            # Protocol recovery is a blocked turn, even when an adapter omitted
            # an explicit failure status. This keeps action truth from implying
            # a successful completion after Forge intentionally stopped.
            status = "blocked"
            payload["status"] = status
        # Create finish honesty: failed/blocked/empty tool outcomes cannot ship as complete.
        try:
            from system.kernel.create_finish_gate import (
                apply_create_finish_gate_to_payload,
            )

            payload["status"] = status
            # Keep payload response/public_text aligned before gate rewrite.
            if not _optional_text(payload.get("public_text")):
                payload["public_text"] = public_text
            if not _optional_text(payload.get("response")):
                payload["response"] = public_text
            finish_gate = apply_create_finish_gate_to_payload(payload)
            status = str(payload.get("status", status) or status)
            annotation_payload = _mapping_to_dict(payload.get("annotation"))
            # Always re-read public surfaces after gate — do not keep stale success copy.
            # BOTH public_text and response_text feed compose_response_envelope; re-sync both.
            gated_public = _optional_text(
                payload.get("public_text") or payload.get("response")
            )
            if not finish_gate.may_complete:
                annotation_payload.setdefault(
                    "blocker_reason", finish_gate.blocker_reason
                )
                payload["annotation"] = annotation_payload
                if gated_public:
                    public_text = firewall.sanitize_text(gated_public)
                else:
                    public_text = finish_gate.blocker_reason
                payload["public_text"] = public_text
                payload["response"] = public_text
                response_text = public_text
            elif gated_public:
                public_text = firewall.sanitize_text(gated_public)
                payload["public_text"] = public_text
                payload["response"] = public_text
                response_text = public_text
        except Exception:
            pass
        vision_ids, file_ids, action_ids, tool_ids = _collect_record_ids_from_steps(
            raw_steps
        )

        context_store = runtime.tool_manager.context_store
        work_item_store = self._work_item_context_store(
            runtime=runtime,
            project_id=context_payload.get("project_id"),
            work_item_ref=(
                getattr(work_item, "storage_ref", None)
                or context_payload.get("work_item_ref")
                or existing_interaction.get("work_item_ref")
                or continuity.get("latest_work_item_ref")
            ),
        )
        work_item = self._finalize_work_item(
            context_store=work_item_store,
            existing_work_item=work_item,
            created_early=work_anchor.created_early,
            cleaned=cleaned,
            status=status,
            public_text=public_text,
            public_steps=public_steps,
            payload=payload,
            vision_ids=vision_ids,
            file_ids=file_ids,
            action_ids=action_ids,
            tool_ids=tool_ids,
        )
        response_interaction = self._response_interaction_builder(
            runtime=runtime,
            session_id=session_id,
            turn_id=started_turn.turn_id,
            work_item_id=getattr(work_item, "work_item_id", None),
            work_item_ref=getattr(work_item, "storage_ref", None),
            raw_output=payload,
            raw_steps=raw_steps,
            current_state=response_interaction_state,
            existing_canvas=existing_interaction,
        )
        updater = getattr(work_item_store, "update_work_item", None)
        if callable(updater) and getattr(work_item, "work_item_id", None):
            updater(
                work_item.work_item_id,
                response_interaction=dict(response_interaction),
            )

        observation_records = self.turn_kernel.record_step_observations(
            session_id=session_id,
            turn_id=started_turn.turn_id,
            raw_steps=raw_steps,
        )

        # ------------------------------------------------------------------
        # Phase 7: Build action truth from raw steps
        # ------------------------------------------------------------------
        action_truth_record = self.action_truth_service.build_from_steps(
            raw_steps,
            observation_records,
            turn_id=started_turn.turn_id,
            session_id=session_id,
            project_id=str(context_payload.get("project_id", "") or ""),
            status=status,
        )
        serious_truth_record = self.action_truth_service.build_serious_mission_record(
            serious_mission,
            turn_id=started_turn.turn_id,
            session_id=session_id,
            project_id=str(context_payload.get("project_id", "") or ""),
        )
        if serious_truth_record is not None:
            action_truth_record = self.action_truth_service.merge(
                serious_truth_record,
                action_truth_record,
            )
        provided_truth = normalize_action_truth_record(payload.get("action_truth"))
        if provided_truth.get("states"):
            action_truth_record = self.action_truth_service.merge(
                provided_truth,
                action_truth_record,
            )
        action_truth_dict = action_truth_record.to_dict()

        # Inject action truth into the IRB as a block + enrich actions
        response_interaction = self._enrich_irb_with_action_truth(
            irb=response_interaction,
            action_truth=action_truth_record,
            raw_steps=raw_steps,
            status=status,
            continuation_mode=continuation_mode,
            control_policy=control_policy,
            has_tools=bool(selected_tool_ids),
            pending_tool_ids=list(
                _mapping_to_dict(
                    _mapping_to_dict(response_interaction).get("governance")
                ).get("pending_tool_ids") or []
            ),
            capability_action=capability_action,
            serious_mission=serious_mission,
            nonstop_run_id=_optional_text(
                context_payload.get("nonstop_run_id")
                or captured_turn_context.get("nonstop_run_id")
            ),
        )

        # Re-build the envelope with action truth included.
        # Prefer post-gate public_text/response_text (must match — both re-synced above).
        envelope_response_text = public_text or response_text
        envelope = self.presentation_composer.compose_response_envelope(
            turn_id=started_turn.turn_id,
            response_text=envelope_response_text,
            raw_steps=raw_steps,
            status=status,
            work_item_id=getattr(work_item, "work_item_id", None),
            work_item_ref=getattr(work_item, "storage_ref", None),
            response_interaction=response_interaction,
            irb=response_interaction,
            action_truth=action_truth_dict,
        )
        public_payload = envelope.to_dict()
        public_payload["response"] = public_payload.get("public_text", public_text)
        public_payload["steps"] = compat_steps
        public_payload["tags"] = list(payload.get("tags", []) or [])
        public_payload["model_used"] = str(payload.get("model_used", "") or "")
        annotation = _mapping_to_dict(payload.get("annotation"))
        if serious_mission.get("is_serious"):
            annotation = {
                **annotation,
                "serious_mission": dict(serious_mission),
            }
        if annotation:
            public_payload["annotation"] = annotation
        if serious_mission.get("is_serious"):
            public_payload["serious_mission"] = dict(serious_mission)
        public_payload["clarifying_questions"] = list(
            payload.get("clarifying_questions", []) or []
        )
        public_payload["test_proposals"] = list(payload.get("test_proposals", []) or [])
        public_payload["custom_tests"] = list(payload.get("custom_tests", []) or [])
        public_payload["work_item_id"] = getattr(work_item, "work_item_id", None)
        public_payload["work_item_ref"] = getattr(work_item, "storage_ref", None)
        public_payload["irb"] = dict(response_interaction) or None
        public_payload["selection_state"] = selection_state
        if payload.get("nonstop_run_id"):
            public_payload["nonstop_run_id"] = payload.get("nonstop_run_id")
        if payload.get("multi_agent_run_id"):
            public_payload["multi_agent_run_id"] = payload.get("multi_agent_run_id")
        if payload.get("multi_agent_run_graph"):
            public_payload["multi_agent_run_graph"] = payload.get(
                "multi_agent_run_graph"
            )
        if payload.get("super_multi_agent_run_id"):
            public_payload["super_multi_agent_run_id"] = payload.get(
                "super_multi_agent_run_id"
            )
        if payload.get("super_multi_agent_run_graph"):
            public_payload["super_multi_agent_run_graph"] = payload.get(
                "super_multi_agent_run_graph"
            )
        if planned_graph is not None:
            task_graph = self.task_graph_service.reconcile_execution_graph(
                session_id=session_id,
                planned_graph=planned_graph,
                raw_steps=raw_steps,
                observation_records=observation_records,
                execution_scope=(
                    current_scope.to_dict() if current_scope is not None else None
                ),
                work_item_id=getattr(work_item, "work_item_id", None),
                work_item_ref=getattr(work_item, "storage_ref", None),
            )
        else:
            task_graph = self.task_graph_service.materialize_execution_graph(
                session_id=session_id,
                turn_id=started_turn.turn_id,
                raw_steps=raw_steps,
                observation_records=observation_records,
                execution_scope=(
                    current_scope.to_dict() if current_scope is not None else None
                ),
                work_item_id=getattr(work_item, "work_item_id", None),
                work_item_ref=getattr(work_item, "storage_ref", None),
            )
        task_payload = self._build_task_payload(
            existing_work_item=work_item,
            query=cleaned,
            action_class=effective_action_class,
            context_payload=context_payload,
            existing_interaction=existing_interaction,
            status=status,
            task_graph=task_graph,
            manual_preflight_required=manual_preflight_required,
            governance_requirement=governance_requirement.to_dict(),
        )
        if callable(updater) and getattr(work_item, "work_item_id", None):
            updated_work_item = updater(
                work_item.work_item_id,
                response_interaction=dict(response_interaction),
                task=task_payload,
            )
            if updated_work_item is not None:
                work_item = updated_work_item
        public_payload["task_graph_id"] = task_graph.graph_id
        public_payload["task_graph"] = task_graph.to_dict()

        legacy_turn_id = self._record_legacy_turn(
            context_store=context_store,
            cleaned=cleaned,
            public_text=public_payload.get("public_text", public_text),
            public_steps=public_payload.get("public_steps", public_steps),
            payload=payload,
            vision_ids=vision_ids,
            context_payload=context_payload,
        )
        action_ids, action_log_refs, truth_refs = _collect_action_refs(raw_steps)
        self.turn_kernel.finish_turn(
            started_turn.turn_id,
            session_id,
            status=TurnStatus.COMPLETE,
            intent_frame_patch={
                "selection_state": selection_state,
                "route_candidates": _normalize_route_candidates(
                    payload.get("route_candidates")
                ),
                "turn_outcome": {
                    "status": status,
                    "response": public_payload.get("public_text", public_text),
                    "work_mode": work_mode,
                    "agent_mode": work_mode,
                    "capability_selection": list(capability_selection),
                    "control_policy": control_policy,
                    "continuation_mode": continuation_mode,
                    "taskation_mode": taskation_mode,
                    "memory_scope": memory_scope,
                    "access_scope": access_scope,
                    "action_class": effective_action_class,
                    "serious_mission": dict(serious_mission),
                    "work_item_id": getattr(work_item, "work_item_id", None),
                    "work_item_ref": getattr(work_item, "storage_ref", None),
                    "irb": dict(response_interaction),
                    "response_interaction": dict(response_interaction),
                    "task_graph_id": task_graph.graph_id,
                    "multi_agent_run_id": payload.get("multi_agent_run_id"),
                    "multi_agent_run_graph": payload.get("multi_agent_run_graph"),
                    "super_multi_agent_run_id": payload.get(
                        "super_multi_agent_run_id"
                    ),
                    "super_multi_agent_run_graph": payload.get(
                        "super_multi_agent_run_graph"
                    ),
                    "legacy_turn_id": legacy_turn_id,
                    "action_ids": action_ids,
                    "action_log_refs": action_log_refs,
                    "action_truth_record_refs": truth_refs,
                    "action_truth": action_truth_dict,
                },
            },
        )
        if not (
            governance_requirement.requires_proposal
            and not governance_requirement.scope_satisfied
        ):
            self.proposal_manager.mark_turn_complete(session_id, started_turn.turn_id)
        if _output_mutates_model(payload):
            runtime.mark_model_dirty()
        return public_payload

    def _enrich_irb_with_action_truth(
        self,
        *,
        irb: Any,
        action_truth: Any,
        raw_steps: Any,
        status: str,
        continuation_mode: str,
        control_policy: str,
        has_tools: bool,
        pending_tool_ids: list,
        capability_action: CapabilityAction | None = None,
        serious_mission: Mapping[str, Any] | None = None,
        nonstop_run_id: str = "",
    ) -> Dict[str, Any]:
        """Enrich the IRB with action truth block and response-control actions.

        Phase 7 guarantee: every meaningful turn produces an IRB with at minimum
        an action_truth block and a continuation block.  Recovery, approval, and
        continuation actions are added based on turn outcome.
        """
        enriched = dict(irb) if isinstance(irb, Mapping) else {}
        blocks = list(enriched.get("blocks") or [])
        actions = list(enriched.get("actions") or [])
        resources = list(enriched.get("resources") or [])
        existing_action_ids = {
            str(a.get("action_id", "") or "").strip()
            for a in actions
            if isinstance(a, Mapping)
        }
        serious_payload = _mapping_to_dict(serious_mission)
        has_existing_irb = bool(
            enriched.get("schema")
            or enriched.get("irb_id")
            or enriched.get("title")
            or blocks
            or actions
            or resources
        )
        has_truth = bool(hasattr(action_truth, "states") and action_truth.states)
        has_capability = bool(
            capability_action is not None
            and capability_action.resolution.status != RESOLUTION_SKIPPED
        )
        has_serious = bool(serious_payload.get("is_serious"))
        has_error = status in ("failed", "error", "blocked")
        if not any(
            (
                has_existing_irb,
                has_truth,
                has_capability,
                has_serious,
                has_error,
                bool(pending_tool_ids),
            )
        ):
            return {}

        # 1. Action truth block — always present
        if has_truth:
            truth_block = self.action_truth_service.build_action_truth_block(action_truth)
            blocks.append(truth_block)

        # 2. Continuation block — always present
        continuation_block = self.action_truth_service.build_continuation_block(
            continuation_mode=continuation_mode,
            control_policy=control_policy,
            is_nonstop_active=bool(nonstop_run_id),
            nonstop_run_id=nonstop_run_id,
        )
        blocks.append(continuation_block)

        # 3. Resource records from steps
        step_resources = self.action_truth_service.build_resources_from_steps(raw_steps)
        step_resource_ids: list[str] = []
        existing_resource_ids = {
            str(r.get("resource_id", "") or "").strip()
            for r in resources
            if isinstance(r, Mapping)
        }
        for resource in step_resources:
            rid = str(resource.get("resource_id", "") or "").strip()
            if rid and rid not in existing_resource_ids:
                resources.append(resource)
                existing_resource_ids.add(rid)
            if rid:
                step_resource_ids.append(rid)
        if step_resource_ids:
            merged_resource_ids = _dedupe_strings(step_resource_ids)
            resource_block_found = False
            for block in blocks:
                if not isinstance(block, Mapping):
                    continue
                if str(block.get("block_type") or "").strip() != "resource":
                    continue
                existing_ids = _dedupe_strings(list(block.get("resource_ids") or []))
                block["resource_ids"] = _dedupe_strings(existing_ids + merged_resource_ids)
                resource_block_found = True
                break
            if not resource_block_found:
                resource_block = self.action_truth_service.build_resource_block(
                    option_keys=merged_resource_ids,
                )
                blocks.append(resource_block)

        # 3b. Phase 12: Capability resolution block + resources + actions
        if has_capability:
            cap_block = self.action_truth_service.build_capability_resolution_block(
                capability_action.resolution,
            )
            blocks.append(cap_block)
            for cap_resource in capability_action.irb_resources:
                rid = str(cap_resource.get("resource_id", "") or "").strip()
                if rid and rid not in existing_resource_ids:
                    resources.append(cap_resource)
                    existing_resource_ids.add(rid)
            for cap_action in capability_action.irb_actions:
                aid = str(cap_action.get("action_id", "") or "").strip()
                if aid not in existing_action_ids:
                    actions.append(cap_action)
                    existing_action_ids.add(aid)

        # 3c. Phase 14: Serious mission state + controls.
        if has_serious:
            blocks.append(
                self.action_truth_service.build_serious_mission_block(
                    serious_payload,
                )
            )
            for serious_action in self.action_truth_service.build_serious_mission_actions(
                serious_payload
            ):
                aid = str(serious_action.get("action_id", "") or "").strip()
                if aid not in existing_action_ids:
                    actions.append(serious_action)
                    existing_action_ids.add(aid)

        # 4. Recovery actions (when turn failed)
        recovery_actions = self.action_truth_service.build_recovery_actions(
            has_error=has_error,
            has_tools=has_tools,
        )
        for action in recovery_actions:
            aid = str(action.get("action_id", "") or "").strip()
            if aid not in existing_action_ids:
                actions.append(action)
                existing_action_ids.add(aid)

        # 5. Approval actions (when tools need approval)
        approval_actions = self.action_truth_service.build_approval_actions(
            pending_tool_ids=pending_tool_ids,
        )
        for action in approval_actions:
            aid = str(action.get("action_id", "") or "").strip()
            if aid not in existing_action_ids:
                actions.append(action)
                existing_action_ids.add(aid)

        # 6. Continuation actions
        continuation_actions = self.action_truth_service.build_continuation_actions(
            continuation_mode=continuation_mode,
            is_nonstop_active=bool(nonstop_run_id),
            is_complete=status == "complete" and not has_error,
            nonstop_run_id=nonstop_run_id,
        )
        for action in continuation_actions:
            aid = str(action.get("action_id", "") or "").strip()
            if aid not in existing_action_ids:
                actions.append(action)
                existing_action_ids.add(aid)

        # 7. Standard actions if none exist
        if not existing_action_ids:
            for action in self.action_truth_service.build_standard_actions():
                actions.append(action)

        enriched["blocks"] = blocks
        enriched["actions"] = actions
        enriched["resources"] = resources
        return enriched

    def _mutable_target_count(
        self,
        *,
        runtime: Any,
        selected_tool_ids: Sequence[str],
        selected_agent_ids: Sequence[str],
    ) -> int:
        tool_manager = getattr(runtime, "tool_manager", None)
        read_only_count = 0
        describer = getattr(tool_manager, "describe_tool_for_governance", None)
        for tool_id in selected_tool_ids:
            if callable(describer):
                try:
                    metadata = dict(describer(tool_id) or {})
                except Exception:
                    metadata = {}
                if bool(metadata.get("read_only", False)):
                    read_only_count += 1
                    continue
            elif (
                str(tool_id)
                .strip()
                .lower()
                .startswith(("get_", "list_", "read_", "search_"))
            ):
                read_only_count += 1
        mutable_tools = max(0, len(list(selected_tool_ids)) - read_only_count)
        return mutable_tools + len(list(selected_agent_ids))

    def _governance_branch_count(
        self,
        *,
        action_class: str,
        route_candidates: Sequence[Mapping[str, Any]],
        selected_route_id: str,
    ) -> int:
        if action_class not in {
            TurnActionClass.PROPOSAL_REQUIRED,
            TurnActionClass.GOVERNED_TASK_GRAPH,
            TurnActionClass.CHILD_AGENT_TASK,
        }:
            return 0
        allowed = [item for item in route_candidates if bool(item.get("allowed", True))]
        if selected_route_id:
            return 0
        if allowed and all(
            bool(
                _mapping_to_dict(item.get("metadata")).get("mode_selector_only", False)
            )
            for item in allowed
        ):
            return 0
        return len(allowed)

    def _proposed_tool_ids_for_governance(
        self,
        *,
        decision: TurnActionDecision,
        selected_tool_ids: Sequence[str],
        selected_route_id: str,
    ) -> list[str]:
        if selected_tool_ids:
            return _dedupe_strings(selected_tool_ids)
        if not selected_route_id:
            return []
        for candidate in decision.route_candidates:
            if not bool(candidate.get("allowed", True)):
                continue
            if _optional_text(candidate.get("route_id")) != selected_route_id:
                continue
            if bool(
                _mapping_to_dict(candidate.get("metadata")).get(
                    "mode_selector_only", False
                )
            ):
                return []
            tool_names = _dedupe_strings(list(candidate.get("tool_names") or []))
            if tool_names:
                return tool_names
        return []

    def _should_pause_for_manual_preflight(
        self,
        *,
        query_mode: str,
        action_class: str,
        turn_intent: TurnIntent,
        governance_requirement: Any,
        route_candidates: Sequence[Mapping[str, Any]],
        selected_tool_ids: Sequence[str],
        selected_agent_ids: Sequence[str],
        manual_preflight_applied: bool,
    ) -> bool:
        if query_mode != "user_choose" or manual_preflight_applied:
            return False
        if bool(getattr(governance_requirement, "requires_proposal", False)):
            return False
        if action_class in {
            TurnActionClass.CHAT_ONLY,
            TurnActionClass.INSPECT_OR_INVENTORY,
            TurnActionClass.CONTINUATION_ONLY_STATE_PATCH,
        }:
            return False
        if turn_intent.primary_class not in {
            TurnClass.OPERATIONAL,
            TurnClass.CREATIVE,
        }:
            return False
        allowed_routes = [
            item for item in route_candidates if bool(item.get("allowed", True))
        ]
        if len(allowed_routes) > 1:
            return True
        return bool(selected_tool_ids or selected_agent_ids)

    def _should_plan_governed_graph(
        self,
        *,
        action_class: str,
        governance_requirement: Any,
        selected_tool_ids: Sequence[str],
        selected_agent_ids: Sequence[str],
    ) -> bool:
        if bool(getattr(governance_requirement, "requires_proposal", False)):
            return True
        if action_class in {
            TurnActionClass.GOVERNED_TASK_GRAPH,
            TurnActionClass.CHILD_AGENT_TASK,
        }:
            return True
        if len(list(selected_tool_ids)) > 1 or selected_agent_ids:
            return True
        return False

    def _fallback_chat_only_response(
        self,
        *,
        query: str,
        turn_intent: TurnIntent,
        capability_snapshot: Mapping[str, Any],
        session_overrides: Mapping[str, Any] | None = None,
    ) -> str:
        lowered = str(query or "").strip().lower()
        remembered_name = _remembered_name_from_session_overrides(
            _mapping_to_dict(session_overrides)
        )
        asks_personal_knowledge = any(
            token in lowered
            for token in (
                "do you know my name",
                "what is my name",
                "what's my name",
                "do you know me",
                "what do you know about me",
                "what do you remember about me",
            )
        )
        mentions_name = any(
            token in lowered
            for token in (
                "your name",
                "what's your name",
                "what is your name",
                "do you have a name",
                "don't you have a name",
                "dont you have a name",
                "u have a name",
                "who are you",
            )
        )
        mentions_capabilities = any(
            token in lowered
            for token in (
                "what can you do",
                "what do you do",
                "how can you help",
                "your capabilities",
                "capabilities",
            )
        ) or lowered in {"help", "/help"}
        enabled_tools = _dedupe_strings(
            list(capability_snapshot.get("enabled_tools") or [])
        )
        tool_count = len(enabled_tools)
        tool_examples = ", ".join(f"`{name}`" for name in enabled_tools[:3])
        availability = _mapping_to_dict(capability_snapshot.get("current_availability"))
        tools_available = bool(
            _mapping_to_dict(availability.get("tools")).get(
                "available", bool(enabled_tools)
            )
        )
        crud_surfaces = [
            _humanize_token(
                item.get("category") or item.get("tool_type") or item.get("name")
            )
            for item in list(capability_snapshot.get("first_party_crud_surfaces") or [])
            if isinstance(item, Mapping)
        ]
        crud_surfaces = [item for item in _dedupe_strings(crud_surfaces) if item]
        identity_prompt = "I'm Fora, the intelligence working inside this workspace."
        if tools_available and tool_count > 0:
            capability_prompt = (
                "Right now I can inspect the workspace, answer questions, and take local action with "
                f"{tool_count} enabled tool(s)"
                + (f" like {tool_examples}" if tool_examples else "")
                + "."
            )
        else:
            capability_prompt = "Right now I can inspect the workspace and answer questions, but no action tools are enabled for this turn."
        if crud_surfaces:
            capability_prompt += (
                " I can also work with built-in workspace records like "
                + ", ".join(crud_surfaces[:3])
                + "."
            )
        approval_prompt = "If something needs approval, like a destructive action, an external action, or delegated work, I'll ask before I do it."
        if lowered in {"hi", "hello", "hey"}:
            return "Hi. I'm Fora."
        if asks_personal_knowledge:
            if remembered_name:
                return f"Yes. You told me your name is {remembered_name}."
            return (
                "Not yet. I only know your name or personal details if you tell me in this workspace, "
                "and I don't currently have that information."
            )
        if mentions_name and mentions_capabilities:
            return f"{identity_prompt} {capability_prompt} {approval_prompt}"
        if mentions_name:
            return identity_prompt
        if mentions_capabilities:
            return f"{identity_prompt} {capability_prompt} {approval_prompt}"
        if turn_intent.primary_class == TurnClass.META:
            return identity_prompt
        return "I can help. Tell me the outcome you want and I'll take the next useful step."

    @staticmethod
    def _is_instant_meta_chat_query(query: str) -> bool:
        lowered = str(query or "").strip().lower()
        if lowered in {"hi", "hello", "hey"}:
            return True
        instant_meta_tokens = (
            "your name",
            "what's your name",
            "what is your name",
            "do you have a name",
            "don't you have a name",
            "dont you have a name",
            "u have a name",
            "who are you",
            "what can you do",
            "what do you do",
            "how can you help",
            "your capabilities",
            "what is my name",
            "what's my name",
            "do you know my name",
            "do u know my name",
            "do you know me",
            "what do you know about me",
            "what do you remember about me",
        )
        return any(token in lowered for token in instant_meta_tokens)

    def _proposal_required_response_text(
        self,
        *,
        decision: TurnActionDecision,
        governance_requirement: Any,
    ) -> str:
        reason_tokens = {
            token
            for token in _dedupe_strings(
                str(getattr(governance_requirement, "reason", "") or "").split(",")
            )
            if token
        }
        proposed_tool_ids = _dedupe_strings(
            list(getattr(governance_requirement, "proposed_tool_ids", []) or [])
        )
        proposed_agent_ids = _dedupe_strings(
            list(getattr(governance_requirement, "proposed_agent_ids", []) or [])
        )
        details: list[str] = []
        if "destructive_boundary" in reason_tokens:
            details.append(
                "I need your approval before making that destructive change."
            )
        elif "external_boundary" in reason_tokens:
            details.append("I need your approval before taking that external action.")
        elif "child_agent_delegation" in reason_tokens:
            details.append(
                "I need your approval before delegating this work to another agent."
            )
        elif decision.action_class == TurnActionClass.GOVERNED_TASK_GRAPH:
            details.append("I need your approval before I run this multi-step task.")
        else:
            details.append("I need your approval before I continue.")
        if proposed_tool_ids:
            details.append(f"Proposed tools: {', '.join(proposed_tool_ids[:4])}.")
        if proposed_agent_ids:
            details.append(f"Proposed agents: {', '.join(proposed_agent_ids[:4])}.")
        if "meaningful_branch_choice" in reason_tokens:
            details.append("Choose the route that fits, then continue.")
        else:
            details.append("Review the approval details below, then continue.")
        return " ".join(details)

    def _build_proposal_required_output(
        self,
        *,
        decision: TurnActionDecision,
        governance_requirement: Any,
    ) -> Dict[str, Any]:
        reason = str(getattr(governance_requirement, "reason", "") or "").strip()
        response = self._proposal_required_response_text(
            decision=decision,
            governance_requirement=governance_requirement,
        )
        return {
            "response": response,
            "status": "waiting",
            "steps": [
                {
                    "tool_calls": [],
                    "observations": [],
                    "annotation": {
                        "action_class": decision.action_class,
                        "classification": "ask",
                        "reason": reason,
                        "governance_requirement": (
                            governance_requirement.to_dict()
                            if hasattr(governance_requirement, "to_dict")
                            else {}
                        ),
                    },
                }
            ],
            "tags": ["governance", "proposal"],
            "model_used": "policy",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": [dict(item) for item in decision.route_candidates],
        }

    def _build_capability_halted_output(
        self,
        *,
        decision: TurnActionDecision,
        capability_action: CapabilityAction,
        action_class: str = "",
        route_candidates: Sequence[Mapping[str, Any]] | None = None,
    ) -> Dict[str, Any]:
        """Build a halted response when capability is missing or awaiting user choice."""
        halt_reason = capability_action.halt_reason or "Capability resolution requires input."
        resolution = capability_action.resolution
        effective_action_class = action_class or decision.action_class
        effective_route_candidates = list(route_candidates or decision.route_candidates)
        status_tag = (
            "capability_blocked" if resolution.status == "blocked" else "capability_waiting"
        )
        return {
            "response": halt_reason,
            "status": "waiting",
            "steps": [
                {
                    "tool_calls": [],
                    "observations": [],
                    "annotation": {
                        "action_class": effective_action_class,
                        "classification": "capability_resolution",
                        "reason": resolution.status,
                        "capability_needed": resolution.capability_needed,
                        "resolution_path": resolution.resolution_path,
                    },
                }
            ],
            "tags": [status_tag, "capability_resolver"],
            "model_used": "policy",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": [dict(item) for item in effective_route_candidates],
            "capability_resolution": resolution.to_dict(),
        }

    def _build_serious_mission_halted_output(
        self,
        *,
        decision: TurnActionDecision,
        serious_mission: Mapping[str, Any],
        action_class: str,
        route_candidates: Sequence[Mapping[str, Any]],
    ) -> Dict[str, Any]:
        """Build a waiting response for serious missions that need choice/input."""
        payload = _mapping_to_dict(serious_mission)
        blocked_reason = _optional_text(payload.get("blocked_reason"))
        first_safe_step = _optional_text(payload.get("first_safe_step"))
        status = _optional_text(payload.get("status")) or "needs_user_choice"
        if blocked_reason:
            response = blocked_reason
        elif first_safe_step:
            response = first_safe_step
        else:
            response = "This is a broad serious task, so I paused for the first safe choice before taking action."
        return {
            "response": response,
            "status": "waiting",
            "steps": [
                {
                    "tool_calls": [],
                    "observations": [],
                    "annotation": {
                        "action_class": action_class,
                        "classification": "serious_mission",
                        "reason": status,
                        "serious_mission": payload,
                    },
                }
            ],
            "tags": ["serious_mission", status],
            "model_used": "policy",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": [dict(item) for item in route_candidates],
            "serious_mission": payload,
            "turn_intent": decision.turn_intent.to_dict(),
        }

    def _build_manual_preflight_output(
        self,
        *,
        decision: TurnActionDecision,
    ) -> Dict[str, Any]:
        response = "I paused before execution so you can choose how I should handle this request."
        return {
            "response": response,
            "status": "waiting",
            "steps": [
                {
                    "tool_calls": [],
                    "observations": [],
                    "annotation": {
                        "action_class": decision.action_class,
                        "classification": "preflight",
                        "reason": "manual_query_mode",
                    },
                }
            ],
            "tags": ["manual_preflight"],
            "model_used": "policy",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": [dict(item) for item in decision.route_candidates],
        }

    def _build_capability_snapshot(
        self,
        *,
        runtime: Any,
        current_scope: ExecutionScope | None,
        selected_tool_ids: Sequence[str],
        selected_agent_ids: Sequence[str],
    ) -> Dict[str, Any]:
        tool_manager = runtime.tool_manager
        active_agent_id = ""
        active_agent_definition: Dict[str, Any] = {}
        get_active_agent_id = getattr(
            runtime.agent_manager, "get_active_agent_id", None
        )
        if callable(get_active_agent_id):
            active_agent_id = str(get_active_agent_id() or "")
        get_definition = getattr(runtime.agent_manager, "get_definition", None)
        if callable(get_definition) and active_agent_id:
            definition = get_definition(active_agent_id)
            if definition is not None and hasattr(definition, "to_dict"):
                active_agent_definition = dict(definition.to_dict())

        capability_envelope = {}
        getter = getattr(tool_manager, "get_capability_envelope", None)
        if callable(getter):
            try:
                envelope = getter()
                if hasattr(envelope, "to_dict"):
                    capability_envelope = dict(envelope.to_dict(include_custom=True))
                elif isinstance(envelope, Mapping):
                    capability_envelope = dict(envelope)
            except Exception:
                capability_envelope = {}

        capability_matrix = {}
        matrix_getter = getattr(tool_manager, "get_capability_matrix", None)
        if callable(matrix_getter):
            try:
                capability_matrix = dict(matrix_getter(surface="turn_orchestrator"))
            except Exception:
                capability_matrix = {}

        confirmation_policy = {}
        confirmation_getter = getattr(tool_manager, "get_confirmation_policy", None)
        if callable(confirmation_getter):
            try:
                confirmation_policy = dict(confirmation_getter())
            except Exception:
                confirmation_policy = {}

        tool_schemas = []
        schema_getter = getattr(tool_manager, "get_tool_schemas", None)
        if callable(schema_getter):
            try:
                tool_schemas = [
                    dict(item)
                    for item in list(schema_getter() or [])
                    if isinstance(item, Mapping)
                ]
            except Exception:
                tool_schemas = []

        first_party_crud = [
            {
                "name": str(item.get("name", "")),
                "category": str(item.get("category", "")),
                "tool_type": str(item.get("tool_type", "")),
            }
            for item in tool_schemas
            if any(
                str(item.get("name", "")).startswith(prefix)
                for prefix in _FIRST_PARTY_CRUD_PREFIXES
            )
        ]
        return {
            "active_agent_id": active_agent_id or None,
            "active_agent_definition": active_agent_definition,
            "effective_capabilities": capability_envelope,
            "enabled_tools": [
                str(item.get("name", ""))
                for item in tool_schemas
                if str(item.get("name", "")).strip()
            ],
            "first_party_crud_surfaces": first_party_crud,
            "confirmation_policy": confirmation_policy,
            "current_availability": _mapping_to_dict(
                capability_matrix.get("current_availability")
            ),
            "capability_matrix_ref": "/api/runtime/capability-matrix",
            "execution_scope": (
                current_scope.to_dict()
                if isinstance(current_scope, ExecutionScope)
                else {}
            ),
            "selected_tool_ids": list(selected_tool_ids),
            "selected_agent_ids": list(selected_agent_ids),
        }

    def _should_surface_task(
        self,
        *,
        action_class: str,
        existing_interaction: Mapping[str, Any] | None = None,
        continuation: Mapping[str, Any] | None = None,
        manual_preflight_required: bool = False,
        governance_requirement: Mapping[str, Any] | None = None,
    ) -> bool:
        if manual_preflight_required:
            return True
        requirement = dict(governance_requirement or {})
        if bool(requirement.get("requires_proposal", False)):
            return True
        if action_class in {
            TurnActionClass.GOVERNED_TASK_GRAPH,
            TurnActionClass.CHILD_AGENT_TASK,
            TurnActionClass.PROPOSAL_REQUIRED,
            TurnActionClass.CONTINUATION_ONLY_STATE_PATCH,
        }:
            return True
        if existing_interaction:
            return True
        return bool(continuation)

    def _build_task_timeline(
        self,
        *,
        task_graph: Any,
        heading: str,
        model_token: str,
        task_status: str,
    ) -> list[Dict[str, Any]]:
        graph_id = str(getattr(task_graph, "graph_id", "") or "").strip()
        timeline: list[Dict[str, Any]] = []
        if graph_id:
            timeline.append(
                _task_event(
                    event_id=f"{graph_id}:routing",
                    event_type="routing",
                    status="selected",
                    title=heading or "Task route selected",
                    detail=(
                        f"Heading: {heading or 'Unclassified'}."
                        + (f" Model: {model_token}." if model_token else "")
                    ).strip(),
                    heading=heading,
                    model_token=model_token,
                    task_graph_id=graph_id,
                )
            )
        for node in list(getattr(task_graph, "nodes", []) or []):
            node_id = str(getattr(node, "node_id", "") or "").strip()
            node_type = str(
                getattr(getattr(node, "node_type", None), "value", "")
                or getattr(node, "node_type", "")
                or ""
            ).strip()
            node_status = (
                str(
                    getattr(getattr(node, "status", None), "value", "")
                    or getattr(node, "status", "")
                    or ""
                )
                .strip()
                .lower()
                or "pending"
            )
            metadata = dict(getattr(node, "metadata", {}) or {})
            detail = ""
            title = _humanize_token(node_type) or "Task step"
            agent_id = ""
            if node_type == "agent_task":
                agent_id = str(metadata.get("agent_id", "") or "").strip()
                title = (
                    f"Delegated to {agent_id}" if agent_id else "Delegated child task"
                )
                detail = "Forge delegated a bounded subtask."
            elif node_type in {"tool_call", "inventory"}:
                tool_name = str(metadata.get("tool_name", "") or "").strip()
                title = _humanize_token(tool_name or node_type) or title
                detail = (
                    "Read-only step."
                    if node_type == "inventory"
                    else "Executable tool step."
                )
            elif node_type == "approval_wait":
                title = "Waiting for approval"
                detail = "Forge paused for a governed continuation."
            elif node_type == "merge":
                title = "Merged results"
                detail = "Forge combined the task outputs into a single result."
            elif node_type == "work_item_update":
                title = "Updated task card"
                detail = "Forge synced the durable task card with the latest result."
            timeline.append(
                _task_event(
                    event_id=f"{graph_id}:{node_id}:{node_status}",
                    event_type=node_type or "task_step",
                    status=node_status,
                    title=title,
                    detail=detail,
                    heading=heading,
                    model_token=model_token,
                    task_graph_id=graph_id,
                    agent_id=agent_id,
                    metadata=metadata,
                )
            )
        if graph_id:
            timeline.append(
                _task_event(
                    event_id=f"{graph_id}:status:{task_status}",
                    event_type="task_status",
                    status=task_status,
                    title="Task status",
                    detail=f"Task is now {task_status.replace('_', ' ')}.",
                    heading=heading,
                    model_token=model_token,
                    task_graph_id=graph_id,
                )
            )
        return timeline

    def _build_task_payload(
        self,
        *,
        existing_work_item: Any,
        query: str,
        action_class: str,
        context_payload: Mapping[str, Any],
        existing_interaction: Mapping[str, Any],
        status: str,
        task_graph: Any,
        manual_preflight_required: bool,
        governance_requirement: Mapping[str, Any],
    ) -> Dict[str, Any]:
        existing_task = _task_payload_from_record(existing_work_item)
        should_surface = self._should_surface_task(
            action_class=action_class,
            existing_interaction=existing_interaction,
            continuation=_mapping_to_dict(context_payload.get("continuation")),
            manual_preflight_required=manual_preflight_required,
            governance_requirement=governance_requirement,
        )
        if not should_surface and not existing_task.get("is_task"):
            return existing_task
        headings = _task_routing_headings_from_context(context_payload)
        heading = _optional_text(
            existing_task.get("task_heading")
        ) or _classify_task_heading(
            query,
            action_class=action_class,
            headings=headings,
        )
        selected_model_token = _selected_model_token_from_context(
            context_payload
        ) or _optional_text(existing_task.get("selected_model_token"))
        selected_model_token = _default_model_for_heading(
            headings,
            heading,
            fallback=selected_model_token,
        )
        task_graph_id = str(getattr(task_graph, "graph_id", "") or "").strip()
        task_status = _normalize_task_status(
            status,
            waiting=manual_preflight_required
            or bool(governance_requirement.get("requires_proposal", False)),
        )
        timeline = self._build_task_timeline(
            task_graph=task_graph,
            heading=heading,
            model_token=selected_model_token,
            task_status=task_status,
        )
        return {
            "is_task": True,
            "task_status": task_status,
            "task_heading": heading,
            "selected_model_token": selected_model_token,
            "task_graph_id": task_graph_id or None,
            "parent_work_item_id": _optional_text(
                existing_task.get("parent_work_item_id")
            )
            or None,
            "delegation_timeline": _merge_task_timeline(
                list(existing_task.get("delegation_timeline") or []),
                timeline,
            ),
        }

    def _open_or_attach_work_anchor(
        self,
        *,
        context_store: Any,
        cleaned: str,
        session_id: str,
        context_payload: Dict[str, Any],
        existing_interaction: Dict[str, Any],
        action_class: str,
    ) -> WorkAnchor:
        getter = getattr(context_store, "get_work_item", None)
        update_work_item = getattr(context_store, "update_work_item", None)
        work_item_id = _optional_text(
            context_payload.get("work_item_id")
        ) or _optional_text(existing_interaction.get("work_item_id"))
        if not work_item_id and existing_interaction:
            continuity = self.turn_kernel.build_turn_continuity(session_id)
            work_item_id = _optional_text(continuity.get("latest_work_item_id"))
        if callable(getter) and work_item_id:
            existing = getter(work_item_id)
            if existing is not None:
                return WorkAnchor(
                    work_item=existing, created_early=False, existing=True
                )

        creator = getattr(context_store, "create_work_item", None)
        if not callable(creator) or not callable(update_work_item):
            return WorkAnchor()
        if action_class == TurnActionClass.CHAT_ONLY and not existing_interaction:
            return WorkAnchor()

        should_surface_task = self._should_surface_task(
            action_class=action_class,
            existing_interaction=existing_interaction,
            continuation=_mapping_to_dict(context_payload.get("continuation")),
        )
        task_payload = {}
        if should_surface_task:
            headings = _task_routing_headings_from_context(context_payload)
            heading = _classify_task_heading(
                cleaned,
                action_class=action_class,
                headings=headings,
            )
            selected_model_token = _default_model_for_heading(
                headings,
                heading,
                fallback=_selected_model_token_from_context(context_payload),
            )
            task_payload = {
                "is_task": True,
                "task_status": "in_progress",
                "task_heading": heading,
                "selected_model_token": selected_model_token,
                "task_graph_id": None,
                "parent_work_item_id": None,
                "delegation_timeline": [
                    _task_event(
                        event_id="task.opened",
                        event_type="task_opened",
                        status="in_progress",
                        title="Task opened",
                        detail="Forge opened a durable task card for this work.",
                        heading=heading,
                        model_token=selected_model_token,
                    )
                ],
            }

        record = creator(
            title=(cleaned[:80] or "Work item"),
            kind="assistant_response",
            status=TurnStatus.ACTIVE.value,
            query_text=cleaned,
            content="",
            steps=[],
            tags=[],
            task=task_payload,
            response_interaction=dict(existing_interaction or {}),
        )
        return WorkAnchor(work_item=record, created_early=True, existing=False)

    def _finalize_work_item(
        self,
        *,
        context_store: Any,
        existing_work_item: Any,
        created_early: bool,
        cleaned: str,
        status: str,
        public_text: str,
        public_steps: list[Dict[str, Any]],
        payload: Dict[str, Any],
        vision_ids: list[str],
        file_ids: list[str],
        action_ids: list[str],
        tool_ids: list[str],
        task: Dict[str, Any] | None = None,
    ) -> Any:
        updater = getattr(context_store, "update_work_item", None)
        if existing_work_item is not None and callable(updater):
            updated = updater(
                existing_work_item.work_item_id,
                status=status,
                query_text=cleaned,
                content=public_text,
                tags=list(payload.get("tags", []) or []),
                clarifying_questions=list(
                    payload.get("clarifying_questions", []) or []
                ),
                test_proposals=list(payload.get("test_proposals", []) or []),
                custom_tests=list(payload.get("custom_tests", []) or []),
                steps=public_steps,
                related_vision_ids=vision_ids,
                related_file_ids=file_ids,
                related_tool_ids=tool_ids,
                related_action_ids=action_ids,
                **({"task": task} if task is not None else {}),
            )
            if updated is not None:
                return updated
            if created_early:
                return existing_work_item

        creator = getattr(context_store, "create_work_item", None)
        if not callable(creator):
            return existing_work_item
        return creator(
            title=(cleaned[:80] or "Work item"),
            kind="assistant_response",
            status=status,
            query_text=cleaned,
            content=public_text,
            tags=list(payload.get("tags", []) or []),
            clarifying_questions=list(payload.get("clarifying_questions", []) or []),
            test_proposals=list(payload.get("test_proposals", []) or []),
            custom_tests=list(payload.get("custom_tests", []) or []),
            steps=public_steps,
            related_vision_ids=vision_ids,
            related_file_ids=file_ids,
            related_tool_ids=tool_ids,
            related_action_ids=action_ids,
            task=task,
        )

    def _record_legacy_turn(
        self,
        *,
        context_store: Any,
        cleaned: str,
        public_text: str,
        public_steps: list[Dict[str, Any]],
        payload: Dict[str, Any],
        vision_ids: list[str],
        context_payload: Dict[str, Any],
    ) -> str | None:
        creator = getattr(context_store, "create_turn", None)
        if not callable(creator):
            return None
        turn = creator(
            query=cleaned,
            response=public_text,
            vision_ids=list(vision_ids),
            test_proposals=list(payload.get("test_proposals", []) or []),
            custom_tests=list(payload.get("custom_tests", []) or []),
            agent_steps=list(public_steps),
            attachment_paths=list(context_payload.get("attachment_paths", []) or []),
        )
        return _optional_text(getattr(turn, "id", None)) or None


__all__ = [
    "TurnActionArbiter",
    "TurnActionClass",
    "TurnActionDecision",
    "TurnOrchestrator",
]
