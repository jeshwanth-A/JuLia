from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import dev.backend.services.agent_service as agent_service_module
from dev.backend.services.agent_service import AgentService
from system.kernel.proposal_manager import ProposalManager
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_kernel import TurnKernel
from system.storage.execution_scope_store import ExecutionScopeStore
from system.storage.observation_store import ObservationStore
from system.storage.proposal_store import ProposalStore
from system.storage.task_graph_store import TaskGraphStore
from system.storage.turn_state_store import TurnStateStore


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _TrackingContextStore:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.work_items: dict[str, SimpleNamespace] = {}
        self.created: list[dict[str, object]] = []
        self.updated: list[dict[str, object]] = []

    def create_work_item(self, **kwargs):
        self.events.append("create")
        self.created.append(dict(kwargs))
        payload = dict(kwargs)
        response_interaction = dict(payload.pop("response_interaction", {}) or {})
        record = SimpleNamespace(
            work_item_id=f"work_item_{len(self.created)}",
            storage_ref=f"state/work_items/work_item_{len(self.created)}.record.json",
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

    def create_turn(self, **_kwargs):
        return SimpleNamespace(id="legacy.turn.1")


class _InventoryToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()

    def get_inventory_records(self, resource_type: str, **filters):
        assert resource_type == "tools"
        assert filters["include_disabled"] is True
        return (
            [
                {"name": "alpha", "category": "agent"},
                {"name": "beta", "category": "vision"},
            ],
            {},
        )

    def get_tool_schemas(self):
        return []


class _InventoryAgentManager:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def respond(self, query: str, context):
        self.calls.append((query, context))
        raise AssertionError("inventory turns should not reach the runtime agent")


class _CrudToolManager:
    def __init__(self, context_store: _TrackingContextStore) -> None:
        self.context_store = context_store

    def get_tool_schemas(self):
        return [
            {"name": "save_view", "category": "vision", "tool_type": "vision"},
        ]


class _CrudAgentManager:
    def __init__(self, context_store: _TrackingContextStore) -> None:
        self.context_store = context_store
        self.calls: list[dict[str, object]] = []

    def respond(self, query: str, context):
        self.calls.append({"query": query, "context": context})
        assert self.context_store.events
        assert self.context_store.events[0] == "create"
        return {
            "response": "Saved early.",
            "status": "complete",
            "steps": [
                {
                    "tool_calls": [
                        {"name": "save_view", "arguments": {"name": "phase2"}}
                    ],
                    "observations": [
                        {
                            "tool_name": "save_view",
                            "result": {
                                "view_id": "view.phase2.early",
                                "_action_log": {
                                    "action_id": "action.phase2.early",
                                    "storage_ref": "logs/actions/action.phase2.early.json",
                                },
                                "_truth": {
                                    "record_refs": [
                                        "state/views/view.phase2.early.record.json"
                                    ]
                                },
                            },
                            "success": True,
                            "error": "",
                        }
                    ],
                }
            ],
            "tags": ["phase2"],
            "model_used": "gpt-5.4",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
        }


class _CapabilityToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()

    def get_tool_schemas(self):
        return [
            {"name": "alpha", "description": "Inspect alpha state"},
            {"name": "beta", "description": "Update beta state"},
        ]


class _CapabilityAgentManager:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def respond(self, query: str, context):
        self.calls.append((query, context))
        raise AssertionError("meta capability turns should not reach the runtime agent")


class _AnsweringAgentManager:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def respond(self, query: str, context):
        self.calls.append((query, context))
        return {
            "response": "Cancer is a broad term for diseases where abnormal cells grow and spread.",
            "status": "complete",
            "steps": [],
            "model_used": "gpt-5.4",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
        }


class _RuntimeStub:
    def __init__(
        self,
        *,
        tool_manager,
        agent_manager,
        turn_kernel: TurnKernel,
        proposal_manager: ProposalManager,
        task_graph_service: TaskGraphService,
    ) -> None:
        self.tool_manager = tool_manager
        self.agent_manager = agent_manager
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.agent_lock = _NullLock()
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


class _SessionOverrideToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()

    def get_tool_schemas(self):
        return []


class _SessionOverrideAgentManager:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def respond(self, query: str, context):
        self.calls.append((query, context))
        return {
            "response": "This should not be used for deterministic meta checks.",
            "status": "complete",
            "steps": [],
        }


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


def test_turn_orchestrator_routes_inventory_queries_without_runtime_agent(
    monkeypatch,
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _InventoryToolManager()
    agent_manager = _InventoryAgentManager()
    runtime = _RuntimeStub(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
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
        "How many tools do we have?",
        {"session_id": "session.phase2.inventory"},
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase2.inventory")

    assert payload["public_text"] == "There are 2 tools."
    assert agent_manager.calls == []
    assert latest_turn is not None
    assert latest_turn.intent_frame["action_arbitration"]["action_class"] == (
        "inspect_or_inventory"
    )
    assert latest_turn.intent_frame["turn_outcome"]["legacy_turn_id"] == "legacy.turn.1"
    assert (
        latest_turn.intent_frame["turn_outcome"]["work_item_id"]
        == payload["work_item_id"]
    )


def test_turn_orchestrator_opens_work_item_before_runtime_dispatch_when_supported(
    monkeypatch,
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    context_store = _TrackingContextStore()
    tool_manager = _CrudToolManager(context_store)
    agent_manager = _CrudAgentManager(context_store)
    runtime = _RuntimeStub(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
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
        "Save a workspace view.",
        {
            "session_id": "session.phase2.anchor",
            "continuation": {"resume": True},
            "session_overrides": {"selected_model_token": "openai/gpt-5"},
        },
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase2.anchor")

    assert payload["public_text"] == "Saved early."
    assert context_store.events[0] == "create"
    assert "respond" not in context_store.events
    assert agent_manager.calls
    assert context_store.created[0]["task"]["is_task"] is True
    assert context_store.created[0]["task"]["task_status"] == "in_progress"
    assert context_store.created[0]["task"]["selected_model_token"] == "openai/gpt-5"
    assert context_store.created[0]["task"]["delegation_timeline"]
    assert context_store.updated
    assert context_store.updated[-1]["task"]["is_task"] is True
    assert context_store.updated[-1]["task"]["task_graph_id"]
    assert context_store.updated[-1]["task"]["selected_model_token"] == "openai/gpt-5"
    assert context_store.updated[-1]["task"]["delegation_timeline"]
    assert latest_turn is not None
    assert latest_turn.intent_frame["work_item_anchor"]["created_early"] is True


def test_turn_orchestrator_answers_capability_meta_turn_without_looping(
    monkeypatch,
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _CapabilityToolManager()
    agent_manager = _CapabilityAgentManager()
    runtime = _RuntimeStub(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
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
        "so what can you do",
        {"session_id": "session.phase2.capabilities"},
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase2.capabilities")

    assert "i'm forge" in payload["public_text"].lower()
    assert "enabled tool" in payload["public_text"].lower()
    assert "i'll ask before i do it" in payload["public_text"].lower()
    assert agent_manager.calls == []
    assert latest_turn is not None
    assert latest_turn.intent_frame["turn_decision"]["action_class"] == "chat_only"


def test_turn_orchestrator_keeps_normal_info_turns_out_of_governed_ui(
    monkeypatch,
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _CapabilityToolManager()
    agent_manager = _AnsweringAgentManager()
    runtime = _RuntimeStub(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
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
        "tell me about cancer",
        {"session_id": "session.phase2.info"},
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase2.info")

    assert "abnormal cells" in payload["public_text"].lower()
    assert payload["response_interaction"] is None
    assert agent_manager.calls
    assert tool_manager.context_store.created
    assert tool_manager.context_store.created[-1]["task"] is None
    assert latest_turn is not None
    assert (
        latest_turn.intent_frame["governance_requirement"]["requires_proposal"] is False
    )


def test_turn_orchestrator_answers_personal_knowledge_meta_queries_directly(
    monkeypatch,
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _CapabilityToolManager()
    agent_manager = _AnsweringAgentManager()
    runtime = _RuntimeStub(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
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
        "do you know my name sir",
        {"session_id": "session.phase2.meta.name"},
    )

    assert "don't currently have that information" in payload["public_text"].lower()
    assert "enabled tool" not in payload["public_text"].lower()


def test_turn_orchestrator_uses_session_memory_for_known_name_meta_queries(
    monkeypatch,
    tmp_path: Path,
) -> None:
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _SessionOverrideToolManager()
    agent_manager = _SessionOverrideAgentManager()
    runtime = _RuntimeStub(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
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
        "do you know my name forge",
        {
            "session_id": "session.phase2.meta.name.known",
            "session_overrides": {
                "chat_memory_notes": ["I am Jeshwanth"],
            },
        },
    )

    assert "your name is jeshwanth" in payload["public_text"].lower()
