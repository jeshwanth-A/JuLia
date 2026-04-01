"""Conservative scheduler for governed task graphs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Sequence, Set, Tuple

from system.contracts.task_graph_v1 import (
    SchedulingPolicy,
    TaskGraph,
    TaskNode,
    TaskNodeStatus,
    TaskNodeType,
)


_TERMINAL_NODE_STATUSES = {
    TaskNodeStatus.COMPLETE,
    TaskNodeStatus.FAILED,
    TaskNodeStatus.SKIPPED,
}

_READ_ONLY_NODE_TYPES = {
    TaskNodeType.INVENTORY,
    TaskNodeType.MERGE,
}

_WRITE_NODE_TYPES = {
    TaskNodeType.TOOL_CALL,
    TaskNodeType.WORK_ITEM_UPDATE,
}


@dataclass(frozen=True)
class ScheduledBatch:
    """Single executable scheduler batch."""

    policy: SchedulingPolicy
    nodes: List[TaskNode]

    def to_dict(self) -> Dict[str, object]:
        return {
            "policy": self.policy.value,
            "node_ids": [node.node_id for node in self.nodes],
        }


class TaskGraphScheduler:
    """Select ready task-graph nodes with conservative conflict handling."""

    def ready_nodes(self, graph: TaskGraph) -> List[TaskNode]:
        node_by_id = {node.node_id: node for node in graph.nodes}
        ready: List[TaskNode] = []
        for node in graph.nodes:
            if node.status != TaskNodeStatus.PENDING:
                continue
            dependencies = [
                node_by_id[dependency_id]
                for dependency_id in node.depends_on
                if dependency_id in node_by_id
            ]
            if any(dependency.status == TaskNodeStatus.FAILED for dependency in dependencies):
                continue
            if all(
                dependency.status in {TaskNodeStatus.COMPLETE, TaskNodeStatus.SKIPPED}
                for dependency in dependencies
            ):
                ready.append(node)
        return ready

    def build_batches(self, graph: TaskGraph) -> List[ScheduledBatch]:
        ready = self.ready_nodes(graph)
        if not ready:
            return []
        if graph.scheduling_policy == SchedulingPolicy.SERIAL:
            return [
                ScheduledBatch(policy=SchedulingPolicy.SERIAL, nodes=[node])
                for node in ready
            ]
        if graph.scheduling_policy == SchedulingPolicy.PARALLEL_READ_ONLY:
            return self._build_parallel_read_only_batches(ready)
        return self._build_parallel_governed_batches(ready)

    def is_read_only(self, node: TaskNode) -> bool:
        if node.node_type in _READ_ONLY_NODE_TYPES:
            return True
        if node.node_type == TaskNodeType.APPROVAL_WAIT:
            return True
        metadata = dict(node.metadata or {})
        if metadata.get("read_only") is True:
            return True
        if node.node_type == TaskNodeType.AGENT_TASK and metadata.get("analysis_only") is True:
            return True
        return False

    def lock_keys(self, node: TaskNode) -> Tuple[str, ...]:
        metadata = dict(node.metadata or {})
        raw_locks = metadata.get("resource_locks")
        if isinstance(raw_locks, list):
            locks = [
                str(item).strip()
                for item in raw_locks
                if str(item).strip()
            ]
            if locks:
                return tuple(sorted(set(locks)))
        if self.is_read_only(node):
            return tuple()
        derived: Set[str] = set()
        for key in (
            "resource_id",
            "resource_ref",
            "work_item_id",
            "worktree_id",
            "path",
            "target_path",
        ):
            token = str(metadata.get(key, "")).strip()
            if token:
                derived.add(f"{key}:{token}")
        if not derived and node.node_type in _WRITE_NODE_TYPES:
            derived.add(f"node:{node.node_id}")
        return tuple(sorted(derived))

    def conflict_policy(self, node: TaskNode) -> str:
        metadata = dict(node.metadata or {})
        token = str(metadata.get("conflict_policy", "")).strip().lower()
        if token in {"exclusive", "shared", "optimistic"}:
            return token
        return "shared" if self.is_read_only(node) else "exclusive"

    def nodes_conflict(self, left: TaskNode, right: TaskNode) -> bool:
        left_locks = set(self.lock_keys(left))
        right_locks = set(self.lock_keys(right))
        if not left_locks or not right_locks:
            return False
        if left_locks.isdisjoint(right_locks):
            return False
        left_policy = self.conflict_policy(left)
        right_policy = self.conflict_policy(right)
        return not (left_policy == right_policy == "shared")

    def _build_parallel_read_only_batches(
        self,
        ready_nodes: Sequence[TaskNode],
    ) -> List[ScheduledBatch]:
        read_only = [node for node in ready_nodes if self.is_read_only(node)]
        writes = [node for node in ready_nodes if node not in read_only]
        batches: List[ScheduledBatch] = []
        if read_only:
            batches.append(
                ScheduledBatch(
                    policy=SchedulingPolicy.PARALLEL_READ_ONLY,
                    nodes=list(read_only),
                )
            )
        batches.extend(
            ScheduledBatch(policy=SchedulingPolicy.SERIAL, nodes=[node])
            for node in writes
        )
        return batches

    def _build_parallel_governed_batches(
        self,
        ready_nodes: Sequence[TaskNode],
    ) -> List[ScheduledBatch]:
        batches: List[ScheduledBatch] = []
        remaining = list(ready_nodes)
        read_only_nodes = [node for node in remaining if self.is_read_only(node)]
        if read_only_nodes:
            batches.append(
                ScheduledBatch(
                    policy=SchedulingPolicy.PARALLEL_GOVERNED
                    if len(read_only_nodes) > 1
                    else SchedulingPolicy.SERIAL,
                    nodes=read_only_nodes,
                )
            )
            remaining = [node for node in remaining if node not in read_only_nodes]
        while remaining:
            current: List[TaskNode] = []
            for node in list(remaining):
                if any(self.nodes_conflict(node, other) for other in current):
                    continue
                current.append(node)
                remaining.remove(node)
            if not current:
                current = [remaining.pop(0)]
            batches.append(
                ScheduledBatch(
                    policy=SchedulingPolicy.PARALLEL_GOVERNED
                    if len(current) > 1
                    else SchedulingPolicy.SERIAL,
                    nodes=current,
                )
            )
        return batches


def graph_is_complete(graph: TaskGraph) -> bool:
    return all(node.status in _TERMINAL_NODE_STATUSES for node in graph.nodes)


def graph_has_failures(graph: TaskGraph) -> bool:
    return any(node.status == TaskNodeStatus.FAILED for node in graph.nodes)


__all__ = [
    "ScheduledBatch",
    "TaskGraphScheduler",
    "graph_has_failures",
    "graph_is_complete",
]
