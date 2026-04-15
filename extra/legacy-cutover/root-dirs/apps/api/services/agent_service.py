"""Agent service wrapper."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from dataclasses import asdict, is_dataclass
from typing import Any, Callable, Dict

from dev.backend.runtime import get_runtime
from dev.backend.services.query_attachment_service import (
    enrich_query_context_with_attachment_parts,
)

try:
    from agents import AgentContext, AgentDefinition
    from system import CapabilityEnvelope
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from agents import AgentContext, AgentDefinition
    from system import CapabilityEnvelope

from system.contracts.execution_scope_v1 import ExecutionScope
from system.contracts.response_interaction_v1 import (
    InteractionAction,
    InteractionBlock,
    InteractionField,
    InteractionOption,
    ResponseBarView,
    ResponseInteractionCanvas,
    normalize_response_interaction_payload,
)
from system.contracts.turn_state_v1 import TurnStatus
from system.kernel.presentation_composer import PresentationComposer
from system.kernel.proposal_manager import ProposalManager
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_kernel import TurnKernel
from system.kernel.turn_orchestrator import TurnOrchestrator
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
_EXECUTION_MODES = {"local_files", "ai_tool_live_creation", "dynamic_both"}
_QUERY_MODES = {"forge_choose", "user_choose"}


def _normalize_session_id(value: Any) -> str:
    token = str(value or "").strip()
    return token or "session.anonymous"


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_execution_mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    return token if token in _EXECUTION_MODES else "dynamic_both"


def _normalize_query_mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    if token == "agent_choose":
        token = "forge_choose"
    return token if token in _QUERY_MODES else "forge_choose"


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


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
        runtime_provider: Callable[[], Any] | None = None,
        turn_kernel: TurnKernel | None = None,
        proposal_manager: ProposalManager | None = None,
        task_graph_service: TaskGraphService | None = None,
        presentation_composer: PresentationComposer | None = None,
        turn_orchestrator: TurnOrchestrator | None = None,
    ) -> None:
        self._runtime_provider = runtime_provider or get_runtime
        self._turn_kernel = turn_kernel
        self._proposal_manager = proposal_manager
        self._task_graph_service = task_graph_service
        self._presentation_composer = presentation_composer or PresentationComposer()
        self._turn_orchestrator = turn_orchestrator

    def _runtime(self) -> Any:
        return self._runtime_provider()

    def _turn_kernel_for_runtime(self, runtime: Any) -> TurnKernel:
        if self._turn_kernel is not None:
            return self._turn_kernel
        existing = getattr(runtime, "turn_kernel", None)
        if existing is None:
            existing = TurnKernel()
            try:
                runtime.turn_kernel = existing
            except Exception:
                pass
        self._turn_kernel = existing
        return existing

    def _proposal_manager_for_runtime(self, runtime: Any) -> ProposalManager:
        if self._proposal_manager is not None:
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
        self._proposal_manager = existing
        return existing

    def _task_graph_service_for_runtime(self, runtime: Any) -> TaskGraphService:
        if self._task_graph_service is not None:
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
        self._task_graph_service = existing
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
        if self._turn_orchestrator is not None:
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
            )
            try:
                runtime.turn_orchestrator = existing
            except Exception:
                pass
        self._turn_orchestrator = existing
        return existing

    def _work_item_context_store(
        self,
        runtime: Any,
        *,
        project_id: Any = None,
        work_item_ref: Any = None,
    ) -> Any:
        base_store = getattr(getattr(runtime, "tool_manager", None), "context_store", None)
        if base_store is None:
            return None
        effective_project_id = (
            extract_project_id_from_storage_ref(work_item_ref)
            or _optional_text(project_id)
            or None
        )
        base_project_id = _optional_text(getattr(base_store, "project_id", None)) or None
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
            "execution_mode",
            _normalize_execution_mode(
                context_payload.get("execution_mode")
                or _mapping_to_dict(context_payload.get("session_overrides")).get(
                    "execution_mode"
                )
            ),
        )
        setattr(
            agent_context,
            "query_mode",
            _normalize_query_mode(
                context_payload.get("query_mode")
                or _mapping_to_dict(context_payload.get("session_overrides")).get(
                    "query_mode"
                )
            ),
        )
        setattr(
            agent_context,
            "memory_scope",
            normalize_memory_scope(
                context_payload.get("memory_scope")
                or _mapping_to_dict(context_payload.get("session_overrides")).get(
                    "memory_scope"
                )
            ),
        )
        setattr(
            agent_context,
            "access_scope",
            normalize_access_scope(
                context_payload.get("access_scope")
                or _mapping_to_dict(context_payload.get("session_overrides")).get(
                    "access_scope"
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
        route_candidates = _normalize_route_candidates(
            raw_output.get("route_candidates")
        )
        selection_state = _mapping_to_dict(raw_output.get("selection_state"))
        proposal_selection = _mapping_to_dict(selection_state.get("proposal_selection"))
        execution_scope = _mapping_to_dict(selection_state.get("execution_scope"))
        governance_requirement = _mapping_to_dict(
            raw_output.get("governance_requirement")
        )
        existing_canvas_payload = normalize_response_interaction_payload(
            existing_canvas,
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )
        existing_metadata = _mapping_to_dict(existing_canvas_payload.get("metadata"))
        query_mode = _normalize_query_mode(
            raw_output.get("query_mode") or existing_metadata.get("query_mode")
        )
        memory_scope = normalize_memory_scope(
            raw_output.get("memory_scope") or existing_metadata.get("memory_scope")
        )
        access_scope = normalize_access_scope(
            raw_output.get("access_scope") or existing_metadata.get("access_scope")
        )
        requires_approval = bool(
            governance_requirement.get("requires_proposal", False)
        ) and not bool(governance_requirement.get("scope_satisfied", False))
        manual_preflight = bool(raw_output.get("manual_preflight", False))
        saved_view_refs, viewport_preview_refs = _extract_saved_view_refs(raw_steps)
        has_workspace_preview = bool(saved_view_refs or viewport_preview_refs)

        base_state = _extract_work_item_state(existing_canvas)
        base_state.update(_mapping_to_dict(current_state))
        if requires_approval and not list(base_state.get("selected_tool_ids") or []):
            inferred_tool_ids = _dedupe_strings(
                [
                    *list(proposal_selection.get("proposed_tool_ids") or []),
                    *list(execution_scope.get("allowed_tool_ids") or []),
                ]
            )
            if inferred_tool_ids:
                base_state["selected_tool_ids"] = inferred_tool_ids
        if requires_approval and not list(base_state.get("selected_agent_ids") or []):
            inferred_agent_ids = _dedupe_strings(
                [
                    *list(proposal_selection.get("proposed_agent_ids") or []),
                    *list(execution_scope.get("allowed_agent_ids") or []),
                ]
            )
            if inferred_agent_ids:
                base_state["selected_agent_ids"] = inferred_agent_ids
        base_state = _normalize_interaction_state(base_state)
        selected_route_id = _optional_text(base_state.get("selected_route_id"))
        if not selected_route_id:
            selected_route_id = self._first_allowed_route_id(route_candidates)
            if selected_route_id:
                base_state["selected_route_id"] = selected_route_id
                base_state = _normalize_interaction_state(base_state)
        blocks: list[InteractionBlock] = []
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
        relevant_agent_ids = _dedupe_strings(
            [
                *list(base_state.get("selected_agent_ids") or []),
                *(
                    list(proposal_selection.get("proposed_agent_ids") or [])
                    if requires_approval
                    else []
                ),
                *(
                    list(execution_scope.get("allowed_agent_ids") or [])
                    if requires_approval
                    else []
                ),
            ]
        )
        recommended_state: Dict[str, Any] = {}
        if selected_route_id and (manual_preflight or meaningful_route_choice):
            recommended_state["selected_route_id"] = selected_route_id
        if relevant_tool_ids:
            recommended_state["selected_tool_ids"] = list(relevant_tool_ids)
        if relevant_agent_ids:
            recommended_state["selected_agent_ids"] = list(relevant_agent_ids)
        interaction_state = _normalize_interaction_state(
            {
                **base_state,
                **recommended_state,
            }
        )
        auto_submit_recommendations = bool(
            raw_output.get("auto_submit_recommendations", False)
        )
        interaction_phase = "continuation"
        if requires_approval or manual_preflight:
            interaction_phase = "preflight"
        elif has_workspace_preview:
            interaction_phase = "post_execution"
        user_choose_interaction = (
            query_mode == "user_choose"
            and not existing_canvas_payload
            and (
                meaningful_route_choice
                or bool(relevant_tool_ids)
                or bool(relevant_agent_ids)
            )
        )
        preview_fallback = (
            has_workspace_preview
            and not existing_canvas_payload
            and not route_candidates
            and not relevant_tool_ids
            and not relevant_agent_ids
        )
        if auto_submit_recommendations and not requires_approval:
            preview_fallback = bool(has_workspace_preview)
        if (
            not requires_approval
            and not manual_preflight
            and not user_choose_interaction
            and not preview_fallback
        ):
            return {}

        if requires_approval:
            title = self._approval_heading(
                governance_requirement=governance_requirement,
            )
            subtitle = "This step needs your sign-off before Forge can continue."
            summary_text = self._approval_summary_text(
                governance_requirement=governance_requirement,
                tool_ids=relevant_tool_ids,
                agent_ids=relevant_agent_ids,
            )
        elif manual_preflight:
            title = "How should Forge handle this?"
            subtitle = "You're steering this one."
            summary_text = self._manual_preflight_summary_text(
                route_candidates=route_candidates,
            )
        else:
            title = "Here's where things stand"
            subtitle = "Take a look at the current workspace state."
            summary_text = ""

        if summary_text:
            blocks.append(
                InteractionBlock(
                    block_id="summary.interaction",
                    block_type="text_block",
                    label="Forge's take",
                    description=summary_text,
                    metadata={"variant": "interaction_summary"},
                )
            )
        if route_options and (
            manual_preflight
            or (meaningful_route_choice and not auto_submit_recommendations)
        ):
            blocks.append(
                InteractionBlock(
                    block_id="steer.route",
                    block_type="choice_group",
                    label="Approach",
                    description="Pick the approach that works best.",
                    state_key="selected_route_id",
                    mode="single",
                    value=selected_route_id or None,
                    options=route_options,
                    metadata={"variant": "route_selector"},
                )
            )
        tool_options = self._build_tool_options(
            runtime,
            selected_tool_ids=relevant_tool_ids,
        )
        show_tool_block = bool(tool_options) and (
            requires_approval
            or (manual_preflight and bool(base_state.get("selected_tool_ids")))
        )
        if show_tool_block:
            blocks.append(
                InteractionBlock(
                    block_id="steer.tools",
                    block_type="tool_approval" if requires_approval else "choice_group",
                    label="Tools"
                    if not requires_approval
                    else "Approve tools for this step",
                    description=(
                        "Approve the tools Forge should use for this step."
                        if requires_approval
                        else "Choose the tools Forge should keep for this turn."
                    ),
                    state_key="selected_tool_ids",
                    mode="multi",
                    value=list(relevant_tool_ids),
                    options=tool_options,
                    metadata={
                        "variant": "tool_approval"
                        if requires_approval
                        else "tool_selector"
                    },
                )
            )
        agent_options = self._build_agent_options(selected_agent_ids=relevant_agent_ids)
        if agent_options:
            blocks.append(
                InteractionBlock(
                    block_id="steer.agents",
                    block_type="choice_group",
                    label="Delegated agents",
                    description="Choose which child agents may participate in this run.",
                    state_key="selected_agent_ids",
                    mode="multi",
                    value=list(relevant_agent_ids),
                    options=agent_options,
                    metadata={"variant": "agent_selector"},
                )
            )
        if saved_view_refs or viewport_preview_refs:
            blocks.append(
                InteractionBlock(
                    block_id="preview.view",
                    block_type="workspace_preview",
                    label="Here's where things stand",
                    description="Take a look at the current workspace state.",
                    media={
                        "saved_view_refs": list(saved_view_refs),
                        "viewport_preview_refs": list(viewport_preview_refs),
                    },
                )
            )

        actions = [
            InteractionAction(
                action_id="action.proceed_with_recommendations",
                label="Go with Forge's picks",
                action_type="submit_with_recommendations",
            )
        ]
        if requires_approval or manual_preflight:
            actions.append(
                InteractionAction(
                    action_id="action.submit_changes",
                    label="Use my selections",
                    action_type="continue_with_selection",
                )
            )

        canvas = ResponseInteractionCanvas(
            canvas_id=(
                _optional_text(existing_canvas_payload.get("canvas_id"))
                or f"canvas.{work_item_id or turn_id}"
            ),
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=_optional_text(work_item_ref) or None,
            status=str(raw_output.get("status", "ready") or "ready"),
            title=title,
            subtitle=subtitle,
            blocks=blocks,
            actions=actions,
            state=interaction_state,
            recommended_state=recommended_state,
            response_bar=ResponseBarView(
                workspace_state_refs=list(saved_view_refs),
                workspace_preview_refs=list(viewport_preview_refs),
                saved_view_refs=list(saved_view_refs),
                viewport_preview_refs=list(viewport_preview_refs),
            ),
            interaction_phase=interaction_phase,
            metadata={
                "route_candidates": [dict(item) for item in route_candidates],
                "execution_mode": base_state.get("execution_mode"),
                "query_mode": query_mode,
                "memory_scope": memory_scope,
                "access_scope": access_scope,
                "interaction_phase": interaction_phase,
                "manual_preflight": manual_preflight,
                "governance_requirement": dict(governance_requirement),
                "selection_state": dict(selection_state),
            },
        )
        return normalize_response_interaction_payload(
            canvas.to_dict(),
            session_id=session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
        )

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

    def query(self, text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        runtime = self._runtime()
        orchestrator = self._turn_orchestrator_for_runtime(runtime)
        enriched_context = enrich_query_context_with_attachment_parts(context)
        return orchestrator.orchestrate_query(
            text, runtime=runtime, context=enriched_context
        )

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
    ) -> Dict[str, Any]:
        runtime = self._runtime()
        session_token = _normalize_session_id(session_id)
        target = self._resolve_interaction_target(
            runtime=runtime,
            session_id=session_token,
            turn_id=turn_id,
            work_item_id=work_item_id,
        )
        interaction = normalize_response_interaction_payload(
            target.get("interaction"),
            session_id=session_token,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
        )
        if not interaction:
            raise KeyError(
                f"No response interaction found for session '{session_token}'."
            )
        return {
            "session_id": session_token,
            "turn_id": str(target.get("turn_id", "") or "") or None,
            "work_item_id": str(target.get("work_item_id", "") or "") or None,
            "work_item_ref": str(target.get("work_item_ref", "") or "") or None,
            "response_interaction": interaction,
        }

    def apply_response_interaction(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        runtime = self._runtime()
        session_id = _normalize_session_id(payload.get("session_id"))
        target = self._resolve_interaction_target(
            runtime=runtime,
            session_id=session_id,
            turn_id=_optional_text(payload.get("turn_id")) or None,
            work_item_id=_optional_text(payload.get("work_item_id")) or None,
        )
        current_interaction = normalize_response_interaction_payload(
            target.get("interaction"),
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
        )
        if not current_interaction:
            raise KeyError(f"No response interaction found for session '{session_id}'.")
        next_state = _normalize_interaction_state(current_interaction.get("state"))
        for key in ("state", "state_patch", "selection", "values", "context"):
            next_state.update(_mapping_to_dict(payload.get(key)))
        field_key = _optional_text(payload.get("state_key") or payload.get("field_id"))
        if field_key:
            next_state[field_key] = payload.get("value")
        next_state = _normalize_interaction_state(next_state)
        updated_interaction = self._apply_state_to_interaction(
            current_interaction,
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
            state=next_state,
        )
        self._persist_response_interaction(
            runtime=runtime,
            session_id=session_id,
            turn_id=str(target.get("turn_id", "") or ""),
            work_item_id=str(target.get("work_item_id", "") or "") or None,
            work_item_ref=str(target.get("work_item_ref", "") or "") or None,
            interaction=updated_interaction,
        )
        return {
            "session_id": session_id,
            "turn_id": str(target.get("turn_id", "") or "") or None,
            "work_item_id": str(target.get("work_item_id", "") or "") or None,
            "work_item_ref": str(target.get("work_item_ref", "") or "") or None,
            "action_id": _optional_text(payload.get("action_id")) or None,
            "response_interaction": updated_interaction,
        }

    def continue_response_interaction(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        runtime = self._runtime()
        applied = self.apply_response_interaction(payload)
        interaction = _mapping_to_dict(applied.get("response_interaction"))
        interaction_metadata = _mapping_to_dict(interaction.get("metadata"))
        state = _normalize_interaction_state(
            interaction.get("state"),
            default_next_move="continue",
        )
        prompt = str(payload.get("prompt", "") or "").strip()
        target = self._resolve_interaction_target(
            runtime=runtime,
            session_id=str(applied.get("session_id", "") or ""),
            turn_id=_optional_text(applied.get("turn_id")) or None,
            work_item_id=_optional_text(applied.get("work_item_id")) or None,
        )
        follow_up_query = (
            prompt
            or self._interaction_action_prompt(
                interaction,
                _optional_text(payload.get("action_id")) or None,
            )
            or self._default_continuation_query(
                target=target,
                interaction=interaction,
            )
        )
        source_turn_id = _optional_text(applied.get("turn_id")) or None
        source_work_item_id = _optional_text(applied.get("work_item_id")) or None
        source_work_item_ref = _optional_text(applied.get("work_item_ref")) or None
        follow_up_context = {
            "session_id": applied.get("session_id"),
            "work_item_id": source_work_item_id,
            "query_mode": _normalize_query_mode(interaction_metadata.get("query_mode")),
            "memory_scope": normalize_memory_scope(
                interaction_metadata.get("memory_scope")
            ),
            "access_scope": normalize_access_scope(
                interaction_metadata.get("access_scope")
            ),
            "manual_preflight_applied": bool(
                interaction_metadata.get("manual_preflight")
            ),
            "response_interaction": interaction,
            "response_interaction_state": state,
            "selected_tool_ids": list(state.get("selected_tool_ids") or []),
            "selected_agent_ids": list(state.get("selected_agent_ids") or []),
            "session_overrides": (
                {
                    **(
                        {"selected_route_id": state["selected_route_id"]}
                        if _optional_text(state.get("selected_route_id"))
                        else {}
                    ),
                    "query_mode": _normalize_query_mode(
                        interaction_metadata.get("query_mode")
                    ),
                    "execution_mode": _normalize_execution_mode(
                        interaction_metadata.get("execution_mode")
                        or state.get("execution_mode")
                    ),
                    "memory_scope": normalize_memory_scope(
                        interaction_metadata.get("memory_scope")
                    ),
                    "access_scope": normalize_access_scope(
                        interaction_metadata.get("access_scope")
                    ),
                }
            ),
            "bind_active_work_item": True,
            "continuation": {
                "source": "response_interaction",
                "action_id": _optional_text(payload.get("action_id")) or None,
                "source_turn_id": source_turn_id,
                "source_work_item_id": source_work_item_id,
                "source_work_item_ref": source_work_item_ref,
                "source_canvas_id": _optional_text(interaction.get("canvas_id"))
                or None,
                "state_patch": dict(state),
                "manual_preflight_applied": bool(
                    interaction_metadata.get("manual_preflight")
                ),
                "prompt_supplied": bool(prompt),
            },
        }
        return self.query(follow_up_query, follow_up_context)

    def run_tool(self, name: str, args: Dict[str, Any] | None = None) -> Any:
        tool_name = str(name).strip()
        if not tool_name:
            raise ValueError("Tool name is required.")
        payload = args if isinstance(args, dict) else {}

        runtime = self._runtime()
        self._bind_runtime_spine(runtime)
        turn_kernel = self._turn_kernel_for_runtime(runtime)
        started_turn = turn_kernel.start_turn(
            session_id="session.direct_tool_api",
            intent_frame={
                "entrypoint": "run_tool",
                "tool_call": {
                    "name": tool_name,
                    "arguments": dict(payload),
                },
            },
        )
        with runtime.agent_lock:
            try:
                result = runtime.agent_manager.run_tool(tool_name, payload)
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
