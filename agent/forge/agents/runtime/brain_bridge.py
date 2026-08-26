"""Kernel-owned bridge that funnels attached brains through one runtime seam."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from inspect import Parameter, signature
from typing import Any, Dict, Iterator, List, Optional

from .brain_adapter import (
    BrainRuntimeEnvelope,
    as_kernel_brain_adapter,
    normalize_brain_plan,
)


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _context_value(context: Any, key: str, default: Any = None) -> Any:
    if context is None:
        return default
    if isinstance(context, Mapping):
        return context.get(key, default)
    return getattr(context, key, default)


def _coerce_string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    rows: List[str] = []
    seen: set[str] = set()
    for item in value:
        token = str(item or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _call_brain_method(brain: Any, method_name: str, **kwargs: Any) -> Any:
    method = getattr(brain, method_name)
    try:
        parameters = signature(method).parameters.values()
    except (TypeError, ValueError):
        return method(**kwargs)

    if any(parameter.kind == Parameter.VAR_KEYWORD for parameter in parameters):
        return method(**kwargs)

    allowed = {
        parameter.name
        for parameter in parameters
        if parameter.kind in {Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY}
    }
    return method(**{key: value for key, value in kwargs.items() if key in allowed})


class BrainBridge:
    """Build kernel-owned brain runtime state and dispatch attached brains."""

    def __init__(
        self,
        *,
        turn_kernel: Any = None,
        proposal_manager: Any = None,
        task_graph_service: Any = None,
        tool_manager: Any = None,
    ) -> None:
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.tool_manager = tool_manager

    def bind_runtime(
        self,
        *,
        turn_kernel: Any = None,
        proposal_manager: Any = None,
        task_graph_service: Any = None,
        tool_manager: Any = None,
    ) -> None:
        if turn_kernel is not None:
            self.turn_kernel = turn_kernel
        if proposal_manager is not None:
            self.proposal_manager = proposal_manager
        if task_graph_service is not None:
            self.task_graph_service = task_graph_service
        if tool_manager is not None:
            self.tool_manager = tool_manager

    def build_runtime_envelope(
        self,
        *,
        agent_id: str,
        adapter: Any,
        context: Any,
        definition: Any = None,
    ) -> BrainRuntimeEnvelope:
        adapter_id = _optional_text(getattr(adapter, "adapter", None)) or "unknown"
        session_id = _optional_text(_context_value(context, "session_id")) or ""
        turn_id = _optional_text(_context_value(context, "turn_id")) or ""

        selection_state: Dict[str, Any] = {}
        if self.proposal_manager is not None and session_id:
            describer = getattr(self.proposal_manager, "describe_selection_state", None)
            if callable(describer):
                try:
                    selection_state = _mapping_to_dict(
                        describer(session_id, turn_id=turn_id or None)
                    )
                except TypeError:
                    selection_state = _mapping_to_dict(describer(session_id))
                except Exception:
                    selection_state = {}

        proposal_selection = _mapping_to_dict(selection_state.get("proposal_selection"))
        if not proposal_selection:
            proposal_selection = _mapping_to_dict(
                _context_value(context, "proposal_selection", {})
            )

        execution_scope = _mapping_to_dict(selection_state.get("execution_scope"))
        if not execution_scope:
            execution_scope = _mapping_to_dict(
                _context_value(context, "execution_scope", {})
            )

        turn_state: Dict[str, Any] = {}
        turn_continuity: Dict[str, Any] = {}
        recent_observation_refs: List[str] = []
        if self.turn_kernel is not None and session_id:
            get_turn = getattr(self.turn_kernel, "get_turn", None)
            if callable(get_turn) and turn_id:
                try:
                    record = get_turn(session_id, turn_id)
                    if record is not None and hasattr(record, "to_dict"):
                        turn_state = _mapping_to_dict(record.to_dict())
                except Exception:
                    turn_state = {}

            build_turn_continuity = getattr(
                self.turn_kernel, "build_turn_continuity", None
            )
            if callable(build_turn_continuity):
                try:
                    turn_continuity = _mapping_to_dict(build_turn_continuity(session_id))
                except Exception:
                    turn_continuity = {}
            recent_observation_refs = _coerce_string_list(
                turn_continuity.get("recent_observation_refs")
            )
        turn_intent = _mapping_to_dict(_context_value(context, "turn_intent", {}))
        route_candidates = [
            dict(item)
            for item in list(_context_value(context, "route_candidates", []) or [])
            if isinstance(item, Mapping)
        ]
        response_interaction = _mapping_to_dict(
            _context_value(context, "response_interaction", {})
        )
        response_interaction_state = _mapping_to_dict(
            _context_value(context, "response_interaction_state", {})
        )
        continuation = _mapping_to_dict(_context_value(context, "continuation", {}))
        if not turn_intent and isinstance(turn_state.get("intent_frame"), Mapping):
            turn_intent = _mapping_to_dict(turn_state.get("intent_frame", {}).get("turn_intent"))
        if not route_candidates and isinstance(turn_state.get("intent_frame"), Mapping):
            route_candidates = [
                dict(item)
                for item in list(turn_state.get("intent_frame", {}).get("route_candidates", []) or [])
                if isinstance(item, Mapping)
            ]
        turn_outcome = (
            _mapping_to_dict(turn_state.get("intent_frame", {}).get("turn_outcome"))
            if isinstance(turn_state.get("intent_frame"), Mapping)
            else {}
        )
        task_graph = (
            _mapping_to_dict(turn_state.get("intent_frame", {}).get("task_graph"))
            if isinstance(turn_state.get("intent_frame"), Mapping)
            else {}
        )
        if not response_interaction:
            response_interaction = _mapping_to_dict(
                turn_outcome.get("response_interaction")
            )
        if not response_interaction and isinstance(
            turn_continuity.get("latest_response_interaction"), Mapping
        ):
            response_interaction = _mapping_to_dict(
                turn_continuity.get("latest_response_interaction")
            )
        if not response_interaction_state:
            response_interaction_state = _mapping_to_dict(
                response_interaction.get("state")
            )
        if not response_interaction_state and isinstance(
            turn_continuity.get("latest_response_interaction_state"), Mapping
        ):
            response_interaction_state = _mapping_to_dict(
                turn_continuity.get("latest_response_interaction_state")
            )

        metadata: Dict[str, Any] = {
            "selected_tool_ids": _coerce_string_list(
                _context_value(context, "selected_tool_ids", [])
            ),
            "selected_agent_ids": _coerce_string_list(
                _context_value(context, "selected_agent_ids", [])
            ),
            "action_class": _optional_text(_context_value(context, "action_class")),
            "capability_snapshot": _mapping_to_dict(
                _context_value(context, "capability_snapshot", {})
            ),
            "continuation": continuation,
            "agent_definition": (
                definition.to_dict()
                if definition is not None and hasattr(definition, "to_dict")
                else _mapping_to_dict(definition)
            ),
            "spawn_agent_surface": "administrative",
            "delegation_surface": (
                "task_graph"
                if _coerce_string_list(_context_value(context, "selected_agent_ids", []))
                else "direct_runtime"
            ),
        }

        return BrainRuntimeEnvelope(
            agent_id=str(agent_id),
            adapter_id=adapter_id,
            session_id=session_id,
            turn_id=turn_id,
            turn_state=turn_state,
            selection_state=selection_state,
            proposal_selection=proposal_selection,
            execution_scope=execution_scope,
            turn_intent=turn_intent,
            route_candidates=route_candidates,
            response_interaction=response_interaction,
            response_interaction_state=response_interaction_state,
            task_graph=task_graph,
            turn_continuity=turn_continuity,
            recent_observation_refs=recent_observation_refs,
            turn_kernel=self.turn_kernel,
            proposal_manager=self.proposal_manager,
            task_graph_service=self.task_graph_service,
            tool_manager=self.tool_manager,
            metadata=metadata,
        )

    @contextmanager
    def _dispatch_guard(self, adapter: Any) -> Iterator[None]:
        prior = bool(getattr(adapter, "_brain_bridge_dispatch_active", False))
        setattr(adapter, "_brain_bridge_dispatch_active", True)
        try:
            yield
        finally:
            setattr(adapter, "_brain_bridge_dispatch_active", prior)

    def respond(
        self,
        query: str,
        context: Any,
        *,
        agent_id: str,
        adapter: Any,
        definition: Any = None,
    ) -> Any:
        runtime = self.build_runtime_envelope(
            agent_id=agent_id,
            adapter=adapter,
            context=context,
            definition=definition,
        )
        brain = as_kernel_brain_adapter(adapter)

        with self._dispatch_guard(adapter):
            proposed_steps = normalize_brain_plan(
                _call_brain_method(
                    brain,
                    "propose_steps",
                    query=query,
                    context=context,
                    runtime=runtime,
                ),
                adapter_id=runtime.adapter_id,
            )
            decomposition_payload = _call_brain_method(
                brain,
                "decompose_work",
                query=query,
                context=context,
                runtime=runtime,
                proposed_steps=proposed_steps,
            )
            decomposition = normalize_brain_plan(
                decomposition_payload or proposed_steps,
                adapter_id=runtime.adapter_id,
                default_mode=proposed_steps.mode or "single_turn",
            )
            return _call_brain_method(
                brain,
                "explain_governed_results",
                query=query,
                context=context,
                runtime=runtime,
                proposed_steps=proposed_steps,
                decomposition=decomposition,
            )


__all__ = ["BrainBridge"]
