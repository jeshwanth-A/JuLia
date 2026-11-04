"""Nonstop run-state contract v1.

Nonstop is a governed self-recursive continuation mode. This module defines
the serializable state records used by the backend service, response controls,
and checkpoints. Execution still happens through the normal Forge turn path.

Schema: ``nonstop_run_state_v1``
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional
from uuid import uuid4

from system.contracts.action_truth_v1 import normalize_action_truth_record
from system.contracts.runtime_axes_v1 import (
    DEFAULT_AGENT_STRUCTURE,
    DEFAULT_CAPABILITY_SELECTION,
    DEFAULT_CONTROL_POLICY,
    normalize_agent_structure_mode,
    normalize_capability_selection,
    normalize_control_policy,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope


SCHEMA_NAME = "nonstop_run_state_v1"

NONSTOP_STATUSES = {
    "active",
    "paused",
    "blocked",
    "recovering",
    "stopped",
    "completed",
    "failed",
    "budget_exhausted",
}

DEFAULT_NONSTOP_STATUS = "active"

NONSTOP_STOP_REASONS = {
    "user_paused",
    "user_stopped",
    "objective_completed",
    "checkpoint_reached",
    "budget_exhausted",
    "approval_required",
    "confirmation_required",
    "capability_unavailable",
    "store_unavailable",
    "project_or_session_unavailable",
    "memory_unavailable",
    "provider_unavailable",
    "tool_failed",
    "protocol_failed",
    "verification_failed",
    "scope_violation",
    "no_useful_next_step",
    "repeated_failure",
    "persistence_failed",
    "policy_blocked",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _string_list(value: Any) -> List[str]:
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _int_or_default(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _float_or_default(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _optional_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _optional_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def normalize_nonstop_status(value: Any) -> str:
    """Normalize a nonstop status string."""
    token = str(value or "").strip().lower()
    return token if token in NONSTOP_STATUSES else DEFAULT_NONSTOP_STATUS


def normalize_nonstop_stop_reason(value: Any) -> str | None:
    token = str(value or "").strip().lower()
    return token if token in NONSTOP_STOP_REASONS else None


@dataclass(frozen=True)
class NonstopBudget:
    """Budget constraints and usage counters for a nonstop run."""

    max_iterations: Optional[int] = 3
    max_tokens: Optional[int] = None
    max_cost_usd: Optional[float] = None
    max_wall_clock_seconds: Optional[int] = None
    max_consecutive_failures: int = 2
    max_no_progress_iterations: int = 2
    iterations_used: int = 0
    tokens_used: int = 0
    cost_used_usd: float = 0.0
    wall_clock_seconds_used: int = 0
    consecutive_failures: int = 0
    no_progress_iterations: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_iterations": self.max_iterations,
            "max_tokens": self.max_tokens,
            "max_cost_usd": self.max_cost_usd,
            "max_wall_clock_seconds": self.max_wall_clock_seconds,
            "max_consecutive_failures": self.max_consecutive_failures,
            "max_no_progress_iterations": self.max_no_progress_iterations,
            "iterations_used": self.iterations_used,
            "tokens_used": self.tokens_used,
            "cost_used_usd": self.cost_used_usd,
            "wall_clock_seconds_used": self.wall_clock_seconds_used,
            "consecutive_failures": self.consecutive_failures,
            "no_progress_iterations": self.no_progress_iterations,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "NonstopBudget":
        source = dict(payload or {})
        return cls(
            max_iterations=(
                _optional_int(source["max_iterations"])
                if "max_iterations" in source
                else 3
            ),
            max_tokens=_optional_int(source.get("max_tokens")),
            max_cost_usd=_optional_float(source.get("max_cost_usd")),
            max_wall_clock_seconds=_optional_int(
                source.get("max_wall_clock_seconds")
            ),
            max_consecutive_failures=max(
                1, _int_or_default(source.get("max_consecutive_failures"), 2)
            ),
            max_no_progress_iterations=max(
                1, _int_or_default(source.get("max_no_progress_iterations"), 2)
            ),
            iterations_used=max(0, _int_or_default(source.get("iterations_used"), 0)),
            tokens_used=max(0, _int_or_default(source.get("tokens_used"), 0)),
            cost_used_usd=max(
                0.0, _float_or_default(source.get("cost_used_usd"), 0.0)
            ),
            wall_clock_seconds_used=max(
                0,
                _int_or_default(source.get("wall_clock_seconds_used"), 0),
            ),
            consecutive_failures=max(
                0, _int_or_default(source.get("consecutive_failures"), 0)
            ),
            no_progress_iterations=max(
                0, _int_or_default(source.get("no_progress_iterations"), 0)
            ),
        )

    def is_exhausted(self) -> bool:
        if self.max_iterations is not None and self.iterations_used >= self.max_iterations:
            return True
        if self.max_tokens is not None and self.tokens_used >= self.max_tokens:
            return True
        if self.max_cost_usd is not None and self.cost_used_usd >= self.max_cost_usd:
            return True
        if (
            self.max_wall_clock_seconds is not None
            and self.wall_clock_seconds_used >= self.max_wall_clock_seconds
        ):
            return True
        if self.consecutive_failures >= self.max_consecutive_failures:
            return True
        if self.no_progress_iterations >= self.max_no_progress_iterations:
            return True
        return False


@dataclass(frozen=True)
class NonstopNextIntent:
    """The proposed next governed step. This is a plan, not proof."""

    intent_id: str
    kind: str = "inspect"
    summary: str = ""
    rationale: str = ""
    requires_approval: bool = False
    required_capabilities: List[str] = field(default_factory=list)
    expected_resources: List[Dict[str, Any]] = field(default_factory=list)
    expected_verification: Optional[str] = None
    created_at: str = ""

    def __post_init__(self) -> None:
        if not self.created_at:
            object.__setattr__(self, "created_at", _utc_now())
        allowed = {
            "inspect",
            "mutate",
            "verify",
            "ask",
            "wait",
            "delegate",
            "recover",
            "stop",
        }
        if self.kind not in allowed:
            object.__setattr__(self, "kind", "inspect")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent_id": self.intent_id,
            "kind": self.kind,
            "summary": self.summary,
            "rationale": self.rationale,
            "requires_approval": self.requires_approval,
            "required_capabilities": list(self.required_capabilities),
            "expected_resources": deepcopy(self.expected_resources),
            "expected_verification": self.expected_verification,
            "created_at": self.created_at or _utc_now(),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "NonstopNextIntent | None":
        source = dict(payload or {})
        intent_id = _optional_text(source.get("intent_id"))
        if not intent_id:
            return None
        return cls(
            intent_id=intent_id,
            kind=_optional_text(source.get("kind")) or "inspect",
            summary=str(source.get("summary") or ""),
            rationale=str(source.get("rationale") or ""),
            requires_approval=bool(source.get("requires_approval")),
            required_capabilities=_string_list(source.get("required_capabilities")),
            expected_resources=[
                dict(item)
                for item in list(source.get("expected_resources") or [])
                if isinstance(item, Mapping)
            ],
            expected_verification=_optional_text(
                source.get("expected_verification")
            )
            or None,
            created_at=_optional_text(source.get("created_at")) or _utc_now(),
        )


@dataclass(frozen=True)
class NonstopFailureState:
    """Safe-to-show failure details and bounded retry state."""

    failure_id: str
    kind: str = "unknown"
    message: str = ""
    recoverable: bool = True
    retry_count: int = 0
    last_retry_at: Optional[str] = None
    recovery_intent: Optional[NonstopNextIntent] = None

    def __post_init__(self) -> None:
        allowed = {
            "provider",
            "tool",
            "protocol",
            "permission",
            "scope",
            "memory",
            "persistence",
            "verification",
            "unknown",
        }
        if self.kind not in allowed:
            object.__setattr__(self, "kind", "unknown")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "failure_id": self.failure_id,
            "kind": self.kind,
            "message": self.message,
            "recoverable": self.recoverable,
            "retry_count": self.retry_count,
            "last_retry_at": self.last_retry_at,
            "recovery_intent": (
                self.recovery_intent.to_dict() if self.recovery_intent else None
            ),
        }

    @classmethod
    def from_dict(
        cls, payload: Mapping[str, Any] | None
    ) -> "NonstopFailureState | None":
        source = dict(payload or {})
        failure_id = _optional_text(source.get("failure_id"))
        if not failure_id:
            return None
        return cls(
            failure_id=failure_id,
            kind=_optional_text(source.get("kind")) or "unknown",
            message=str(source.get("message") or ""),
            recoverable=bool(source.get("recoverable", True)),
            retry_count=max(0, _int_or_default(source.get("retry_count"), 0)),
            last_retry_at=_optional_text(source.get("last_retry_at")) or None,
            recovery_intent=NonstopNextIntent.from_dict(
                _mapping_to_dict(source.get("recovery_intent"))
            ),
        )


@dataclass(frozen=True)
class NonstopCheckpoint:
    """A persisted checkpoint for one terminal nonstop iteration/control action."""

    checkpoint_id: str
    run_id: str = ""
    iteration: int = 0
    timestamp: str = ""
    summary: str = ""
    action_truth: Optional[Dict[str, Any]] = None
    resources_created: List[Dict[str, Any]] = field(default_factory=list)
    resources_changed: List[Dict[str, Any]] = field(default_factory=list)
    verification: List[Dict[str, Any]] = field(default_factory=list)
    next_intent: Optional[Dict[str, Any]] = None
    stop_reason: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.timestamp:
            object.__setattr__(self, "timestamp", _utc_now())
        object.__setattr__(
            self,
            "stop_reason",
            normalize_nonstop_stop_reason(self.stop_reason),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "checkpoint_id": self.checkpoint_id,
            "run_id": self.run_id,
            "iteration": self.iteration,
            "timestamp": self.timestamp or _utc_now(),
            "summary": self.summary,
            "action_truth": deepcopy(self.action_truth),
            "resources_created": deepcopy(self.resources_created),
            "resources_changed": deepcopy(self.resources_changed),
            "verification": deepcopy(self.verification),
            "next_intent": deepcopy(self.next_intent),
            "stop_reason": self.stop_reason,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "NonstopCheckpoint":
        source = dict(payload or {})
        return cls(
            checkpoint_id=_optional_text(source.get("checkpoint_id"))
            or f"cp.{source.get('iteration', 0)}.{uuid4().hex[:12]}",
            run_id=_optional_text(source.get("run_id")),
            iteration=_int_or_default(source.get("iteration"), 0),
            timestamp=_optional_text(source.get("timestamp")) or _utc_now(),
            summary=str(source.get("summary") or ""),
            action_truth=normalize_action_truth_record(source.get("action_truth"))
            or None,
            resources_created=[
                dict(item)
                for item in list(source.get("resources_created") or [])
                if isinstance(item, Mapping)
            ],
            resources_changed=[
                dict(item)
                for item in list(source.get("resources_changed") or [])
                if isinstance(item, Mapping)
            ],
            verification=[
                dict(item)
                for item in list(source.get("verification") or [])
                if isinstance(item, Mapping)
            ],
            next_intent=_mapping_to_dict(source.get("next_intent")) or None,
            stop_reason=_optional_text(source.get("stop_reason")) or None,
        )


@dataclass(frozen=True)
class NonstopRunState:
    """Full run state for one governed nonstop loop."""

    run_id: str
    project_id: str
    session_id: str
    user_id: str
    status: str = DEFAULT_NONSTOP_STATUS
    objective: str = ""
    current_state: Dict[str, Any] = field(default_factory=dict)
    iteration: int = 0
    budget: NonstopBudget = field(default_factory=NonstopBudget)
    paused: bool = False
    pause_requested: bool = False
    stopped: bool = False
    stop_reason: Optional[str] = None
    last_action_truth: Optional[Dict[str, Any]] = None
    next_intent: Optional[NonstopNextIntent] = None
    continuation_state: Dict[str, Any] = field(default_factory=dict)
    selected_model_token: str = ""
    agent_structure: str = DEFAULT_AGENT_STRUCTURE
    capability_selection: List[str] = field(
        default_factory=lambda: list(DEFAULT_CAPABILITY_SELECTION)
    )
    continuation_mode: str = "nonstop"
    control_policy: str = DEFAULT_CONTROL_POLICY
    memory_scope: str = "current_session"
    access_scope: str = "project"
    checkpoints: List[NonstopCheckpoint] = field(default_factory=list)
    failure_state: Optional[NonstopFailureState] = None
    created_by_turn_id: Optional[str] = None
    active_turn_id: Optional[str] = None
    started_at: str = ""
    updated_at: str = ""
    paused_at: Optional[str] = None
    stopped_at: Optional[str] = None
    completed_at: Optional[str] = None

    def __post_init__(self) -> None:
        now = _utc_now()
        if not self.started_at:
            object.__setattr__(self, "started_at", now)
        if not self.updated_at:
            object.__setattr__(self, "updated_at", now)
        object.__setattr__(self, "status", normalize_nonstop_status(self.status))
        object.__setattr__(
            self,
            "stop_reason",
            normalize_nonstop_stop_reason(self.stop_reason),
        )
        object.__setattr__(
            self,
            "agent_structure",
            normalize_agent_structure_mode(self.agent_structure),
        )
        object.__setattr__(
            self,
            "capability_selection",
            normalize_capability_selection(self.capability_selection),
        )
        object.__setattr__(
            self,
            "control_policy",
            normalize_control_policy(self.control_policy),
        )
        object.__setattr__(
            self,
            "memory_scope",
            normalize_memory_scope(self.memory_scope),
        )
        object.__setattr__(
            self,
            "access_scope",
            normalize_access_scope(self.access_scope),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "run_id": self.run_id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "status": self.status,
            "objective": self.objective,
            "current_state": deepcopy(self.current_state),
            "iteration": self.iteration,
            "budget": self.budget.to_dict(),
            "paused": self.paused,
            "pause_requested": self.pause_requested,
            "stopped": self.stopped,
            "stop_reason": self.stop_reason,
            "last_action_truth": deepcopy(self.last_action_truth),
            "next_intent": self.next_intent.to_dict() if self.next_intent else None,
            "continuation_state": deepcopy(self.continuation_state),
            "selected_model_token": self.selected_model_token,
            "agent_structure": self.agent_structure,
            "capability_selection": list(self.capability_selection),
            "continuation_mode": "nonstop",
            "control_policy": self.control_policy,
            "memory_scope": self.memory_scope,
            "access_scope": self.access_scope,
            "checkpoints": [cp.to_dict() for cp in self.checkpoints],
            "failure_state": (
                self.failure_state.to_dict() if self.failure_state else None
            ),
            "created_by_turn_id": self.created_by_turn_id,
            "active_turn_id": self.active_turn_id,
            "started_at": self.started_at or _utc_now(),
            "updated_at": self.updated_at or _utc_now(),
            "paused_at": self.paused_at,
            "stopped_at": self.stopped_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any] | None) -> "NonstopRunState":
        source = dict(payload or {})
        next_intent = NonstopNextIntent.from_dict(
            _mapping_to_dict(source.get("next_intent"))
        )
        failure_state = NonstopFailureState.from_dict(
            _mapping_to_dict(source.get("failure_state"))
        )
        return cls(
            run_id=_optional_text(source.get("run_id")),
            project_id=_optional_text(source.get("project_id")),
            session_id=_optional_text(source.get("session_id")),
            user_id=_optional_text(source.get("user_id")),
            status=_optional_text(source.get("status")) or DEFAULT_NONSTOP_STATUS,
            objective=str(source.get("objective") or ""),
            current_state=_mapping_to_dict(source.get("current_state")),
            iteration=max(0, _int_or_default(source.get("iteration"), 0)),
            budget=NonstopBudget.from_dict(_mapping_to_dict(source.get("budget"))),
            paused=bool(source.get("paused", False)),
            pause_requested=bool(source.get("pause_requested", False)),
            stopped=bool(source.get("stopped", False)),
            stop_reason=_optional_text(source.get("stop_reason")) or None,
            last_action_truth=normalize_action_truth_record(
                source.get("last_action_truth")
            )
            or None,
            next_intent=next_intent,
            continuation_state=_mapping_to_dict(source.get("continuation_state")),
            selected_model_token=_optional_text(source.get("selected_model_token")),
            agent_structure=_optional_text(source.get("agent_structure"))
            or DEFAULT_AGENT_STRUCTURE,
            capability_selection=normalize_capability_selection(
                source.get("capability_selection")
            ),
            continuation_mode="nonstop",
            control_policy=_optional_text(source.get("control_policy"))
            or DEFAULT_CONTROL_POLICY,
            memory_scope=_optional_text(source.get("memory_scope"))
            or "current_session",
            access_scope=_optional_text(source.get("access_scope")) or "project",
            checkpoints=[
                NonstopCheckpoint.from_dict(item)
                for item in list(source.get("checkpoints") or [])
                if isinstance(item, Mapping)
            ],
            failure_state=failure_state,
            created_by_turn_id=_optional_text(source.get("created_by_turn_id"))
            or None,
            active_turn_id=_optional_text(source.get("active_turn_id")) or None,
            started_at=_optional_text(source.get("started_at")) or _utc_now(),
            updated_at=_optional_text(source.get("updated_at")) or _utc_now(),
            paused_at=_optional_text(source.get("paused_at")) or None,
            stopped_at=_optional_text(source.get("stopped_at")) or None,
            completed_at=_optional_text(source.get("completed_at")) or None,
        )


__all__ = [
    "DEFAULT_NONSTOP_STATUS",
    "NONSTOP_STATUSES",
    "NONSTOP_STOP_REASONS",
    "NonstopBudget",
    "NonstopCheckpoint",
    "NonstopFailureState",
    "NonstopNextIntent",
    "NonstopRunState",
    "SCHEMA_NAME",
    "normalize_nonstop_status",
    "normalize_nonstop_stop_reason",
]
