"""Governed Super Multi Agent runtime service.

Phase 24 implements the runtime minimum from the frozen command-governance
contract: recursive owner lanes, command identity/idempotency, authority-scope
inheritance, leases, conflict rejection, override audit state, budget guards,
Super + Nonstop propagation, and parent synthesis.  It deliberately does not
implement the Phase 25 workspace graph UI.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Any, Dict, List
from uuid import uuid4

from dev.backend.services.persistence_service import PersistenceService
from system.contracts.action_truth_v1 import (
    ActionTruthEntry,
    ActionTruthRecord,
    normalize_action_truth_record,
)
from system.contracts.runtime_axes_v1 import (
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.contracts.super_multi_agent_run_graph_v1 import (
    SUPER_COMMAND_KINDS,
    SuperAuthorityScope,
    SuperBudgetSlice,
    SuperCommand,
    SuperCommandConflict,
    SuperCommandLease,
    SuperCommandOverride,
    SuperCommandRejection,
    SuperMultiAgentRunGraph,
    SuperOwnerNode,
    SuperResourceLock,
    SuperRuntimeLimits,
    SuperSynthesis,
    SuperVerificationSummary,
    SuperWorkerNode,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope


SuperChildQueryRunner = Callable[[str, Dict[str, Any]], Dict[str, Any]]
SuperOwnerPlanner = Callable[..., Any]
SuperOwnerSynthesizer = Callable[..., Any]

_TERMINAL_COMMAND_STATUSES = {
    "complete",
    "blocked",
    "failed",
    "rejected",
    "expired",
    "cancelled",
    "superseded",
    "overridden",
}
_LEASED_COMMAND_KINDS = {
    "spawn_owner",
    "spawn_worker",
    "spawn_reviewer",
    "delegate_task",
    "mutate_resource",
    "create_tool",
    "use_tool",
    "use_store",
    "verify",
    "pause_lane",
    "stop_lane",
    "retry_lane",
    "recover_lane",
    "adjust_budget",
    "adjust_capabilities",
}
_CONFIRMATION_SAFE_COMMAND_KINDS = {
    "ask_user",
    "synthesize",
    "pause_lane",
    "stop_lane",
}
_TOOL_MUTATION_KINDS = {"create_tool", "use_tool", "verify"}
_STORE_MUTATION_KINDS = {"use_store"}
_BUILDER_TOOL_IDS = {
    "create_tool",
    "register_tool",
    "update_tool",
    "delete_tool",
    "test_tool",
}
_STORE_TOOL_IDS = {
    "search_store",
    "install_store_package",
    "use_store_package",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _utc_after(seconds: int) -> str:
    return (
        datetime.now(timezone.utc) + timedelta(seconds=max(1, int(seconds)))
    ).replace(microsecond=0).isoformat()


def _parse_time(value: Any) -> datetime | None:
    token = str(value or "").strip()
    if not token:
        return None
    try:
        parsed = datetime.fromisoformat(token.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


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


def _short(value: Any, *, limit: int = 260) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _resource_key(value: Mapping[str, Any] | str) -> str:
    if isinstance(value, Mapping):
        token = _text(
            value.get("resource_ref")
            or value.get("ref")
            or value.get("file_ref")
            or value.get("tool_id")
            or value.get("package_id")
            or value.get("id")
        )
    else:
        token = _text(value)
    return token


def _resource_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        ref = _resource_key(value)
        kind = _text(value.get("kind") or value.get("type")) or "resource"
        return {**dict(value), "ref": ref, "kind": kind}
    token = _text(value)
    return {"ref": token, "kind": "resource"} if token else {}


def _resources(value: Any) -> List[Dict[str, Any]]:
    return [item for item in (_resource_dict(row) for row in _list(value)) if item]


def _budget_model_calls(slice_: SuperBudgetSlice) -> int:
    return max(0, int(slice_.max_model_calls))


def _tool_allowed(tool_id: str, capability_selection: Sequence[str]) -> bool:
    capabilities = set(normalize_capability_selection(list(capability_selection)))
    token = _text(tool_id).lower()
    if token in _STORE_TOOL_IDS:
        return "use_store" in capabilities
    if token in _BUILDER_TOOL_IDS:
        return "create_tools" in capabilities
    return "use_existing_tools" in capabilities


def _allowed_tool_ids(
    selected_tool_ids: Sequence[Any],
    capability_selection: Sequence[str],
) -> List[str]:
    return [
        tool_id
        for tool_id in _strings(selected_tool_ids)
        if _tool_allowed(tool_id, capability_selection)
    ]


class SuperMultiAgentGovernanceService:
    """Forge-owned governance boundary for recursive Super graphs."""

    def __init__(self, *, persistence: PersistenceService | None = None) -> None:
        self.persistence = persistence or PersistenceService()

    def list(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        rows = self.persistence.list_super_multi_agent_runs(
            self._require_user(user_id),
            project_id=project_id,
            session_id=session_id,
            status=status,
            limit=limit,
        )
        graphs = [SuperMultiAgentRunGraph.from_dict(row).to_dict() for row in rows]
        return {"count": len(graphs), "runs": graphs}

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]:
        row = self.persistence.get_super_multi_agent_run(
            self._require_user(user_id),
            run_id,
        )
        return {"run": SuperMultiAgentRunGraph.from_dict(row).to_dict()}

    def run(
        self,
        *,
        user_id: str,
        objective: str,
        parent_context: Mapping[str, Any],
        turn_id: str,
        child_query_runner: SuperChildQueryRunner,
        owner_planner: SuperOwnerPlanner | None = None,
        owner_synthesizer: SuperOwnerSynthesizer | None = None,
    ) -> Dict[str, Any]:
        user_token = self._require_user(user_id)
        context = _dict(parent_context)
        graph = self.create_graph(
            user_id=user_token,
            objective=objective,
            parent_context=context,
            turn_id=turn_id,
        )
        graph = self._save(graph)

        command_specs = self.plan_commands(
            objective=objective,
            context=context,
            graph=graph,
            owner_planner=owner_planner,
        )
        if graph.control_policy == "i_choose" and command_specs and not bool(
            context.get("super_multi_agent_execute_i_choose")
        ):
            graph = self._blocked_for_user_choice(graph, command_specs)
            return self._payload_from_graph(graph)

        root_owner = self._owner_by_id(graph, graph.root_owner_id)
        root_scope = self._scope_by_id(graph, root_owner.authority_scope_id)
        for spec in command_specs:
            graph = self._execute_command_spec(
                graph,
                issuer=root_owner,
                scope=root_scope,
                spec=spec,
                context=context,
                child_query_runner=child_query_runner,
                root_command_id=None,
                parent_command_id=None,
            )

        graph = self._save(graph)
        graph = self.expire_leases(user_token, graph.run_id)["run"]
        graph = SuperMultiAgentRunGraph.from_dict(graph)
        graph = self.verify_graph(graph)
        graph = self.synthesize_graph(graph, owner_synthesizer=owner_synthesizer)
        graph = self._save(graph)
        return self._payload_from_graph(graph)

    def create_graph(
        self,
        *,
        user_id: str,
        objective: str,
        parent_context: Mapping[str, Any],
        turn_id: str,
    ) -> SuperMultiAgentRunGraph:
        context = _dict(parent_context)
        project_id = _text(context.get("project_id"))
        session_id = _text(context.get("session_id"))
        if not project_id:
            raise ValueError("project_id is required for Super Multi Agent runs.")
        if not session_id:
            raise ValueError("session_id is required for Super Multi Agent runs.")

        capability_selection = normalize_capability_selection(
            context.get("capability_selection"),
            legacy_execution_mode=context.get("execution_mode"),
        )
        control_policy = normalize_control_policy(context.get("control_policy"))
        continuation_mode = normalize_continuation_mode(context.get("continuation_mode"))
        memory_scope = normalize_memory_scope(context.get("memory_scope"))
        access_scope = normalize_access_scope(context.get("access_scope"))
        selected_model_token = _text(
            context.get("selected_model_token")
            or _dict(context.get("session_overrides")).get("selected_model_token")
            or _dict(context.get("captured_turn_context")).get("selected_model_token")
        )
        limits = SuperRuntimeLimits.from_dict(
            context.get("super_multi_agent_runtime_limits")
            or context.get("runtime_limits")
        )
        run_id = _text(context.get("super_multi_agent_run_id")) or f"smar_{uuid4().hex}"
        root_owner_id = f"{run_id}.root"
        root_scope_id = f"{root_owner_id}.scope"
        budget_slice = SuperBudgetSlice.from_dict(
            context.get("super_multi_agent_budget_slice")
            or {
                "max_model_calls": limits.max_model_calls
                if limits.max_model_calls is not None
                else 10,
                "max_tool_calls": limits.max_tool_calls,
                "max_cost_usd": limits.max_cost_usd,
                "max_wall_time_seconds": limits.max_wall_time_seconds,
            }
        )
        root_scope = SuperAuthorityScope(
            scope_id=root_scope_id,
            run_id=run_id,
            agent_id=root_owner_id,
            parent_scope_id=None,
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id or None,
            nonstop_run_id=_text(context.get("nonstop_run_id")) or None,
            owner_path=[root_owner_id],
            spawn_depth=0,
            capability_selection=capability_selection,
            allowed_tool_ids=_allowed_tool_ids(
                context.get("selected_tool_ids"),
                capability_selection,
            ),
            memory_scope=memory_scope,
            access_scope=access_scope,
            control_policy=control_policy,
            resource_read_refs=_resources(
                context.get("resource_read_refs")
                or context.get("selected_file_refs")
            ),
            resource_write_refs=_resources(context.get("resource_write_refs")),
            package_refs=_resources(context.get("package_refs")),
            budget_slice=budget_slice,
            confirmation_required=bool(context.get("confirmation_required", False)),
        )
        root_owner = SuperOwnerNode(
            agent_id=root_owner_id,
            run_id=run_id,
            parent_agent_id=None,
            owner_path=[root_owner_id],
            spawn_depth=0,
            heading="Root Owner",
            objective=objective,
            assignment_reason=(
                "Own the user-visible Super Multi Agent graph and command ledger."
            ),
            model_token=selected_model_token or "default",
            model_selection_source="selected_default"
            if selected_model_token
            else "fallback",
            status="active",
            authority_scope_id=root_scope_id,
            budget_slice=budget_slice,
            started_at=_utc_now(),
        )
        return SuperMultiAgentRunGraph(
            run_id=run_id,
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id or None,
            nonstop_run_id=_text(context.get("nonstop_run_id")) or None,
            status="commanding",
            root_owner_id=root_owner_id,
            owner_nodes=[root_owner],
            authority_scopes=[root_scope],
            runtime_limits=limits,
            capability_selection=capability_selection,
            continuation_mode=continuation_mode,
            control_policy=control_policy,
            memory_scope=memory_scope,
            access_scope=access_scope,
        )

    def plan_commands(
        self,
        *,
        objective: str,
        context: Mapping[str, Any],
        graph: SuperMultiAgentRunGraph,
        owner_planner: SuperOwnerPlanner | None = None,
    ) -> List[Dict[str, Any]]:
        if callable(owner_planner):
            try:
                planned = owner_planner(
                    objective=objective,
                    context=dict(context),
                    graph=graph.to_dict(),
                )
                specs = self._normalize_command_specs(planned)
                if specs:
                    return specs
            except TypeError:
                planned = owner_planner(objective, dict(context))
                specs = self._normalize_command_specs(planned)
                if specs:
                    return specs

        hinted = self._normalize_command_specs(
            context.get("super_multi_agent_commands")
            or context.get("super_multi_agent_child_tasks")
        )
        if hinted:
            return hinted

        return [
            {
                "kind": "spawn_owner",
                "heading": "Recursive Delivery Owner",
                "objective": "Coordinate a bounded recursive delivery lane.",
                "rationale": "The objective is broad enough to need a sub-owner.",
                "required_capabilities": list(graph.capability_selection),
                "budget_reservation": {"max_model_calls": 3},
                "child_capability_selection": list(graph.capability_selection),
                "child_commands": [
                    {
                        "kind": "spawn_worker",
                        "heading": "Implementation Worker",
                        "objective": "Produce inspectable scoped work.",
                        "rationale": "The sub-owner needs a concrete worker output.",
                        "budget_reservation": {"max_model_calls": 1},
                    },
                    {
                        "kind": "spawn_reviewer",
                        "heading": "Verification Reviewer",
                        "objective": "Verify the worker output and note gaps.",
                        "rationale": "The root owner needs independent verification.",
                        "budget_reservation": {"max_model_calls": 1},
                    },
                ],
            }
        ]

    def propose_command(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        *,
        issuer_scope: SuperAuthorityScope | None = None,
    ) -> tuple[SuperMultiAgentRunGraph, SuperCommand, bool]:
        existing = self._command_by_idempotency(graph, command.idempotency_key)
        if existing is not None:
            if self._material_key(existing) == self._material_key(command):
                return graph, existing, False
            rejection = SuperCommandRejection(
                code="idempotency_conflict",
                message="Idempotency key was reused for a materially different command.",
                recoverable=False,
            )
            command = replace(
                command,
                status="rejected",
                rejection=rejection,
                finished_at=_utc_now(),
            )
            return self._append_command(graph, command), command, True

        scope = issuer_scope or self._scope_for_agent(graph, command.issuer_agent_id)
        rejection = self._validate_command(graph, command, scope)
        if rejection is not None:
            command = replace(
                command,
                status="rejected",
                rejection=rejection,
                finished_at=_utc_now(),
            )
            return self._append_command(graph, command), command, True

        command = replace(
            command,
            status="accepted",
            target_scope_id=command.target_scope_id or scope.scope_id,
            accepted_at=_utc_now(),
        )
        graph = self._reserve_budget(graph, command)
        return self._append_command(graph, command), command, True

    def acquire_lease(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        *,
        scope: SuperAuthorityScope,
        lease_seconds: int = 300,
    ) -> tuple[SuperMultiAgentRunGraph, SuperCommand | None]:
        if command.lease_id:
            existing = self._lease_by_id(graph, command.lease_id)
            if existing and existing.status == "active":
                return graph, command

        active_leases = [lease for lease in graph.leases if lease.status == "active"]
        if len(active_leases) >= graph.runtime_limits.max_active_leases:
            return self._reject_existing_command(
                graph,
                command,
                code="lease_unavailable",
                message="Active command lease limit has been reached.",
            ), None

        locks = self._locks_for_command(command)
        lease_id = f"sml_{uuid4().hex}"
        lease = SuperCommandLease(
            lease_id=lease_id,
            command_id=command.command_id,
            run_id=graph.run_id,
            agent_id=command.issuer_agent_id,
            scope_id=scope.scope_id,
            status="active",
            resource_locks=locks,
            budget_reserved=command.budget_reservation,
            heartbeat_at=_utc_now(),
            expires_at=command.expires_at or _utc_after(lease_seconds),
            created_at=_utc_now(),
        )
        command = replace(
            command,
            status="leased",
            lease_id=lease_id,
            started_at=command.started_at or _utc_now(),
            expires_at=lease.expires_at,
        )
        graph = replace(
            self._replace_command(graph, command),
            leases=[*graph.leases, lease],
            status="waiting_for_lanes",
            updated_at=_utc_now(),
        )
        return graph, command

    def heartbeat_lease(
        self,
        user_id: str,
        run_id: str,
        lease_id: str,
    ) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        lease = self._lease_by_id(graph, lease_id)
        if lease is None:
            raise KeyError(f"Unknown Super Multi Agent lease '{lease_id}'")
        lease = replace(lease, heartbeat_at=_utc_now())
        graph = self._save(self._replace_lease(graph, lease))
        return {"run": graph.to_dict(), "lease": lease.to_dict()}

    def release_lease(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        *,
        terminal_status: str,
        consume_budget: bool,
    ) -> SuperMultiAgentRunGraph:
        lease = self._lease_by_id(graph, command.lease_id)
        if lease is not None and lease.status == "active":
            lease = replace(
                lease,
                status="released",
                released_at=_utc_now(),
            )
            graph = self._replace_lease(graph, lease)
        command = replace(
            command,
            status=terminal_status,
            finished_at=command.finished_at or _utc_now(),
        )
        graph = self._replace_command(graph, command)
        graph = self._release_budget(graph, command, consume=consume_budget)
        return replace(graph, updated_at=_utc_now())

    def expire_leases(self, user_id: str, run_id: str) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        now = datetime.now(timezone.utc)
        leases: List[SuperCommandLease] = []
        commands = list(graph.command_ledger)
        expired_any = False
        for lease in graph.leases:
            if lease.status != "active":
                leases.append(lease)
                continue
            expires_at = _parse_time(lease.expires_at)
            if expires_at is None or expires_at > now:
                leases.append(lease)
                continue
            expired_any = True
            leases.append(replace(lease, status="expired", released_at=_utc_now()))
            commands = [
                replace(command, status="expired", finished_at=_utc_now())
                if command.command_id == lease.command_id
                else command
                for command in commands
            ]
        if expired_any:
            graph = replace(
                graph,
                leases=leases,
                command_ledger=commands,
                status="blocked",
                updated_at=_utc_now(),
            )
            for command in commands:
                if command.status == "expired":
                    graph = self._release_budget(graph, command, consume=False)
            graph = self._save(graph)
        return {"run": graph.to_dict()}

    def override_command(
        self,
        user_id: str,
        run_id: str,
        command_id: str,
        *,
        actor_type: str,
        actor_id: str,
        kind: str,
        reason: str,
        new_status: str | None = None,
    ) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        command = self._command_by_id(graph, command_id)
        if command is None:
            raise KeyError(f"Unknown Super Multi Agent command '{command_id}'")
        previous = command.status
        target_status = new_status or (
            "overridden" if kind not in {"deny", "stop"} else "cancelled"
        )
        truth = ActionTruthRecord(
            turn_id=graph.turn_id or graph.run_id,
            session_id=graph.session_id,
            project_id=graph.project_id,
            states=[
                ActionTruthEntry(
                    state="attempted",
                    description=f"{actor_type} override {kind}: {reason}",
                    metadata={
                        "super_multi_agent_run_id": graph.run_id,
                        "command_id": command_id,
                    },
                )
            ],
            summary=f"Command override recorded: {kind}.",
        ).to_dict()
        override = SuperCommandOverride(
            override_id=f"smo_{uuid4().hex}",
            run_id=graph.run_id,
            command_id=command_id,
            actor_type=actor_type,
            actor_id=actor_id,
            kind=kind,
            reason=reason,
            previous_status=previous,
            new_status=target_status,
            action_truth=truth,
        )
        command = replace(
            command,
            status=target_status,
            override=override,
            finished_at=command.finished_at or _utc_now(),
        )
        graph = self._replace_command(graph, command)
        graph = replace(graph, updated_at=_utc_now())
        graph = self._save(graph)
        return {"run": graph.to_dict(), "override": override.to_dict()}

    def pause_graph(
        self,
        user_id: str,
        run_id: str,
        *,
        actor_id: str = "user",
        reason: str = "User paused the Super graph.",
    ) -> Dict[str, Any]:
        return self._priority_control(
            user_id,
            run_id,
            kind="pause_lane",
            actor_id=actor_id,
            reason=reason,
            graph_status="blocked",
            lease_status="revoked",
        )

    def stop_graph(
        self,
        user_id: str,
        run_id: str,
        *,
        actor_id: str = "user",
        reason: str = "User stopped the Super graph.",
    ) -> Dict[str, Any]:
        return self._priority_control(
            user_id,
            run_id,
            kind="stop_lane",
            actor_id=actor_id,
            reason=reason,
            graph_status="policy_stopped",
            lease_status="revoked",
        )

    def retry_command(
        self,
        user_id: str,
        run_id: str,
        command_id: str,
    ) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        command = self._command_by_id(graph, command_id)
        if command is None:
            raise KeyError(f"Unknown Super Multi Agent command '{command_id}'")
        return {
            "run": graph.to_dict(),
            "retry_candidate": command.to_dict(),
            "safe_to_replay": command.status in {"failed", "blocked", "expired"},
        }

    def recover_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        graph = SuperMultiAgentRunGraph.from_dict(
            self.expire_leases(user_id, run_id)["run"]
        )
        if graph.status in {"policy_stopped", "cancelled"}:
            graph = replace(graph, updated_at=_utc_now())
        elif any(command.status == "expired" for command in graph.command_ledger):
            graph = replace(graph, status="blocked", updated_at=_utc_now())
        else:
            graph = replace(graph, status="active", updated_at=_utc_now())
        graph = self.synthesize_graph(graph)
        graph = self._save(graph)
        return {"run": graph.to_dict()}

    def verify_graph(
        self,
        graph: SuperMultiAgentRunGraph,
    ) -> SuperMultiAgentRunGraph:
        passed = 0
        failed = 0
        blocked = 0
        unverified = 0
        evidence: List[str] = []
        for command in graph.command_ledger:
            if command.kind == "verify" and command.status == "complete":
                passed += 1
                evidence.append(command.command_id)
            elif command.status == "failed":
                failed += 1
            elif command.status in {"blocked", "rejected"}:
                blocked += 1
            elif command.status not in _TERMINAL_COMMAND_STATUSES:
                unverified += 1
        for worker in [*graph.worker_nodes, *graph.reviewer_nodes]:
            output = _dict(worker.output)
            if worker.role == "reviewer" and worker.status == "complete":
                passed += 1
                evidence.append(worker.agent_id)
            elif worker.status == "failed":
                failed += 1
            elif worker.status == "blocked":
                blocked += 1
            elif worker.status != "complete":
                unverified += 1
            for item in _list(output.get("verification_results")):
                if isinstance(item, Mapping) and _text(
                    item.get("result") or item.get("status")
                ).lower() in {"passed", "pass", "verified", "complete", "success"}:
                    passed += 1
                    evidence.append(_text(item.get("verification_id")) or worker.agent_id)
        return replace(
            graph,
            verification=SuperVerificationSummary(
                passed_count=passed,
                failed_count=failed,
                blocked_count=blocked,
                unverified_count=unverified,
                evidence_refs=evidence,
                notes="Derived from command states and reviewer outputs.",
            ),
            status="verifying" if graph.status not in {"policy_stopped"} else graph.status,
            updated_at=_utc_now(),
        )

    def synthesize_graph(
        self,
        graph: SuperMultiAgentRunGraph,
        *,
        owner_synthesizer: SuperOwnerSynthesizer | None = None,
    ) -> SuperMultiAgentRunGraph:
        if callable(owner_synthesizer):
            try:
                payload = owner_synthesizer(graph=graph.to_dict())
                if isinstance(payload, Mapping):
                    synthesis = SuperSynthesis.from_dict(payload)
                    status = self._terminal_status(graph, synthesis)
                    action_truth = self._graph_action_truth(graph, synthesis, status)
                    return replace(
                        graph,
                        status=status,
                        synthesis=synthesis,
                        action_truth=action_truth,
                        response_resources=self._response_resources(graph),
                        updated_at=_utc_now(),
                    )
            except TypeError:
                payload = owner_synthesizer(graph.to_dict())
                if isinstance(payload, Mapping):
                    synthesis = SuperSynthesis.from_dict(payload)
                    status = self._terminal_status(graph, synthesis)
                    action_truth = self._graph_action_truth(graph, synthesis, status)
                    return replace(
                        graph,
                        status=status,
                        synthesis=synthesis,
                        action_truth=action_truth,
                        response_resources=self._response_resources(graph),
                        updated_at=_utc_now(),
                    )

        synthesis = self._default_synthesis(graph)
        status = self._terminal_status(graph, synthesis)
        action_truth = self._graph_action_truth(graph, synthesis, status)
        final_graph = replace(
            graph,
            status=status,
            synthesis=synthesis,
            action_truth=action_truth,
            response_resources=self._response_resources(graph),
            updated_at=_utc_now(),
        )
        return final_graph

    def record_command_result(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        *,
        status: str,
        consume_budget: bool,
    ) -> SuperMultiAgentRunGraph:
        return self.release_lease(
            graph,
            command,
            terminal_status=status,
            consume_budget=consume_budget,
        )

    def resolve_conflict(
        self,
        user_id: str,
        run_id: str,
        conflict_id: str,
        *,
        resolution: str,
        command_id: str | None = None,
    ) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        conflicts = []
        resolved = None
        for conflict in graph.conflicts:
            if conflict.conflict_id == conflict_id:
                resolved = replace(
                    conflict,
                    resolution=resolution,
                    resolved_by_command_id=command_id,
                    resolved_at=_utc_now(),
                )
                conflicts.append(resolved)
            else:
                conflicts.append(conflict)
        if resolved is None:
            raise KeyError(f"Unknown Super Multi Agent conflict '{conflict_id}'")
        graph = self._save(replace(graph, conflicts=conflicts, updated_at=_utc_now()))
        return {"run": graph.to_dict(), "conflict": resolved.to_dict()}

    def synthesize_lane(
        self,
        user_id: str,
        run_id: str,
        owner_id: str,
    ) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        owner = self._owner_by_id(graph, owner_id)
        descendants = [
            node.to_dict()
            for node in [*graph.worker_nodes, *graph.reviewer_nodes]
            if owner_id in node.owner_path
        ]
        return {"run": graph.to_dict(), "owner": owner.to_dict(), "descendants": descendants}

    # ------------------------------------------------------------------
    # Execution internals
    # ------------------------------------------------------------------

    def _execute_command_spec(
        self,
        graph: SuperMultiAgentRunGraph,
        *,
        issuer: SuperOwnerNode,
        scope: SuperAuthorityScope,
        spec: Mapping[str, Any],
        context: Mapping[str, Any],
        child_query_runner: SuperChildQueryRunner,
        root_command_id: str | None,
        parent_command_id: str | None,
    ) -> SuperMultiAgentRunGraph:
        command = self._command_from_spec(
            graph,
            issuer=issuer,
            spec=spec,
            root_command_id=root_command_id,
            parent_command_id=parent_command_id,
        )
        graph, command, created = self.propose_command(
            graph,
            command,
            issuer_scope=scope,
        )
        if not created:
            return graph
        if command.status != "accepted":
            return graph

        if command.kind in _LEASED_COMMAND_KINDS:
            graph, leased = self.acquire_lease(
                graph,
                command,
                scope=scope,
                lease_seconds=int(_dict(spec).get("lease_seconds") or 300),
            )
            if leased is None:
                return graph
            command = leased

        if command.kind == "spawn_owner":
            return self._execute_spawn_owner(
                graph,
                command=command,
                issuer=issuer,
                scope=scope,
                spec=spec,
                context=context,
                child_query_runner=child_query_runner,
            )
        if command.kind in {
            "spawn_worker",
            "spawn_reviewer",
            "delegate_task",
            "inspect_resource",
            "mutate_resource",
            "create_tool",
            "use_tool",
            "use_store",
            "verify",
        }:
            return self._execute_worker_command(
                graph,
                command=command,
                issuer=issuer,
                scope=scope,
                spec=spec,
                context=context,
                child_query_runner=child_query_runner,
            )
        if command.kind in {"pause_lane", "stop_lane"}:
            status = "paused" if command.kind == "pause_lane" else "stopped"
            graph = self._set_owner_status(graph, command.target_agent_id, status)
            return self.release_lease(
                graph,
                command,
                terminal_status="complete",
                consume_budget=False,
            )
        if command.kind in {"synthesize", "ask_user"}:
            terminal = "blocked" if command.kind == "ask_user" else "complete"
            return self.release_lease(
                graph,
                command,
                terminal_status=terminal,
                consume_budget=False,
            )
        return self._reject_existing_command(
            graph,
            command,
            code="unsupported_command",
            message=f"Unsupported Super Multi Agent command kind: {command.kind}.",
        )

    def _execute_spawn_owner(
        self,
        graph: SuperMultiAgentRunGraph,
        *,
        command: SuperCommand,
        issuer: SuperOwnerNode,
        scope: SuperAuthorityScope,
        spec: Mapping[str, Any],
        context: Mapping[str, Any],
        child_query_runner: SuperChildQueryRunner,
    ) -> SuperMultiAgentRunGraph:
        agent_id = _text(spec.get("agent_id")) or f"{graph.run_id}.owner.{len(graph.owner_nodes)}"
        child_scope = self._child_scope(
            graph,
            parent_scope=scope,
            agent_id=agent_id,
            owner_path=[*issuer.owner_path, agent_id],
            spawn_depth=issuer.spawn_depth + 1,
            spec=spec,
        )
        owner = SuperOwnerNode(
            agent_id=agent_id,
            run_id=graph.run_id,
            parent_agent_id=issuer.agent_id,
            owner_path=[*issuer.owner_path, agent_id],
            spawn_depth=issuer.spawn_depth + 1,
            heading=_text(spec.get("heading")) or f"Owner {len(graph.owner_nodes)}",
            objective=command.objective,
            assignment_reason=command.rationale
            or "Parent owner spawned a bounded recursive owner.",
            model_token=_text(spec.get("model_token")) or issuer.model_token,
            model_selection_source=_text(
                spec.get("model_selection_source"),
                "owner_choice",
            ),
            status="active",
            authority_scope_id=child_scope.scope_id,
            budget_slice=child_scope.budget_slice,
            started_at=_utc_now(),
        )
        owners = [
            replace(
                existing,
                child_agent_ids=[*existing.child_agent_ids, agent_id],
                active_command_ids=[
                    *existing.active_command_ids,
                    command.command_id,
                ],
            )
            if existing.agent_id == issuer.agent_id
            else existing
            for existing in graph.owner_nodes
        ]
        graph = replace(
            graph,
            owner_nodes=[*owners, owner],
            authority_scopes=[*graph.authority_scopes, child_scope],
            updated_at=_utc_now(),
        )
        for child_spec in self._normalize_command_specs(spec.get("child_commands")):
            graph = self._execute_command_spec(
                graph,
                issuer=owner,
                scope=child_scope,
                spec=child_spec,
                context=context,
                child_query_runner=child_query_runner,
                root_command_id=command.root_command_id or command.command_id,
                parent_command_id=command.command_id,
            )
        owner = self._owner_by_id(graph, agent_id)
        graph = self._replace_owner(
            graph,
            replace(
                owner,
                status="complete",
                finished_at=_utc_now(),
                action_truth=self._owner_truth(graph, owner, "complete"),
            ),
        )
        return self.release_lease(
            graph,
            command,
            terminal_status="complete",
            consume_budget=False,
        )

    def _execute_worker_command(
        self,
        graph: SuperMultiAgentRunGraph,
        *,
        command: SuperCommand,
        issuer: SuperOwnerNode,
        scope: SuperAuthorityScope,
        spec: Mapping[str, Any],
        context: Mapping[str, Any],
        child_query_runner: SuperChildQueryRunner,
    ) -> SuperMultiAgentRunGraph:
        role = "reviewer" if command.kind in {"spawn_reviewer", "verify"} else "worker"
        agent_id = _text(spec.get("agent_id")) or f"{graph.run_id}.{role}.{len(graph.worker_nodes) + len(graph.reviewer_nodes) + 1}"
        node = SuperWorkerNode(
            agent_id=agent_id,
            run_id=graph.run_id,
            parent_agent_id=issuer.agent_id,
            owner_path=list(issuer.owner_path),
            role=role,
            heading=_text(spec.get("heading")) or (
                "Verification Reviewer" if role == "reviewer" else "Worker"
            ),
            task=command.objective,
            command_id=command.command_id,
            status="active",
            model_token=_text(spec.get("model_token")) or issuer.model_token,
            started_at=_utc_now(),
        )
        try:
            payload = child_query_runner(
                self._worker_prompt(graph, command, node),
                self._worker_context(graph, command, node, scope, context),
            )
            output = self._worker_output(node, payload)
            status = _text(output.get("status"), "complete").lower()
            if status not in {"complete", "blocked", "failed", "cancelled", "noop"}:
                status = "complete"
            node = replace(
                node,
                status=status,
                output=output,
                action_truth=normalize_action_truth_record(output.get("action_truth")),
                finished_at=_utc_now(),
            )
        except Exception as exc:
            output = self._failed_worker_output(node, _short(exc))
            node = replace(
                node,
                status="failed",
                output=output,
                action_truth=normalize_action_truth_record(output.get("action_truth")),
                finished_at=_utc_now(),
            )
        graph = self._append_worker_node(graph, node)
        command_status = "complete" if node.status == "complete" else node.status
        return self.release_lease(
            graph,
            command,
            terminal_status=command_status,
            consume_budget=True,
        )

    # ------------------------------------------------------------------
    # Validation and governance
    # ------------------------------------------------------------------

    def _validate_command(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        scope: SuperAuthorityScope,
    ) -> SuperCommandRejection | None:
        issuer = self._owner_by_id_or_none(graph, command.issuer_agent_id)
        if issuer is None or issuer.status not in {"active", "commanding", "waiting"}:
            return self._rejection(
                "invalid_identity",
                "Issuer is not an active owner in this Super graph.",
            )
        if command.kind not in SUPER_COMMAND_KINDS:
            return self._rejection("unsupported_command", "Unsupported command kind.")
        if len(graph.command_ledger) >= graph.runtime_limits.max_commands_total:
            return self._rejection(
                "budget_exhausted",
                "Command limit has been reached for this Super graph.",
            )
        if graph.status in {"policy_stopped", "cancelled"}:
            return self._rejection(
                "nonstop_stopped",
                "The Super graph is stopped and cannot schedule new commands.",
                recoverable=False,
            )
        if (
            scope.confirmation_required
            and command.kind not in _CONFIRMATION_SAFE_COMMAND_KINDS
        ):
            return self._rejection(
                "confirmation_required",
                "Command requires user confirmation before Super Multi Agent execution.",
                recoverable=True,
                required_user_action="Approve, edit, or skip the proposed command.",
            )
        if command.kind == "spawn_owner":
            next_depth = issuer.spawn_depth + 1
            if next_depth > graph.runtime_limits.max_owner_depth:
                return self._rejection(
                    "recursive_depth_exceeded",
                    "Owner depth limit would be exceeded.",
                    recoverable=True,
                )
            target = _text(command.target_agent_id)
            if target and target in issuer.owner_path:
                return self._rejection(
                    "recursive_loop",
                    "Command would create an owner-path cycle.",
                    recoverable=False,
                )
            if len(graph.owner_nodes) >= graph.runtime_limits.max_owner_nodes_total:
                return self._rejection(
                    "budget_exhausted",
                    "Owner-node limit has been reached.",
                    recoverable=True,
                )
        required_capabilities = set(command.required_capabilities)
        available_capabilities = set(scope.capability_selection)
        missing_capabilities = sorted(required_capabilities - available_capabilities)
        if missing_capabilities:
            return self._rejection(
                "capability_not_selected",
                "Command requires unselected capability: "
                + ", ".join(missing_capabilities),
                recoverable=True,
                required_user_action="Enable the missing capability or edit the command.",
            )
        missing_tools = sorted(set(command.required_tool_ids) - set(scope.allowed_tool_ids))
        if missing_tools:
            return self._rejection(
                "tool_not_allowed",
                "Command requires tools outside inherited authority: "
                + ", ".join(missing_tools),
                recoverable=True,
            )
        if not self._resources_subset(
            command.resource_read_refs,
            scope.resource_read_refs + scope.resource_write_refs,
        ):
            return self._rejection(
                "resource_not_in_scope",
                "Command reads resources outside inherited authority.",
                recoverable=True,
            )
        if not self._resources_subset(command.resource_write_refs, scope.resource_write_refs):
            return self._rejection(
                "resource_not_in_scope",
                "Command writes resources outside inherited authority.",
                recoverable=True,
            )
        if self._budget_exceeded(graph, scope, command):
            return self._rejection(
                "budget_overcommit",
                "Command budget reservation would overcommit the graph or lane.",
                recoverable=True,
            )
        conflict = self._blocking_conflict(graph, command)
        if conflict is not None:
            graph_conflict = conflict.to_dict()
            return self._rejection(
                "conflict_blocked",
                _text(graph_conflict.get("reason")) or "Command conflict is blocking.",
                recoverable=True,
            )
        return None

    def _blocking_conflict(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
    ) -> SuperCommandConflict | None:
        duplicate = self._duplicate_objective_conflict(graph, command)
        if duplicate is not None:
            return duplicate
        active_leases = [lease for lease in graph.leases if lease.status == "active"]
        wanted_locks = self._locks_for_command(command)
        for lease in active_leases:
            existing_command = self._command_by_id(graph, lease.command_id)
            if existing_command is None:
                continue
            for wanted in wanted_locks:
                for existing in lease.resource_locks:
                    if (
                        wanted.resource_ref
                        and wanted.resource_ref == existing.resource_ref
                        and "write" in {wanted.mode, existing.mode}
                    ):
                        kind = (
                            "tool_mutation_overlap"
                            if wanted.mode == "tool" or existing.mode == "tool"
                            else "store_install_overlap"
                            if wanted.mode == "package" or existing.mode == "package"
                            else "same_resource_write"
                        )
                        conflict = SuperCommandConflict(
                            conflict_id=f"smc_{uuid4().hex}",
                            run_id=graph.run_id,
                            kind=kind,
                            command_ids=[existing_command.command_id, command.command_id],
                            resource_refs=[
                                {"ref": wanted.resource_ref, "kind": wanted.mode}
                            ],
                            severity="blocking",
                            resolution="reject_lower_priority",
                            reason=(
                                f"Active command {existing_command.command_id} already "
                                f"holds {wanted.resource_ref}."
                            ),
                            created_at=_utc_now(),
                        )
                        object.__setattr__(
                            self,
                            "_last_conflict",
                            conflict,
                        )
                        return conflict
        object.__setattr__(self, "_last_conflict", None)
        return None

    def _duplicate_objective_conflict(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
    ) -> SuperCommandConflict | None:
        objective_key = _short(command.objective.lower(), limit=160)
        if not objective_key:
            return None
        for existing in graph.command_ledger:
            if existing.status not in {
                "accepted",
                "leased",
                "running",
                "complete",
            }:
                continue
            if existing.kind != command.kind:
                continue
            if existing.issuer_agent_id != command.issuer_agent_id:
                continue
            if _short(existing.objective.lower(), limit=160) != objective_key:
                continue
            conflict = SuperCommandConflict(
                conflict_id=f"smc_{uuid4().hex}",
                run_id=graph.run_id,
                kind="duplicate_objective",
                command_ids=[existing.command_id, command.command_id],
                severity="warning",
                resolution="reject_lower_priority",
                reason="Duplicate command objective would execute the same work twice.",
            )
            object.__setattr__(self, "_last_conflict", conflict)
            return conflict
        return None

    # ------------------------------------------------------------------
    # Helpers: command shapes
    # ------------------------------------------------------------------

    def _command_from_spec(
        self,
        graph: SuperMultiAgentRunGraph,
        *,
        issuer: SuperOwnerNode,
        spec: Mapping[str, Any],
        root_command_id: str | None,
        parent_command_id: str | None,
    ) -> SuperCommand:
        kind = _text(spec.get("kind") or spec.get("command_kind"), "delegate_task").lower()
        if kind == "worker":
            kind = "spawn_worker"
        if kind == "reviewer":
            kind = "spawn_reviewer"
        objective = _text(spec.get("objective") or spec.get("bounded_task") or spec.get("task"))
        if not objective:
            objective = "Perform a bounded Super Multi Agent command."
        command_id = _text(spec.get("command_id")) or f"smcmd_{uuid4().hex}"
        reservation = SuperBudgetSlice.from_dict(spec.get("budget_reservation"))
        idempotency = _text(spec.get("idempotency_key")) or self._idempotency_key(
            graph.run_id,
            issuer.agent_id,
            kind,
            objective,
            reservation,
            spec,
        )
        return SuperCommand(
            command_id=command_id,
            run_id=graph.run_id,
            root_command_id=root_command_id,
            parent_command_id=parent_command_id,
            issuer_agent_id=issuer.agent_id,
            target_agent_id=_text(spec.get("target_agent_id")) or None,
            target_scope_id=_text(spec.get("target_scope_id")) or None,
            kind=kind,
            status="proposed",
            priority=max(0, min(int(spec.get("priority", 50) or 50), 100)),
            objective=objective,
            rationale=_text(spec.get("rationale") or spec.get("assignment_reason")),
            expected_output=_dict(spec.get("expected_output")),
            required_capabilities=normalize_capability_selection(
                spec.get("required_capabilities")
            ),
            required_tool_ids=_strings(spec.get("required_tool_ids")),
            resource_read_refs=_resources(spec.get("resource_read_refs")),
            resource_write_refs=_resources(spec.get("resource_write_refs")),
            budget_reservation=reservation,
            idempotency_key=idempotency,
            conflict_group=_text(spec.get("conflict_group")) or None,
            created_at=_utc_now(),
            expires_at=_text(spec.get("expires_at")) or None,
        )

    def _normalize_command_specs(self, value: Any) -> List[Dict[str, Any]]:
        if isinstance(value, Mapping):
            value = value.get("commands") or value.get("children") or value.get("tasks") or []
        rows: List[Dict[str, Any]] = []
        for item in _list(value):
            if not isinstance(item, Mapping):
                continue
            spec = dict(item)
            kind = _text(spec.get("kind") or spec.get("command_kind"), "delegate_task").lower()
            if kind == "worker":
                kind = "spawn_worker"
            if kind == "reviewer":
                kind = "spawn_reviewer"
            spec["kind"] = kind if kind in SUPER_COMMAND_KINDS else "delegate_task"
            objective = _text(
                spec.get("objective")
                or spec.get("bounded_task")
                or spec.get("task")
                or spec.get("heading")
            )
            if not objective:
                continue
            spec["objective"] = objective
            rows.append(spec)
        return rows

    def _idempotency_key(
        self,
        run_id: str,
        issuer_id: str,
        kind: str,
        objective: str,
        reservation: SuperBudgetSlice,
        spec: Mapping[str, Any],
    ) -> str:
        nonce = _text(spec.get("nonce") or spec.get("client_nonce"))
        material = "|".join(
            [
                run_id,
                issuer_id,
                kind,
                objective,
                str(reservation.to_dict()),
                nonce,
            ]
        )
        return "smik_" + sha256(material.encode("utf-8")).hexdigest()[:32]

    def _material_key(self, command: SuperCommand) -> str:
        material = {
            "issuer": command.issuer_agent_id,
            "kind": command.kind,
            "objective": command.objective,
            "required_capabilities": sorted(command.required_capabilities),
            "required_tool_ids": sorted(command.required_tool_ids),
            "resource_read_refs": sorted(_resource_key(item) for item in command.resource_read_refs),
            "resource_write_refs": sorted(_resource_key(item) for item in command.resource_write_refs),
            "budget": command.budget_reservation.to_dict(),
        }
        return sha256(str(material).encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------
    # Helpers: scopes, budget, conflicts
    # ------------------------------------------------------------------

    def _child_scope(
        self,
        graph: SuperMultiAgentRunGraph,
        *,
        parent_scope: SuperAuthorityScope,
        agent_id: str,
        owner_path: List[str],
        spawn_depth: int,
        spec: Mapping[str, Any],
    ) -> SuperAuthorityScope:
        child_capabilities = normalize_capability_selection(
            spec.get("child_capability_selection")
            if "child_capability_selection" in spec
            else parent_scope.capability_selection
        )
        child_capabilities = [
            item for item in child_capabilities if item in parent_scope.capability_selection
        ]
        allowed_tools = _strings(
            spec.get("child_allowed_tool_ids")
            if "child_allowed_tool_ids" in spec
            else parent_scope.allowed_tool_ids
        )
        allowed_tools = [
            item for item in allowed_tools if item in set(parent_scope.allowed_tool_ids)
        ]
        read_refs = self._bounded_resources(
            spec.get("child_resource_read_refs"),
            parent_scope.resource_read_refs + parent_scope.resource_write_refs,
            default=parent_scope.resource_read_refs,
        )
        write_refs = self._bounded_resources(
            spec.get("child_resource_write_refs"),
            parent_scope.resource_write_refs,
            default=parent_scope.resource_write_refs,
        )
        package_refs = self._bounded_resources(
            spec.get("child_package_refs"),
            parent_scope.package_refs,
            default=parent_scope.package_refs,
        )
        memory_scope = normalize_memory_scope(
            spec.get("child_memory_scope") or parent_scope.memory_scope
        )
        if parent_scope.memory_scope == "conversation" and memory_scope != "conversation":
            memory_scope = "conversation"
        access_scope = normalize_access_scope(
            spec.get("child_access_scope") or parent_scope.access_scope
        )
        if parent_scope.access_scope == "project" and access_scope == "workspace":
            access_scope = "project"
        budget_slice = self._bounded_budget(
            SuperBudgetSlice.from_dict(spec.get("child_budget_slice")),
            parent_scope.budget_slice,
        )
        return SuperAuthorityScope(
            scope_id=f"{agent_id}.scope",
            run_id=graph.run_id,
            agent_id=agent_id,
            parent_scope_id=parent_scope.scope_id,
            user_id=graph.user_id,
            project_id=graph.project_id,
            session_id=graph.session_id,
            turn_id=graph.turn_id,
            nonstop_run_id=graph.nonstop_run_id,
            owner_path=owner_path,
            spawn_depth=spawn_depth,
            capability_selection=child_capabilities,
            allowed_tool_ids=allowed_tools,
            memory_scope=memory_scope,
            access_scope=access_scope,
            control_policy=parent_scope.control_policy,
            resource_read_refs=read_refs,
            resource_write_refs=write_refs,
            package_refs=package_refs,
            budget_slice=budget_slice,
            confirmation_required=bool(
                parent_scope.confirmation_required
                or spec.get("child_confirmation_required", False)
            ),
            expires_at=_text(spec.get("child_expires_at")) or parent_scope.expires_at,
        )

    def _bounded_budget(
        self,
        requested: SuperBudgetSlice,
        parent: SuperBudgetSlice,
    ) -> SuperBudgetSlice:
        return SuperBudgetSlice(
            max_model_calls=min(requested.max_model_calls, parent.max_model_calls),
            max_tool_calls=self._min_optional(
                requested.max_tool_calls,
                parent.max_tool_calls,
            ),
            max_cost_usd=self._min_optional_float(
                requested.max_cost_usd,
                parent.max_cost_usd,
            ),
            max_wall_time_seconds=self._min_optional(
                requested.max_wall_time_seconds,
                parent.max_wall_time_seconds,
            ),
        )

    def _min_optional(self, child: int | None, parent: int | None) -> int | None:
        if child is None:
            return parent
        if parent is None:
            return child
        return min(child, parent)

    def _min_optional_float(
        self,
        child: float | None,
        parent: float | None,
    ) -> float | None:
        if child is None:
            return parent
        if parent is None:
            return child
        return min(child, parent)

    def _bounded_resources(
        self,
        requested_value: Any,
        allowed_value: Sequence[Mapping[str, Any]],
        *,
        default: Sequence[Mapping[str, Any]],
    ) -> List[Dict[str, Any]]:
        if requested_value is None:
            return [dict(item) for item in default]
        requested = _resources(requested_value)
        allowed = {_resource_key(item) for item in allowed_value}
        return [item for item in requested if _resource_key(item) in allowed]

    def _resources_subset(
        self,
        requested_value: Sequence[Mapping[str, Any]],
        allowed_value: Sequence[Mapping[str, Any]],
    ) -> bool:
        requested = {_resource_key(item) for item in requested_value if _resource_key(item)}
        if not requested:
            return True
        allowed = {_resource_key(item) for item in allowed_value if _resource_key(item)}
        return requested.issubset(allowed)

    def _budget_exceeded(
        self,
        graph: SuperMultiAgentRunGraph,
        scope: SuperAuthorityScope,
        command: SuperCommand,
    ) -> bool:
        reservation = _budget_model_calls(command.budget_reservation)
        if reservation > scope.budget_slice.max_model_calls:
            return True
        graph_limit = graph.runtime_limits.max_model_calls
        if graph_limit is None:
            return False
        planned_total = (
            graph.budget.model_calls_used
            + graph.budget.model_calls_reserved
            + reservation
        )
        return planned_total > graph_limit

    def _reserve_budget(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
    ) -> SuperMultiAgentRunGraph:
        reservation = _budget_model_calls(command.budget_reservation)
        budget = replace(
            graph.budget,
            model_calls_reserved=graph.budget.model_calls_reserved + reservation,
        )
        return replace(graph, budget=budget, updated_at=_utc_now())

    def _release_budget(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        *,
        consume: bool,
    ) -> SuperMultiAgentRunGraph:
        reservation = _budget_model_calls(command.budget_reservation)
        used = graph.budget.model_calls_used + (reservation if consume else 0)
        budget = replace(
            graph.budget,
            model_calls_reserved=max(
                0,
                graph.budget.model_calls_reserved - reservation,
            ),
            model_calls_used=used,
        )
        status = graph.status
        if (
            graph.runtime_limits.max_model_calls is not None
            and used >= graph.runtime_limits.max_model_calls
            and any(
                command.status not in _TERMINAL_COMMAND_STATUSES
                for command in graph.command_ledger
            )
        ):
            status = "budget_exhausted"
            budget = replace(budget, blocked_reason="Super graph model-call budget exhausted.")
        return replace(graph, budget=budget, status=status, updated_at=_utc_now())

    def _locks_for_command(self, command: SuperCommand) -> List[SuperResourceLock]:
        locks: List[SuperResourceLock] = []
        for item in command.resource_write_refs:
            ref = _resource_key(item)
            if ref:
                locks.append(
                    SuperResourceLock(
                        resource_ref=ref,
                        mode="write",
                        reason=command.kind,
                    )
                )
        if command.kind in _TOOL_MUTATION_KINDS:
            tool_ids = command.required_tool_ids or [
                _resource_key(item) for item in command.resource_write_refs
            ]
            for tool_id in tool_ids:
                if tool_id:
                    locks.append(
                        SuperResourceLock(
                            resource_ref=f"tool:{tool_id}",
                            mode="tool",
                            reason=command.kind,
                        )
                    )
        if command.kind in _STORE_MUTATION_KINDS:
            for item in command.resource_write_refs or command.resource_read_refs:
                ref = _resource_key(item)
                if ref:
                    locks.append(
                        SuperResourceLock(
                            resource_ref=f"package:{ref}",
                            mode="package",
                            reason=command.kind,
                        )
                    )
        return locks

    # ------------------------------------------------------------------
    # Helpers: output and synthesis
    # ------------------------------------------------------------------

    def _worker_prompt(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        node: SuperWorkerNode,
    ) -> str:
        return (
            f"Super Multi Agent {node.role} command for objective: {graph.owner_nodes[0].objective}\n"
            f"Command: {command.objective}\n"
            f"Command id: {command.command_id}\n"
            f"Expected output: {command.expected_output or {'kind': 'analysis'}}\n"
            "You are a bounded Super Multi Agent lane. Stay inside inherited "
            "capability, budget, memory, access, resource, and confirmation scope. "
            "Return inspectable work, verification, blocked reason, or failure truth."
        )

    def _worker_context(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        node: SuperWorkerNode,
        scope: SuperAuthorityScope,
        context: Mapping[str, Any],
    ) -> Dict[str, Any]:
        captured = {
            **_dict(context.get("captured_turn_context")),
            "schema": "forge_captured_turn_context_v1",
            "project_id": graph.project_id,
            "session_id": graph.session_id,
            "selected_model_token": node.model_token,
            "taskation_mode": "single_agent",
            "agent_structure": "single_agent",
            "capability_selection": list(scope.capability_selection),
            "continuation_mode": graph.continuation_mode,
            "control_policy": graph.control_policy,
            "memory_scope": scope.memory_scope,
            "access_scope": scope.access_scope,
            "super_multi_agent_parent_run_id": graph.run_id,
            "super_multi_agent_command_id": command.command_id,
            "super_multi_agent_owner_id": node.parent_agent_id,
            "super_multi_agent_child_role": node.role,
            "super_multi_agent_spawn_depth": len(node.owner_path) - 1,
        }
        session_overrides = {
            **_dict(context.get("session_overrides")),
            "selected_model_token": node.model_token,
            "capability_selection": list(scope.capability_selection),
            "continuation_mode": graph.continuation_mode,
            "control_policy": graph.control_policy,
            "taskation_mode": "single_agent",
            "memory_scope": scope.memory_scope,
            "access_scope": scope.access_scope,
        }
        return {
            **dict(context),
            "selected_model_token": node.model_token,
            "project_id": graph.project_id,
            "session_id": graph.session_id,
            "taskation_mode": "single_agent",
            "agent_structure": "single_agent",
            "capability_selection": list(scope.capability_selection),
            "continuation_mode": graph.continuation_mode,
            "control_policy": graph.control_policy,
            "memory_scope": scope.memory_scope,
            "access_scope": scope.access_scope,
            "selected_tool_ids": list(command.required_tool_ids or scope.allowed_tool_ids),
            "selected_file_refs": [
                _resource_key(item)
                for item in command.resource_read_refs + command.resource_write_refs
                if _resource_key(item)
            ],
            "super_multi_agent_parent_run_id": graph.run_id,
            "super_multi_agent_command_id": command.command_id,
            "super_multi_agent_owner_id": node.parent_agent_id,
            "super_multi_agent_child_task_id": node.agent_id,
            "super_multi_agent_child_role": node.role,
            "super_multi_agent_spawn_depth": len(node.owner_path) - 1,
            "captured_turn_context": captured,
            "session_overrides": session_overrides,
            "persist_session_exchange": False,
        }

    def _worker_output(
        self,
        node: SuperWorkerNode,
        payload: Mapping[str, Any],
    ) -> Dict[str, Any]:
        source = _dict(payload)
        status = _text(source.get("status"), "complete").lower()
        if status in {"success", "succeeded", "ok"}:
            status = "complete"
        if status not in {"complete", "blocked", "failed", "cancelled", "noop"}:
            status = "complete"
        public_text = _text(source.get("public_text") or source.get("response"))
        action_truth = normalize_action_truth_record(source.get("action_truth"))
        if not action_truth:
            action_truth = self._node_truth(
                node,
                state="attempted" if status == "complete" else status,
                summary=public_text or f"{node.heading} returned {status}.",
            )
        resources = self._resources_from_payload(node, source)
        verification = self._verification_from_payload(node, source)
        return {
            "schema": "multi_agent_child_result_v1",
            "child_task_id": node.agent_id,
            "agent_id": node.agent_id,
            "status": status,
            "summary": public_text
            or _text(source.get("summary"))
            or f"{node.heading} {status}.",
            "artifacts": [
                item for item in resources if _text(item.get("kind")) in {"file", "artifact"}
            ],
            "patches": [item for item in resources if _text(item.get("kind")) == "patch"],
            "reports": [
                item
                for item in resources
                if _text(item.get("kind")) in {"report", "analysis"}
            ],
            "verification_results": verification,
            "tool_outputs": self._tool_outputs_from_payload(source),
            "action_truth": action_truth,
            "blocked_reason": _text(source.get("blocked_reason")) or None,
            "failed_reason": _text(source.get("failed_reason")) or None,
            "noop_reasoning": _text(source.get("noop_reasoning")) or None,
            "next_recommendation": _text(source.get("next_recommendation")) or None,
            "completed_at": _utc_now(),
        }

    def _resources_from_payload(
        self,
        node: SuperWorkerNode,
        payload: Mapping[str, Any],
    ) -> List[Dict[str, Any]]:
        resources: List[Dict[str, Any]] = []
        irb = _dict(payload.get("irb") or payload.get("response_interaction"))
        for item in _list(irb.get("resources")):
            if isinstance(item, Mapping):
                resources.append(dict(item))
        for item in _list(payload.get("response_resources")):
            if isinstance(item, Mapping):
                resources.append(dict(item))
        for step in _list(payload.get("steps")):
            if not isinstance(step, Mapping):
                continue
            for observation in _list(step.get("observations")):
                if not isinstance(observation, Mapping):
                    continue
                result = _dict(observation.get("result"))
                file_ref = _text(result.get("file_id") or result.get("path"))
                if file_ref:
                    resources.append(
                        {
                            "resource_id": f"file.{file_ref}",
                            "kind": "file",
                            "label": file_ref.rsplit("/", 1)[-1] or file_ref,
                            "status": "available",
                            "metadata": {"source_super_agent": node.agent_id},
                        }
                    )
        if not resources:
            public_text = _text(payload.get("public_text") or payload.get("response"))
            if public_text:
                resources.append(
                    {
                        "resource_id": f"report.{node.agent_id}",
                        "kind": "report",
                        "label": node.heading,
                        "status": "available",
                        "summary": _short(public_text, limit=300),
                        "metadata": {"source_super_agent": node.agent_id},
                    }
                )
        return resources

    def _verification_from_payload(
        self,
        node: SuperWorkerNode,
        payload: Mapping[str, Any],
    ) -> List[Dict[str, Any]]:
        rows = [
            dict(item)
            for item in _list(payload.get("verification_results"))
            if isinstance(item, Mapping)
        ]
        if rows:
            return rows
        truth = normalize_action_truth_record(payload.get("action_truth"))
        results: List[Dict[str, Any]] = []
        for item in _list(truth.get("states")):
            if not isinstance(item, Mapping) or item.get("state") != "verified":
                continue
            results.append(
                {
                    "resource_id": f"verification.{node.agent_id}",
                    "kind": "verification",
                    "label": f"{node.heading} verification",
                    "status": "passed",
                    "verification_id": f"sver_{uuid4().hex}",
                    "target_ref": node.agent_id,
                    "method": "action_truth",
                    "result": "passed",
                    "evidence": [],
                    "notes": _text(item.get("description")) or None,
                }
            )
        return results

    def _tool_outputs_from_payload(self, payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
        outputs: List[Dict[str, Any]] = []
        for step in _list(payload.get("steps")):
            if not isinstance(step, Mapping):
                continue
            for observation in _list(step.get("observations")):
                if not isinstance(observation, Mapping):
                    continue
                tool_name = _text(observation.get("tool_name"))
                if not tool_name:
                    continue
                success = bool(observation.get("success", True))
                outputs.append(
                    {
                        "resource_id": f"tool_output.{tool_name}.{len(outputs) + 1}",
                        "kind": "tool_output",
                        "label": f"{tool_name} output",
                        "status": "passed" if success else "failed",
                        "tool_name": tool_name,
                        "success": success,
                        "result": _dict(observation.get("result")),
                        "error": _text(observation.get("error")) or None,
                        "metadata": {
                            "tool_name": tool_name,
                            "success": success,
                        },
                    }
                )
        return outputs

    def _failed_worker_output(
        self,
        node: SuperWorkerNode,
        reason: str,
    ) -> Dict[str, Any]:
        return {
            "schema": "multi_agent_child_result_v1",
            "child_task_id": node.agent_id,
            "agent_id": node.agent_id,
            "status": "failed",
            "summary": reason,
            "artifacts": [],
            "patches": [],
            "reports": [],
            "verification_results": [],
            "tool_outputs": [],
            "action_truth": self._node_truth(node, state="failed", summary=reason),
            "blocked_reason": None,
            "failed_reason": reason,
            "completed_at": _utc_now(),
        }

    def _node_truth(
        self,
        node: SuperWorkerNode,
        *,
        state: str,
        summary: str,
    ) -> Dict[str, Any]:
        return ActionTruthRecord(
            turn_id=node.agent_id,
            states=[
                ActionTruthEntry(
                    state="planned",
                    description=f"{node.heading}: {node.task}",
                    metadata={
                        "super_multi_agent_run_id": node.run_id,
                        "command_id": node.command_id,
                    },
                ),
                ActionTruthEntry(
                    state=state if state in {"attempted", "verified", "failed", "blocked"} else "attempted",
                    description=summary,
                    metadata={
                        "super_multi_agent_run_id": node.run_id,
                        "command_id": node.command_id,
                    },
                ),
            ],
            summary=summary,
        ).to_dict()

    def _owner_truth(
        self,
        graph: SuperMultiAgentRunGraph,
        owner: SuperOwnerNode,
        state: str,
    ) -> Dict[str, Any]:
        return ActionTruthRecord(
            turn_id=graph.turn_id or graph.run_id,
            session_id=graph.session_id,
            project_id=graph.project_id,
            states=[
                ActionTruthEntry(
                    state="planned",
                    description=f"{owner.heading}: {owner.objective}",
                    metadata={"super_multi_agent_run_id": graph.run_id},
                ),
                ActionTruthEntry(
                    state="attempted" if state == "complete" else "blocked",
                    description=f"{owner.heading} reached {state}.",
                    metadata={
                        "super_multi_agent_run_id": graph.run_id,
                        "owner_id": owner.agent_id,
                    },
                ),
            ],
            summary=f"{owner.heading} {state}.",
        ).to_dict()

    def _default_synthesis(self, graph: SuperMultiAgentRunGraph) -> SuperSynthesis:
        accepted: List[str] = []
        rejected: List[str] = []
        blocked: List[str] = []
        failed: List[str] = []
        expired: List[str] = []
        unverified: List[str] = []
        lines: List[str] = []

        for command in graph.command_ledger:
            ref = command.command_id
            if command.status == "complete":
                accepted.append(ref)
            elif command.status == "rejected":
                rejected.append(ref)
                message = command.rejection.message if command.rejection else ref
                blocked.append(message)
            elif command.status == "blocked":
                blocked.append(ref)
            elif command.status == "failed":
                failed.append(ref)
                rejected.append(ref)
            elif command.status == "expired":
                expired.append(ref)
                blocked.append(f"{ref}: lease expired")
            elif command.status not in _TERMINAL_COMMAND_STATUSES:
                unverified.append(ref)

        for node in [*graph.worker_nodes, *graph.reviewer_nodes]:
            output = _dict(node.output)
            summary = _text(output.get("summary"))
            if summary:
                lines.append(f"{node.heading}: {summary}")
            if node.status == "complete":
                accepted.append(node.agent_id)
            elif node.status == "blocked":
                blocked.append(_text(output.get("blocked_reason")) or node.agent_id)
            elif node.status == "failed":
                failed.append(_text(output.get("failed_reason")) or node.agent_id)
                rejected.append(node.agent_id)
            elif node.status != "noop":
                unverified.append(node.agent_id)

        if not lines:
            lines.append("Super Multi Agent command governance completed with no worker output.")

        if expired:
            next_recommendation = "Recover or retry expired command leases before continuing."
        elif blocked:
            next_recommendation = "Resolve blocked commands or adjust authority scope."
        elif failed:
            next_recommendation = "Retry or replace failed lanes before relying on the synthesis."
        elif unverified:
            next_recommendation = "Verify unverified Super lanes before treating them as durable truth."
        else:
            next_recommendation = "Continue from the governed Super Multi Agent synthesis."

        return SuperSynthesis(
            summary=_short(" ".join(lines[:6]), limit=700),
            user_visible_result=_short(" ".join(lines[:6]), limit=1200),
            command_refs=[command.command_id for command in graph.command_ledger],
            owner_refs=[owner.agent_id for owner in graph.owner_nodes],
            worker_refs=[
                node.agent_id for node in [*graph.worker_nodes, *graph.reviewer_nodes]
            ],
            accepted_outputs=accepted,
            rejected_outputs=rejected,
            blocked_paths=blocked,
            failed_paths=failed,
            expired_paths=expired,
            unverified_claims=unverified,
            next_recommendation=next_recommendation,
            requires_user_choice=bool(blocked or expired),
        )

    def _terminal_status(
        self,
        graph: SuperMultiAgentRunGraph,
        synthesis: SuperSynthesis,
    ) -> str:
        if graph.status == "policy_stopped":
            return "policy_stopped"
        if graph.status == "budget_exhausted" or graph.budget.blocked_reason:
            return "budget_exhausted"
        if synthesis.expired_paths or synthesis.blocked_paths:
            return "blocked"
        if synthesis.failed_paths and not synthesis.accepted_outputs:
            return "failed"
        return "complete"

    def _graph_action_truth(
        self,
        graph: SuperMultiAgentRunGraph,
        synthesis: SuperSynthesis,
        status: str,
    ) -> Dict[str, Any]:
        states = [
            ActionTruthEntry(
                state="planned",
                description=(
                    f"Opened Super Multi Agent graph {graph.run_id} with "
                    f"{len(graph.owner_nodes)} owner lane(s)."
                ),
                metadata={"super_multi_agent_run_id": graph.run_id},
            ),
            ActionTruthEntry(
                state="attempted",
                description=(
                    f"Adjudicated {len(graph.command_ledger)} command(s) through the command ledger."
                ),
                metadata={"super_multi_agent_run_id": graph.run_id},
            ),
        ]
        if synthesis.accepted_outputs:
            states.append(
                ActionTruthEntry(
                    state="changed",
                    description=f"Accepted {len(synthesis.accepted_outputs)} governed output(s).",
                    metadata={"super_multi_agent_run_id": graph.run_id},
                )
            )
        verification = graph.verification.to_dict() if graph.verification else {}
        if int(verification.get("passed_count") or 0) > 0:
            states.append(
                ActionTruthEntry(
                    state="verified",
                    description=(
                        f"Recorded {verification.get('passed_count')} Super verification signal(s)."
                    ),
                    metadata={"super_multi_agent_run_id": graph.run_id},
                )
            )
        if synthesis.failed_paths:
            states.append(
                ActionTruthEntry(
                    state="failed",
                    description="One or more Super command paths failed.",
                    metadata={
                        "super_multi_agent_run_id": graph.run_id,
                        "failed_paths": list(synthesis.failed_paths),
                    },
                )
            )
        if synthesis.blocked_paths or synthesis.expired_paths or status in {"blocked", "budget_exhausted", "policy_stopped"}:
            states.append(
                ActionTruthEntry(
                    state="blocked",
                    description=(
                        graph.budget.blocked_reason
                        or "One or more Super command paths are blocked."
                    ),
                    metadata={
                        "super_multi_agent_run_id": graph.run_id,
                        "blocked_paths": list(synthesis.blocked_paths),
                        "expired_paths": list(synthesis.expired_paths),
                    },
                )
            )
        states.append(
            ActionTruthEntry(
                state="next",
                description=synthesis.next_recommendation
                or "Continue from the Super synthesis.",
                metadata={"super_multi_agent_run_id": graph.run_id},
            )
        )
        return ActionTruthRecord(
            turn_id=graph.turn_id or graph.run_id,
            session_id=graph.session_id,
            project_id=graph.project_id,
            states=states,
            summary=(
                f"Super Multi Agent graph {status}: "
                f"{len(graph.owner_nodes)} owner lane(s), "
                f"{len(graph.command_ledger)} command(s)."
            ),
        ).to_dict()

    def _response_resources(self, graph: SuperMultiAgentRunGraph) -> List[Dict[str, Any]]:
        resources: List[Dict[str, Any]] = [
            {
                "resource_id": f"super_multi_agent.{graph.run_id}",
                "kind": "super_multi_agent_graph",
                "label": "Super Multi Agent graph",
                "status": graph.status,
                "metadata": {
                    "run_id": graph.run_id,
                    "owners": len(graph.owner_nodes),
                    "commands": len(graph.command_ledger),
                    "leases": len(graph.leases),
                    "conflicts": len(graph.conflicts),
                },
            },
            {
                "resource_id": f"super_commands.{graph.run_id}",
                "kind": "command_ledger",
                "label": "Command ledger",
                "status": graph.status,
                "metadata": {"run_id": graph.run_id},
            },
        ]
        if graph.conflicts:
            resources.append(
                {
                    "resource_id": f"super_conflicts.{graph.run_id}",
                    "kind": "command_conflicts",
                    "label": "Command conflicts",
                    "status": "blocked",
                    "metadata": {"count": len(graph.conflicts)},
                }
            )
        if graph.leases:
            resources.append(
                {
                    "resource_id": f"super_leases.{graph.run_id}",
                    "kind": "command_leases",
                    "label": "Command leases",
                    "status": graph.status,
                    "metadata": {"count": len(graph.leases)},
                }
            )
        for node in [*graph.worker_nodes, *graph.reviewer_nodes]:
            output = _dict(node.output)
            for key in (
                "artifacts",
                "patches",
                "reports",
                "verification_results",
                "tool_outputs",
            ):
                for item in _list(output.get(key)):
                    if isinstance(item, Mapping):
                        resources.append(dict(item))
        return resources

    def _payload_from_graph(self, graph: SuperMultiAgentRunGraph) -> Dict[str, Any]:
        graph_payload = graph.to_dict()
        synthesis = graph.synthesis.to_dict() if graph.synthesis else {}
        public_text = _text(synthesis.get("user_visible_result")) or _text(
            synthesis.get("summary")
        )
        if not public_text:
            public_text = (
                "Super Multi Agent graph completed without a user-visible synthesis."
            )
        status = graph.status
        if status in {"budget_exhausted", "policy_stopped"}:
            status = "blocked"
        return {
            "response": public_text,
            "public_text": public_text,
            "status": status,
            "super_multi_agent_status": graph.status,
            "super_multi_agent_run_id": graph.run_id,
            "super_multi_agent_run_graph": graph_payload,
            "action_truth": graph_payload.get("action_truth"),
            "response_resources": list(graph_payload.get("response_resources") or []),
            "model_used": graph.owner_nodes[0].model_token if graph.owner_nodes else "",
            "annotation": {
                "super_multi_agent_run_id": graph.run_id,
                "super_multi_agent_status": graph.status,
                "owners": len(graph.owner_nodes),
                "commands": len(graph.command_ledger),
            },
            "steps": [
                {
                    "thought": (
                        "Super Multi Agent owner graph enforced command governance, "
                        "leases, conflicts, and synthesis."
                    ),
                    "tool_calls": [
                        {
                            "name": "super_multi_agent_run_graph",
                            "arguments": {"run_id": graph.run_id},
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "super_multi_agent_run_graph",
                            "success": graph.status
                            not in {"failed", "cancelled", "blocked", "policy_stopped"},
                            "result": {
                                "run_id": graph.run_id,
                                "status": graph.status,
                                "owners": len(graph.owner_nodes),
                                "commands": len(graph.command_ledger),
                                "super_multi_agent_run_graph": graph_payload,
                            },
                        }
                    ],
                }
            ],
        }

    def _blocked_for_user_choice(
        self,
        graph: SuperMultiAgentRunGraph,
        specs: Sequence[Mapping[str, Any]],
    ) -> SuperMultiAgentRunGraph:
        commands = []
        root_owner = self._owner_by_id(graph, graph.root_owner_id)
        root_scope = self._scope_by_id(graph, root_owner.authority_scope_id)
        for spec in specs:
            command = self._command_from_spec(
                graph,
                issuer=root_owner,
                spec=spec,
                root_command_id=None,
                parent_command_id=None,
            )
            rejection = SuperCommandRejection(
                code="confirmation_required",
                message="I Choose requires approval before Super commands run.",
                safe_to_show=True,
                recoverable=True,
                required_user_action="Approve, edit, or skip the proposed command.",
            )
            commands.append(
                replace(
                    command,
                    status="blocked",
                    target_scope_id=root_scope.scope_id,
                    rejection=rejection,
                    finished_at=_utc_now(),
                )
            )
        synthesis = SuperSynthesis(
            summary="Super command proposal is waiting for user choice.",
            user_visible_result=(
                f"I prepared {len(commands)} Super command proposal(s), but "
                "I Choose is active, so I am waiting before running them."
            ),
            command_refs=[command.command_id for command in commands],
            owner_refs=[owner.agent_id for owner in graph.owner_nodes],
            blocked_paths=["super_commands_require_user_choice"],
            next_recommendation="Approve, edit, or skip the proposed Super commands.",
            requires_user_choice=True,
        )
        graph = replace(
            graph,
            status="blocked",
            command_ledger=[*graph.command_ledger, *commands],
            synthesis=synthesis,
            action_truth=self._graph_action_truth(graph, synthesis, "blocked"),
            updated_at=_utc_now(),
        )
        graph = replace(graph, response_resources=self._response_resources(graph))
        return self._save(graph)

    def _priority_control(
        self,
        user_id: str,
        run_id: str,
        *,
        kind: str,
        actor_id: str,
        reason: str,
        graph_status: str,
        lease_status: str,
    ) -> Dict[str, Any]:
        graph = self._load_graph(user_id, run_id)
        root = self._owner_by_id(graph, graph.root_owner_id)
        command = SuperCommand(
            command_id=f"smcmd_{uuid4().hex}",
            run_id=graph.run_id,
            root_command_id=None,
            parent_command_id=None,
            issuer_agent_id=root.agent_id,
            target_agent_id=root.agent_id,
            target_scope_id=root.authority_scope_id,
            kind=kind,
            status="complete",
            priority=100,
            objective=reason,
            rationale=f"Priority-100 {kind} control.",
            budget_reservation=SuperBudgetSlice(max_model_calls=0),
            idempotency_key=f"{graph.run_id}.{kind}.{uuid4().hex}",
            created_at=_utc_now(),
            accepted_at=_utc_now(),
            started_at=_utc_now(),
            finished_at=_utc_now(),
        )
        leases = [
            replace(lease, status=lease_status, released_at=_utc_now())
            if lease.status == "active"
            else lease
            for lease in graph.leases
        ]
        owners = [
            replace(owner, status="paused" if kind == "pause_lane" else "stopped")
            if owner.status in {"active", "commanding", "waiting"}
            else owner
            for owner in graph.owner_nodes
        ]
        graph = replace(
            graph,
            status=graph_status,
            owner_nodes=owners,
            leases=leases,
            command_ledger=[*graph.command_ledger, command],
            updated_at=_utc_now(),
        )
        graph = self._save(graph)
        override = self.override_command(
            user_id,
            graph.run_id,
            command.command_id,
            actor_type="user",
            actor_id=actor_id,
            kind="pause" if kind == "pause_lane" else "stop",
            reason=reason,
            new_status="complete",
        )
        graph = SuperMultiAgentRunGraph.from_dict(override["run"])
        graph = replace(graph, status=graph_status, leases=leases, owner_nodes=owners)
        graph = self.synthesize_graph(graph)
        graph = self._save(graph)
        return {"run": graph.to_dict(), "command": command.to_dict()}

    # ------------------------------------------------------------------
    # Graph mutation helpers
    # ------------------------------------------------------------------

    def _append_command(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
    ) -> SuperMultiAgentRunGraph:
        conflict = getattr(self, "_last_conflict", None)
        conflicts = list(graph.conflicts)
        if isinstance(conflict, SuperCommandConflict):
            conflicts.append(conflict)
            object.__setattr__(self, "_last_conflict", None)
        return replace(
            graph,
            command_ledger=[*graph.command_ledger, command],
            conflicts=conflicts,
            updated_at=_utc_now(),
        )

    def _replace_command(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
    ) -> SuperMultiAgentRunGraph:
        return replace(
            graph,
            command_ledger=[
                command if existing.command_id == command.command_id else existing
                for existing in graph.command_ledger
            ],
            updated_at=_utc_now(),
        )

    def _reject_existing_command(
        self,
        graph: SuperMultiAgentRunGraph,
        command: SuperCommand,
        *,
        code: str,
        message: str,
    ) -> SuperMultiAgentRunGraph:
        rejection = self._rejection(code, message, recoverable=True)
        command = replace(
            command,
            status="rejected",
            rejection=rejection,
            finished_at=_utc_now(),
        )
        graph = self._replace_command(graph, command)
        return self._release_budget(graph, command, consume=False)

    def _replace_lease(
        self,
        graph: SuperMultiAgentRunGraph,
        lease: SuperCommandLease,
    ) -> SuperMultiAgentRunGraph:
        return replace(
            graph,
            leases=[
                lease if existing.lease_id == lease.lease_id else existing
                for existing in graph.leases
            ],
            updated_at=_utc_now(),
        )

    def _replace_owner(
        self,
        graph: SuperMultiAgentRunGraph,
        owner: SuperOwnerNode,
    ) -> SuperMultiAgentRunGraph:
        return replace(
            graph,
            owner_nodes=[
                owner if existing.agent_id == owner.agent_id else existing
                for existing in graph.owner_nodes
            ],
            updated_at=_utc_now(),
        )

    def _set_owner_status(
        self,
        graph: SuperMultiAgentRunGraph,
        owner_id: str | None,
        status: str,
    ) -> SuperMultiAgentRunGraph:
        target = owner_id or graph.root_owner_id
        return replace(
            graph,
            owner_nodes=[
                replace(owner, status=status, finished_at=_utc_now())
                if owner.agent_id == target or target in owner.owner_path
                else owner
                for owner in graph.owner_nodes
            ],
            updated_at=_utc_now(),
        )

    def _append_worker_node(
        self,
        graph: SuperMultiAgentRunGraph,
        node: SuperWorkerNode,
    ) -> SuperMultiAgentRunGraph:
        if node.role == "reviewer":
            return replace(
                graph,
                reviewer_nodes=[*graph.reviewer_nodes, node],
                updated_at=_utc_now(),
            )
        return replace(
            graph,
            worker_nodes=[*graph.worker_nodes, node],
            updated_at=_utc_now(),
        )

    # ------------------------------------------------------------------
    # Lookup and persistence
    # ------------------------------------------------------------------

    def _owner_by_id(
        self,
        graph: SuperMultiAgentRunGraph,
        owner_id: str,
    ) -> SuperOwnerNode:
        owner = self._owner_by_id_or_none(graph, owner_id)
        if owner is None:
            raise KeyError(f"Unknown Super Multi Agent owner '{owner_id}'")
        return owner

    def _owner_by_id_or_none(
        self,
        graph: SuperMultiAgentRunGraph,
        owner_id: str,
    ) -> SuperOwnerNode | None:
        for owner in graph.owner_nodes:
            if owner.agent_id == owner_id:
                return owner
        return None

    def _scope_by_id(
        self,
        graph: SuperMultiAgentRunGraph,
        scope_id: str,
    ) -> SuperAuthorityScope:
        for scope in graph.authority_scopes:
            if scope.scope_id == scope_id:
                return scope
        raise KeyError(f"Unknown Super Multi Agent scope '{scope_id}'")

    def _scope_for_agent(
        self,
        graph: SuperMultiAgentRunGraph,
        agent_id: str,
    ) -> SuperAuthorityScope:
        owner = self._owner_by_id(graph, agent_id)
        return self._scope_by_id(graph, owner.authority_scope_id)

    def _command_by_id(
        self,
        graph: SuperMultiAgentRunGraph,
        command_id: str,
    ) -> SuperCommand | None:
        for command in graph.command_ledger:
            if command.command_id == command_id:
                return command
        return None

    def _command_by_idempotency(
        self,
        graph: SuperMultiAgentRunGraph,
        idempotency_key: str,
    ) -> SuperCommand | None:
        if not idempotency_key:
            return None
        for command in graph.command_ledger:
            if command.idempotency_key == idempotency_key:
                return command
        return None

    def _lease_by_id(
        self,
        graph: SuperMultiAgentRunGraph,
        lease_id: str | None,
    ) -> SuperCommandLease | None:
        if not lease_id:
            return None
        for lease in graph.leases:
            if lease.lease_id == lease_id:
                return lease
        return None

    def _load_graph(self, user_id: str, run_id: str) -> SuperMultiAgentRunGraph:
        row = self.persistence.get_super_multi_agent_run(
            self._require_user(user_id),
            run_id,
        )
        return SuperMultiAgentRunGraph.from_dict(row)

    def _save(self, graph: SuperMultiAgentRunGraph) -> SuperMultiAgentRunGraph:
        saved = self.persistence.upsert_super_multi_agent_run(
            graph.user_id,
            graph.to_dict(),
        )
        return SuperMultiAgentRunGraph.from_dict(saved)

    def _rejection(
        self,
        code: str,
        message: str,
        *,
        recoverable: bool = False,
        required_user_action: str | None = None,
    ) -> SuperCommandRejection:
        return SuperCommandRejection(
            code=code,
            message=message,
            safe_to_show=True,
            recoverable=recoverable,
            required_user_action=required_user_action,
        )

    def _require_user(self, user_id: str) -> str:
        token = _text(user_id)
        if not token:
            raise ValueError("user_id is required.")
        return token


SuperMultiAgentRunService = SuperMultiAgentGovernanceService


__all__ = [
    "SuperMultiAgentGovernanceService",
    "SuperMultiAgentRunService",
]
