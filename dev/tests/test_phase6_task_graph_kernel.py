from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import dev.backend.services.agent_service as agent_service_module
from dev.backend.services.agent_service import AgentService
from system.contracts import RouteCandidateRecord
from system.contracts.proposal_selection_v1 import ProposalState
from system.contracts.task_graph_v1 import (
    SchedulingPolicy,
    TaskGraph,
    TaskNode,
    TaskNodeStatus,
    TaskNodeType,
)
from system.kernel.scheduler import TaskGraphScheduler
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_intent_resolver import TurnClass, TurnIntentResolver
from system.kernel.turn_kernel import TurnKernel
from system.storage.context_store import ContextStore
from system.storage.observation_store import ObservationStore
from system.storage.proposal_store import ProposalStore
from system.storage.task_graph_store import TaskGraphStore
from system.storage.turn_state_store import TurnStateStore
from system.storage.execution_scope_store import ExecutionScopeStore
from system.kernel.proposal_manager import ProposalManager


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeAgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def respond(self, _query: str, _context):
        self.calls.append({"query": _query})
        return {
            "response": "Finished the governed work.",
            "status": "complete",
            "steps": [
                {
                    "tool_calls": [
                        {
                            "name": "list_tools",
                            "arguments": {"include_disabled": True},
                        },
                        {
                            "name": "list_files",
                            "arguments": {"role": "all"},
                        },
                    ],
                    "observations": [
                        {
                            "tool_name": "list_tools",
                            "parallel_group": "readers",
                            "result": {
                                "schema": "inventory_page_v1",
                                "resource_type": "tools",
                                "total_count": 2,
                            },
                            "success": True,
                            "error": "",
                        },
                        {
                            "tool_name": "list_files",
                            "parallel_group": "readers",
                            "result": {
                                "schema": "inventory_page_v1",
                                "resource_type": "files",
                                "total_count": 1,
                            },
                            "success": True,
                            "error": "",
                        },
                    ],
                }
            ],
            "tags": ["phase6"],
            "model_used": "gpt-5.4",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
        }

    def run_tool(self, name: str, _arguments):
        return {
            "tool_name": name,
            "status": "complete",
            "file_id": "file_phase6_tool",
            "_truth": {
                "durable_write": True,
                "storage_ref": "state/files/file_phase6_tool.record.json",
                "record_refs": ["state/files/file_phase6_tool.record.json"],
            },
        }


class _FakeToolManager:
    def __init__(self, context_store: ContextStore) -> None:
        self.context_store = context_store


class _TrackingContextStore:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.work_items: dict[str, SimpleNamespace] = {}
        self.created: list[dict[str, object]] = []
        self.updated: list[dict[str, object]] = []
        self.turns: list[dict[str, object]] = []

    def create_work_item(self, **kwargs):
        self.events.append("create")
        self.created.append(dict(kwargs))
        payload = dict(kwargs)
        response_interaction = dict(payload.pop("response_interaction", {}) or {})
        work_item_id = f"work_item_{len(self.created)}"
        record = SimpleNamespace(
            work_item_id=work_item_id,
            storage_ref=f"state/work_items/{work_item_id}.record.json",
            response_interaction=response_interaction,
            **payload,
        )
        self.work_items[record.work_item_id] = record
        return record

    def update_work_item(self, work_item_id: str, **updates):
        self.events.append("update")
        self.updated.append({"work_item_id": work_item_id, **dict(updates)})
        record = self.work_items[work_item_id]
        for key, value in updates.items():
            setattr(record, key, value)
        return record

    def get_work_item(self, work_item_id: str):
        return self.work_items.get(work_item_id)

    def create_turn(self, **kwargs):
        self.turns.append(dict(kwargs))
        return SimpleNamespace(id=f"legacy.turn.{len(self.turns)}")


