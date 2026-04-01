"""Task graph contract v1 — governed supervisor execution model.

Replaces the flat serial tool loop with a structured task graph where
each node represents a discrete unit of work with explicit scope
and dependency edges.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


SCHEMA_NAME = "task_graph_v1"


class TaskNodeType(str, enum.Enum):
    INVENTORY = "inventory"
    TOOL_CALL = "tool_call"
    AGENT_TASK = "agent_task"
    APPROVAL_WAIT = "approval_wait"
    MERGE = "merge"
    WORK_ITEM_UPDATE = "work_item_update"


class TaskNodeStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    SKIPPED = "skipped"
    WAITING = "waiting"


@dataclass(frozen=True)
class TaskNode:
    """Single node in the task graph."""

    node_id: str
    node_type: TaskNodeType
    status: TaskNodeStatus = TaskNodeStatus.PENDING
    parent_node_id: Optional[str] = None
    depends_on: List[str] = field(default_factory=list)
    scope_ref: Optional[str] = None
    observation_refs: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "status": self.status.value,
            "parent_node_id": self.parent_node_id,
            "depends_on": list(self.depends_on),
            "scope_ref": self.scope_ref,
            "observation_refs": list(self.observation_refs),
            "metadata": dict(self.metadata),
        }


class SchedulingPolicy(str, enum.Enum):
    SERIAL = "serial"
    PARALLEL_READ_ONLY = "parallel_read_only"
    PARALLEL_GOVERNED = "parallel_governed"


@dataclass(frozen=True)
class TaskGraph:
    """Governed task execution graph."""

    graph_id: str
    turn_id: str
    nodes: List[TaskNode] = field(default_factory=list)
    root_node_id: Optional[str] = None
    scheduling_policy: SchedulingPolicy = SchedulingPolicy.SERIAL

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "graph_id": self.graph_id,
            "turn_id": self.turn_id,
            "nodes": [node.to_dict() for node in self.nodes],
            "root_node_id": self.root_node_id,
            "scheduling_policy": self.scheduling_policy.value,
        }


__all__ = [
    "SCHEMA_NAME",
    "SchedulingPolicy",
    "TaskGraph",
    "TaskNode",
    "TaskNodeStatus",
    "TaskNodeType",
]
