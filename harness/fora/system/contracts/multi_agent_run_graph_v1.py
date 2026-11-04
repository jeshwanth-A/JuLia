"""Multi Agent run graph contract v1.

The graph captures one owner agent, optional child/reviewer nodes, bounded child
task envelopes, terminal child results, parent synthesis, and graph-level action
truth.  It is intentionally data-only so runtime services can persist and replay
the graph without depending on a frontend graph implementation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import hashlib
import math
from typing import Any, Dict, List, Optional

from system.contracts.action_truth_v1 import normalize_action_truth_record
from system.contracts.runtime_axes_v1 import (
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope


SCHEMA_NAME = "multi_agent_run_graph_v1"
NODE_SCHEMA_NAME = "multi_agent_node_v1"
GUILD_PRESET_SCHEMA_NAME = "multi_agent_guild_preset_v1"
CHILD_TASK_ENVELOPE_SCHEMA_NAME = "multi_agent_child_task_envelope_v1"
CHILD_RESULT_SCHEMA_NAME = "multi_agent_child_result_v1"
PARENT_SYNTHESIS_SCHEMA_NAME = "multi_agent_parent_synthesis_v1"
RUNTIME_LIMITS_SCHEMA_NAME = "multi_agent_runtime_limits_v1"

MULTI_AGENT_RUN_STATUSES = {
    "pending",
    "active",
    "allocating",
    "waiting_for_children",
    "synthesizing",
    "verifying",
    "complete",
    "failed",
    "blocked",
    "cancelled",
    "budget_exhausted",
}

MULTI_AGENT_NODE_STATUSES = {
    "pending",
    "active",
    "complete",
    "failed",
    "blocked",
    "cancelled",
    "noop",
}

MULTI_AGENT_NODE_ROLES = {"owner", "child", "reviewer"}
CHILD_RESULT_STATUSES = {"complete", "failed", "blocked", "cancelled", "noop"}
CHILD_EXPECTED_OUTPUT_KINDS = {
    "artifact",
    "patch",
    "report",
    "verification",
    "tool_output",
    "analysis",
    "noop",
}
MODEL_SELECTION_SOURCES = {
    "selected_default",
    "owner_choice",
    "guild_preset",
    "fallback",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def _dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _list(value: Any) -> List[Any]:
    return list(value) if isinstance(value, (list, tuple, set)) else []


def _strings(value: Any) -> List[str]:
    rows: List[str] = []
    seen: set[str] = set()
    for item in _list(value):
        token = _text(item)
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _status(value: Any, allowed: set[str], default: str) -> str:
    token = _text(value).lower()
    return token if token in allowed else default


def _float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (OverflowError, TypeError, ValueError):
        return None


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (OverflowError, TypeError, ValueError):
        return None


def _int_or_default(value: Any, default: int) -> int:
    result = _int_or_none(value)
    return default if result is None else result


def _float_or_default(value: Any, default: float) -> float:
    result = _float_or_none(value)
    return default if result is None else result


@dataclass(frozen=True)
class MultiAgentRuntimeLimits:
    max_children_total: int = 3
    max_children_active: int = 2
    max_reviewer_children: int = 1
    max_spawn_depth: int = 1
    max_graph_iterations: int = 1
    max_wall_time_seconds: Optional[int] = None
    max_model_calls: Optional[int] = 8
    max_tool_calls: Optional[int] = None
    max_cost_usd: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_LIMITS_SCHEMA_NAME,
            "max_children_total": max(0, int(self.max_children_total)),
            "max_children_active": max(1, int(self.max_children_active)),
            "max_reviewer_children": max(0, int(self.max_reviewer_children)),
            "max_spawn_depth": 1,
            "max_graph_iterations": max(1, int(self.max_graph_iterations)),
            "max_wall_time_seconds": self.max_wall_time_seconds,
            "max_model_calls": self.max_model_calls,
            "max_tool_calls": self.max_tool_calls,
            "max_cost_usd": self.max_cost_usd,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "MultiAgentRuntimeLimits":
        source = _dict(value)
        return cls(
            max_children_total=max(0, _int_or_default(source.get("max_children_total"), 3)),
            max_children_active=max(1, _int_or_default(source.get("max_children_active"), 2)),
            max_reviewer_children=max(
                0, _int_or_default(source.get("max_reviewer_children"), 1)
            ),
            max_spawn_depth=1,
            max_graph_iterations=max(
                1, _int_or_default(source.get("max_graph_iterations"), 1)
            ),
            max_wall_time_seconds=_int_or_none(source.get("max_wall_time_seconds")),
            max_model_calls=_int_or_none(source.get("max_model_calls", 8)),
            max_tool_calls=_int_or_none(source.get("max_tool_calls")),
            max_cost_usd=_float_or_none(source.get("max_cost_usd")),
        )


@dataclass(frozen=True)
class MultiAgentBudget:
    model_calls_used: int = 0
    tool_calls_used: int = 0
    cost_used_usd: float = 0.0
    blocked_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_calls_used": max(0, int(self.model_calls_used)),
            "tool_calls_used": max(0, int(self.tool_calls_used)),
            "cost_used_usd": max(0.0, float(self.cost_used_usd)),
            "blocked_reason": self.blocked_reason,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "MultiAgentBudget":
        source = _dict(value)
        return cls(
            model_calls_used=max(0, _int_or_default(source.get("model_calls_used"), 0)),
            tool_calls_used=max(0, _int_or_default(source.get("tool_calls_used"), 0)),
            cost_used_usd=max(0.0, _float_or_default(source.get("cost_used_usd"), 0.0)),
            blocked_reason=_text(source.get("blocked_reason")) or None,
        )


@dataclass(frozen=True)
class ChildBudgetSlice:
    max_model_calls: int = 1
    max_tool_calls: Optional[int] = None
    max_cost_usd: Optional[float] = None
    max_wall_time_seconds: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_model_calls": max(1, int(self.max_model_calls)),
            "max_tool_calls": self.max_tool_calls,
            "max_cost_usd": self.max_cost_usd,
            "max_wall_time_seconds": self.max_wall_time_seconds,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "ChildBudgetSlice":
        source = _dict(value)
        return cls(
            max_model_calls=max(1, _int_or_default(source.get("max_model_calls"), 1)),
            max_tool_calls=_int_or_none(source.get("max_tool_calls")),
            max_cost_usd=_float_or_none(source.get("max_cost_usd")),
            max_wall_time_seconds=_int_or_none(source.get("max_wall_time_seconds")),
        )


@dataclass(frozen=True)
class GuildPreset:
    preset_id: str
    heading: str
    model_token: Optional[str] = None
    guidance: Optional[str] = None
    enabled: bool = True
    priority: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": GUILD_PRESET_SCHEMA_NAME,
            "preset_id": self.preset_id,
            "heading": self.heading,
            "model_token": self.model_token,
            "guidance": self.guidance,
            "enabled": bool(self.enabled),
            "priority": self.priority,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "GuildPreset":
        source = _dict(value)
        preset_id = _text(source.get("preset_id") or source.get("id"))
        heading = _text(source.get("heading") or source.get("name"))
        return cls(
            preset_id=preset_id or f"guild.{hashlib.sha256(heading.encode()).hexdigest()[:12]}",
            heading=heading or "Guild Hint",
            model_token=_text(source.get("model_token") or source.get("model")) or None,
            guidance=_text(source.get("guidance")) or None,
            enabled=bool(source.get("enabled", True)),
            priority=_int_or_none(source.get("priority")),
        )


@dataclass(frozen=True)
class ChildExpectedOutput:
    kind: str = "analysis"
    description: str = "Return inspectable analysis or an explicit terminal reason."
    required_refs: List[str] = field(default_factory=list)
    must_verify: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": _status(self.kind, CHILD_EXPECTED_OUTPUT_KINDS, "analysis"),
            "description": self.description,
            "required_refs": _strings(self.required_refs),
            "must_verify": bool(self.must_verify),
        }

    @classmethod
    def from_dict(cls, value: Any) -> "ChildExpectedOutput":
        source = _dict(value)
        return cls(
            kind=_status(source.get("kind"), CHILD_EXPECTED_OUTPUT_KINDS, "analysis"),
            description=_text(source.get("description"))
            or "Return inspectable analysis or an explicit terminal reason.",
            required_refs=_strings(source.get("required_refs")),
            must_verify=bool(source.get("must_verify", False)),
        )


@dataclass(frozen=True)
class ChildTaskEnvelope:
    child_task_id: str
    run_id: str
    project_id: str
    session_id: str
    objective: str
    bounded_task: str
    context_summary: str
    expected_output: ChildExpectedOutput = field(default_factory=ChildExpectedOutput)
    input_resources: List[Dict[str, Any]] = field(default_factory=list)
    acceptance_check: Optional[str] = None
    capability_selection: List[str] = field(default_factory=list)
    allowed_tool_ids: List[str] = field(default_factory=list)
    memory_scope: str = "conversation"
    access_scope: str = "project"
    control_policy: str = "forge_chooses"
    model_token: str = ""
    guild_preset_id: Optional[str] = None
    budget_slice: ChildBudgetSlice = field(default_factory=ChildBudgetSlice)
    idempotency_key: str = ""
    nonstop_run_id: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": CHILD_TASK_ENVELOPE_SCHEMA_NAME,
            "child_task_id": self.child_task_id,
            "run_id": self.run_id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "nonstop_run_id": self.nonstop_run_id,
            "objective": self.objective,
            "bounded_task": self.bounded_task,
            "context_summary": self.context_summary,
            "input_resources": [dict(item) for item in self.input_resources],
            "expected_output": self.expected_output.to_dict(),
            "acceptance_check": self.acceptance_check,
            "capability_selection": normalize_capability_selection(
                self.capability_selection
            ),
            "allowed_tool_ids": _strings(self.allowed_tool_ids),
            "memory_scope": normalize_memory_scope(self.memory_scope),
            "access_scope": normalize_access_scope(self.access_scope),
            "control_policy": normalize_control_policy(self.control_policy),
            "model_token": self.model_token,
            "guild_preset_id": self.guild_preset_id,
            "budget_slice": self.budget_slice.to_dict(),
            "idempotency_key": self.idempotency_key,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "ChildTaskEnvelope":
        source = _dict(value)
        return cls(
            child_task_id=_text(source.get("child_task_id")),
            run_id=_text(source.get("run_id")),
            project_id=_text(source.get("project_id")),
            session_id=_text(source.get("session_id")),
            nonstop_run_id=_text(source.get("nonstop_run_id")) or None,
            objective=_text(source.get("objective")),
            bounded_task=_text(source.get("bounded_task") or source.get("task")),
            context_summary=_text(source.get("context_summary")),
            input_resources=[
                dict(item) for item in _list(source.get("input_resources")) if isinstance(item, Mapping)
            ],
            expected_output=ChildExpectedOutput.from_dict(source.get("expected_output")),
            acceptance_check=_text(source.get("acceptance_check")) or None,
            capability_selection=normalize_capability_selection(
                source.get("capability_selection")
            ),
            allowed_tool_ids=_strings(source.get("allowed_tool_ids")),
            memory_scope=normalize_memory_scope(source.get("memory_scope")),
            access_scope=normalize_access_scope(source.get("access_scope")),
            control_policy=normalize_control_policy(source.get("control_policy")),
            model_token=_text(source.get("model_token")),
            guild_preset_id=_text(source.get("guild_preset_id")) or None,
            budget_slice=ChildBudgetSlice.from_dict(source.get("budget_slice")),
            idempotency_key=_text(source.get("idempotency_key")),
            created_at=_text(source.get("created_at")) or _utc_now(),
        )


@dataclass(frozen=True)
class ChildResult:
    child_task_id: str
    agent_id: str
    status: str
    summary: str
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    patches: List[Dict[str, Any]] = field(default_factory=list)
    reports: List[Dict[str, Any]] = field(default_factory=list)
    verification_results: List[Dict[str, Any]] = field(default_factory=list)
    tool_outputs: List[Dict[str, Any]] = field(default_factory=list)
    action_truth: Dict[str, Any] = field(default_factory=dict)
    blocked_reason: Optional[str] = None
    failed_reason: Optional[str] = None
    noop_reasoning: Optional[str] = None
    next_recommendation: Optional[str] = None
    completed_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": CHILD_RESULT_SCHEMA_NAME,
            "child_task_id": self.child_task_id,
            "agent_id": self.agent_id,
            "status": _status(self.status, CHILD_RESULT_STATUSES, "failed"),
            "summary": self.summary,
            "artifacts": [dict(item) for item in self.artifacts],
            "patches": [dict(item) for item in self.patches],
            "reports": [dict(item) for item in self.reports],
            "verification_results": [dict(item) for item in self.verification_results],
            "tool_outputs": [dict(item) for item in self.tool_outputs],
            "action_truth": normalize_action_truth_record(self.action_truth),
            "blocked_reason": self.blocked_reason,
            "failed_reason": self.failed_reason,
            "noop_reasoning": self.noop_reasoning,
            "next_recommendation": self.next_recommendation,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "ChildResult":
        source = _dict(value)
        return cls(
            child_task_id=_text(source.get("child_task_id")),
            agent_id=_text(source.get("agent_id")),
            status=_status(source.get("status"), CHILD_RESULT_STATUSES, "failed"),
            summary=_text(source.get("summary")),
            artifacts=[dict(item) for item in _list(source.get("artifacts")) if isinstance(item, Mapping)],
            patches=[dict(item) for item in _list(source.get("patches")) if isinstance(item, Mapping)],
            reports=[dict(item) for item in _list(source.get("reports")) if isinstance(item, Mapping)],
            verification_results=[
                dict(item)
                for item in _list(source.get("verification_results"))
                if isinstance(item, Mapping)
            ],
            tool_outputs=[dict(item) for item in _list(source.get("tool_outputs")) if isinstance(item, Mapping)],
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            blocked_reason=_text(source.get("blocked_reason")) or None,
            failed_reason=_text(source.get("failed_reason")) or None,
            noop_reasoning=_text(source.get("noop_reasoning")) or None,
            next_recommendation=_text(source.get("next_recommendation")) or None,
            completed_at=_text(source.get("completed_at")) or _utc_now(),
        )


@dataclass(frozen=True)
class ParentSynthesis:
    summary: str
    user_visible_result: str
    child_result_refs: List[str] = field(default_factory=list)
    accepted_outputs: List[str] = field(default_factory=list)
    rejected_outputs: List[str] = field(default_factory=list)
    unverified_claims: List[str] = field(default_factory=list)
    blocked_paths: List[str] = field(default_factory=list)
    failed_paths: List[str] = field(default_factory=list)
    next_recommendation: Optional[str] = None
    requires_user_choice: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": PARENT_SYNTHESIS_SCHEMA_NAME,
            "summary": self.summary,
            "child_result_refs": _strings(self.child_result_refs),
            "accepted_outputs": _strings(self.accepted_outputs),
            "rejected_outputs": _strings(self.rejected_outputs),
            "unverified_claims": _strings(self.unverified_claims),
            "blocked_paths": _strings(self.blocked_paths),
            "failed_paths": _strings(self.failed_paths),
            "user_visible_result": self.user_visible_result,
            "next_recommendation": self.next_recommendation,
            "requires_user_choice": bool(self.requires_user_choice),
        }

    @classmethod
    def from_dict(cls, value: Any) -> "ParentSynthesis":
        source = _dict(value)
        return cls(
            summary=_text(source.get("summary")),
            child_result_refs=_strings(source.get("child_result_refs")),
            accepted_outputs=_strings(source.get("accepted_outputs")),
            rejected_outputs=_strings(source.get("rejected_outputs")),
            unverified_claims=_strings(source.get("unverified_claims")),
            blocked_paths=_strings(source.get("blocked_paths")),
            failed_paths=_strings(source.get("failed_paths")),
            user_visible_result=_text(source.get("user_visible_result")),
            next_recommendation=_text(source.get("next_recommendation")) or None,
            requires_user_choice=bool(source.get("requires_user_choice", False)),
        )


@dataclass(frozen=True)
class MultiAgentNode:
    agent_id: str
    parent_run_id: str
    role: str
    heading: str
    task: str
    assignment_reason: str
    model_token: str
    model_selection_source: str
    status: str = "pending"
    parent_agent_id: Optional[str] = None
    guild_preset_id: Optional[str] = None
    input: Optional[ChildTaskEnvelope] = None
    output: Optional[ChildResult] = None
    budget_slice: ChildBudgetSlice = field(default_factory=ChildBudgetSlice)
    capability_selection: List[str] = field(default_factory=list)
    memory_scope: str = "conversation"
    access_scope: str = "project"
    control_policy: str = "forge_chooses"
    action_truth: Dict[str, Any] = field(default_factory=dict)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        source = _status(
            self.model_selection_source,
            MODEL_SELECTION_SOURCES,
            "selected_default",
        )
        return {
            "schema": NODE_SCHEMA_NAME,
            "agent_id": self.agent_id,
            "parent_run_id": self.parent_run_id,
            "parent_agent_id": self.parent_agent_id,
            "role": _status(self.role, MULTI_AGENT_NODE_ROLES, "child"),
            "heading": self.heading,
            "task": self.task,
            "assignment_reason": self.assignment_reason,
            "model_token": self.model_token,
            "model_selection_source": source,
            "guild_preset_id": self.guild_preset_id,
            "status": _status(self.status, MULTI_AGENT_NODE_STATUSES, "pending"),
            "input": self.input.to_dict() if self.input else None,
            "output": self.output.to_dict() if self.output else None,
            "budget_slice": self.budget_slice.to_dict(),
            "capability_selection": normalize_capability_selection(
                self.capability_selection
            ),
            "memory_scope": normalize_memory_scope(self.memory_scope),
            "access_scope": normalize_access_scope(self.access_scope),
            "control_policy": normalize_control_policy(self.control_policy),
            "action_truth": normalize_action_truth_record(self.action_truth),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "MultiAgentNode":
        source = _dict(value)
        raw_input = source.get("input")
        raw_output = source.get("output")
        return cls(
            agent_id=_text(source.get("agent_id")),
            parent_run_id=_text(source.get("parent_run_id")),
            parent_agent_id=_text(source.get("parent_agent_id")) or None,
            role=_status(source.get("role"), MULTI_AGENT_NODE_ROLES, "child"),
            heading=_text(source.get("heading")),
            task=_text(source.get("task")),
            assignment_reason=_text(source.get("assignment_reason")),
            model_token=_text(source.get("model_token")),
            model_selection_source=_status(
                source.get("model_selection_source"),
                MODEL_SELECTION_SOURCES,
                "selected_default",
            ),
            guild_preset_id=_text(source.get("guild_preset_id")) or None,
            status=_status(source.get("status"), MULTI_AGENT_NODE_STATUSES, "pending"),
            input=ChildTaskEnvelope.from_dict(raw_input) if isinstance(raw_input, Mapping) else None,
            output=ChildResult.from_dict(raw_output) if isinstance(raw_output, Mapping) else None,
            budget_slice=ChildBudgetSlice.from_dict(source.get("budget_slice")),
            capability_selection=normalize_capability_selection(
                source.get("capability_selection")
            ),
            memory_scope=normalize_memory_scope(source.get("memory_scope")),
            access_scope=normalize_access_scope(source.get("access_scope")),
            control_policy=normalize_control_policy(source.get("control_policy")),
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            started_at=_text(source.get("started_at")) or None,
            finished_at=_text(source.get("finished_at")) or None,
        )


@dataclass(frozen=True)
class MultiAgentRunGraph:
    run_id: str
    project_id: str
    session_id: str
    owner_agent: MultiAgentNode
    user_id: str = ""
    turn_id: Optional[str] = None
    nonstop_run_id: Optional[str] = None
    taskation_mode: str = "multi_agent"
    status: str = "pending"
    children: List[MultiAgentNode] = field(default_factory=list)
    guild_presets: List[GuildPreset] = field(default_factory=list)
    runtime_limits: MultiAgentRuntimeLimits = field(default_factory=MultiAgentRuntimeLimits)
    budget: MultiAgentBudget = field(default_factory=MultiAgentBudget)
    capability_selection: List[str] = field(default_factory=list)
    continuation_mode: str = "reply_once"
    control_policy: str = "forge_chooses"
    memory_scope: str = "conversation"
    access_scope: str = "project"
    synthesis: Optional[ParentSynthesis] = None
    verification: Optional[Dict[str, Any]] = None
    action_truth: Dict[str, Any] = field(default_factory=dict)
    response_resources: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "run_id": self.run_id,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "nonstop_run_id": self.nonstop_run_id,
            "taskation_mode": "multi_agent",
            "status": _status(self.status, MULTI_AGENT_RUN_STATUSES, "pending"),
            "owner_agent": self.owner_agent.to_dict(),
            "children": [child.to_dict() for child in self.children],
            "guild_presets": [preset.to_dict() for preset in self.guild_presets],
            "runtime_limits": self.runtime_limits.to_dict(),
            "budget": self.budget.to_dict(),
            "capability_selection": normalize_capability_selection(
                self.capability_selection
            ),
            "continuation_mode": normalize_continuation_mode(self.continuation_mode),
            "control_policy": normalize_control_policy(self.control_policy),
            "memory_scope": normalize_memory_scope(self.memory_scope),
            "access_scope": normalize_access_scope(self.access_scope),
            "synthesis": self.synthesis.to_dict() if self.synthesis else None,
            "verification": dict(self.verification or {}),
            "action_truth": normalize_action_truth_record(self.action_truth),
            "response_resources": [dict(item) for item in self.response_resources],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "MultiAgentRunGraph":
        source = _dict(value)
        owner = source.get("owner_agent")
        raw_synthesis = source.get("synthesis")
        guild_presets: List[GuildPreset] = []
        seen_preset_ids: set[str] = set()
        for item in _list(source.get("guild_presets")):
            if not isinstance(item, Mapping):
                continue
            preset = GuildPreset.from_dict(item)
            if preset.preset_id not in seen_preset_ids:
                seen_preset_ids.add(preset.preset_id)
                guild_presets.append(preset)
        return cls(
            run_id=_text(source.get("run_id")),
            user_id=_text(source.get("user_id")),
            project_id=_text(source.get("project_id")),
            session_id=_text(source.get("session_id")),
            turn_id=_text(source.get("turn_id")) or None,
            nonstop_run_id=_text(source.get("nonstop_run_id")) or None,
            status=_status(source.get("status"), MULTI_AGENT_RUN_STATUSES, "pending"),
            owner_agent=replace(
                MultiAgentNode.from_dict(owner if isinstance(owner, Mapping) else {}),
                role="owner",
            ),
            children=[
                MultiAgentNode.from_dict(item)
                for item in _list(source.get("children"))
                if isinstance(item, Mapping)
            ],
            guild_presets=guild_presets,
            runtime_limits=MultiAgentRuntimeLimits.from_dict(
                source.get("runtime_limits")
            ),
            budget=MultiAgentBudget.from_dict(source.get("budget")),
            capability_selection=normalize_capability_selection(
                source.get("capability_selection")
            ),
            continuation_mode=normalize_continuation_mode(
                source.get("continuation_mode")
            ),
            control_policy=normalize_control_policy(source.get("control_policy")),
            memory_scope=normalize_memory_scope(source.get("memory_scope")),
            access_scope=normalize_access_scope(source.get("access_scope")),
            synthesis=(
                ParentSynthesis.from_dict(raw_synthesis)
                if isinstance(raw_synthesis, Mapping)
                else None
            ),
            verification=_dict(source.get("verification")),
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            response_resources=[
                dict(item)
                for item in _list(source.get("response_resources"))
                if isinstance(item, Mapping)
            ],
            created_at=_text(source.get("created_at")) or _utc_now(),
            updated_at=_text(source.get("updated_at")) or _utc_now(),
        )


def normalize_multi_agent_run_graph(value: Any) -> Dict[str, Any]:
    return MultiAgentRunGraph.from_dict(value).to_dict()


__all__ = [
    "CHILD_RESULT_STATUSES",
    "MULTI_AGENT_NODE_ROLES",
    "MULTI_AGENT_NODE_STATUSES",
    "MULTI_AGENT_RUN_STATUSES",
    "SCHEMA_NAME",
    "ChildBudgetSlice",
    "ChildExpectedOutput",
    "ChildResult",
    "ChildTaskEnvelope",
    "GuildPreset",
    "MultiAgentBudget",
    "MultiAgentNode",
    "MultiAgentRunGraph",
    "MultiAgentRuntimeLimits",
    "ParentSynthesis",
    "normalize_multi_agent_run_graph",
]
