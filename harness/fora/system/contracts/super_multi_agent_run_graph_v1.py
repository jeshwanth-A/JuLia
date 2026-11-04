"""Super Multi Agent run graph contract v1.

The graph captures recursive owner lanes plus command-governance state:
authority scopes, command identity, leases, conflicts, overrides, synthesis,
verification, response resources, and action truth.  It is intentionally
data-only so backend services can persist and recover a Super graph without a
frontend graph implementation.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional

from system.contracts.action_truth_v1 import normalize_action_truth_record
from system.contracts.runtime_axes_v1 import (
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope


SCHEMA_NAME = "super_multi_agent_run_graph_v1"
OWNER_NODE_SCHEMA_NAME = "super_multi_agent_owner_node_v1"
WORKER_NODE_SCHEMA_NAME = "super_multi_agent_worker_node_v1"
AUTHORITY_SCOPE_SCHEMA_NAME = "super_multi_agent_authority_scope_v1"
COMMAND_SCHEMA_NAME = "super_multi_agent_command_v1"
COMMAND_LEASE_SCHEMA_NAME = "super_multi_agent_command_lease_v1"
COMMAND_CONFLICT_SCHEMA_NAME = "super_multi_agent_command_conflict_v1"
COMMAND_REJECTION_SCHEMA_NAME = "super_multi_agent_command_rejection_v1"
COMMAND_OVERRIDE_SCHEMA_NAME = "super_multi_agent_command_override_v1"
RUNTIME_LIMITS_SCHEMA_NAME = "super_multi_agent_runtime_limits_v1"
SYNTHESIS_SCHEMA_NAME = "super_multi_agent_synthesis_v1"
VERIFICATION_SCHEMA_NAME = "super_multi_agent_verification_summary_v1"

SUPER_RUN_STATUSES = {
    "pending",
    "active",
    "commanding",
    "waiting_for_leases",
    "waiting_for_lanes",
    "resolving_conflicts",
    "synthesizing",
    "verifying",
    "complete",
    "failed",
    "blocked",
    "cancelled",
    "budget_exhausted",
    "policy_stopped",
}

SUPER_NODE_STATUSES = {
    "pending",
    "active",
    "commanding",
    "waiting",
    "synthesizing",
    "complete",
    "failed",
    "blocked",
    "cancelled",
    "paused",
    "stopped",
    "noop",
}

SUPER_WORKER_ROLES = {"worker", "reviewer"}
SUPER_COMMAND_KINDS = {
    "spawn_owner",
    "spawn_worker",
    "spawn_reviewer",
    "delegate_task",
    "inspect_resource",
    "mutate_resource",
    "create_tool",
    "use_tool",
    "use_store",
    "verify",
    "synthesize",
    "pause_lane",
    "stop_lane",
    "retry_lane",
    "recover_lane",
    "ask_user",
    "adjust_budget",
    "adjust_capabilities",
}
SUPER_COMMAND_STATUSES = {
    "proposed",
    "queued",
    "accepted",
    "leased",
    "running",
    "complete",
    "blocked",
    "failed",
    "rejected",
    "expired",
    "cancelled",
    "superseded",
    "overridden",
}
SUPER_CONFLICT_KINDS = {
    "same_resource_write",
    "read_after_write_risk",
    "tool_mutation_overlap",
    "store_install_overlap",
    "budget_overcommit",
    "capability_mismatch",
    "scope_mismatch",
    "duplicate_objective",
    "recursive_loop",
    "lease_overlap",
    "nonstop_stop_conflict",
}
SUPER_CONFLICT_RESOLUTIONS = {
    "unresolved",
    "allow_parallel",
    "serialize",
    "reject_lower_priority",
    "ask_user",
    "override",
}
SUPER_REJECTION_CODES = {
    "invalid_identity",
    "invalid_target",
    "scope_expansion",
    "capability_not_selected",
    "tool_not_allowed",
    "resource_not_in_scope",
    "confirmation_required",
    "budget_exhausted",
    "budget_overcommit",
    "lease_unavailable",
    "lease_expired",
    "conflict_blocked",
    "recursive_depth_exceeded",
    "recursive_loop",
    "nonstop_paused",
    "nonstop_stopped",
    "project_or_session_unavailable",
    "provider_unavailable",
    "store_unavailable",
    "policy_blocked",
    "unsafe_payload",
    "idempotency_conflict",
    "unsupported_command",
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
    if isinstance(value, set):
        return sorted(value, key=str)
    return list(value) if isinstance(value, (list, tuple)) else []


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


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _int_default(source: Dict[str, Any], key: str, default: int) -> int:
    value = source.get(key)
    if value is None or value == "":
        return default
    parsed = _int_or_none(value)
    return default if parsed is None else parsed


def _float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


@dataclass(frozen=True)
class SuperBudgetSlice:
    max_model_calls: int = 1
    max_tool_calls: Optional[int] = None
    max_cost_usd: Optional[float] = None
    max_wall_time_seconds: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_model_calls": max(0, int(self.max_model_calls)),
            "max_tool_calls": self.max_tool_calls,
            "max_cost_usd": _float_or_none(self.max_cost_usd),
            "max_wall_time_seconds": self.max_wall_time_seconds,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperBudgetSlice":
        source = _dict(value)
        return cls(
            max_model_calls=max(0, _int_default(source, "max_model_calls", 1)),
            max_tool_calls=_int_or_none(source.get("max_tool_calls")),
            max_cost_usd=_float_or_none(source.get("max_cost_usd")),
            max_wall_time_seconds=_int_or_none(source.get("max_wall_time_seconds")),
        )


@dataclass(frozen=True)
class SuperBudget:
    model_calls_reserved: int = 0
    model_calls_used: int = 0
    tool_calls_reserved: int = 0
    tool_calls_used: int = 0
    cost_reserved_usd: float = 0.0
    cost_used_usd: float = 0.0
    blocked_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_calls_reserved": max(0, int(self.model_calls_reserved)),
            "model_calls_used": max(0, int(self.model_calls_used)),
            "tool_calls_reserved": max(0, int(self.tool_calls_reserved)),
            "tool_calls_used": max(0, int(self.tool_calls_used)),
            "cost_reserved_usd": max(0.0, _float_or_none(self.cost_reserved_usd) or 0.0),
            "cost_used_usd": max(0.0, _float_or_none(self.cost_used_usd) or 0.0),
            "blocked_reason": self.blocked_reason,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperBudget":
        source = _dict(value)
        return cls(
            model_calls_reserved=max(0, _int_or_none(source.get("model_calls_reserved")) or 0),
            model_calls_used=max(0, _int_or_none(source.get("model_calls_used")) or 0),
            tool_calls_reserved=max(0, _int_or_none(source.get("tool_calls_reserved")) or 0),
            tool_calls_used=max(0, _int_or_none(source.get("tool_calls_used")) or 0),
            cost_reserved_usd=max(
                0.0, _float_or_none(source.get("cost_reserved_usd")) or 0.0
            ),
            cost_used_usd=max(
                0.0, _float_or_none(source.get("cost_used_usd")) or 0.0
            ),
            blocked_reason=_text(source.get("blocked_reason")) or None,
        )


@dataclass(frozen=True)
class SuperRuntimeLimits:
    max_owner_depth: int = 2
    max_owner_nodes_total: int = 4
    max_owner_nodes_active: int = 3
    max_worker_nodes_total: int = 8
    max_worker_nodes_active: int = 4
    max_commands_total: int = 24
    max_active_leases: int = 6
    max_graph_iterations: int = 1
    max_wall_time_seconds: Optional[int] = None
    max_model_calls: Optional[int] = 10
    max_tool_calls: Optional[int] = None
    max_cost_usd: Optional[float] = None
    max_consecutive_failures: int = 2
    max_no_progress_commands: int = 3

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_LIMITS_SCHEMA_NAME,
            "max_owner_depth": max(0, int(self.max_owner_depth)),
            "max_owner_nodes_total": max(1, int(self.max_owner_nodes_total)),
            "max_owner_nodes_active": max(1, int(self.max_owner_nodes_active)),
            "max_worker_nodes_total": max(0, int(self.max_worker_nodes_total)),
            "max_worker_nodes_active": max(1, int(self.max_worker_nodes_active)),
            "max_commands_total": max(1, int(self.max_commands_total)),
            "max_active_leases": max(1, int(self.max_active_leases)),
            "max_graph_iterations": max(1, int(self.max_graph_iterations)),
            "max_wall_time_seconds": self.max_wall_time_seconds,
            "max_model_calls": self.max_model_calls,
            "max_tool_calls": self.max_tool_calls,
            "max_cost_usd": _float_or_none(self.max_cost_usd),
            "max_consecutive_failures": max(0, int(self.max_consecutive_failures)),
            "max_no_progress_commands": max(0, int(self.max_no_progress_commands)),
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperRuntimeLimits":
        source = _dict(value)
        return cls(
            max_owner_depth=max(0, _int_default(source, "max_owner_depth", 2)),
            max_owner_nodes_total=max(
                1, _int_default(source, "max_owner_nodes_total", 4)
            ),
            max_owner_nodes_active=max(
                1, _int_default(source, "max_owner_nodes_active", 3)
            ),
            max_worker_nodes_total=max(
                0, _int_default(source, "max_worker_nodes_total", 8)
            ),
            max_worker_nodes_active=max(1, _int_or_none(source.get("max_worker_nodes_active")) or 4),
            max_commands_total=max(1, _int_or_none(source.get("max_commands_total")) or 24),
            max_active_leases=max(1, _int_or_none(source.get("max_active_leases")) or 6),
            max_graph_iterations=max(
                1, _int_or_none(source.get("max_graph_iterations")) or 1
            ),
            max_wall_time_seconds=_int_or_none(source.get("max_wall_time_seconds")),
            max_model_calls=_int_or_none(source.get("max_model_calls")),
            max_tool_calls=_int_or_none(source.get("max_tool_calls")),
            max_cost_usd=_float_or_none(source.get("max_cost_usd")),
            max_consecutive_failures=max(
                0, _int_default(source, "max_consecutive_failures", 2)
            ),
            max_no_progress_commands=max(
                0, _int_default(source, "max_no_progress_commands", 3)
            ),
        )


@dataclass(frozen=True)
class SuperResourceLock:
    resource_ref: str
    mode: str = "write"
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "resource_ref": self.resource_ref,
            "mode": _status(self.mode, {"read", "write", "tool", "package"}, "write"),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperResourceLock":
        source = _dict(value)
        return cls(
            resource_ref=_text(source.get("resource_ref") or source.get("ref")),
            mode=_status(source.get("mode"), {"read", "write", "tool", "package"}, "write"),
            reason=_text(source.get("reason")),
        )


@dataclass(frozen=True)
class SuperCommandRejection:
    code: str
    message: str
    safe_to_show: bool = True
    recoverable: bool = False
    required_user_action: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": COMMAND_REJECTION_SCHEMA_NAME,
            "code": _status(self.code, SUPER_REJECTION_CODES, "policy_blocked"),
            "message": self.message,
            "safe_to_show": bool(self.safe_to_show),
            "recoverable": bool(self.recoverable),
            "required_user_action": self.required_user_action,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperCommandRejection":
        source = _dict(value)
        return cls(
            code=_status(source.get("code"), SUPER_REJECTION_CODES, "policy_blocked"),
            message=_text(source.get("message")),
            safe_to_show=bool(source.get("safe_to_show", True)),
            recoverable=bool(source.get("recoverable", False)),
            required_user_action=_text(source.get("required_user_action")) or None,
            created_at=_text(source.get("created_at")) or _utc_now(),
        )


@dataclass(frozen=True)
class SuperCommandOverride:
    override_id: str
    run_id: str
    command_id: str
    actor_type: str
    actor_id: str
    kind: str
    reason: str
    previous_status: str
    new_status: str
    action_truth: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": COMMAND_OVERRIDE_SCHEMA_NAME,
            "override_id": self.override_id,
            "run_id": self.run_id,
            "command_id": self.command_id,
            "actor_type": _status(
                self.actor_type,
                {"user", "root_owner", "parent_owner", "policy", "system_recovery"},
                "policy",
            ),
            "actor_id": self.actor_id,
            "kind": _status(
                self.kind,
                {
                    "approve",
                    "deny",
                    "pause",
                    "stop",
                    "retry",
                    "recover",
                    "raise_priority",
                    "lower_priority",
                    "replace",
                    "force_synthesize",
                },
                "replace",
            ),
            "reason": self.reason,
            "previous_status": self.previous_status,
            "new_status": self.new_status,
            "action_truth": normalize_action_truth_record(self.action_truth),
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperCommandOverride":
        source = _dict(value)
        return cls(
            override_id=_text(source.get("override_id")),
            run_id=_text(source.get("run_id")),
            command_id=_text(source.get("command_id")),
            actor_type=_text(source.get("actor_type"), "policy"),
            actor_id=_text(source.get("actor_id")),
            kind=_text(source.get("kind"), "replace"),
            reason=_text(source.get("reason")),
            previous_status=_text(source.get("previous_status")),
            new_status=_text(source.get("new_status")),
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            created_at=_text(source.get("created_at")) or _utc_now(),
        )


@dataclass(frozen=True)
class SuperCommandLease:
    lease_id: str
    command_id: str
    run_id: str
    agent_id: str
    scope_id: str
    status: str
    resource_locks: List[SuperResourceLock] = field(default_factory=list)
    budget_reserved: SuperBudgetSlice = field(default_factory=SuperBudgetSlice)
    heartbeat_at: Optional[str] = None
    expires_at: str = field(default_factory=_utc_now)
    created_at: str = field(default_factory=_utc_now)
    released_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": COMMAND_LEASE_SCHEMA_NAME,
            "lease_id": self.lease_id,
            "command_id": self.command_id,
            "run_id": self.run_id,
            "agent_id": self.agent_id,
            "scope_id": self.scope_id,
            "status": _status(self.status, {"active", "released", "expired", "revoked"}, "active"),
            "resource_locks": [lock.to_dict() for lock in self.resource_locks],
            "budget_reserved": self.budget_reserved.to_dict(),
            "heartbeat_at": self.heartbeat_at,
            "expires_at": self.expires_at,
            "created_at": self.created_at,
            "released_at": self.released_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperCommandLease":
        source = _dict(value)
        return cls(
            lease_id=_text(source.get("lease_id")),
            command_id=_text(source.get("command_id")),
            run_id=_text(source.get("run_id")),
            agent_id=_text(source.get("agent_id")),
            scope_id=_text(source.get("scope_id")),
            status=_status(source.get("status"), {"active", "released", "expired", "revoked"}, "active" if source.get("status") in (None, "") else "expired"),
            resource_locks=[
                SuperResourceLock.from_dict(item)
                for item in _list(source.get("resource_locks"))
                if isinstance(item, Mapping)
            ],
            budget_reserved=SuperBudgetSlice.from_dict(
                source.get("budget_reserved")
            ),
            heartbeat_at=_text(source.get("heartbeat_at")) or None,
            expires_at=_text(source.get("expires_at")),
            created_at=_text(source.get("created_at")) or _utc_now(),
            released_at=_text(source.get("released_at")) or None,
        )


@dataclass(frozen=True)
class SuperCommandConflict:
    conflict_id: str
    run_id: str
    kind: str
    command_ids: List[str] = field(default_factory=list)
    resource_refs: List[Dict[str, Any]] = field(default_factory=list)
    severity: str = "blocking"
    resolution: str = "unresolved"
    reason: str = ""
    resolved_by_command_id: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)
    resolved_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": COMMAND_CONFLICT_SCHEMA_NAME,
            "conflict_id": self.conflict_id,
            "run_id": self.run_id,
            "kind": _status(self.kind, SUPER_CONFLICT_KINDS, "scope_mismatch"),
            "command_ids": _strings(self.command_ids),
            "resource_refs": [deepcopy(item) for item in self.resource_refs],
            "severity": _status(self.severity, {"info", "warning", "blocking"}, "blocking"),
            "resolution": _status(
                self.resolution,
                SUPER_CONFLICT_RESOLUTIONS,
                "unresolved",
            ),
            "reason": self.reason,
            "resolved_by_command_id": self.resolved_by_command_id,
            "created_at": self.created_at,
            "resolved_at": self.resolved_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperCommandConflict":
        source = _dict(value)
        return cls(
            conflict_id=_text(source.get("conflict_id")),
            run_id=_text(source.get("run_id")),
            kind=_text(source.get("kind"), "scope_mismatch"),
            command_ids=_strings(source.get("command_ids")),
            resource_refs=[
                deepcopy(item)
                for item in _list(source.get("resource_refs"))
                if isinstance(item, Mapping)
            ],
            severity=_text(source.get("severity"), "blocking"),
            resolution=_text(source.get("resolution"), "unresolved"),
            reason=_text(source.get("reason")),
            resolved_by_command_id=_text(source.get("resolved_by_command_id")) or None,
            created_at=_text(source.get("created_at")) or _utc_now(),
            resolved_at=_text(source.get("resolved_at")) or None,
        )


@dataclass(frozen=True)
class SuperAuthorityScope:
    scope_id: str
    run_id: str
    agent_id: str
    parent_scope_id: Optional[str]
    user_id: str
    project_id: str
    session_id: str
    turn_id: Optional[str] = None
    nonstop_run_id: Optional[str] = None
    owner_path: List[str] = field(default_factory=list)
    spawn_depth: int = 0
    capability_selection: List[str] = field(default_factory=list)
    allowed_tool_ids: List[str] = field(default_factory=list)
    memory_scope: str = "conversation"
    access_scope: str = "project"
    control_policy: str = "forge_chooses"
    resource_read_refs: List[Dict[str, Any]] = field(default_factory=list)
    resource_write_refs: List[Dict[str, Any]] = field(default_factory=list)
    package_refs: List[Dict[str, Any]] = field(default_factory=list)
    budget_slice: SuperBudgetSlice = field(default_factory=SuperBudgetSlice)
    confirmation_required: bool = False
    expires_at: Optional[str] = None
    created_at: str = field(default_factory=_utc_now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": AUTHORITY_SCOPE_SCHEMA_NAME,
            "scope_id": self.scope_id,
            "run_id": self.run_id,
            "agent_id": self.agent_id,
            "parent_scope_id": self.parent_scope_id,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "nonstop_run_id": self.nonstop_run_id,
            "owner_path": _strings(self.owner_path),
            "spawn_depth": max(0, int(self.spawn_depth)),
            "capability_selection": normalize_capability_selection(
                self.capability_selection
            ),
            "allowed_tool_ids": _strings(self.allowed_tool_ids),
            "memory_scope": normalize_memory_scope(self.memory_scope),
            "access_scope": normalize_access_scope(self.access_scope),
            "control_policy": normalize_control_policy(self.control_policy),
            "resource_read_refs": [deepcopy(item) for item in self.resource_read_refs],
            "resource_write_refs": [deepcopy(item) for item in self.resource_write_refs],
            "package_refs": [deepcopy(item) for item in self.package_refs],
            "budget_slice": self.budget_slice.to_dict(),
            "confirmation_required": bool(self.confirmation_required),
            "expires_at": self.expires_at,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperAuthorityScope":
        source = _dict(value)
        return cls(
            scope_id=_text(source.get("scope_id")),
            run_id=_text(source.get("run_id")),
            agent_id=_text(source.get("agent_id")),
            parent_scope_id=_text(source.get("parent_scope_id")) or None,
            user_id=_text(source.get("user_id")),
            project_id=_text(source.get("project_id")),
            session_id=_text(source.get("session_id")),
            turn_id=_text(source.get("turn_id")) or None,
            nonstop_run_id=_text(source.get("nonstop_run_id")) or None,
            owner_path=_strings(source.get("owner_path")),
            spawn_depth=max(0, _int_or_none(source.get("spawn_depth")) or 0),
            capability_selection=normalize_capability_selection(
                source.get("capability_selection")
            ),
            allowed_tool_ids=_strings(source.get("allowed_tool_ids")),
            memory_scope=normalize_memory_scope(source.get("memory_scope")),
            access_scope=normalize_access_scope(source.get("access_scope")),
            control_policy=normalize_control_policy(source.get("control_policy")),
            resource_read_refs=[
                deepcopy(item)
                for item in _list(source.get("resource_read_refs"))
                if isinstance(item, Mapping)
            ],
            resource_write_refs=[
                deepcopy(item)
                for item in _list(source.get("resource_write_refs"))
                if isinstance(item, Mapping)
            ],
            package_refs=[
                deepcopy(item)
                for item in _list(source.get("package_refs"))
                if isinstance(item, Mapping)
            ],
            budget_slice=SuperBudgetSlice.from_dict(source.get("budget_slice")),
            confirmation_required=bool(source.get("confirmation_required", False)),
            expires_at=_text(source.get("expires_at")) or None,
            created_at=_text(source.get("created_at")) or _utc_now(),
        )


@dataclass(frozen=True)
class SuperOwnerNode:
    agent_id: str
    run_id: str
    parent_agent_id: Optional[str]
    owner_path: List[str]
    spawn_depth: int
    heading: str
    objective: str
    assignment_reason: str
    model_token: str
    model_selection_source: str
    status: str
    authority_scope_id: str
    active_command_ids: List[str] = field(default_factory=list)
    child_agent_ids: List[str] = field(default_factory=list)
    budget_slice: SuperBudgetSlice = field(default_factory=SuperBudgetSlice)
    action_truth: Dict[str, Any] = field(default_factory=dict)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": OWNER_NODE_SCHEMA_NAME,
            "agent_id": self.agent_id,
            "run_id": self.run_id,
            "parent_agent_id": self.parent_agent_id,
            "owner_path": _strings(self.owner_path),
            "spawn_depth": max(0, int(self.spawn_depth)),
            "heading": self.heading,
            "objective": self.objective,
            "assignment_reason": self.assignment_reason,
            "model_token": self.model_token,
            "model_selection_source": _status(
                self.model_selection_source,
                {"selected_default", "owner_choice", "guild_preset", "fallback"},
                "selected_default",
            ),
            "status": _status(self.status, SUPER_NODE_STATUSES, "pending"),
            "authority_scope_id": self.authority_scope_id,
            "active_command_ids": _strings(self.active_command_ids),
            "child_agent_ids": _strings(self.child_agent_ids),
            "budget_slice": self.budget_slice.to_dict(),
            "action_truth": normalize_action_truth_record(self.action_truth),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperOwnerNode":
        source = _dict(value)
        return cls(
            agent_id=_text(source.get("agent_id")),
            run_id=_text(source.get("run_id")),
            parent_agent_id=_text(source.get("parent_agent_id")) or None,
            owner_path=_strings(source.get("owner_path")),
            spawn_depth=max(0, _int_or_none(source.get("spawn_depth")) or 0),
            heading=_text(source.get("heading")),
            objective=_text(source.get("objective")),
            assignment_reason=_text(source.get("assignment_reason")),
            model_token=_text(source.get("model_token")),
            model_selection_source=_text(
                source.get("model_selection_source"),
                "selected_default",
            ),
            status=_status(source.get("status"), SUPER_NODE_STATUSES, "pending"),
            authority_scope_id=_text(source.get("authority_scope_id")),
            active_command_ids=_strings(source.get("active_command_ids")),
            child_agent_ids=_strings(source.get("child_agent_ids")),
            budget_slice=SuperBudgetSlice.from_dict(source.get("budget_slice")),
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            started_at=_text(source.get("started_at")) or None,
            finished_at=_text(source.get("finished_at")) or None,
        )


@dataclass(frozen=True)
class SuperWorkerNode:
    agent_id: str
    run_id: str
    parent_agent_id: str
    owner_path: List[str]
    role: str
    heading: str
    task: str
    command_id: str
    status: str
    model_token: str
    output: Optional[Dict[str, Any]] = None
    action_truth: Dict[str, Any] = field(default_factory=dict)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": WORKER_NODE_SCHEMA_NAME,
            "agent_id": self.agent_id,
            "run_id": self.run_id,
            "parent_agent_id": self.parent_agent_id,
            "owner_path": _strings(self.owner_path),
            "role": _status(self.role, SUPER_WORKER_ROLES, "worker"),
            "heading": self.heading,
            "task": self.task,
            "command_id": self.command_id,
            "status": _status(self.status, SUPER_NODE_STATUSES, "pending"),
            "model_token": self.model_token,
            "output": deepcopy(self.output) if self.output else None,
            "action_truth": normalize_action_truth_record(self.action_truth),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperWorkerNode":
        source = _dict(value)
        output = source.get("output")
        return cls(
            agent_id=_text(source.get("agent_id")),
            run_id=_text(source.get("run_id")),
            parent_agent_id=_text(source.get("parent_agent_id")),
            owner_path=_strings(source.get("owner_path")),
            role=_status(source.get("role"), SUPER_WORKER_ROLES, "worker"),
            heading=_text(source.get("heading")),
            task=_text(source.get("task")),
            command_id=_text(source.get("command_id")),
            status=_status(source.get("status"), SUPER_NODE_STATUSES, "pending"),
            model_token=_text(source.get("model_token")),
            output=deepcopy(output) if isinstance(output, Mapping) else None,
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            started_at=_text(source.get("started_at")) or None,
            finished_at=_text(source.get("finished_at")) or None,
        )


@dataclass(frozen=True)
class SuperCommand:
    command_id: str
    run_id: str
    root_command_id: Optional[str]
    parent_command_id: Optional[str]
    issuer_agent_id: str
    target_agent_id: Optional[str]
    target_scope_id: Optional[str]
    kind: str
    status: str
    priority: int
    objective: str
    rationale: str
    expected_output: Dict[str, Any] = field(default_factory=dict)
    required_capabilities: List[str] = field(default_factory=list)
    required_tool_ids: List[str] = field(default_factory=list)
    resource_read_refs: List[Dict[str, Any]] = field(default_factory=list)
    resource_write_refs: List[Dict[str, Any]] = field(default_factory=list)
    budget_reservation: SuperBudgetSlice = field(default_factory=SuperBudgetSlice)
    lease_id: Optional[str] = None
    idempotency_key: str = ""
    conflict_group: Optional[str] = None
    rejection: Optional[SuperCommandRejection] = None
    override: Optional[SuperCommandOverride] = None
    created_at: str = field(default_factory=_utc_now)
    accepted_at: Optional[str] = None
    started_at: Optional[str] = None
    expires_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": COMMAND_SCHEMA_NAME,
            "command_id": self.command_id,
            "run_id": self.run_id,
            "root_command_id": self.root_command_id,
            "parent_command_id": self.parent_command_id,
            "issuer_agent_id": self.issuer_agent_id,
            "target_agent_id": self.target_agent_id,
            "target_scope_id": self.target_scope_id,
            "kind": _status(self.kind, SUPER_COMMAND_KINDS, "delegate_task"),
            "status": _status(self.status, SUPER_COMMAND_STATUSES, "proposed"),
            "priority": max(0, min(int(self.priority), 100)),
            "objective": self.objective,
            "rationale": self.rationale,
            "expected_output": deepcopy(self.expected_output),
            "required_capabilities": normalize_capability_selection(
                self.required_capabilities
            ),
            "required_tool_ids": _strings(self.required_tool_ids),
            "resource_read_refs": [deepcopy(item) for item in self.resource_read_refs],
            "resource_write_refs": [deepcopy(item) for item in self.resource_write_refs],
            "budget_reservation": self.budget_reservation.to_dict(),
            "lease_id": self.lease_id,
            "idempotency_key": self.idempotency_key,
            "conflict_group": self.conflict_group,
            "rejection": self.rejection.to_dict() if self.rejection else None,
            "override": self.override.to_dict() if self.override else None,
            "created_at": self.created_at,
            "accepted_at": self.accepted_at,
            "started_at": self.started_at,
            "expires_at": self.expires_at,
            "finished_at": self.finished_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperCommand":
        source = _dict(value)
        rejection = source.get("rejection")
        override = source.get("override")
        return cls(
            command_id=_text(source.get("command_id")),
            run_id=_text(source.get("run_id")),
            root_command_id=_text(source.get("root_command_id")) or None,
            parent_command_id=_text(source.get("parent_command_id")) or None,
            issuer_agent_id=_text(source.get("issuer_agent_id")),
            target_agent_id=_text(source.get("target_agent_id")) or None,
            target_scope_id=_text(source.get("target_scope_id")) or None,
            kind=_status(source.get("kind"), SUPER_COMMAND_KINDS, "delegate_task"),
            status=_status(source.get("status"), SUPER_COMMAND_STATUSES, "proposed"),
            priority=max(0, min(_int_or_none(source.get("priority")) if _int_or_none(source.get("priority")) is not None else 50, 100)),
            objective=_text(source.get("objective")),
            rationale=_text(source.get("rationale")),
            expected_output=deepcopy(_dict(source.get("expected_output"))),
            required_capabilities=normalize_capability_selection(
                source.get("required_capabilities")
            ),
            required_tool_ids=_strings(source.get("required_tool_ids")),
            resource_read_refs=[
                deepcopy(item)
                for item in _list(source.get("resource_read_refs"))
                if isinstance(item, Mapping)
            ],
            resource_write_refs=[
                deepcopy(item)
                for item in _list(source.get("resource_write_refs"))
                if isinstance(item, Mapping)
            ],
            budget_reservation=SuperBudgetSlice.from_dict(
                source.get("budget_reservation")
            ),
            lease_id=_text(source.get("lease_id")) or None,
            idempotency_key=_text(source.get("idempotency_key")),
            conflict_group=_text(source.get("conflict_group")) or None,
            rejection=(
                SuperCommandRejection.from_dict(rejection)
                if isinstance(rejection, Mapping)
                else None
            ),
            override=(
                SuperCommandOverride.from_dict(override)
                if isinstance(override, Mapping)
                else None
            ),
            created_at=_text(source.get("created_at")) or _utc_now(),
            accepted_at=_text(source.get("accepted_at")) or None,
            started_at=_text(source.get("started_at")) or None,
            expires_at=_text(source.get("expires_at")) or None,
            finished_at=_text(source.get("finished_at")) or None,
        )


@dataclass(frozen=True)
class SuperSynthesis:
    summary: str
    user_visible_result: str
    command_refs: List[str] = field(default_factory=list)
    owner_refs: List[str] = field(default_factory=list)
    worker_refs: List[str] = field(default_factory=list)
    accepted_outputs: List[str] = field(default_factory=list)
    rejected_outputs: List[str] = field(default_factory=list)
    blocked_paths: List[str] = field(default_factory=list)
    failed_paths: List[str] = field(default_factory=list)
    expired_paths: List[str] = field(default_factory=list)
    unverified_claims: List[str] = field(default_factory=list)
    next_recommendation: Optional[str] = None
    requires_user_choice: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SYNTHESIS_SCHEMA_NAME,
            "summary": self.summary,
            "user_visible_result": self.user_visible_result,
            "command_refs": _strings(self.command_refs),
            "owner_refs": _strings(self.owner_refs),
            "worker_refs": _strings(self.worker_refs),
            "accepted_outputs": _strings(self.accepted_outputs),
            "rejected_outputs": _strings(self.rejected_outputs),
            "blocked_paths": _strings(self.blocked_paths),
            "failed_paths": _strings(self.failed_paths),
            "expired_paths": _strings(self.expired_paths),
            "unverified_claims": _strings(self.unverified_claims),
            "next_recommendation": self.next_recommendation,
            "requires_user_choice": bool(self.requires_user_choice),
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperSynthesis":
        source = _dict(value)
        return cls(
            summary=_text(source.get("summary")),
            user_visible_result=_text(source.get("user_visible_result")),
            command_refs=_strings(source.get("command_refs")),
            owner_refs=_strings(source.get("owner_refs")),
            worker_refs=_strings(source.get("worker_refs")),
            accepted_outputs=_strings(source.get("accepted_outputs")),
            rejected_outputs=_strings(source.get("rejected_outputs")),
            blocked_paths=_strings(source.get("blocked_paths")),
            failed_paths=_strings(source.get("failed_paths")),
            expired_paths=_strings(source.get("expired_paths")),
            unverified_claims=_strings(source.get("unverified_claims")),
            next_recommendation=_text(source.get("next_recommendation")) or None,
            requires_user_choice=bool(source.get("requires_user_choice", False)),
        )


@dataclass(frozen=True)
class SuperVerificationSummary:
    passed_count: int = 0
    failed_count: int = 0
    blocked_count: int = 0
    unverified_count: int = 0
    evidence_refs: List[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": VERIFICATION_SCHEMA_NAME,
            "passed_count": max(0, int(self.passed_count)),
            "failed_count": max(0, int(self.failed_count)),
            "blocked_count": max(0, int(self.blocked_count)),
            "unverified_count": max(0, int(self.unverified_count)),
            "evidence_refs": _strings(self.evidence_refs),
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperVerificationSummary":
        source = _dict(value)
        return cls(
            passed_count=max(0, _int_or_none(source.get("passed_count")) or 0),
            failed_count=max(0, _int_or_none(source.get("failed_count")) or 0),
            blocked_count=max(0, _int_or_none(source.get("blocked_count")) or 0),
            unverified_count=max(0, _int_or_none(source.get("unverified_count")) or 0),
            evidence_refs=_strings(source.get("evidence_refs")),
            notes=_text(source.get("notes")),
        )


@dataclass(frozen=True)
class SuperMultiAgentRunGraph:
    run_id: str
    project_id: str
    session_id: str
    root_owner_id: str
    user_id: str = ""
    turn_id: Optional[str] = None
    nonstop_run_id: Optional[str] = None
    taskation_mode: str = "super_multi_agent"
    status: str = "pending"
    owner_nodes: List[SuperOwnerNode] = field(default_factory=list)
    worker_nodes: List[SuperWorkerNode] = field(default_factory=list)
    reviewer_nodes: List[SuperWorkerNode] = field(default_factory=list)
    command_ledger: List[SuperCommand] = field(default_factory=list)
    leases: List[SuperCommandLease] = field(default_factory=list)
    conflicts: List[SuperCommandConflict] = field(default_factory=list)
    authority_scopes: List[SuperAuthorityScope] = field(default_factory=list)
    runtime_limits: SuperRuntimeLimits = field(default_factory=SuperRuntimeLimits)
    budget: SuperBudget = field(default_factory=SuperBudget)
    capability_selection: List[str] = field(default_factory=list)
    continuation_mode: str = "reply_once"
    control_policy: str = "forge_chooses"
    memory_scope: str = "conversation"
    access_scope: str = "project"
    synthesis: Optional[SuperSynthesis] = None
    verification: Optional[SuperVerificationSummary] = None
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
            "taskation_mode": self.taskation_mode,
            "status": _status(self.status, SUPER_RUN_STATUSES, "pending"),
            "root_owner_id": self.root_owner_id,
            "owner_nodes": [node.to_dict() for node in self.owner_nodes],
            "worker_nodes": [node.to_dict() for node in self.worker_nodes],
            "reviewer_nodes": [node.to_dict() for node in self.reviewer_nodes],
            "command_ledger": [command.to_dict() for command in self.command_ledger],
            "leases": [lease.to_dict() for lease in self.leases],
            "conflicts": [conflict.to_dict() for conflict in self.conflicts],
            "authority_scopes": [scope.to_dict() for scope in self.authority_scopes],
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
            "verification": self.verification.to_dict() if self.verification else None,
            "action_truth": normalize_action_truth_record(self.action_truth),
            "response_resources": [deepcopy(item) for item in self.response_resources],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "SuperMultiAgentRunGraph":
        source = _dict(value)
        raw_synthesis = source.get("synthesis")
        raw_verification = source.get("verification")
        return cls(
            run_id=_text(source.get("run_id")),
            user_id=_text(source.get("user_id")),
            project_id=_text(source.get("project_id")),
            session_id=_text(source.get("session_id")),
            turn_id=_text(source.get("turn_id")) or None,
            nonstop_run_id=_text(source.get("nonstop_run_id")) or None,
            status=_status(source.get("status"), SUPER_RUN_STATUSES, "pending"),
            root_owner_id=_text(source.get("root_owner_id")),
            owner_nodes=[
                SuperOwnerNode.from_dict(item)
                for item in _list(source.get("owner_nodes"))
                if isinstance(item, Mapping)
            ],
            worker_nodes=[
                SuperWorkerNode.from_dict(item)
                for item in _list(source.get("worker_nodes"))
                if isinstance(item, Mapping)
            ],
            reviewer_nodes=[
                SuperWorkerNode.from_dict(item)
                for item in _list(source.get("reviewer_nodes"))
                if isinstance(item, Mapping)
            ],
            command_ledger=[
                SuperCommand.from_dict(item)
                for item in _list(source.get("command_ledger"))
                if isinstance(item, Mapping)
            ],
            leases=[
                SuperCommandLease.from_dict(item)
                for item in _list(source.get("leases"))
                if isinstance(item, Mapping)
            ],
            conflicts=[
                SuperCommandConflict.from_dict(item)
                for item in _list(source.get("conflicts"))
                if isinstance(item, Mapping)
            ],
            authority_scopes=[
                SuperAuthorityScope.from_dict(item)
                for item in _list(source.get("authority_scopes"))
                if isinstance(item, Mapping)
            ],
            runtime_limits=SuperRuntimeLimits.from_dict(
                source.get("runtime_limits")
            ),
            budget=SuperBudget.from_dict(source.get("budget")),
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
                SuperSynthesis.from_dict(raw_synthesis)
                if isinstance(raw_synthesis, Mapping)
                else None
            ),
            verification=(
                SuperVerificationSummary.from_dict(raw_verification)
                if isinstance(raw_verification, Mapping)
                else None
            ),
            action_truth=normalize_action_truth_record(source.get("action_truth")),
            response_resources=[
                deepcopy(item)
                for item in _list(source.get("response_resources"))
                if isinstance(item, Mapping)
            ],
            created_at=_text(source.get("created_at")) or _utc_now(),
            updated_at=_text(source.get("updated_at")) or _utc_now(),
        )


def normalize_super_multi_agent_run_graph(value: Any) -> Dict[str, Any]:
    return SuperMultiAgentRunGraph.from_dict(value).to_dict()


__all__ = [
    "COMMAND_CONFLICT_SCHEMA_NAME",
    "COMMAND_LEASE_SCHEMA_NAME",
    "COMMAND_OVERRIDE_SCHEMA_NAME",
    "COMMAND_REJECTION_SCHEMA_NAME",
    "COMMAND_SCHEMA_NAME",
    "OWNER_NODE_SCHEMA_NAME",
    "SCHEMA_NAME",
    "SUPER_COMMAND_KINDS",
    "SUPER_COMMAND_STATUSES",
    "SUPER_CONFLICT_KINDS",
    "SUPER_NODE_STATUSES",
    "SUPER_REJECTION_CODES",
    "SUPER_RUN_STATUSES",
    "SUPER_WORKER_ROLES",
    "AUTHORITY_SCOPE_SCHEMA_NAME",
    "RUNTIME_LIMITS_SCHEMA_NAME",
    "SuperAuthorityScope",
    "SuperBudget",
    "SuperBudgetSlice",
    "SuperCommand",
    "SuperCommandConflict",
    "SuperCommandLease",
    "SuperCommandOverride",
    "SuperCommandRejection",
    "SuperMultiAgentRunGraph",
    "SuperOwnerNode",
    "SuperResourceLock",
    "SuperRuntimeLimits",
    "SuperSynthesis",
    "SuperVerificationSummary",
    "SuperWorkerNode",
    "normalize_super_multi_agent_run_graph",
]
