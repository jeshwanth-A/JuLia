"""Kernel-facing brain adapter contract and legacy compatibility wrappers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


@dataclass(frozen=True)
class BrainPlanStep:
    """Single brain-proposed step within a kernel-governed turn."""

    step_id: str
    kind: str = "analysis"
    description: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": str(self.step_id),
            "kind": str(self.kind),
            "description": str(self.description),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class BrainPlan:
    """Thin plan/decomposition payload returned by a brain adapter."""

    adapter_id: str
    mode: str = "single_turn"
    steps: List[BrainPlanStep] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "adapter_id": str(self.adapter_id),
            "mode": str(self.mode),
            "steps": [item.to_dict() for item in self.steps],
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class BrainRuntimeEnvelope:
    """Kernel-owned turn envelope shared with every attached brain."""

    agent_id: str
    adapter_id: str
    session_id: str = ""
    turn_id: str = ""
    turn_state: Dict[str, Any] = field(default_factory=dict)
    selection_state: Dict[str, Any] = field(default_factory=dict)
    proposal_selection: Dict[str, Any] = field(default_factory=dict)
    execution_scope: Dict[str, Any] = field(default_factory=dict)
    turn_intent: Dict[str, Any] = field(default_factory=dict)
    route_candidates: List[Dict[str, Any]] = field(default_factory=list)
    response_interaction: Dict[str, Any] = field(default_factory=dict)
    response_interaction_state: Dict[str, Any] = field(default_factory=dict)
    task_graph: Dict[str, Any] = field(default_factory=dict)
    turn_continuity: Dict[str, Any] = field(default_factory=dict)
    recent_observation_refs: List[str] = field(default_factory=list)
    turn_kernel: Any = None
    proposal_manager: Any = None
    task_graph_service: Any = None
    tool_manager: Any = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": str(self.agent_id),
            "adapter_id": str(self.adapter_id),
            "session_id": str(self.session_id),
            "turn_id": str(self.turn_id),
            "turn_state": dict(self.turn_state),
            "selection_state": dict(self.selection_state),
            "proposal_selection": dict(self.proposal_selection),
            "execution_scope": dict(self.execution_scope),
            "turn_intent": dict(self.turn_intent),
            "route_candidates": [dict(item) for item in self.route_candidates],
            "response_interaction": dict(self.response_interaction),
            "response_interaction_state": dict(self.response_interaction_state),
            "task_graph": dict(self.task_graph),
            "turn_continuity": dict(self.turn_continuity),
            "recent_observation_refs": list(self.recent_observation_refs),
            "metadata": dict(self.metadata),
            "services": {
                "turn_kernel": self.turn_kernel is not None,
                "proposal_manager": self.proposal_manager is not None,
                "task_graph_service": self.task_graph_service is not None,
                "tool_manager": self.tool_manager is not None,
            },
        }


@runtime_checkable
class KernelBrainAdapter(Protocol):
    """Thin contract for brains that plug into JuLia's kernel boundary."""

    def propose_steps(
        self,
        query: str,
        context: Any,
        runtime: BrainRuntimeEnvelope,
    ) -> BrainPlan | Dict[str, Any] | None: ...

    def decompose_work(
        self,
        query: str,
        context: Any,
        runtime: BrainRuntimeEnvelope,
        proposed_steps: BrainPlan | Dict[str, Any] | None = None,
    ) -> BrainPlan | Dict[str, Any] | None: ...

    def explain_governed_results(
        self,
        query: str,
        context: Any,
        runtime: BrainRuntimeEnvelope,
        proposed_steps: BrainPlan | Dict[str, Any] | None = None,
        decomposition: BrainPlan | Dict[str, Any] | None = None,
    ) -> Any: ...


def is_kernel_brain_adapter(candidate: object) -> bool:
    """Return whether a runtime object exposes the thin brain contract."""

    required = (
        "propose_steps",
        "decompose_work",
        "explain_governed_results",
    )
    return all(callable(getattr(candidate, name, None)) for name in required)