class _GovernedToolManager:
    def __init__(self, context_store: _TrackingContextStore) -> None:
        self.context_store = context_store

    def get_tool_schemas(self):
        return [
            {"name": "save_view", "category": "vision", "tool_type": "vision"},
            {"name": "list_tools", "category": "agent", "tool_type": "inventory"},
            {"name": "read_file", "category": "filesystem", "tool_type": "read"},
        ]

    def get_route_candidates(
        self,
        turn_class: str,
        query: str = "",
        selected_tool_ids=None,
    ):
        if turn_class not in {
            TurnClass.CREATIVE,
            TurnClass.OPERATIONAL,
            TurnClass.RETRIEVAL,
        }:
            return []
        return [
            RouteCandidateRecord(
                route_id="delegate_compare",
                label="Delegate compare",
                allowed=True,
                configured=True,
                locality="workspace",
                is_external=False,
                privacy_hint="workspace",
                cost_hint="medium",
                tool_names=["list_tools", "read_file"],
                metadata={"mode": "governed"},
            ),
            RouteCandidateRecord(
                route_id="local_review",
                label="Local review",
                allowed=True,
                configured=True,
                locality="local",
                is_external=False,
                privacy_hint="workspace",
                cost_hint="low",
                tool_names=["list_tools"],
                metadata={"mode": "local"},
            ),
        ]

    def describe_tool_for_governance(self, tool_name: str):
        token = str(tool_name or "").strip()
        return {
            "tool_name": token,
            "read_only": token in {"list_tools", "read_file"},
            "resource_locks": [],
        }


@dataclass
class _DataclassAgentOutput:
    response: str
    status: str
    steps: list[dict]
    tags: list[str]
    model_used: str
    clarifying_questions: list[str]
    test_proposals: list[dict]
    custom_tests: list[dict]
    route_candidates: list[dict]


class _DataclassAgentManager:
    def respond(self, _query: str, context):
        return _DataclassAgentOutput(
            response="Saved the governed draft from a dataclass output.",
            status="complete",
            steps=[
                {
                    "tool_calls": [
                        {"name": "save_view", "arguments": {"name": "phase6.dataclass"}}
                    ],
                    "observations": [
                        {
                            "tool_name": "save_view",
                            "result": {
                                "view_id": "view.phase6.dataclass",
                                "saved_view": {"view_id": "view.phase6.dataclass"},
                                "view_state": {
                                    "active_view": "viewport.phase6.dataclass"
                                },
                            },
                            "success": True,
                            "error": "",
                        }
                    ],
                }
            ],
            tags=["phase6", "dataclass"],
            model_used="gpt-5.4",
            clarifying_questions=[],
            test_proposals=[],
            custom_tests=[],
            route_candidates=[
                dict(item)
                for item in list(getattr(context, "route_candidates", []) or [])
            ],
        )


class _GoldenPathAgentManager:
    def __init__(self, context_store: _TrackingContextStore) -> None:
        self.context_store = context_store
        self.calls: list[dict[str, object]] = []

    def respond(self, query: str, context):
        state = dict(getattr(context, "response_interaction_state", {}) or {})
        selected_tool_ids = list(getattr(context, "selected_tool_ids", []) or [])
        selected_agent_ids = list(getattr(context, "selected_agent_ids", []) or [])
        continuation = dict(getattr(context, "continuation", {}) or {})
        route_candidates = [
            dict(item) for item in list(getattr(context, "route_candidates", []) or [])
        ]
        self.calls.append(
            {
                "query": query,
                "state": state,
                "selected_tool_ids": selected_tool_ids,
                "selected_agent_ids": selected_agent_ids,
                "continuation": continuation,
                "route_candidates": route_candidates,
            }
        )
        if not continuation:
            assert self.context_store.events
            assert self.context_store.events[0] == "create"
            return {
                "response": "I saved a comparison preview. Pick a route and continue.",
                "status": "complete",
                "steps": [
                    {
                        "tool_calls": [
                            {
                                "name": "save_view",
                                "arguments": {"name": "phase6.governed"},
                            }
                        ],
                        "observations": [
                            {
                                "tool_name": "save_view",
                                "result": {
                                    "view_id": "view.phase6.preview",
                                    "saved_view": {"view_id": "view.phase6.preview"},
                                    "view_state": {
                                        "active_view": "viewport.phase6.preview"
                                    },
                                },
                                "success": True,
                                "error": "",
                            }
                        ],
                    }
                ],
                "tags": ["phase6", "golden"],
                "model_used": "gpt-5.4",
                "clarifying_questions": [],
                "test_proposals": [],
                "custom_tests": [],
                "route_candidates": route_candidates,
            }
        assert state["selected_route_id"] == "delegate_compare"
        assert state["response_detail"] == "deep"
        assert selected_tool_ids == ["read_file", "list_tools"]
        assert selected_agent_ids == ["agent.worker"]
        return {
            "response": "I compared the options and merged the child observations.",
            "status": "complete",
            "steps": [
                {
                    "tool_calls": [
                        {"name": "list_tools", "arguments": {"include_disabled": True}},
                        {
                            "name": "read_file",
                            "arguments": {"path": "plans/runtime.md"},
                        },
                    ],
                    "observations": [
                        {
                            "tool_name": "list_tools",
                            "parallel_group": "readers",
                            "result": {
                                "schema": "inventory_page_v1",
                                "resource_type": "tools",
                                "total_count": 2,
                            },
                            "success": True,
                            "error": "",
                        },
                        {
                            "tool_name": "read_file",
                            "parallel_group": "readers",
                            "result": {
                                "file_id": "file.phase6.runtime",
                                "path": "plans/runtime.md",
                            },
                            "success": True,
                            "error": "",
                        },
                    ],
                },
                {
                    "tool_calls": [
                        {
                            "name": "spawn_agent",
                            "arguments": {
                                "agent_id": "agent.worker",
                                "task": "compare governed options",
                            },
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "spawn_agent",
                            "result": {
                                "agent_id": "agent.worker",
                                "status": "complete",
                                "summary": "Compared two governed options.",
                                "observation_refs": [
                                    "obs.child.option_a",
                                    "obs.child.option_b",
                                ],
                            },
                            "success": True,
                            "error": "",
                        }
                    ],
                },
            ],
            "tags": ["phase6", "golden", "governed"],
            "model_used": "gpt-5.4",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
            "route_candidates": route_candidates,
        }


