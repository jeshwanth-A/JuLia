from __future__ import annotations

from pathlib import Path

import harness.fora.backend.services.agent_service as agent_service_module
from system.contracts.observation_record_v1 import Completeness
from system.contracts.turn_state_v1 import TurnStatus
from system.kernel.turn_kernel import TurnKernel
from system.storage.context_store import ContextStore
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeAgentManager:
    def respond(self, _query: str, _context):
        return {
            "response": "Saved the view.",
            "status": "complete",
            "steps": [
                {
                    "thought": "I should save a durable view.",
                    "tool_calls": [
                        {
                            "name": "save_view",
                            "arguments": {"name": "phase2", "description": "scratch"},
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "save_view",
                            "result": {
                                "view_id": "view_phase2",
                                "saved": True,
                                "_action_log": {
                                    "action_id": "action_phase2",
                                    "storage_ref": "logs/actions/action_phase2.json",
                                },
                                "_truth": {
                                    "storage_ref": "state/views/view_phase2.record.json",
                                    "record_refs": [
                                        "state/views/view_phase2.record.json"
                                    ],
                                    "output_type": "saved_view",
                                    "object_type": "saved_view",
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

    def run_tool(self, _name: str, _arguments):
        return {
            "view_id": "view_phase2_tool",
            "saved": True,
            "_action_log": {
                "action_id": "action_phase2_tool",
                "storage_ref": "logs/actions/action_phase2_tool.json",
            },
            "_truth": {
                "storage_ref": "state/views/view_phase2_tool.record.json",
                "record_refs": ["state/views/view_phase2_tool.record.json"],
                "output_type": "saved_view",
                "object_type": "saved_view",
            },
        }


class _FakeToolManager:
    def __init__(self, context_store: ContextStore) -> None:
        self.context_store = context_store


class _FakeRuntime:
    def __init__(self, *, context_store: ContextStore, turn_kernel: TurnKernel) -> None:
        self.agent_lock = _NullLock()
        self.agent_manager = _FakeAgentManager()
        self.tool_manager = _FakeToolManager(context_store)
        self.turn_kernel = turn_kernel
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


def _build_turn_kernel(root: Path) -> TurnKernel:
    kernel_root = root / "kernel"
    return TurnKernel(
        turn_state_store=TurnStateStore(root=kernel_root),
        observation_store=ObservationStore(root=kernel_root),
    )


def test_turn_kernel_persists_turn_lifecycle_and_continuity(tmp_path: Path) -> None:
    kernel = _build_turn_kernel(tmp_path)

    started = kernel.start_turn(
        session_id="session.phase2",
        turn_id="turn.phase2.alpha",
        intent_frame={"query_text": "list tools"},
    )
    observation = kernel.record_observation(
        session_id="session.phase2",
        turn_id=started.turn_id,
        tool_name="list_tools",
        input_summary={"limit": 100},
        output_summary={"count": 2},
        raw_output={
            "count": 2,
            "tools": [{"name": "alpha"}, {"name": "beta"}],
        },
    )
    finished = kernel.finish_turn(
        started.turn_id,
        "session.phase2",
        status=TurnStatus.COMPLETE,
        intent_frame_patch={
            "turn_outcome": {"work_item_id": "work_item_phase2_alpha"}
        },
    )

    reloaded = _build_turn_kernel(tmp_path)
    latest_turn = reloaded.get_latest_turn("session.phase2")
    continuity = reloaded.build_turn_continuity("session.phase2")
    observations = reloaded.list_observations_for_turn(
        "session.phase2",
        started.turn_id,
    )

    assert finished.status == TurnStatus.COMPLETE
    assert finished.finished_at is not None
    assert latest_turn is not None
    assert latest_turn.turn_id == started.turn_id
    assert latest_turn.observation_refs == [observation.observation_id]
    assert latest_turn.intent_frame["turn_outcome"]["work_item_id"] == (
        "work_item_phase2_alpha"
    )
    assert continuity["latest_turn_id"] == started.turn_id
    assert observation.observation_id in continuity["recent_observation_refs"]
    assert observations[0].observation_id == observation.observation_id


def test_turn_kernel_records_step_observations_with_partial_semantics(
    tmp_path: Path,
) -> None:
    kernel = _build_turn_kernel(tmp_path)
    started = kernel.start_turn(session_id="session.phase2.partial")

    records = kernel.record_step_observations(
        session_id="session.phase2.partial",
        turn_id=started.turn_id,
        raw_steps=[
            {
                "tool_calls": [{"name": "list_tools", "arguments": {"limit": 20}}],
                "observations": [
                    {
                        "tool_name": "list_tools",
                        "result": {
                            "count": 73,
                            "tools": [{"name": f"tool_{i}"} for i in range(20)],
                            "_action_log": {
                                "action_id": "action_partial",
                                "storage_ref": "logs/actions/action_partial.json",
                            },
                            "_truth": {
                                "storage_ref": "state/tools/snapshot.json",
                                "record_refs": ["state/tools/snapshot.json"],
                                "output_type": "object",
                            },
                        },
                        "success": True,
                        "error": "",
                    }
                ],
            }
        ],
    )

    assert len(records) == 1
    assert records[0].completeness == Completeness.PARTIAL
    assert records[0].output_summary["count"] == 73
    assert records[0].output_summary["action_id"] == "action_partial"
    assert records[0].output_summary["action_log_ref"] == (
        "logs/actions/action_partial.json"
    )
    assert records[0].output_summary["record_refs"] == ["state/tools/snapshot.json"]


def test_agent_service_query_dual_writes_turn_state_observations_and_legacy_turn(
    monkeypatch,
    tmp_path: Path,
) -> None:
    context_store = ContextStore(root=tmp_path / "profile")
    turn_kernel = _build_turn_kernel(tmp_path)
    runtime = _FakeRuntime(context_store=context_store, turn_kernel=turn_kernel)
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = agent_service_module.AgentService(turn_kernel=turn_kernel).query(
        "Save a workspace view.",
        {
            "session_id": "session.phase2.integration",
            "attachment_paths": ["docs/spec.md"],
        },
    )

    latest_turn = turn_kernel.get_latest_turn("session.phase2.integration")
    observations = turn_kernel.list_observations_for_turn(
        "session.phase2.integration",
        payload["turn_id"],
    )
    work_item = context_store.get_work_item(payload["work_item_id"])

    assert payload["schema"] == "response_envelope_v1"
    assert latest_turn is not None
    assert latest_turn.status == TurnStatus.COMPLETE
    assert latest_turn.observation_refs == [observations[0].observation_id]
    assert latest_turn.intent_frame["turn_outcome"]["work_item_id"] == payload[
        "work_item_id"
    ]
    assert latest_turn.intent_frame["turn_outcome"]["legacy_turn_id"] == (
        context_store.turns[0].id
    )
    assert latest_turn.intent_frame["turn_outcome"]["action_ids"] == ["action_phase2"]
    assert latest_turn.intent_frame["turn_outcome"]["action_log_refs"] == [
        "logs/actions/action_phase2.json"
    ]
    assert latest_turn.intent_frame["turn_outcome"][
        "action_truth_record_refs"
    ] == ["state/views/view_phase2.record.json"]
    assert observations[0].tool_name == "save_view"
    assert observations[0].output_summary["action_id"] == "action_phase2"
    assert observations[0].output_summary["action_log_ref"] == (
        "logs/actions/action_phase2.json"
    )
    assert len(context_store.turns) == 1
    assert context_store.turns[0].query == "Save a workspace view."
    assert work_item is not None
    assert work_item.related_action_ids == ["action_phase2"]


def test_agent_service_run_tool_records_direct_kernel_turn(
    monkeypatch,
    tmp_path: Path,
) -> None:
    context_store = ContextStore(root=tmp_path / "profile")
    turn_kernel = _build_turn_kernel(tmp_path)
    runtime = _FakeRuntime(context_store=context_store, turn_kernel=turn_kernel)
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    result = agent_service_module.AgentService(turn_kernel=turn_kernel).run_tool(
        "save_view",
        {"name": "phase2 direct"},
    )

    latest_turn = turn_kernel.get_latest_turn("session.direct_tool_api")
    assert latest_turn is not None
    observations = turn_kernel.list_observations_for_turn(
        "session.direct_tool_api",
        latest_turn.turn_id,
    )

    assert result["view_id"] == "view_phase2_tool"
    assert latest_turn.status == TurnStatus.COMPLETE
    assert latest_turn.intent_frame["entrypoint"] == "run_tool"
    assert latest_turn.intent_frame["turn_outcome"]["action_ids"] == [
        "action_phase2_tool"
    ]
    assert latest_turn.intent_frame["turn_outcome"]["action_log_refs"] == [
        "logs/actions/action_phase2_tool.json"
    ]
    assert observations[0].tool_name == "save_view"
    assert observations[0].output_summary["action_id"] == "action_phase2_tool"