def normalize_brain_plan(
    value: BrainPlan | Mapping[str, Any] | None,
    *,
    adapter_id: str,
    default_mode: str = "single_turn",
) -> BrainPlan:
    """Normalize arbitrary plan-like values into the shared BrainPlan shape."""

    if isinstance(value, BrainPlan):
        return value
    payload = _mapping_to_dict(value)
    raw_steps = payload.get("steps")
    steps: List[BrainPlanStep] = []
    if isinstance(raw_steps, list):
        for index, item in enumerate(raw_steps, start=1):
            row = _mapping_to_dict(item)
            steps.append(
                BrainPlanStep(
                    step_id=(
                        _optional_text(row.get("step_id"))
                        or f"{adapter_id}.step.{index}"
                    ),
                    kind=_optional_text(row.get("kind")) or "analysis",
                    description=str(row.get("description") or ""),
                    metadata=_mapping_to_dict(row.get("metadata")),
                )
            )
    return BrainPlan(
        adapter_id=_optional_text(payload.get("adapter_id")) or adapter_id,
        mode=_optional_text(payload.get("mode")) or default_mode,
        steps=steps,
        metadata=_mapping_to_dict(payload.get("metadata")),
    )


class LegacyBrainAdapter:
    """Compatibility wrapper for adapters that still expose only respond()."""

    def __init__(self, delegate: Any) -> None:
        self.delegate = delegate
        self.adapter_id = (
            _optional_text(getattr(delegate, "adapter", None)) or "unknown"
        )

    def propose_steps(
        self,
        query: str,
        context: Any,
        runtime: BrainRuntimeEnvelope,
    ) -> BrainPlan:
        return BrainPlan(
            adapter_id=self.adapter_id,
            mode="legacy_adapter",
            steps=[
                BrainPlanStep(
                    step_id=f"{self.adapter_id}.legacy.respond",
                    kind="respond",
                    description=(
                        "Legacy adapter owns its internal reasoning loop while "
                        "JuLia retains runtime authority."
                    ),
                    metadata={
                        "legacy": True,
                        "native": bool(
                            getattr(self.delegate, "is_native", lambda: True)()
                        ),
                        "session_id": runtime.session_id,
                        "turn_id": runtime.turn_id,
                    },
                )
            ],
            metadata={
                "legacy": True,
                "selection_state": dict(runtime.selection_state),
            },
        )

    def decompose_work(
        self,
        query: str,
        context: Any,
        runtime: BrainRuntimeEnvelope,
        proposed_steps: BrainPlan | Dict[str, Any] | None = None,
    ) -> BrainPlan:
        return normalize_brain_plan(
            proposed_steps,
            adapter_id=self.adapter_id,
            default_mode="legacy_adapter",
        )

    def explain_governed_results(
        self,
        query: str,
        context: Any,
        runtime: BrainRuntimeEnvelope,
        proposed_steps: BrainPlan | Dict[str, Any] | None = None,
        decomposition: BrainPlan | Dict[str, Any] | None = None,
    ) -> Any:
        responder = getattr(self.delegate, "respond", None)
        if not callable(responder):
            raise RuntimeError(
                f"Legacy adapter '{self.adapter_id}' does not expose respond()."
            )
        return responder(query, context)


def as_kernel_brain_adapter(candidate: Any) -> KernelBrainAdapter:
    """Return a kernel-brain-compatible wrapper for the supplied adapter."""

    if is_kernel_brain_adapter(candidate):
        return candidate
    return LegacyBrainAdapter(candidate)


__all__ = [
    "BrainPlan",
    "BrainPlanStep",
    "BrainRuntimeEnvelope",
    "KernelBrainAdapter",
    "LegacyBrainAdapter",
    "as_kernel_brain_adapter",
    "is_kernel_brain_adapter",
    "normalize_brain_plan",
]