class _FakeRuntime:
    def __init__(
        self,
        *,
        context_store: ContextStore,
        turn_kernel: TurnKernel,
        proposal_manager: ProposalManager,
        task_graph_service: TaskGraphService,
    ) -> None:
        self.agent_lock = _NullLock()
        self.agent_manager = _FakeAgentManager()
        self.tool_manager = _FakeToolManager(context_store)
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


class _ConfigurableRuntime:
    def __init__(
        self,
        *,
        tool_manager,
        agent_manager,
        turn_kernel: TurnKernel,
        proposal_manager: ProposalManager,
        task_graph_service: TaskGraphService,
    ) -> None:
        self.agent_lock = _NullLock()
        self.agent_manager = agent_manager
        self.tool_manager = tool_manager
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


def _build_kernel_bundle(
    root: Path,
) -> tuple[TurnKernel, ProposalManager, TaskGraphService]:
    kernel_root = root / "kernel"
    turn_kernel = TurnKernel(
        turn_state_store=TurnStateStore(root=kernel_root),
        observation_store=ObservationStore(root=kernel_root),
    )
    proposal_manager = ProposalManager(
        proposal_store=ProposalStore(root=kernel_root),
        execution_scope_store=ExecutionScopeStore(root=kernel_root),
        turn_kernel=turn_kernel,
    )
    task_graph_service = TaskGraphService(
        task_graph_store=TaskGraphStore(root=kernel_root),
        turn_kernel=turn_kernel,
    )
    return turn_kernel, proposal_manager, task_graph_service


def _find_node(graph: TaskGraph, node_type: TaskNodeType) -> TaskNode:
    return next(node for node in graph.nodes if node.node_type == node_type)


def _find_block(payload: dict, block_id: str) -> dict:
    return next(
        dict(block)
        for block in list(payload.get("blocks") or [])
        if isinstance(block, dict)
        and str(block.get("block_id", "")).strip() == block_id
    )


def test_phase6_task_graph_store_persists_graphs_per_session_and_turn(
    tmp_path: Path,
) -> None:
    store = TaskGraphStore(root=tmp_path / "kernel")
    graph = TaskGraph(
        graph_id="graph.phase6.store",
        turn_id="turn.phase6.store",
        nodes=[
            TaskNode(node_id="node.inventory", node_type=TaskNodeType.INVENTORY),
            TaskNode(
                node_id="node.merge",
                node_type=TaskNodeType.MERGE,
                depends_on=["node.inventory"],
            ),
        ],
        root_node_id="node.inventory",
        scheduling_policy=SchedulingPolicy.PARALLEL_READ_ONLY,
    )

    store.save(graph, session_id="session.phase6.store")
    reloaded = store.get("session.phase6.store", "graph.phase6.store")
    rows = store.list_for_turn("session.phase6.store", "turn.phase6.store")

    assert reloaded is not None
    assert reloaded.graph_id == graph.graph_id
    assert reloaded.scheduling_policy == SchedulingPolicy.PARALLEL_READ_ONLY
    assert rows[0].root_node_id == "node.inventory"


