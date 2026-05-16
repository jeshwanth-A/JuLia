"""Governed Multi Agent runtime service.

Phase 20 implements the runtime minimum from the frozen Multi Agent contract:
one owner graph, bounded child/reviewer tasks, inherited capability/scope
envelopes, child result persistence, parent synthesis, and graph action truth.
The service does not implement Super Multi Agent recursion or workspace graph UI.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import uuid4

from dev.backend.services.persistence_service import PersistenceService
from system.contracts.action_truth_v1 import (
    ActionTruthEntry,
    ActionTruthRecord,
    normalize_action_truth_record,
)
from system.contracts.multi_agent_run_graph_v1 import (
    ChildBudgetSlice,
    ChildExpectedOutput,
    ChildResult,
    ChildTaskEnvelope,
    GuildPreset,
    MultiAgentBudget,
    MultiAgentNode,
    MultiAgentRunGraph,
    MultiAgentRuntimeLimits,
    ParentSynthesis,
)
from system.contracts.runtime_axes_v1 import (
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope


ChildQueryRunner = Callable[[str, Dict[str, Any]], Dict[str, Any]]
OwnerAllocator = Callable[..., Any]
OwnerSynthesizer = Callable[..., Any]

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


def _status_to_child_status(value: Any) -> str:
    token = _text(value).lower()
    if token in {"complete", "completed", "success", "succeeded", "ok"}:
        return "complete"
    if token in {"blocked", "waiting", "needs_input", "needs_user"}:
        return "blocked"
    if token in {"cancelled", "canceled", "stopped"}:
        return "cancelled"
    if token in {"noop", "no_op", "skipped"}:
        return "noop"
    return "failed" if token in {"failed", "error"} else "complete"


def _is_verification_passed(result: Mapping[str, Any]) -> bool:
    token = _text(result.get("result") or result.get("status")).lower()
    return token in {"passed", "pass", "verified", "complete", "success"}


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


class MultiAgentRunService:
    """Service boundary for Phase 20 Multi Agent graphs."""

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
        rows = self.persistence.list_multi_agent_runs(
            self._require_user(user_id),
            project_id=project_id,
            session_id=session_id,
            status=status,
            limit=limit,
        )
        graphs = [MultiAgentRunGraph.from_dict(row).to_dict() for row in rows]
        return {"count": len(graphs), "runs": graphs}

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]:
        row = self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        return {"run": MultiAgentRunGraph.from_dict(row).to_dict()}

    def run(
        self,
        *,
        user_id: str,
        objective: str,
        parent_context: Mapping[str, Any],
        turn_id: str,
        child_query_runner: ChildQueryRunner,
        owner_allocator: OwnerAllocator | None = None,
        owner_synthesizer: OwnerSynthesizer | None = None,
    ) -> Dict[str, Any]:
        """Create, execute, persist, and return one Multi Agent graph payload."""
        user_token = self._require_user(user_id)
        context = _dict(parent_context)
        project_id = _text(context.get("project_id"))
        session_id = _text(context.get("session_id"))
        if not project_id:
            raise ValueError("project_id is required for Multi Agent runs.")
        if not session_id:
            raise ValueError("session_id is required for Multi Agent runs.")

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
        run_id = _text(context.get("multi_agent_run_id")) or f"mar_{uuid4().hex}"
        limits = MultiAgentRuntimeLimits.from_dict(
            context.get("multi_agent_runtime_limits")
            or context.get("runtime_limits")
        )
        guild_presets = self._guild_presets(context)
        owner = MultiAgentNode(
            agent_id=f"{run_id}.owner",
            parent_run_id=run_id,
            parent_agent_id=None,
            role="owner",
            heading="Owner",
            task=objective,
            assignment_reason="Own the user-visible Multi Agent graph and synthesis.",
            model_token=selected_model_token,
            model_selection_source="selected_default" if selected_model_token else "fallback",
            status="active",
            capability_selection=capability_selection,
            memory_scope=memory_scope,
            access_scope=access_scope,
            control_policy=control_policy,
            started_at=_utc_now(),
        )
        graph = MultiAgentRunGraph(
            run_id=run_id,
            user_id=user_token,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id or None,
            nonstop_run_id=_text(context.get("nonstop_run_id")) or None,
            status="allocating",
            owner_agent=owner,
            guild_presets=guild_presets,
            runtime_limits=limits,
            capability_selection=capability_selection,
            continuation_mode=continuation_mode,
            control_policy=control_policy,
            memory_scope=memory_scope,
            access_scope=access_scope,
        )
        graph = self._save(graph)

        child_specs = self.allocate_children(
            objective=objective,
            context=context,
            guild_presets=guild_presets,
            runtime_limits=limits,
            owner_allocator=owner_allocator,
        )
        child_specs, truncated = self._apply_budget(child_specs, limits)
        if control_policy == "i_choose" and child_specs and not bool(
            context.get("multi_agent_execute_i_choose")
        ):
            graph = self._blocked_for_user_choice(graph, child_specs, context=context)
            return self._payload_from_graph(graph)

        if not child_specs:
            graph = self._run_owner_direct(
                graph,
                objective=objective,
                context=context,
                child_query_runner=child_query_runner,
            )
        else:
            graph = replace(graph, status="waiting_for_children", updated_at=_utc_now())
            graph = self._save(graph)
            children: List[MultiAgentNode] = []
            for index, spec in enumerate(child_specs, start=1):
                child = self.start_child(
                    graph,
                    spec=spec,
                    index=index,
                    context=context,
                    child_query_runner=child_query_runner,
                )
                children.append(child)
            graph = replace(
                graph,
                children=children,
                budget=MultiAgentBudget(model_calls_used=len(children)),
                updated_at=_utc_now(),
            )
            if truncated:
                graph = replace(
                    graph,
                    status="budget_exhausted",
                    budget=replace(
                        graph.budget,
                        blocked_reason="max_children_total reached before all owner allocations ran.",
                    ),
                )
            else:
                graph = replace(graph, status="synthesizing")
            graph = self._save(graph)

        graph = self.verify_graph(graph)
        graph = self.synthesize_graph(
            graph,
            owner_synthesizer=owner_synthesizer,
        )
        graph = self._save(graph)
        return self._payload_from_graph(graph)

    def allocate_children(
        self,
        *,
        objective: str,
        context: Mapping[str, Any],
        guild_presets: Sequence[GuildPreset],
        runtime_limits: MultiAgentRuntimeLimits,
        owner_allocator: OwnerAllocator | None = None,
    ) -> List[Dict[str, Any]]:
        """Return owner-selected child specs, preserving a testable fallback."""
        if callable(owner_allocator):
            try:
                allocated = owner_allocator(
                    objective=objective,
                    context=dict(context),
                    guild_presets=[preset.to_dict() for preset in guild_presets],
                    runtime_limits=runtime_limits.to_dict(),
                )
                specs = self._normalize_child_specs(allocated)
                if specs:
                    return specs
            except TypeError:
                allocated = owner_allocator(objective, dict(context))
                specs = self._normalize_child_specs(allocated)
                if specs:
                    return specs

        hinted_specs = self._normalize_child_specs(context.get("multi_agent_child_tasks"))
        if hinted_specs:
            return hinted_specs

        enabled_presets = [preset for preset in guild_presets if preset.enabled]
        if enabled_presets:
            return [
                {
                    "heading": preset.heading,
                    "bounded_task": (
                        f"Apply this guild guidance to the objective: {preset.guidance}"
                        if preset.guidance
                        else f"Analyze the objective from the {preset.heading} angle."
                    ),
                    "assignment_reason": "Enabled guild preset was relevant owner guidance.",
                    "model_token": preset.model_token,
                    "model_selection_source": "guild_preset",
                    "guild_preset_id": preset.preset_id,
                    "role": (
                        "reviewer"
                        if any(
                            marker in preset.heading.lower()
                            for marker in ("review", "verify", "qa")
                        )
                        else "child"
                    ),
                    "expected_output": {
                        "kind": "verification"
                        if "review" in preset.heading.lower()
                        else "analysis",
                        "description": "Return an inspectable report.",
                        "must_verify": "review" not in preset.heading.lower(),
                    },
                }
                for preset in enabled_presets[: runtime_limits.max_children_total]
            ]

        words = objective.split()
        serious = bool(_dict(context.get("serious_mission")).get("is_serious"))
        if len(words) < 14 and not serious:
            return []

        return [
            {
                "heading": "Context Analyst",
                "bounded_task": "Identify the key constraints, resources, and likely work paths.",
                "assignment_reason": "The objective is broad enough that a separate context pass is useful.",
                "expected_output": {
                    "kind": "analysis",
                    "description": "A concise analysis report with constraints and next actions.",
                    "must_verify": True,
                },
            },
            {
                "heading": "Verification Reviewer",
                "role": "reviewer",
                "bounded_task": "Review the context analysis for unsupported claims and missing blockers.",
                "assignment_reason": "The owner needs independent verification before synthesis.",
                "expected_output": {
                    "kind": "verification",
                    "description": "Verification result with method and evidence.",
                    "must_verify": False,
                },
            },
        ]

    def start_child(
        self,
        graph: MultiAgentRunGraph,
        *,
        spec: Mapping[str, Any],
        index: int,
        context: Mapping[str, Any],
        child_query_runner: ChildQueryRunner,
    ) -> MultiAgentNode:
        role = _text(spec.get("role"), "child").lower()
        if role not in {"child", "reviewer"}:
            role = "child"
        child_task_id = _text(spec.get("child_task_id")) or f"mat_{uuid4().hex}"
        agent_id = _text(spec.get("agent_id")) or f"{graph.run_id}.{role}.{index}"
        model_token, model_source = self._child_model(graph, spec)
        expected = ChildExpectedOutput.from_dict(spec.get("expected_output"))
        required_capabilities = set(
            normalize_capability_selection(spec.get("required_capabilities"))
            if "required_capabilities" in spec
            else []
        )
        inherited = set(graph.capability_selection)
        missing_capabilities = sorted(required_capabilities - inherited)
        allowed_tools = _allowed_tool_ids(
            spec.get("allowed_tool_ids") or context.get("selected_tool_ids"),
            graph.capability_selection,
        )
        envelope = ChildTaskEnvelope(
            child_task_id=child_task_id,
            run_id=graph.run_id,
            project_id=graph.project_id,
            session_id=graph.session_id,
            nonstop_run_id=graph.nonstop_run_id,
            objective=_text(context.get("objective")) or graph.owner_agent.task,
            bounded_task=_text(spec.get("bounded_task") or spec.get("task")),
            context_summary=_short(
                spec.get("context_summary")
                or context.get("context_summary")
                or "Bounded child receives only the parent-selected turn context."
            ),
            input_resources=[
                dict(item)
                for item in _list(spec.get("input_resources"))
                if isinstance(item, Mapping)
            ],
            expected_output=expected,
            acceptance_check=_text(spec.get("acceptance_check")) or None,
            capability_selection=list(graph.capability_selection),
            allowed_tool_ids=allowed_tools,
            memory_scope=graph.memory_scope,
            access_scope=graph.access_scope,
            control_policy=graph.control_policy,
            model_token=model_token,
            guild_preset_id=_text(spec.get("guild_preset_id")) or None,
            budget_slice=ChildBudgetSlice.from_dict(spec.get("budget_slice")),
            idempotency_key=_text(spec.get("idempotency_key")) or child_task_id,
        )
        node = MultiAgentNode(
            agent_id=agent_id,
            parent_run_id=graph.run_id,
            parent_agent_id=graph.owner_agent.agent_id,
            role=role,
            heading=_text(spec.get("heading")) or f"Child {index}",
            task=envelope.bounded_task,
            assignment_reason=_text(spec.get("assignment_reason"))
            or "Owner allocated a bounded child task.",
            model_token=model_token,
            model_selection_source=model_source,
            guild_preset_id=envelope.guild_preset_id,
            status="active",
            input=envelope,
            budget_slice=envelope.budget_slice,
            capability_selection=list(graph.capability_selection),
            memory_scope=graph.memory_scope,
            access_scope=graph.access_scope,
            control_policy=graph.control_policy,
            started_at=_utc_now(),
        )
        if missing_capabilities:
            result = self._blocked_child_result(
                node,
                f"Missing selected capability: {', '.join(missing_capabilities)}.",
            )
            return replace(
                node,
                status="blocked",
                output=result,
                action_truth=result.action_truth,
                finished_at=result.completed_at,
            )

        try:
            payload = child_query_runner(
                self._child_prompt(envelope, role=role),
                self._child_context(graph, node, context),
            )
            result = self._result_from_payload(node, payload)
            return replace(
                node,
                status=result.status,
                output=result,
                action_truth=result.action_truth,
                finished_at=result.completed_at,
            )
        except Exception as exc:
            result = self._failed_child_result(node, _short(exc))
            return replace(
                node,
                status="failed",
                output=result,
                action_truth=result.action_truth,
                finished_at=result.completed_at,
            )

    def record_child_result(
        self,
        graph: MultiAgentRunGraph,
        child: MultiAgentNode,
    ) -> MultiAgentRunGraph:
        children = [existing for existing in graph.children if existing.agent_id != child.agent_id]
        children.append(child)
        return self._save(replace(graph, children=children, updated_at=_utc_now()))

    def verify_graph(self, graph: MultiAgentRunGraph) -> MultiAgentRunGraph:
        results = [
            child.output
            for child in graph.children
            if child.output is not None
        ]
        verification_results = [
            result
            for child in results
            for result in child.verification_results
            if isinstance(result, Mapping)
        ]
        passed = [row for row in verification_results if _is_verification_passed(row)]
        failed = [
            row
            for row in verification_results
            if _text(row.get("result")).lower() == "failed"
        ]
        summary = {
            "schema": "multi_agent_verification_summary_v1",
            "checked_count": len(verification_results),
            "passed_count": len(passed),
            "failed_count": len(failed),
            "blocked_count": len(
                [
                    row
                    for row in verification_results
                    if _text(row.get("result")).lower() == "blocked"
                ]
            ),
            "results": [dict(row) for row in verification_results],
        }
        status = graph.status
        if status not in {"budget_exhausted", "blocked", "failed"} and verification_results:
            status = "verifying"
        return replace(graph, status=status, verification=summary, updated_at=_utc_now())

    def synthesize_graph(
        self,
        graph: MultiAgentRunGraph,
        *,
        owner_synthesizer: OwnerSynthesizer | None = None,
    ) -> MultiAgentRunGraph:
        synthesis = self._owner_synthesis(graph, owner_synthesizer=owner_synthesizer)
        terminal_status = self._terminal_graph_status(graph, synthesis)
        action_truth = self._graph_action_truth(graph, synthesis, terminal_status)
        owner = replace(
            graph.owner_agent,
            status="complete" if terminal_status in {"complete", "budget_exhausted"} else terminal_status,
            action_truth=action_truth,
            finished_at=_utc_now(),
        )
        resources = self._response_resources(graph)
        return replace(
            graph,
            status=terminal_status,
            owner_agent=owner,
            synthesis=synthesis,
            action_truth=action_truth,
            response_resources=resources,
            updated_at=_utc_now(),
        )

    def pause_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        graph = MultiAgentRunGraph.from_dict(
            self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        )
        graph = replace(graph, status="blocked", updated_at=_utc_now())
        return {"run": self._save(graph).to_dict()}

    def stop_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        graph = MultiAgentRunGraph.from_dict(
            self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        )
        graph = replace(graph, status="cancelled", updated_at=_utc_now())
        return {"run": self._save(graph).to_dict()}

    def retry_child(self, user_id: str, run_id: str, child_task_id: str) -> Dict[str, Any]:
        graph = MultiAgentRunGraph.from_dict(
            self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        )
        matches = [
            child.to_dict()
            for child in graph.children
            if child.input and child.input.child_task_id == child_task_id
        ]
        return {"run": graph.to_dict(), "retry_candidates": matches}

    def recover_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        graph = MultiAgentRunGraph.from_dict(
            self.persistence.get_multi_agent_run(self._require_user(user_id), run_id)
        )
        graph = replace(graph, updated_at=_utc_now())
        return {"run": self._save(graph).to_dict()}

    def _run_owner_direct(
        self,
        graph: MultiAgentRunGraph,
        *,
        objective: str,
        context: Mapping[str, Any],
        child_query_runner: ChildQueryRunner,
    ) -> MultiAgentRunGraph:
        envelope = ChildTaskEnvelope(
            child_task_id=f"owner_direct_{uuid4().hex}",
            run_id=graph.run_id,
            project_id=graph.project_id,
            session_id=graph.session_id,
            nonstop_run_id=graph.nonstop_run_id,
            objective=objective,
            bounded_task="Handle the objective directly because delegation was not useful.",
            context_summary="Owner chose zero children for this Multi Agent graph.",
            expected_output=ChildExpectedOutput(
                kind="analysis",
                description="Owner direct answer with inspectable action truth.",
                must_verify=False,
            ),
            capability_selection=list(graph.capability_selection),
            allowed_tool_ids=_allowed_tool_ids(
                context.get("selected_tool_ids"),
                graph.capability_selection,
            ),
            memory_scope=graph.memory_scope,
            access_scope=graph.access_scope,
            control_policy=graph.control_policy,
            model_token=graph.owner_agent.model_token,
            idempotency_key=f"{graph.run_id}.owner_direct",
        )
        owner = replace(
            graph.owner_agent,
            input=envelope,
            status="active",
            started_at=graph.owner_agent.started_at or _utc_now(),
        )
        try:
            payload = child_query_runner(
                self._child_prompt(envelope, role="owner"),
                self._child_context(graph, owner, context),
            )
            result = self._result_from_payload(owner, payload)
            owner = replace(
                owner,
                status=result.status,
                output=result,
                action_truth=result.action_truth,
                finished_at=result.completed_at,
            )
        except Exception as exc:
            result = self._failed_child_result(owner, _short(exc))
            owner = replace(
                owner,
                status="failed",
                output=result,
                action_truth=result.action_truth,
                finished_at=result.completed_at,
            )
        return self._save(
            replace(
                graph,
                owner_agent=owner,
                status="synthesizing",
                updated_at=_utc_now(),
            )
        )

    def _blocked_for_user_choice(
        self,
        graph: MultiAgentRunGraph,
        child_specs: Sequence[Mapping[str, Any]],
        *,
        context: Mapping[str, Any],
    ) -> MultiAgentRunGraph:
        child_count = len(child_specs)
        proposal_nodes = [
            self._proposal_child_node(
                graph,
                spec=spec,
                index=index,
                context=context,
            )
            for index, spec in enumerate(child_specs, start=1)
        ]
        action_truth = ActionTruthRecord(
            turn_id=graph.turn_id or graph.run_id,
            session_id=graph.session_id,
            project_id=graph.project_id,
            states=[
                ActionTruthEntry(
                    state="planned",
                    description=f"Prepared {child_count} Multi Agent child task proposal(s).",
                    metadata={"multi_agent_run_id": graph.run_id},
                ),
                ActionTruthEntry(
                    state="blocked",
                    description="I Choose requires approval before material child work runs.",
                    metadata={"multi_agent_run_id": graph.run_id},
                ),
                ActionTruthEntry(
                    state="next",
                    description="Approve, edit, or skip the proposed child tasks.",
                    metadata={"multi_agent_run_id": graph.run_id},
                ),
            ],
            summary="Multi Agent delegation is waiting for approval.",
        ).to_dict()
        synthesis = ParentSynthesis(
            summary="Delegation proposal is waiting for user choice.",
            child_result_refs=[],
            accepted_outputs=[],
            rejected_outputs=[],
            unverified_claims=[],
            blocked_paths=["child_delegation_requires_user_choice"],
            failed_paths=[],
            user_visible_result=(
                f"I prepared {child_count} child task proposal(s), but I Choose is active, "
                "so I am waiting before running them."
            ),
            next_recommendation="Approve, edit, or skip the proposed child tasks.",
            requires_user_choice=True,
        )
        return self._save(
            replace(
                graph,
                status="blocked",
                children=proposal_nodes,
                synthesis=synthesis,
                action_truth=action_truth,
                response_resources=self._response_resources(
                    replace(graph, status="blocked", children=proposal_nodes)
                ),
                updated_at=_utc_now(),
            )
        )

    def _proposal_child_node(
        self,
        graph: MultiAgentRunGraph,
        *,
        spec: Mapping[str, Any],
        index: int,
        context: Mapping[str, Any],
    ) -> MultiAgentNode:
        role = _text(spec.get("role"), "child").lower()
        if role not in {"child", "reviewer"}:
            role = "child"
        child_task_id = _text(spec.get("child_task_id")) or f"mat_{uuid4().hex}"
        agent_id = _text(spec.get("agent_id")) or f"{graph.run_id}.{role}.{index}"
        model_token, model_source = self._child_model(graph, spec)
        expected = ChildExpectedOutput.from_dict(spec.get("expected_output"))
        envelope = ChildTaskEnvelope(
            child_task_id=child_task_id,
            run_id=graph.run_id,
            project_id=graph.project_id,
            session_id=graph.session_id,
            nonstop_run_id=graph.nonstop_run_id,
            objective=_text(context.get("objective")) or graph.owner_agent.task,
            bounded_task=_text(spec.get("bounded_task") or spec.get("task")),
            context_summary=_short(
                spec.get("context_summary")
                or context.get("context_summary")
                or "Pending child proposal prepared for user approval."
            ),
            input_resources=[
                dict(item)
                for item in _list(spec.get("input_resources"))
                if isinstance(item, Mapping)
            ],
            expected_output=expected,
            acceptance_check=_text(spec.get("acceptance_check")) or None,
            capability_selection=list(graph.capability_selection),
            allowed_tool_ids=_allowed_tool_ids(
                spec.get("allowed_tool_ids") or context.get("selected_tool_ids"),
                graph.capability_selection,
            ),
            memory_scope=graph.memory_scope,
            access_scope=graph.access_scope,
            control_policy=graph.control_policy,
            model_token=model_token,
            guild_preset_id=_text(spec.get("guild_preset_id")) or None,
            budget_slice=ChildBudgetSlice.from_dict(spec.get("budget_slice")),
            idempotency_key=_text(spec.get("idempotency_key")) or child_task_id,
        )
        action_truth = ActionTruthRecord(
            turn_id=child_task_id,
            session_id=graph.session_id,
            project_id=graph.project_id,
            states=[
                ActionTruthEntry(
                    state="planned",
                    description=(
                        f"Proposed {role} child task {envelope.bounded_task}."
                    ),
                    metadata={"multi_agent_run_id": graph.run_id},
                ),
                ActionTruthEntry(
                    state="blocked",
                    description="Waiting for user approval because I Choose is active.",
                    metadata={"multi_agent_run_id": graph.run_id},
                ),
            ],
            summary="Child proposal is waiting for user approval.",
        ).to_dict()
        return MultiAgentNode(
            agent_id=agent_id,
            parent_run_id=graph.run_id,
            parent_agent_id=graph.owner_agent.agent_id,
            role=role,
            heading=_text(spec.get("heading")) or f"Child {index}",
            task=envelope.bounded_task,
            assignment_reason=_text(spec.get("assignment_reason"))
            or "Owner proposed a bounded child task.",
            model_token=model_token,
            model_selection_source=model_source,
            guild_preset_id=envelope.guild_preset_id,
            status="pending",
            input=envelope,
            budget_slice=envelope.budget_slice,
            capability_selection=list(graph.capability_selection),
            memory_scope=graph.memory_scope,
            access_scope=graph.access_scope,
            control_policy=graph.control_policy,
            action_truth=action_truth,
        )

    def _payload_from_graph(self, graph: MultiAgentRunGraph) -> Dict[str, Any]:
        graph_payload = graph.to_dict()
        synthesis = graph.synthesis.to_dict() if graph.synthesis else {}
        public_text = _text(synthesis.get("user_visible_result")) or _text(
            synthesis.get("summary")
        )
        if not public_text:
            public_text = "Multi Agent graph completed without a user-visible synthesis."
        status = graph.status
        if status == "budget_exhausted":
            status = "blocked"
        raw_status = graph.status
        return {
            "response": public_text,
            "public_text": public_text,
            "status": status,
            "multi_agent_status": raw_status,
            "multi_agent_run_id": graph.run_id,
            "multi_agent_run_graph": graph_payload,
            "action_truth": graph_payload.get("action_truth"),
            "response_resources": list(graph_payload.get("response_resources") or []),
            "model_used": graph.owner_agent.model_token,
            "annotation": {
                "multi_agent_run_id": graph.run_id,
                "multi_agent_status": raw_status,
                "children": len(graph.children),
            },
            "steps": [
                {
                    "thought": "Multi Agent owner allocated, collected, and synthesized child work.",
                    "tool_calls": [
                        {
                            "name": "multi_agent_run_graph",
                            "arguments": {"run_id": graph.run_id},
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "multi_agent_run_graph",
                            "success": raw_status
                            not in {"failed", "cancelled", "blocked"},
                            "result": {
                                "run_id": graph.run_id,
                                "status": raw_status,
                                "children": len(graph.children),
                                "multi_agent_run_graph": graph_payload,
                            },
                        }
                    ],
                }
            ],
        }

    def _owner_synthesis(
        self,
        graph: MultiAgentRunGraph,
        *,
        owner_synthesizer: OwnerSynthesizer | None,
    ) -> ParentSynthesis:
        if callable(owner_synthesizer):
            try:
                payload = owner_synthesizer(graph=graph.to_dict())
                if isinstance(payload, Mapping):
                    return ParentSynthesis.from_dict(payload)
            except TypeError:
                payload = owner_synthesizer(graph.to_dict())
                if isinstance(payload, Mapping):
                    return ParentSynthesis.from_dict(payload)

        result_nodes = [child for child in graph.children if child.output is not None]
        owner_result = graph.owner_agent.output
        if not result_nodes and owner_result is not None:
            result_nodes = [graph.owner_agent]

        accepted: List[str] = []
        rejected: List[str] = []
        blocked: List[str] = []
        failed: List[str] = []
        unverified: List[str] = []
        lines: List[str] = []
        refs: List[str] = []
        graph_has_passed_verification = int(
            _dict(graph.verification).get("passed_count") or 0
        ) > 0

        for node in result_nodes:
            result = node.output
            if result is None:
                continue
            ref = f"{node.agent_id}:{result.child_task_id}"
            refs.append(ref)
            prefix = f"{node.heading}: "
            if result.status == "complete":
                accepted.append(ref)
                lines.append(prefix + result.summary)
                expected = node.input.expected_output if node.input else None
                if (
                    expected
                    and expected.must_verify
                    and not result.verification_results
                    and not graph_has_passed_verification
                ):
                    unverified.append(ref)
            elif result.status == "noop":
                accepted.append(ref)
                lines.append(prefix + (result.noop_reasoning or result.summary))
            elif result.status == "blocked":
                blocked.append(result.blocked_reason or ref)
                lines.append(prefix + (result.blocked_reason or "blocked"))
            elif result.status == "failed":
                failed.append(result.failed_reason or ref)
                rejected.append(ref)
                lines.append(prefix + (result.failed_reason or "failed"))
            else:
                rejected.append(ref)
                lines.append(prefix + result.summary)

        if not lines:
            lines.append("No child or owner output was available for synthesis.")

        summary = " ".join(lines[:4])
        next_recommendation = None
        if blocked:
            next_recommendation = "Resolve the blocked child path or skip it."
        elif failed:
            next_recommendation = "Retry or replace the failed child task if its output is needed."
        elif unverified:
            next_recommendation = "Verify the unverified child output before treating it as durable truth."
        else:
            next_recommendation = "Continue from the synthesized Multi Agent result."

        return ParentSynthesis(
            summary=_short(summary, limit=500),
            child_result_refs=refs,
            accepted_outputs=accepted,
            rejected_outputs=rejected,
            unverified_claims=unverified,
            blocked_paths=blocked,
            failed_paths=failed,
            user_visible_result=_short(summary, limit=1200),
            next_recommendation=next_recommendation,
            requires_user_choice=bool(blocked),
        )

    def _terminal_graph_status(
        self,
        graph: MultiAgentRunGraph,
        synthesis: ParentSynthesis,
    ) -> str:
        if graph.status == "budget_exhausted":
            return "budget_exhausted"
        if synthesis.blocked_paths:
            return "blocked"
        if synthesis.failed_paths and not synthesis.accepted_outputs:
            return "failed"
        return "complete"

    def _graph_action_truth(
        self,
        graph: MultiAgentRunGraph,
        synthesis: ParentSynthesis,
        status: str,
    ) -> Dict[str, Any]:
        child_count = len(graph.children)
        states = [
            ActionTruthEntry(
                state="planned",
                description=(
                    f"Opened Multi Agent graph {graph.run_id} with one owner and "
                    f"{child_count} child node(s)."
                ),
                metadata={"multi_agent_run_id": graph.run_id},
            ),
            ActionTruthEntry(
                state="attempted",
                description="Dispatched child work through bounded inherited context.",
                metadata={"multi_agent_run_id": graph.run_id},
            ),
        ]
        if synthesis.accepted_outputs:
            states.append(
                ActionTruthEntry(
                    state="changed",
                    description=f"Accepted {len(synthesis.accepted_outputs)} child output(s).",
                    metadata={"multi_agent_run_id": graph.run_id},
                )
            )
        verification = graph.verification or {}
        if int(verification.get("passed_count") or 0) > 0:
            states.append(
                ActionTruthEntry(
                    state="verified",
                    description=(
                        f"Recorded {verification.get('passed_count')} passed verification result(s)."
                    ),
                    metadata={"multi_agent_run_id": graph.run_id},
                )
            )
        if synthesis.failed_paths:
            states.append(
                ActionTruthEntry(
                    state="failed",
                    description="One or more child paths failed.",
                    metadata={
                        "multi_agent_run_id": graph.run_id,
                        "failed_paths": list(synthesis.failed_paths),
                    },
                )
            )
        if synthesis.blocked_paths or status in {"blocked", "budget_exhausted"}:
            states.append(
                ActionTruthEntry(
                    state="blocked",
                    description=(
                        graph.budget.blocked_reason
                        or "One or more child paths are blocked."
                        if status == "budget_exhausted"
                        else "One or more child paths are blocked."
                    ),
                    metadata={
                        "multi_agent_run_id": graph.run_id,
                        "blocked_paths": list(synthesis.blocked_paths),
                    },
                )
            )
        states.append(
            ActionTruthEntry(
                state="next",
                description=synthesis.next_recommendation
                or "Continue from the parent synthesis.",
                metadata={"multi_agent_run_id": graph.run_id},
            )
        )
        return ActionTruthRecord(
            turn_id=graph.turn_id or graph.run_id,
            session_id=graph.session_id,
            project_id=graph.project_id,
            states=states,
            summary=f"Multi Agent graph {status}: {child_count} child node(s).",
        ).to_dict()

    def _response_resources(self, graph: MultiAgentRunGraph) -> List[Dict[str, Any]]:
        resources: List[Dict[str, Any]] = [
            {
                "resource_id": f"multi_agent.{graph.run_id}",
                "kind": "multi_agent_graph",
                "label": "Multi Agent graph",
                "status": graph.status,
                "metadata": {
                    "run_id": graph.run_id,
                    "children": len(graph.children),
                },
            }
        ]
        for node in graph.children:
            if node.output is None:
                continue
            resources.extend(node.output.artifacts)
            resources.extend(node.output.patches)
            resources.extend(node.output.reports)
            resources.extend(node.output.verification_results)
            resources.extend(node.output.tool_outputs)
        return resources

    def _result_from_payload(
        self,
        node: MultiAgentNode,
        payload: Mapping[str, Any],
    ) -> ChildResult:
        source = _dict(payload)
        status = _status_to_child_status(source.get("status"))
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
        reports = [
            item
            for item in resources
            if _text(item.get("kind")) in {"report", "analysis"}
        ]
        if status == "complete" and not any(
            [
                resources,
                verification,
                self._tool_outputs_from_payload(source),
                _text(source.get("blocked_reason")),
                _text(source.get("failed_reason")),
            ]
        ):
            reports = [self._text_report_resource(node, public_text)]
        return ChildResult(
            child_task_id=node.input.child_task_id if node.input else node.agent_id,
            agent_id=node.agent_id,
            status=status,
            summary=public_text or _text(source.get("summary")) or f"{node.heading} {status}.",
            artifacts=[
                item
                for item in resources
                if _text(item.get("kind")) in {"file", "artifact"}
            ],
            patches=[
                item for item in resources if _text(item.get("kind")) == "patch"
            ],
            reports=reports,
            verification_results=verification,
            tool_outputs=self._tool_outputs_from_payload(source),
            action_truth=action_truth,
            blocked_reason=_text(source.get("blocked_reason")) or None,
            failed_reason=_text(source.get("failed_reason")) or None,
            noop_reasoning=_text(source.get("noop_reasoning")) or None,
            next_recommendation=_text(source.get("next_recommendation")) or None,
        )

    def _resources_from_payload(
        self,
        node: MultiAgentNode,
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
                            "metadata": {"source_child": node.agent_id},
                        }
                    )
        if not resources:
            public_text = _text(payload.get("public_text") or payload.get("response"))
            if public_text:
                resources.append(self._text_report_resource(node, public_text))
        return resources

    def _text_report_resource(
        self,
        node: MultiAgentNode,
        text: str,
    ) -> Dict[str, Any]:
        return {
            "resource_id": f"report.{node.agent_id}",
            "kind": "report",
            "label": node.heading,
            "status": "available",
            "summary": _short(text, limit=300),
            "metadata": {"source_child": node.agent_id},
        }

    def _verification_from_payload(
        self,
        node: MultiAgentNode,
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
        results = []
        for item in _list(truth.get("states")):
            if not isinstance(item, Mapping) or item.get("state") != "verified":
                continue
            results.append(
                {
                    "resource_id": f"verification.{node.agent_id}",
                    "kind": "verification",
                    "label": f"{node.heading} verification",
                    "status": "passed",
                    "verification_id": f"ver_{uuid4().hex}",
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

    def _blocked_child_result(self, node: MultiAgentNode, reason: str) -> ChildResult:
        return ChildResult(
            child_task_id=node.input.child_task_id if node.input else node.agent_id,
            agent_id=node.agent_id,
            status="blocked",
            summary=reason,
            action_truth=self._node_truth(node, state="blocked", summary=reason),
            blocked_reason=reason,
        )

    def _failed_child_result(self, node: MultiAgentNode, reason: str) -> ChildResult:
        return ChildResult(
            child_task_id=node.input.child_task_id if node.input else node.agent_id,
            agent_id=node.agent_id,
            status="failed",
            summary=reason,
            action_truth=self._node_truth(node, state="failed", summary=reason),
            failed_reason=reason,
        )

    def _node_truth(
        self,
        node: MultiAgentNode,
        *,
        state: str,
        summary: str,
    ) -> Dict[str, Any]:
        return ActionTruthRecord(
            turn_id=node.input.child_task_id if node.input else node.agent_id,
            session_id=node.input.session_id if node.input else "",
            project_id=node.input.project_id if node.input else "",
            states=[
                ActionTruthEntry(
                    state="planned",
                    description=f"{node.heading}: {node.task}",
                    metadata={"multi_agent_run_id": node.parent_run_id},
                ),
                ActionTruthEntry(
                    state=state if state in {"attempted", "verified", "failed", "blocked", "noop"} else "attempted",
                    description=summary,
                    metadata={"multi_agent_run_id": node.parent_run_id},
                ),
            ],
            summary=summary,
        ).to_dict()

    def _child_context(
        self,
        graph: MultiAgentRunGraph,
        node: MultiAgentNode,
        context: Mapping[str, Any],
    ) -> Dict[str, Any]:
        envelope = node.input
        captured = {
            **_dict(context.get("captured_turn_context")),
            "schema": "forge_captured_turn_context_v1",
            "project_id": graph.project_id,
            "session_id": graph.session_id,
            "selected_model_token": node.model_token,
            "taskation_mode": "single_agent",
            "agent_structure": "single_agent",
            "capability_selection": list(graph.capability_selection),
            "continuation_mode": graph.continuation_mode,
            "control_policy": graph.control_policy,
            "memory_scope": graph.memory_scope,
            "access_scope": graph.access_scope,
            "multi_agent_parent_run_id": graph.run_id,
            "multi_agent_child_task_id": envelope.child_task_id if envelope else node.agent_id,
            "multi_agent_child_role": node.role,
        }
        session_overrides = {
            **_dict(context.get("session_overrides")),
            "selected_model_token": node.model_token,
            "capability_selection": list(graph.capability_selection),
            "continuation_mode": graph.continuation_mode,
            "control_policy": graph.control_policy,
            "taskation_mode": "single_agent",
            "memory_scope": graph.memory_scope,
            "access_scope": graph.access_scope,
        }
        return {
            **dict(context),
            "selected_model_token": node.model_token,
            "project_id": graph.project_id,
            "session_id": graph.session_id,
            "taskation_mode": "single_agent",
            "agent_structure": "single_agent",
            "capability_selection": list(graph.capability_selection),
            "continuation_mode": graph.continuation_mode,
            "control_policy": graph.control_policy,
            "memory_scope": graph.memory_scope,
            "access_scope": graph.access_scope,
            "selected_tool_ids": list(envelope.allowed_tool_ids if envelope else []),
            "multi_agent_parent_run_id": graph.run_id,
            "multi_agent_child_task_id": envelope.child_task_id if envelope else node.agent_id,
            "multi_agent_child_role": node.role,
            "multi_agent_spawn_depth": 1,
            "captured_turn_context": captured,
            "session_overrides": session_overrides,
            "persist_session_exchange": False,
        }

    def _child_prompt(self, envelope: ChildTaskEnvelope, *, role: str) -> str:
        return (
            f"Multi Agent {role} task for objective: {envelope.objective}\n"
            f"Bounded task: {envelope.bounded_task}\n"
            f"Context summary: {envelope.context_summary}\n"
            f"Expected output: {envelope.expected_output.to_dict()}\n"
            f"Acceptance check: {envelope.acceptance_check or 'Return inspectable work or an explicit terminal reason.'}\n"
            "You are a child-level node in Multi Agent mode. Do not spawn children "
            "or act as an owner agent. Stay inside the inherited capability, memory, "
            "access, and control-policy envelope."
        )

    def _child_model(self, graph: MultiAgentRunGraph, spec: Mapping[str, Any]) -> tuple[str, str]:
        model = _text(spec.get("model_token") or spec.get("model"))
        source = _text(spec.get("model_selection_source"))
        if model:
            if source in {"guild_preset", "owner_choice", "fallback", "selected_default"}:
                return model, source
            return model, "owner_choice"
        guild_id = _text(spec.get("guild_preset_id"))
        for preset in graph.guild_presets:
            if guild_id and preset.preset_id == guild_id and preset.model_token:
                return preset.model_token, "guild_preset"
        if graph.owner_agent.model_token:
            return graph.owner_agent.model_token, "selected_default"
        return "default", "fallback"

    def _apply_budget(
        self,
        specs: Sequence[Mapping[str, Any]],
        limits: MultiAgentRuntimeLimits,
    ) -> tuple[List[Dict[str, Any]], bool]:
        normalized = [dict(item) for item in specs if isinstance(item, Mapping)]
        limit = max(0, int(limits.max_children_total))
        if len(normalized) <= limit:
            return normalized, False
        return normalized[:limit], True

    def _normalize_child_specs(self, value: Any) -> List[Dict[str, Any]]:
        if isinstance(value, Mapping):
            value = value.get("children") or value.get("tasks") or []
        rows: List[Dict[str, Any]] = []
        for item in _list(value):
            if not isinstance(item, Mapping):
                continue
            spec = dict(item)
            bounded = _text(spec.get("bounded_task") or spec.get("task"))
            heading = _text(spec.get("heading") or spec.get("name"))
            if not bounded and heading:
                bounded = f"Work on {heading} for the objective."
            if not bounded:
                continue
            spec["bounded_task"] = bounded
            spec["heading"] = heading or f"Child {len(rows) + 1}"
            rows.append(spec)
        return rows

    def _guild_presets(self, context: Mapping[str, Any]) -> List[GuildPreset]:
        raw = (
            context.get("multi_agent_guild_presets")
            or context.get("guild_presets")
            or _dict(context.get("session_overrides")).get("multi_agent_guild_presets")
            or _dict(context.get("captured_turn_context")).get("multi_agent_guild_presets")
        )
        presets = [
            GuildPreset.from_dict(item)
            for item in _list(raw)
            if isinstance(item, Mapping)
        ]
        return sorted(
            presets,
            key=lambda preset: (
                preset.priority if preset.priority is not None else 999,
                preset.heading,
            ),
        )

    def _save(self, graph: MultiAgentRunGraph) -> MultiAgentRunGraph:
        saved = self.persistence.upsert_multi_agent_run(graph.user_id, graph.to_dict())
        return MultiAgentRunGraph.from_dict(saved)

    def _require_user(self, user_id: str) -> str:
        token = _text(user_id)
        if not token:
            raise ValueError("user_id is required.")
        return token


__all__ = ["MultiAgentRunService"]
