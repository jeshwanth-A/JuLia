"""Phase 6 task-graph planning, persistence, and governed execution."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any, Callable, Dict, List, Mapping, Sequence
from uuid import uuid4

from system.contracts.execution_scope_v1 import ExecutionScope
from system.contracts.observation_record_v1 import ObservationRecord
from system.contracts.task_graph_v1 import (
    SchedulingPolicy,
    TaskGraph,
    TaskNode,
    TaskNodeStatus,
    TaskNodeType,
)
from system.kernel.scheduler import TaskGraphScheduler, graph_is_complete
from system.kernel.turn_kernel import TurnKernel
from system.storage.observation_store import ObservationStore
from system.storage.task_graph_store import TaskGraphStore


def _normalize_session_id(session_id: Any) -> str:
    token = str(session_id or "").strip()
    return token or "session.anonymous"


def _dedupe_strings(values: Sequence[Any]) -> List[str]:
    seen: set[str] = set()
    rows: List[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _coerce_execution_scope(
    execution_scope: ExecutionScope | Mapping[str, Any] | None,
) -> ExecutionScope | None:
    if isinstance(execution_scope, ExecutionScope):
        return execution_scope
    if not isinstance(execution_scope, Mapping):
        return None
    scope_id = str(execution_scope.get("scope_id", "")).strip()
    turn_id = str(execution_scope.get("turn_id", "")).strip()
    if not scope_id or not turn_id:
        return None
    return ExecutionScope(
        scope_id=scope_id,
        turn_id=turn_id,
        allowed_tool_ids=_dedupe_strings(list(execution_scope.get("allowed_tool_ids") or [])),
        allowed_agent_ids=_dedupe_strings(
            list(execution_scope.get("allowed_agent_ids") or [])
        ),
        denied_tool_ids=_dedupe_strings(list(execution_scope.get("denied_tool_ids") or [])),
        source_proposal_id=(
            str(execution_scope.get("source_proposal_id", "")).strip() or None
            if execution_scope.get("source_proposal_id") is not None
            else None
        ),
        enforced=bool(execution_scope.get("enforced", True)),
    )


class TaskGraphService:
    """Own task-graph planning, execution, and durable task-graph state."""

    def __init__(
        self,
        *,
        task_graph_store: TaskGraphStore | None = None,
        turn_kernel: TurnKernel | None = None,
        observation_store: ObservationStore | None = None,
        scheduler: TaskGraphScheduler | None = None,
    ) -> None:
        self.task_graph_store = task_graph_store or TaskGraphStore()
        self.turn_kernel = turn_kernel or TurnKernel()
        self.observation_store = observation_store or self.turn_kernel.observation_store
        self.scheduler = scheduler or TaskGraphScheduler()

    def create_graph(
        self,
        *,
        session_id: str,
        turn_id: str,
        nodes: Sequence[TaskNode] | None = None,
        root_node_id: str | None = None,
        scheduling_policy: SchedulingPolicy = SchedulingPolicy.SERIAL,
        graph_id: str | None = None,
    ) -> TaskGraph:
        graph = TaskGraph(
            graph_id=str(graph_id or "").strip() or f"graph.{uuid4().hex[:12]}",
            turn_id=str(turn_id or "").strip(),
            nodes=list(nodes or []),
            root_node_id=str(root_node_id or "").strip() or None,
            scheduling_policy=scheduling_policy,
        )
        return self.save_graph(session_id, graph)

    def save_graph(
        self,
        session_id: str,
        graph: TaskGraph,
        *,
        phase: str = "saved",
    ) -> TaskGraph:
        session_token = _normalize_session_id(session_id)
        self.task_graph_store.save(graph, session_id=session_token)
        self._record_graph_summary(
            session_token,
            graph,
            phase=phase,
        )
        return graph

    def get_graph(self, session_id: str, graph_id: str) -> TaskGraph | None:
        return self.task_graph_store.get(_normalize_session_id(session_id), graph_id)

    def get_latest_graph(
        self,
        session_id: str,
        *,
        turn_id: str | None = None,
    ) -> TaskGraph | None:
        session_token = _normalize_session_id(session_id)
        if turn_id:
            rows = self.task_graph_store.list_for_turn(session_token, turn_id, limit=1)
            return rows[0] if rows else None
        return self.task_graph_store.get_latest(session_token)

    def list_graphs_for_turn(
        self,
        session_id: str,
        turn_id: str,
        *,
        limit: int | None = None,
    ) -> List[TaskGraph]:
        return self.task_graph_store.list_for_turn(
            _normalize_session_id(session_id),
            turn_id,
            limit=limit,
        )

    def build_child_agent_envelope(
        self,
        *,
        session_id: str,
        turn_id: str,
        agent_id: str,
        execution_scope: ExecutionScope | Mapping[str, Any] | None = None,
        allowed_tool_ids: Sequence[Any] | None = None,
        output_contract: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Dict[str, Any]:
        resolved_scope = _coerce_execution_scope(execution_scope)
        requested_agent_id = str(agent_id or "").strip()
        if not requested_agent_id:
            raise ValueError("agent_id is required for child-agent envelopes")
        if (
            resolved_scope is not None
            and resolved_scope.enforced
            and not resolved_scope.is_agent_allowed(requested_agent_id)
        ):
            raise RuntimeError(
                f"Child agent '{requested_agent_id}' is outside the approved execution scope."
            )
        requested_tool_ids = _dedupe_strings(list(allowed_tool_ids or []))
        if (
            resolved_scope is not None
            and resolved_scope.enforced
            and resolved_scope.allowed_tool_ids
        ):
            disallowed = [
                tool_id
                for tool_id in requested_tool_ids
                if tool_id not in resolved_scope.allowed_tool_ids
            ]
            if disallowed:
                raise RuntimeError(
                    "Child agent tool scope exceeds the approved execution scope: "
                    + ", ".join(disallowed)
                )
        child_allowed_tool_ids = requested_tool_ids or (
            list(resolved_scope.allowed_tool_ids) if resolved_scope is not None else []
        )
        child_scope = ExecutionScope(
            scope_id=f"scope.child.{uuid4().hex[:12]}",
            turn_id=str(turn_id or "").strip(),
            allowed_tool_ids=child_allowed_tool_ids,
            allowed_agent_ids=[requested_agent_id],
            denied_tool_ids=(
                list(resolved_scope.denied_tool_ids) if resolved_scope is not None else []
            ),
            source_proposal_id=(
                resolved_scope.source_proposal_id if resolved_scope is not None else None
            ),
            enforced=bool(resolved_scope.enforced) if resolved_scope is not None else True,
        )
        return {
            "turn_id": str(turn_id or "").strip(),
            "session_id": _normalize_session_id(session_id),
            "agent_id": requested_agent_id,
            "execution_scope": child_scope.to_dict(),
            "parent_scope_ref": (
                resolved_scope.scope_id if resolved_scope is not None else None
            ),
            "output_contract": {
                "mode": "observation_refs_only",
                "required_fields": ["observation_refs", "status"],
                **(
                    dict(output_contract)
                    if isinstance(output_contract, Mapping)
                    else {}
                ),
            },
            "metadata": dict(metadata or {}),
        }

    def plan_execution_graph(
        self,
        *,
        session_id: str,
        turn_id: str,
        action_class: str,
        selected_tool_ids: Sequence[Any] | None = None,
        selected_agent_ids: Sequence[Any] | None = None,
        execution_scope: ExecutionScope | Mapping[str, Any] | None = None,
        work_item_id: str | None = None,
        work_item_ref: str | None = None,
        tool_metadata_resolver: Callable[[str], Mapping[str, Any] | None] | None = None,
        graph_id: str | None = None,
        proposal_required: bool = False,
    ) -> TaskGraph:
        resolved_scope = _coerce_execution_scope(execution_scope)
        tool_ids = _dedupe_strings(selected_tool_ids or [])
        agent_ids = _dedupe_strings(selected_agent_ids or [])
        nodes: List[TaskNode] = []
        executable_node_ids: List[str] = []

        if proposal_required and not tool_ids and not agent_ids:
            approval_node = TaskNode(
                node_id="node.approval",
                node_type=TaskNodeType.APPROVAL_WAIT,
                status=TaskNodeStatus.PENDING,
                scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                metadata={
                    "action_class": str(action_class or "").strip(),
                    "reason": "proposal_scope_required",
                    "read_only": True,
                    "conflict_policy": "shared",
                },
            )
            nodes.append(approval_node)
            executable_node_ids.append(approval_node.node_id)

        for index, tool_id in enumerate(tool_ids, start=1):
            metadata = (
                dict(tool_metadata_resolver(tool_id) or {})
                if callable(tool_metadata_resolver)
                else {}
            )
            read_only = bool(metadata.get("read_only", False))
            node = TaskNode(
                node_id=f"node.tool.{index}",
                node_type=(
                    TaskNodeType.INVENTORY if read_only else TaskNodeType.TOOL_CALL
                ),
                status=TaskNodeStatus.PENDING,
                scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                metadata={
                    "tool_name": tool_id,
                    "read_only": read_only,
                    "conflict_policy": (
                        "shared" if read_only else "exclusive"
                    ),
                    "resource_locks": list(metadata.get("resource_locks") or []),
                    "planned": True,
                    **metadata,
                },
            )
            nodes.append(node)
            executable_node_ids.append(node.node_id)

        child_allowed_tool_ids = (
            list(resolved_scope.allowed_tool_ids)
            if resolved_scope is not None and resolved_scope.allowed_tool_ids
            else tool_ids
        )
        for index, agent_id in enumerate(agent_ids, start=1):
            envelope = self.build_child_agent_envelope(
                session_id=session_id,
                turn_id=turn_id,
                agent_id=agent_id,
                execution_scope=resolved_scope,
                allowed_tool_ids=child_allowed_tool_ids,
                metadata={"delegation_surface": "task_graph"},
            )
            node = TaskNode(
                node_id=f"node.agent.{index}",
                node_type=TaskNodeType.AGENT_TASK,
                status=TaskNodeStatus.PENDING,
                scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                metadata={
                    "agent_id": agent_id,
                    "child_agent_envelope": envelope,
                    "delegation_surface": "task_graph",
                    "observation_contract": "observation_refs_only",
                    "read_only": False,
                    "conflict_policy": "exclusive",
                    "resource_locks": [f"agent:{agent_id}"],
                    "planned": True,
                },
            )
            nodes.append(node)
            executable_node_ids.append(node.node_id)

        merge_node_id = "node.merge"
        nodes.append(
            TaskNode(
                node_id=merge_node_id,
                node_type=TaskNodeType.MERGE,
                status=TaskNodeStatus.PENDING,
                depends_on=list(executable_node_ids),
                scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                metadata={
                    "merge_mode": "observation_refs_only",
                    "consumed_observation_refs": [],
                    "read_only": True,
                    "conflict_policy": "shared",
                    "planned": True,
                },
            )
        )
        if str(work_item_id or "").strip() or str(work_item_ref or "").strip():
            nodes.append(
                TaskNode(
                    node_id="node.work_item_update",
                    node_type=TaskNodeType.WORK_ITEM_UPDATE,
                    status=TaskNodeStatus.PENDING,
                    depends_on=[merge_node_id],
                    scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                    metadata={
                        "work_item_id": str(work_item_id or "").strip() or None,
                        "work_item_ref": str(work_item_ref or "").strip() or None,
                        "update_mode": "deterministic_merge",
                        "resource_locks": (
                            [f"work_item:{str(work_item_id).strip()}"]
                            if str(work_item_id or "").strip()
                            else []
                        ),
                        "planned": True,
                    },
                )
            )

        graph = TaskGraph(
            graph_id=str(graph_id or "").strip() or f"graph.{uuid4().hex[:12]}",
            turn_id=str(turn_id or "").strip(),
            nodes=nodes,
            root_node_id=executable_node_ids[0] if executable_node_ids else merge_node_id,
            scheduling_policy=self._infer_scheduling_policy(
                nodes,
                len(executable_node_ids) > 1,
            ),
        )
        return self.save_graph(session_id, graph, phase="planned")

    def materialize_execution_graph(
        self,
        *,
        session_id: str,
        turn_id: str,
        raw_steps: Any,
        observation_records: Sequence[ObservationRecord] | None = None,
        execution_scope: ExecutionScope | Mapping[str, Any] | None = None,
        work_item_id: str | None = None,
        work_item_ref: str | None = None,
        graph_id: str | None = None,
        persist: bool = True,
    ) -> TaskGraph:
        resolved_scope = _coerce_execution_scope(execution_scope)
        records = list(observation_records or [])
        record_index = 0
        nodes: List[TaskNode] = []
        sequential_barrier_ids: List[str] = []
        parallel_group_nodes: Dict[str, List[str]] = {}
        parallel_group_anchors: Dict[str, List[str]] = {}
        all_observation_refs: List[str] = []
        root_node_id: str | None = None
        has_parallel_group = False

        for step_index, raw_step in enumerate(list(raw_steps or []), start=1):
            if not isinstance(raw_step, Mapping):
                continue
            tool_calls = [
                dict(item)
                for item in list(raw_step.get("tool_calls") or [])
                if isinstance(item, Mapping)
            ]
            observations = [
                dict(item)
                for item in list(raw_step.get("observations") or [])
                if isinstance(item, Mapping)
            ]
            for observation_index, observation in enumerate(observations, start=1):
                tool_call = (
                    tool_calls[observation_index - 1]
                    if observation_index - 1 < len(tool_calls)
                    else {}
                )
                node_id = f"node.{step_index}.{observation_index}"
                tool_name = str(
                    observation.get("tool_name") or tool_call.get("name") or "respond"
                ).strip() or "respond"
                result = observation.get("result")
                success = bool(observation.get("success", False))
                parallel_group = str(
                    observation.get("parallel_group")
                    or raw_step.get("parallel_group")
                    or ""
                ).strip()
                if parallel_group:
                    has_parallel_group = True
                    if parallel_group not in parallel_group_anchors:
                        parallel_group_anchors[parallel_group] = list(sequential_barrier_ids)
                    depends_on = list(parallel_group_anchors[parallel_group])
                else:
                    if parallel_group_nodes:
                        sequential_barrier_ids = _dedupe_strings(
                            [
                                node_id
                                for node_ids in parallel_group_nodes.values()
                                for node_id in node_ids
                            ]
                        )
                        parallel_group_nodes.clear()
                        parallel_group_anchors.clear()
                    depends_on = list(sequential_barrier_ids)

                record = records[record_index] if record_index < len(records) else None
                if record is not None:
                    record_index += 1
                observation_refs = (
                    [record.observation_id]
                    if record is not None and str(record.observation_id).strip()
                    else []
                )
                all_observation_refs.extend(observation_refs)
                node_type = self._infer_node_type(
                    tool_name=tool_name,
                    result=result,
                    explicit_value=(
                        observation.get("node_type")
                        or raw_step.get("node_type")
                        or ""
                    ),
                )
                metadata = self._build_execution_node_metadata(
                    node_type=node_type,
                    tool_name=tool_name,
                    tool_call=tool_call,
                    result=result,
                    success=success,
                    step_index=step_index,
                    observation_index=observation_index,
                    parallel_group=parallel_group or None,
                )
                nodes.append(
                    TaskNode(
                        node_id=node_id,
                        node_type=node_type,
                        status=(
                            TaskNodeStatus.COMPLETE if success else TaskNodeStatus.FAILED
                        ),
                        depends_on=depends_on,
                        scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                        observation_refs=observation_refs,
                        metadata=metadata,
                    )
                )
                if root_node_id is None:
                    root_node_id = node_id
                if parallel_group:
                    parallel_group_nodes.setdefault(parallel_group, []).append(node_id)
                else:
                    sequential_barrier_ids = [node_id]

        if parallel_group_nodes:
            sequential_barrier_ids = _dedupe_strings(
                [node_id for node_ids in parallel_group_nodes.values() for node_id in node_ids]
            )

        merge_refs = _dedupe_strings(all_observation_refs)
        merge_node_id = "node.merge"
        nodes.append(
            TaskNode(
                node_id=merge_node_id,
                node_type=TaskNodeType.MERGE,
                status=TaskNodeStatus.COMPLETE if merge_refs or not nodes else TaskNodeStatus.PENDING,
                depends_on=list(sequential_barrier_ids),
                scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                observation_refs=merge_refs,
                metadata={
                    "merge_mode": "observation_refs_only",
                    "consumed_observation_refs": merge_refs,
                    "read_only": True,
                    "conflict_policy": "shared",
                },
            )
        )
        if root_node_id is None:
            root_node_id = merge_node_id

        if str(work_item_id or "").strip() or str(work_item_ref or "").strip():
            nodes.append(
                TaskNode(
                    node_id="node.work_item_update",
                    node_type=TaskNodeType.WORK_ITEM_UPDATE,
                    status=TaskNodeStatus.COMPLETE if merge_refs else TaskNodeStatus.PENDING,
                    depends_on=[merge_node_id],
                    scope_ref=resolved_scope.scope_id if resolved_scope is not None else None,
                    metadata={
                        "work_item_id": str(work_item_id or "").strip() or None,
                        "work_item_ref": str(work_item_ref or "").strip() or None,
                        "update_mode": "deterministic_merge",
                        "resource_locks": (
                            [f"work_item:{str(work_item_id).strip()}"]
                            if str(work_item_id or "").strip()
                            else []
                        ),
                    },
                )
            )

        graph = TaskGraph(
            graph_id=str(graph_id or "").strip() or f"graph.{uuid4().hex[:12]}",
            turn_id=str(turn_id or "").strip(),
            nodes=nodes,
            root_node_id=root_node_id,
            scheduling_policy=self._infer_scheduling_policy(nodes, has_parallel_group),
        )
        if not persist:
            return graph
        return self.save_graph(session_id, graph)

    def reconcile_execution_graph(
        self,
        *,
        session_id: str,
        planned_graph: TaskGraph | None = None,
        graph_id: str | None = None,
        raw_steps: Any,
        observation_records: Sequence[ObservationRecord] | None = None,
        execution_scope: ExecutionScope | Mapping[str, Any] | None = None,
        work_item_id: str | None = None,
        work_item_ref: str | None = None,
    ) -> TaskGraph:
        resolved_planned_graph = planned_graph
        if resolved_planned_graph is None and str(graph_id or "").strip():
            resolved_planned_graph = self.get_graph(
                session_id,
                str(graph_id or "").strip(),
            )
        if resolved_planned_graph is None:
            return self.materialize_execution_graph(
                session_id=session_id,
                turn_id=str(getattr(planned_graph, "turn_id", "") or ""),
                raw_steps=raw_steps,
                observation_records=observation_records,
                execution_scope=execution_scope,
                work_item_id=work_item_id,
                work_item_ref=work_item_ref,
            )

        actual_graph = self.materialize_execution_graph(
            session_id=session_id,
            turn_id=resolved_planned_graph.turn_id,
            raw_steps=raw_steps,
            observation_records=observation_records,
            execution_scope=execution_scope,
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
            persist=False,
        )
        planned_exec = [
            node
            for node in resolved_planned_graph.nodes
            if node.node_type not in {TaskNodeType.MERGE, TaskNodeType.WORK_ITEM_UPDATE}
        ]
        actual_exec = [
            node
            for node in actual_graph.nodes
            if node.node_type not in {TaskNodeType.MERGE, TaskNodeType.WORK_ITEM_UPDATE}
        ]
        used_actual_ids: set[str] = set()
        merged_nodes: List[TaskNode] = []

        for planned_node in planned_exec:
            match = self._match_actual_node(planned_node, actual_exec, used_actual_ids)
            if match is None:
                merged_nodes.append(planned_node)
                continue
            used_actual_ids.add(match.node_id)
            merged_nodes.append(
                replace(
                    planned_node,
                    status=match.status,
                    observation_refs=_dedupe_strings(
                        [*planned_node.observation_refs, *match.observation_refs]
                    ),
                    metadata={**dict(planned_node.metadata), **dict(match.metadata)},
                )
            )

        merged_nodes.extend(
            node for node in actual_exec if node.node_id not in used_actual_ids
        )
        executable_node_ids = [
            node.node_id
            for node in merged_nodes
            if node.node_type not in {TaskNodeType.MERGE, TaskNodeType.WORK_ITEM_UPDATE}
        ]

        actual_merge = next(
            (node for node in actual_graph.nodes if node.node_type == TaskNodeType.MERGE),
            None,
        )
        if actual_merge is not None:
            planned_merge = next(
                (
                    node
                    for node in resolved_planned_graph.nodes
                    if node.node_type == TaskNodeType.MERGE
                ),
                None,
            )
            merge_template = planned_merge or actual_merge
            merged_nodes.append(
                replace(
                    merge_template,
                    status=actual_merge.status,
                    depends_on=list(executable_node_ids),
                    observation_refs=list(actual_merge.observation_refs),
                    metadata={**dict(merge_template.metadata), **dict(actual_merge.metadata)},
                )
            )

        actual_work_item_node = next(
            (
                node
                for node in actual_graph.nodes
                if node.node_type == TaskNodeType.WORK_ITEM_UPDATE
            ),
            None,
        )
        if actual_work_item_node is not None:
            planned_work_item_node = next(
                (
                    node
                    for node in resolved_planned_graph.nodes
                    if node.node_type == TaskNodeType.WORK_ITEM_UPDATE
                ),
                None,
            )
            work_item_template = planned_work_item_node or actual_work_item_node
            merged_nodes.append(
                replace(
                    work_item_template,
                    status=actual_work_item_node.status,
                    depends_on=["node.merge"],
                    observation_refs=list(actual_work_item_node.observation_refs),
                    metadata={
                        **dict(work_item_template.metadata),
                        **dict(actual_work_item_node.metadata),
                    },
                )
            )

        reconciled_graph = replace(
            resolved_planned_graph,
            nodes=merged_nodes,
            scheduling_policy=resolved_planned_graph.scheduling_policy,
        )
        return self.save_graph(session_id, reconciled_graph, phase="reconciled")

    def build_deterministic_merge(
        self,
        *,
        session_id: str,
        observation_refs: Sequence[Any],
    ) -> Dict[str, Any]:
        session_token = _normalize_session_id(session_id)
        refs = _dedupe_strings(observation_refs)
        observations = [
            self.turn_kernel.get_observation(session_token, observation_id)
            for observation_id in refs
        ]
        resolved = [row for row in observations if row is not None]
        return {
            "merge_mode": "observation_refs_only",
            "consumed_observation_refs": refs,
            "tool_names": _dedupe_strings([row.tool_name for row in resolved]),
            "outputs": [
                {
                    "observation_id": row.observation_id,
                    "tool_name": row.tool_name,
                    "timestamp": row.timestamp,
                    "output_summary": dict(row.output_summary),
                    "completeness": row.completeness.value,
                }
                for row in resolved
            ],
        }

    def execute_graph(
        self,
        *,
        session_id: str,
        graph_id: str | None = None,
        graph: TaskGraph | None = None,
        inventory_executor: Callable[[TaskNode], Any] | None = None,
        tool_executor: Callable[[TaskNode], Any] | None = None,
        agent_task_executor: Callable[[TaskNode, Dict[str, Any] | None], Any] | None = None,
        approval_wait_executor: Callable[[TaskNode], Any] | None = None,
        merge_executor: Callable[[TaskNode, Dict[str, Any]], Any] | None = None,
        work_item_update_executor: Callable[[TaskNode, Dict[str, Any]], Any] | None = None,
        max_workers: int = 4,
    ) -> TaskGraph:
        session_token = _normalize_session_id(session_id)
        resolved_graph = graph
        if resolved_graph is None:
            if not str(graph_id or "").strip():
                raise ValueError("graph_id or graph is required")
            resolved_graph = self.get_graph(session_token, str(graph_id or "").strip())
        if resolved_graph is None:
            raise KeyError(f"Unknown task graph '{graph_id}'")

        while not graph_is_complete(resolved_graph):
            batches = self.scheduler.build_batches(resolved_graph)
            if not batches:
                break
            for batch in batches:
                resolved_graph = self._mark_batch_status(
                    resolved_graph,
                    batch.nodes,
                    TaskNodeStatus.RUNNING,
                )
                self.save_graph(session_token, resolved_graph)
                outcomes = self._execute_batch(
                    batch.nodes,
                    inventory_executor=inventory_executor,
                    tool_executor=tool_executor,
                    agent_task_executor=agent_task_executor,
                    approval_wait_executor=approval_wait_executor,
                    merge_executor=merge_executor,
                    work_item_update_executor=work_item_update_executor,
                    graph=resolved_graph,
                    session_id=session_token,
                    max_workers=max_workers,
                )
                for node_id, outcome in outcomes.items():
                    resolved_graph = self._apply_node_outcome(
                        session_id=session_token,
                        graph=resolved_graph,
                        node_id=node_id,
                        outcome=outcome,
                    )
                self.save_graph(session_token, resolved_graph)
        return self.save_graph(session_token, resolved_graph)

    def _execute_batch(
        self,
        nodes: Sequence[TaskNode],
        *,
        inventory_executor: Callable[[TaskNode], Any] | None,
        tool_executor: Callable[[TaskNode], Any] | None,
        agent_task_executor: Callable[[TaskNode, Dict[str, Any] | None], Any] | None,
        approval_wait_executor: Callable[[TaskNode], Any] | None,
        merge_executor: Callable[[TaskNode, Dict[str, Any]], Any] | None,
        work_item_update_executor: Callable[[TaskNode, Dict[str, Any]], Any] | None,
        graph: TaskGraph,
        session_id: str,
        max_workers: int,
    ) -> Dict[str, Dict[str, Any]]:
        def _run(node: TaskNode) -> Dict[str, Any]:
            return self._execute_node(
                node,
                inventory_executor=inventory_executor,
                tool_executor=tool_executor,
                agent_task_executor=agent_task_executor,
                approval_wait_executor=approval_wait_executor,
                merge_executor=merge_executor,
                work_item_update_executor=work_item_update_executor,
                graph=graph,
                session_id=session_id,
            )

        if len(nodes) <= 1:
            node = nodes[0]
            return {node.node_id: _run(node)}

        outcomes: Dict[str, Dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(nodes)))) as pool:
            future_map = {pool.submit(_run, node): node for node in nodes}
            for future, node in future_map.items():
                outcomes[node.node_id] = future.result()
        return outcomes

    def _execute_node(
        self,
        node: TaskNode,
        *,
        inventory_executor: Callable[[TaskNode], Any] | None,
        tool_executor: Callable[[TaskNode], Any] | None,
        agent_task_executor: Callable[[TaskNode, Dict[str, Any] | None], Any] | None,
        approval_wait_executor: Callable[[TaskNode], Any] | None,
        merge_executor: Callable[[TaskNode, Dict[str, Any]], Any] | None,
        work_item_update_executor: Callable[[TaskNode, Dict[str, Any]], Any] | None,
        graph: TaskGraph,
        session_id: str,
    ) -> Dict[str, Any]:
        try:
            if node.node_type == TaskNodeType.INVENTORY:
                result = inventory_executor(node) if callable(inventory_executor) else {}
                return {"status": TaskNodeStatus.COMPLETE, "result": result}
            if node.node_type == TaskNodeType.TOOL_CALL:
                result = tool_executor(node) if callable(tool_executor) else {}
                return {"status": TaskNodeStatus.COMPLETE, "result": result}
            if node.node_type == TaskNodeType.AGENT_TASK:
                envelope = (
                    dict(node.metadata.get("child_agent_envelope"))
                    if isinstance(node.metadata.get("child_agent_envelope"), Mapping)
                    else None
                )
                result = (
                    agent_task_executor(node, envelope)
                    if callable(agent_task_executor)
                    else {"status": "complete", "observation_refs": list(node.observation_refs)}
                )
                return {"status": TaskNodeStatus.COMPLETE, "result": result}
            if node.node_type == TaskNodeType.APPROVAL_WAIT:
                result = (
                    approval_wait_executor(node)
                    if callable(approval_wait_executor)
                    else {"status": "waiting"}
                )
                waiting = bool(
                    isinstance(result, Mapping)
                    and str(result.get("status", "")).strip().lower() == "waiting"
                )
                return {
                    "status": TaskNodeStatus.WAITING if waiting else TaskNodeStatus.COMPLETE,
                    "result": result,
                }
            if node.node_type == TaskNodeType.MERGE:
                merge_payload = self.build_deterministic_merge(
                    session_id=session_id,
                    observation_refs=self._resolve_node_observation_refs(graph, node),
                )
                result = (
                    merge_executor(node, merge_payload)
                    if callable(merge_executor)
                    else merge_payload
                )
                return {"status": TaskNodeStatus.COMPLETE, "result": result}
            if node.node_type == TaskNodeType.WORK_ITEM_UPDATE:
                merge_inputs = self.build_deterministic_merge(
                    session_id=session_id,
                    observation_refs=self._resolve_node_observation_refs(graph, node),
                )
                result = (
                    work_item_update_executor(node, merge_inputs)
                    if callable(work_item_update_executor)
                    else {
                        "status": "complete",
                        "work_item_id": node.metadata.get("work_item_id"),
                        "work_item_ref": node.metadata.get("work_item_ref"),
                        "merge_inputs": merge_inputs,
                    }
                )
                return {"status": TaskNodeStatus.COMPLETE, "result": result}
            return {
                "status": TaskNodeStatus.SKIPPED,
                "result": {"warning": "unsupported_node_type"},
            }
        except Exception as exc:
            return {
                "status": TaskNodeStatus.FAILED,
                "error": str(exc),
            }

    def _apply_node_outcome(
        self,
        *,
        session_id: str,
        graph: TaskGraph,
        node_id: str,
        outcome: Mapping[str, Any],
    ) -> TaskGraph:
        node = next((item for item in graph.nodes if item.node_id == node_id), None)
        if node is None:
            return graph
        next_status = outcome.get("status", TaskNodeStatus.COMPLETE)
        if not isinstance(next_status, TaskNodeStatus):
            next_status = TaskNodeStatus(str(next_status))
        metadata = dict(node.metadata)
        result = outcome.get("result")
        observation_refs = list(node.observation_refs)

        if node.node_type in {
            TaskNodeType.INVENTORY,
            TaskNodeType.TOOL_CALL,
            TaskNodeType.AGENT_TASK,
        } and next_status == TaskNodeStatus.COMPLETE:
            if isinstance(result, Mapping) and result.get("observation_refs") is not None:
                observation_refs = _dedupe_strings(
                    [*observation_refs, *list(result.get("observation_refs") or [])]
                )
            else:
                tool_name = str(metadata.get("tool_name", "")).strip() or node.node_id
                recorded = self.turn_kernel.record_observation(
                    session_id=session_id,
                    turn_id=graph.turn_id,
                    tool_name=tool_name,
                    input_summary=dict(metadata.get("input_summary", {}))
                    if isinstance(metadata.get("input_summary"), Mapping)
                    else {},
                    output_summary=self._result_summary(result),
                    raw_output=dict(result) if isinstance(result, Mapping) else {"value": result},
                )
                observation_refs = _dedupe_strings([*observation_refs, recorded.observation_id])
        elif node.node_type == TaskNodeType.MERGE and isinstance(result, Mapping):
            metadata["merge_result"] = dict(result)
            observation_refs = _dedupe_strings(
                [*observation_refs, *list(result.get("consumed_observation_refs") or [])]
            )
        elif node.node_type == TaskNodeType.WORK_ITEM_UPDATE and isinstance(result, Mapping):
            metadata["work_item_update_result"] = dict(result)

        error_text = str(outcome.get("error", "") or "").strip()
        if error_text:
            metadata["error"] = error_text

        updated_node = replace(
            node,
            status=next_status,
            observation_refs=observation_refs,
            metadata=metadata,
        )
        updated_nodes = [
            updated_node if item.node_id == node_id else item for item in graph.nodes
        ]
        return replace(graph, nodes=updated_nodes)

    def _match_actual_node(
        self,
        planned_node: TaskNode,
        actual_nodes: Sequence[TaskNode],
        used_actual_ids: set[str],
    ) -> TaskNode | None:
        planned_tool_name = str(planned_node.metadata.get("tool_name", "")).strip()
        planned_agent_id = str(planned_node.metadata.get("agent_id", "")).strip()
        for actual_node in actual_nodes:
            if actual_node.node_id in used_actual_ids:
                continue
            if actual_node.node_type != planned_node.node_type:
                continue
            actual_tool_name = str(actual_node.metadata.get("tool_name", "")).strip()
            actual_agent_id = str(actual_node.metadata.get("agent_id", "")).strip()
            if planned_tool_name and actual_tool_name and planned_tool_name != actual_tool_name:
                continue
            if planned_agent_id and actual_agent_id and planned_agent_id != actual_agent_id:
                continue
            return actual_node
        return None

    def _mark_batch_status(
        self,
        graph: TaskGraph,
        nodes: Sequence[TaskNode],
        status: TaskNodeStatus,
    ) -> TaskGraph:
        target_ids = {node.node_id for node in nodes}
        updated_nodes = [
            replace(node, status=status) if node.node_id in target_ids else node
            for node in graph.nodes
        ]
        return replace(graph, nodes=updated_nodes)

    def _result_summary(self, result: Any) -> Dict[str, Any]:
        if not isinstance(result, Mapping):
            return {"value": result}
        summary: Dict[str, Any] = {}
        for key in (
            "status",
            "count",
            "total_count",
            "resource_type",
            "file_id",
            "vision_id",
            "item_id",
            "work_item_id",
        ):
            if key in result and result.get(key) is not None:
                summary[key] = result.get(key)
        if not summary:
            summary["keys"] = sorted(str(key) for key in result.keys())[:10]
        return summary

    def _infer_node_type(
        self,
        *,
        tool_name: str,
        result: Any,
        explicit_value: Any,
    ) -> TaskNodeType:
        token = str(explicit_value or "").strip().lower()
        if token:
            try:
                return TaskNodeType(token)
            except ValueError:
                pass
        if isinstance(result, Mapping):
            schema = str(result.get("schema", "")).strip().lower()
            if schema in {"inventory_page_v1", "inventory_aggregate_v1"}:
                return TaskNodeType.INVENTORY
            if str(result.get("agent_id", "")).strip():
                return TaskNodeType.AGENT_TASK
        lowered = str(tool_name or "").strip().lower()
        if lowered.startswith("list_") or lowered.startswith("summarize_"):
            return TaskNodeType.INVENTORY
        if lowered in {"spawn_agent", "delegate_agent_task", "run_agent_task"}:
            return TaskNodeType.AGENT_TASK
        return TaskNodeType.TOOL_CALL

    def _build_execution_node_metadata(
        self,
        *,
        node_type: TaskNodeType,
        tool_name: str,
        tool_call: Mapping[str, Any],
        result: Any,
        success: bool,
        step_index: int,
        observation_index: int,
        parallel_group: str | None,
    ) -> Dict[str, Any]:
        arguments = (
            dict(tool_call.get("arguments", {}))
            if isinstance(tool_call.get("arguments"), Mapping)
            else {}
        )
        read_only = self._is_result_read_only(
            node_type=node_type,
            tool_name=tool_name,
            result=result,
        )
        metadata: Dict[str, Any] = {
            "tool_name": str(tool_name or "").strip(),
            "input_summary": arguments,
            "step_index": step_index,
            "observation_index": observation_index,
            "success": bool(success),
            "read_only": read_only,
            "conflict_policy": "shared" if read_only else "exclusive",
        }
        if parallel_group:
            metadata["parallel_group"] = parallel_group
        resource_locks = self._resource_locks_from_result(
            node_type=node_type,
            tool_name=tool_name,
            tool_call=tool_call,
            result=result,
            read_only=read_only,
        )
        if resource_locks:
            metadata["resource_locks"] = resource_locks
        return metadata

    def _is_result_read_only(
        self,
        *,
        node_type: TaskNodeType,
        tool_name: str,
        result: Any,
    ) -> bool:
        if node_type in {
            TaskNodeType.INVENTORY,
            TaskNodeType.MERGE,
            TaskNodeType.APPROVAL_WAIT,
        }:
            return True
        if node_type == TaskNodeType.AGENT_TASK:
            if isinstance(result, Mapping) and bool(result.get("analysis_only")):
                return True
            return False
        if isinstance(result, Mapping):
            truth = result.get("_truth")
            if isinstance(truth, Mapping) and truth.get("durable_write") is True:
                return False
            if isinstance(result.get("_action_log"), Mapping):
                return False
            if str(result.get("schema", "")).strip().lower() in {
                "inventory_page_v1",
                "inventory_aggregate_v1",
            }:
                return True
        lowered = str(tool_name or "").strip().lower()
        if lowered.startswith("get_") or lowered.startswith("read_") or lowered.startswith("list_"):
            return True
        return False

    def _resource_locks_from_result(
        self,
        *,
        node_type: TaskNodeType,
        tool_name: str,
        tool_call: Mapping[str, Any],
        result: Any,
        read_only: bool,
    ) -> List[str]:
        if read_only:
            return []
        locks: List[str] = []
        arguments = (
            dict(tool_call.get("arguments", {}))
            if isinstance(tool_call.get("arguments"), Mapping)
            else {}
        )
        for key in (
            "path",
            "target_path",
            "work_item_id",
            "item_id",
            "file_id",
            "vision_id",
        ):
            token = str(arguments.get(key, "")).strip()
            if token:
                locks.append(f"{key}:{token}")
        if isinstance(result, Mapping):
            for key in ("work_item_id", "item_id", "file_id", "vision_id"):
                token = str(result.get(key, "")).strip()
                if token:
                    locks.append(f"{key}:{token}")
        if not locks and node_type == TaskNodeType.TOOL_CALL:
            locks.append(f"tool:{str(tool_name or '').strip().lower()}")
        return _dedupe_strings(locks)

    def _infer_scheduling_policy(
        self,
        nodes: Sequence[TaskNode],
        has_parallel_group: bool,
    ) -> SchedulingPolicy:
        executable = [
            node
            for node in nodes
            if node.node_type not in {TaskNodeType.MERGE, TaskNodeType.WORK_ITEM_UPDATE}
        ]
        if not executable:
            return SchedulingPolicy.SERIAL
        if has_parallel_group:
            if all(self.scheduler.is_read_only(node) for node in executable):
                return SchedulingPolicy.PARALLEL_READ_ONLY
            return SchedulingPolicy.PARALLEL_GOVERNED
        if len(executable) > 1 and all(self.scheduler.is_read_only(node) for node in executable):
            return SchedulingPolicy.PARALLEL_READ_ONLY
        return SchedulingPolicy.SERIAL

    def _resolve_node_observation_refs(
        self,
        graph: TaskGraph,
        node: TaskNode,
    ) -> List[str]:
        if node.observation_refs:
            return _dedupe_strings(node.observation_refs)
        node_by_id = {item.node_id: item for item in graph.nodes}
        seen: set[str] = set()
        refs: List[str] = []

        visited: set[str] = set()

        def _walk(current_id: str) -> None:
            if current_id in visited:
                return
            visited.add(current_id)
            current = node_by_id.get(current_id)
            if current is None:
                return
            for observation_ref in current.observation_refs:
                token = str(observation_ref or "").strip()
                if token and token not in seen:
                    seen.add(token)
                    refs.append(token)
            for dependency_id in current.depends_on:
                _walk(dependency_id)

        for dependency_id in node.depends_on:
            _walk(dependency_id)
        return refs

    def _record_graph_summary(
        self,
        session_id: str,
        graph: TaskGraph,
        *,
        phase: str,
    ) -> None:
        try:
            self.turn_kernel.update_turn(
                graph.turn_id,
                session_id,
                intent_frame_patch={
                    "task_graph": {
                        "graph_id": graph.graph_id,
                        "root_node_id": graph.root_node_id,
                        "scheduling_policy": graph.scheduling_policy.value,
                        "node_count": len(graph.nodes),
                        "completed_node_ids": [
                            node.node_id
                            for node in graph.nodes
                            if node.status == TaskNodeStatus.COMPLETE
                        ],
                        "failed_node_ids": [
                            node.node_id
                            for node in graph.nodes
                            if node.status == TaskNodeStatus.FAILED
                        ],
                        "phase": phase,
                    }
                },
            )
        except KeyError:
            return


__all__ = ["TaskGraphService"]