def test_phase6_scheduler_batches_parallel_reads_and_serializes_conflicting_writes() -> (
    None
):
    scheduler = TaskGraphScheduler()
    graph = TaskGraph(
        graph_id="graph.phase6.scheduler",
        turn_id="turn.phase6.scheduler",
        scheduling_policy=SchedulingPolicy.PARALLEL_GOVERNED,
        nodes=[
            TaskNode(
                node_id="node.tools",
                node_type=TaskNodeType.INVENTORY,
                metadata={"read_only": True},
            ),
            TaskNode(
                node_id="node.files",
                node_type=TaskNodeType.INVENTORY,
                metadata={"read_only": True},
            ),
            TaskNode(
                node_id="node.write.a",
                node_type=TaskNodeType.WORK_ITEM_UPDATE,
                metadata={"resource_locks": ["work_item:shared"]},
            ),
            TaskNode(
                node_id="node.write.b",
                node_type=TaskNodeType.WORK_ITEM_UPDATE,
                metadata={"resource_locks": ["work_item:shared"]},
            ),
        ],
    )

    batches = scheduler.build_batches(graph)

    assert [node.node_id for node in batches[0].nodes] == ["node.tools", "node.files"]
    assert batches[0].policy == SchedulingPolicy.PARALLEL_GOVERNED
    assert [node.node_id for node in batches[1].nodes] == ["node.write.a"]
    assert [node.node_id for node in batches[2].nodes] == ["node.write.b"]


def test_phase6_child_agent_envelope_narrows_scope_and_output_contract(
    tmp_path: Path,
) -> None:
    turn_kernel, _proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    started_turn = turn_kernel.start_turn(
        session_id="session.phase6.child",
        turn_id="turn.phase6.child",
    )

    envelope = task_graph_service.build_child_agent_envelope(
        session_id="session.phase6.child",
        turn_id=started_turn.turn_id,
        agent_id="agent.react",
        execution_scope={
            "scope_id": "scope.phase6.parent",
            "turn_id": started_turn.turn_id,
            "allowed_tool_ids": ["list_tools", "read_file"],
            "allowed_agent_ids": ["agent.react"],
            "denied_tool_ids": ["write_file"],
            "enforced": True,
        },
        allowed_tool_ids=["read_file"],
        output_contract={"required_fields": ["observation_refs", "status", "summary"]},
    )

    assert envelope["agent_id"] == "agent.react"
    assert envelope["parent_scope_ref"] == "scope.phase6.parent"
    assert envelope["execution_scope"]["allowed_tool_ids"] == ["read_file"]
    assert envelope["execution_scope"]["allowed_agent_ids"] == ["agent.react"]
    assert envelope["output_contract"]["mode"] == "observation_refs_only"
    assert "summary" in envelope["output_contract"]["required_fields"]


def test_phase6_materialized_graph_merges_observation_refs_and_work_item_updates(
    tmp_path: Path,
) -> None:
    turn_kernel, _proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    started_turn = turn_kernel.start_turn(
        session_id="session.phase6.materialize",
        turn_id="turn.phase6.materialize",
    )
    observations = turn_kernel.record_step_observations(
        session_id="session.phase6.materialize",
        turn_id=started_turn.turn_id,
        raw_steps=[
            {
                "tool_calls": [
                    {"name": "list_tools", "arguments": {"include_disabled": True}},
                    {"name": "list_files", "arguments": {"role": "all"}},
                ],
                "observations": [
                    {
                        "tool_name": "list_tools",
                        "parallel_group": "readers",
                        "result": {
                            "schema": "inventory_page_v1",
                            "resource_type": "tools",
                            "total_count": 2,
                        },
                        "success": True,
                        "error": "",
                    },
                    {
                        "tool_name": "list_files",
                        "parallel_group": "readers",
                        "result": {
                            "schema": "inventory_page_v1",
                            "resource_type": "files",
                            "total_count": 1,
                        },
                        "success": True,
                        "error": "",
                    },
                ],
            }
        ],
    )

    graph = task_graph_service.materialize_execution_graph(
        session_id="session.phase6.materialize",
        turn_id=started_turn.turn_id,
        raw_steps=[
            {
                "tool_calls": [
                    {"name": "list_tools", "arguments": {"include_disabled": True}},
                    {"name": "list_files", "arguments": {"role": "all"}},
                ],
                "observations": [
                    {
                        "tool_name": "list_tools",
                        "parallel_group": "readers",
                        "result": {
                            "schema": "inventory_page_v1",
                            "resource_type": "tools",
                            "total_count": 2,
                        },
                        "success": True,
                        "error": "",
                    },
                    {
                        "tool_name": "list_files",
                        "parallel_group": "readers",
                        "result": {
                            "schema": "inventory_page_v1",
                            "resource_type": "files",
                            "total_count": 1,
                        },
                        "success": True,
                        "error": "",
                    },
                ],
            }
        ],
        observation_records=observations,
        work_item_id="work_item_phase6",
        work_item_ref="state/work_items/work_item_phase6.record.json",
    )

    merge_node = next(
        node for node in graph.nodes if node.node_type == TaskNodeType.MERGE
    )
    work_item_node = next(
        node for node in graph.nodes if node.node_type == TaskNodeType.WORK_ITEM_UPDATE
    )
    turn = turn_kernel.get_turn("session.phase6.materialize", started_turn.turn_id)

    assert graph.scheduling_policy == SchedulingPolicy.PARALLEL_READ_ONLY
    assert len(merge_node.observation_refs) == 2
    assert work_item_node.depends_on == ["node.merge"]
    assert work_item_node.metadata["work_item_id"] == "work_item_phase6"
    assert turn is not None
    assert turn.intent_frame["task_graph"]["graph_id"] == graph.graph_id


def test_phase4_task_graph_service_plans_graph_before_governed_execution(
    tmp_path: Path,
) -> None:
    turn_kernel, _proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    started_turn = turn_kernel.start_turn(
        session_id="session.phase4.plan",
        turn_id="turn.phase4.plan",
    )

    graph = task_graph_service.plan_execution_graph(
        session_id="session.phase4.plan",
        turn_id=started_turn.turn_id,
        action_class="governed_task_graph",
        selected_tool_ids=["list_tools", "list_files"],
        execution_scope={
            "scope_id": "scope.phase4.plan",
            "turn_id": started_turn.turn_id,
            "allowed_tool_ids": ["list_tools", "list_files"],
            "enforced": True,
        },
        work_item_id="work_item.phase4.plan",
        work_item_ref="state/work_items/work_item.phase4.plan.record.json",
        tool_metadata_resolver=lambda tool_name: {
            "tool_name": tool_name,
            "read_only": True,
            "resource_locks": [],
        },
    )

    turn = turn_kernel.get_turn("session.phase4.plan", started_turn.turn_id)
    executable_nodes = [
        node
        for node in graph.nodes
        if node.node_type in {TaskNodeType.INVENTORY, TaskNodeType.TOOL_CALL}
    ]

    assert graph.scheduling_policy == SchedulingPolicy.PARALLEL_READ_ONLY
    assert all(node.status == TaskNodeStatus.PENDING for node in executable_nodes)
    assert [node.metadata["tool_name"] for node in executable_nodes] == [
        "list_tools",
        "list_files",
    ]
    assert turn is not None
    assert turn.intent_frame["task_graph"]["graph_id"] == graph.graph_id
    assert turn.intent_frame["task_graph"]["phase"] == "planned"


def test_phase4_agent_service_blocks_destructive_turns_until_governed_scope_exists(
    monkeypatch,
    tmp_path: Path,
) -> None:
    context_store = ContextStore(root=tmp_path / "profile")
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _FakeToolManager(context_store)
    tool_manager.get_tool_schemas = lambda: [{"name": "delete_file"}]
    runtime = _FakeRuntime(
        context_store=context_store,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    runtime.tool_manager = tool_manager
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = AgentService(
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    ).query(
        "Delete the archived files.",
        {"session_id": "session.phase4.block"},
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase4.block")
    blocks = [
        block
        for block in list(payload["response_interaction"].get("blocks") or [])
        if isinstance(block, dict)
    ]

    assert "approval" in payload["public_text"].lower()
    assert "governed scope is required" not in payload["public_text"].lower()
    assert payload["response_interaction"]["title"] == "Quick check before continuing"
    assert payload["response_interaction"]["interaction_phase"] == "preflight"
    assert any(block["block_id"] == "summary.interaction" for block in blocks)
    assert not any(block["block_id"] == "steer.defaults" for block in blocks)
    assert not any(block["block_id"] == "steer.settings" for block in blocks)
    assert payload["response_interaction"]["actions"][0]["label"] == (
        "Go with Forge's picks"
    )
    assert payload["response_interaction"]["actions"][1]["label"] == "Use my selections"
    assert any(
        node["node_type"] == "approval_wait" for node in payload["task_graph"]["nodes"]
    )
    assert runtime.agent_manager.calls == []
    assert latest_turn is not None
    assert (
        latest_turn.intent_frame["governance_requirement"]["requires_proposal"] is True
    )
    assert latest_turn.intent_frame["task_graph"]["phase"] in {"planned", "reconciled"}


def test_phase6_agent_service_query_records_task_graph_on_turn(
    monkeypatch,
    tmp_path: Path,
) -> None:
    context_store = ContextStore(root=tmp_path / "profile")
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    runtime = _FakeRuntime(
        context_store=context_store,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = AgentService(
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    ).query(
        "Review the governed workspace state.",
        {"session_id": "session.phase6.integration"},
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase6.integration")
    graph = task_graph_service.get_graph(
        "session.phase6.integration",
        str(payload.get("task_graph_id", "")),
    )

    assert payload["task_graph_id"]
    assert payload["task_graph"]["schema"] == "task_graph_v1"
    assert latest_turn is not None
    assert (
        latest_turn.intent_frame["turn_outcome"]["task_graph_id"]
        == payload["task_graph_id"]
    )
    assert (
        latest_turn.intent_frame["task_graph"]["graph_id"] == payload["task_graph_id"]
    )
    assert graph is not None
    assert any(node["node_type"] == "merge" for node in payload["task_graph"]["nodes"])
    assert payload["work_item_id"]


def test_phase6_agent_service_accepts_dataclass_agent_output(
    monkeypatch,
    tmp_path: Path,
) -> None:
    context_store = _TrackingContextStore()
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    runtime = _ConfigurableRuntime(
        tool_manager=_GovernedToolManager(context_store),
        agent_manager=_DataclassAgentManager(),
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = AgentService(
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    ).query(
        "Use the approved save tool.",
        {
            "session_id": "session.phase6.dataclass",
            "selected_tool_ids": ["save_view"],
        },
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase6.dataclass")

    assert payload["schema"] == "response_envelope_v1"
    assert payload["public_text"] == "Saved the governed draft from a dataclass output."
    assert payload["response"] == payload["public_text"]
    assert payload["tags"] == ["phase6", "dataclass"]
    assert payload["task_graph"]["schema"] == "task_graph_v1"
    assert payload["response_interaction"] is None
    assert context_store.created
    assert latest_turn is not None
    assert (
        latest_turn.intent_frame["turn_outcome"]["task_graph_id"]
        == payload["task_graph_id"]
    )


def test_phase6_route_candidate_records_round_trip_through_turn_intent_contract() -> (
    None
):
    class _RouteToolManager:
        def get_route_candidates(
            self,
            turn_class: str,
            query: str = "",
            selected_tool_ids=None,
        ):
            assert turn_class == TurnClass.CREATIVE
            return [
                RouteCandidateRecord(
                    route_id="local_artifact",
                    label="Local artifact tools",
                    allowed=True,
                    configured=True,
                    locality="local",
                    privacy_hint="workspace",
                    cost_hint="low",
                    tool_names=["create_vision", "save_view"],
                    metadata={"source": "phase6"},
                )
            ]

    resolver = TurnIntentResolver(tool_manager=_RouteToolManager())

    intent = resolver.resolve("design a workspace concept")
    payload = intent.to_dict()

    assert intent.primary_class == TurnClass.CREATIVE
    assert intent.route_candidates
    assert intent.route_candidates[0]["route_id"] == "local_artifact"
    assert intent.route_candidates[0]["tool_names"] == ["create_vision", "save_view"]
    assert intent.route_candidates[0]["metadata"]["source"] == "phase6"
    assert payload["route_candidates"][0]["route_id"] == "local_artifact"
    assert payload["route_candidates"][0]["tool_names"] == [
        "create_vision",
        "save_view",
    ]


def test_phase6_governed_turn_golden_path_locks_scope_reuses_canvas_and_reconciles_child_work(
    monkeypatch,
    tmp_path: Path,
) -> None:
    session_id = "session.phase6.golden"
    context_store = _TrackingContextStore()
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    runtime = _ConfigurableRuntime(
        tool_manager=_GovernedToolManager(context_store),
        agent_manager=_GoldenPathAgentManager(context_store),
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )

    initial = service.query(
        "Save a workspace plan.",
        {
            "session_id": session_id,
            "selected_tool_ids": ["save_view"],
            "query_mode": "user_choose",
        },
    )

    initial_turn = turn_kernel.get_turn(session_id, initial["turn_id"])
    route_block = _find_block(initial["response_interaction"], "steer.route")

    assert initial["schema"] == "response_envelope_v1"
    assert initial["work_item_id"]
    assert context_store.events
    assert context_store.events[0] == "create"
    assert initial_turn is not None
    assert initial_turn.intent_frame["work_item_anchor"]["created_early"] is True
    assert route_block["state_key"] == "selected_route_id"

    follow_up = service.continue_response_interaction(
        {
            "session_id": session_id,
            "turn_id": initial["turn_id"],
            "action_id": "action.submit_changes",
            "state": {
                "selected_route_id": "delegate_compare",
                "selected_tool_ids": ["read_file", "list_tools", "read_file"],
                "selected_agent_ids": ["agent.worker"],
                "response_detail": "deep",
            },
        }
    )

    follow_up_turn = turn_kernel.get_turn(session_id, follow_up["turn_id"])
    proposal = proposal_manager.get_current_proposal(
        session_id,
        turn_id=follow_up["turn_id"],
    )
    scope = proposal_manager.get_current_execution_scope(
        session_id,
        turn_id=follow_up["turn_id"],
    )
    graph = task_graph_service.get_graph(session_id, str(follow_up["task_graph_id"]))
    work_item = context_store.get_work_item(follow_up["work_item_id"])
    agent_node = (
        _find_node(graph, TaskNodeType.AGENT_TASK) if graph is not None else None
    )
    merge_node = _find_node(graph, TaskNodeType.MERGE) if graph is not None else None
    work_item_node = (
        _find_node(graph, TaskNodeType.WORK_ITEM_UPDATE) if graph is not None else None
    )

    assert follow_up["schema"] == "response_envelope_v1"
    assert follow_up["response"] == follow_up["public_text"]
    assert follow_up["response_interaction"] is None
    assert (
        follow_up["selection_state"]["governance_requirement"]["requires_proposal"]
        is True
    )
    assert (
        follow_up["selection_state"]["governance_requirement"]["scope_satisfied"]
        is True
    )
    assert follow_up_turn is not None
    assert follow_up_turn.intent_frame["work_item_anchor"]["existing"] is True
    assert proposal is not None
    assert proposal.state == ProposalState.COMPLETE
    assert scope is not None
    assert set(scope.allowed_tool_ids) == {"list_tools", "read_file"}
    assert scope.allowed_agent_ids == ["agent.worker"]
    assert graph is not None
    assert graph.scheduling_policy == SchedulingPolicy.PARALLEL_GOVERNED
    assert agent_node is not None
    assert agent_node.metadata["child_agent_envelope"]["output_contract"]["mode"] == (
        "observation_refs_only"
    )
    assert agent_node.metadata["child_agent_envelope"]["agent_id"] == "agent.worker"
    assert merge_node is not None
    assert merge_node.observation_refs
    assert work_item_node is not None
    assert work_item_node.depends_on == ["node.merge"]
    assert (
        follow_up_turn.intent_frame["turn_outcome"]["task_graph_id"]
        == follow_up["task_graph_id"]
    )
    assert work_item is not None
    assert work_item.response_interaction == {}
