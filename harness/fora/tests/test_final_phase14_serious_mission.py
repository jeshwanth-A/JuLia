from __future__ import annotations

from pathlib import Path

import harness.fora.backend.services.agent_service as agent_service_module
from agents.implementations.react.prompt_builder import PromptBuilderMixin
from agents.implementations.react.types import AgentContext
from harness.fora.backend.services.agent_service import AgentService
from system.kernel.serious_mission import SeriousMissionDetector
from system.kernel.turn_intent_resolver import TurnIntent

from harness.fora.tests.test_phase2_turn_orchestrator import (
    _NullLock,
    _TrackingContextStore,
    _build_kernel_bundle,
)


class _Phase14ToolManager:
    def __init__(self) -> None:
        self.context_store = _TrackingContextStore()

    def get_tool_schemas(self, include_hidden: bool = False):
        return [
            {
                "name": "read_file",
                "description": "Read a workspace file",
                "scope_class": "system",
            }
        ]


class _Phase14Runtime:
    def __init__(self, *, tool_manager, agent_manager, turn_kernel, proposal_manager, task_graph_service):
        self.tool_manager = tool_manager
        self.agent_manager = agent_manager
        self.turn_kernel = turn_kernel
        self.proposal_manager = proposal_manager
        self.task_graph_service = task_graph_service
        self.agent_lock = _NullLock()
        self.model_dirty = False
        self.memory_service = None

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


class _SeriousMissionAgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def respond_bounded(self, query: str, context, **metadata):
        self.calls.append(
            {
                "query": query,
                "context": context,
                "metadata": dict(metadata),
            }
        )
        assert getattr(context, "serious_mission", {}).get("is_serious") is True
        assert metadata["serious_mission"]["is_serious"] is True
        return {
            "response": "Started the mission by choosing a safe first workspace step.",
            "status": "complete",
            "steps": [
                {
                    "tool_calls": [],
                    "observations": [],
                    "annotation": {
                        "classification": "serious_mission_model_path",
                    },
                }
            ],
            "model_used": "gpt-5.5",
            "clarifying_questions": [],
            "test_proposals": [],
            "custom_tests": [],
        }


class _NoRuntimeAgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def respond_bounded(self, query: str, context, **metadata):
        self.calls.append({"query": query, "context": context, "metadata": dict(metadata)})
        raise AssertionError("serious mission pause should not dispatch to runtime")


def _service(monkeypatch, tmp_path: Path, agent_manager):
    turn_kernel, proposal_manager, task_graph_service = _build_kernel_bundle(tmp_path)
    tool_manager = _Phase14ToolManager()
    runtime = _Phase14Runtime(
        tool_manager=tool_manager,
        agent_manager=agent_manager,
        turn_kernel=turn_kernel,
        proposal_manager=proposal_manager,
        task_graph_service=task_graph_service,
    )
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    return (
        AgentService(
            turn_kernel=turn_kernel,
            proposal_manager=proposal_manager,
            task_graph_service=task_graph_service,
        ),
        runtime,
        turn_kernel,
    )


def _intent(query: str) -> TurnIntent:
    return TurnIntent(
        raw_query=query,
        normalized_query=query.lower(),
        action_summary=query,
    )


def _find_block(irb: dict, block_id: str) -> dict:
    for block in list(irb.get("blocks") or []):
        if block.get("block_id") == block_id:
            return block
    raise AssertionError(f"Missing block {block_id}")


def test_phase14_prompt_block_guides_without_fixed_scaffolds() -> None:
    builder = PromptBuilderMixin()
    context = AgentContext(
        work_mode="build",
        control_policy="forge_chooses",
        serious_mission=SeriousMissionDetector()
        .assess("solve cancer", turn_intent=_intent("solve cancer"))
        .to_dict(),
    )

    block = builder._serious_mission_prompt_block(context)

    assert "SERIOUS_MISSION_BLOCK" in block
    assert "not answer as a generic chatbot plan" in block
    assert "no mandatory filenames" in block
    assert "do not claim cures" in block.lower()


def test_phase14_detector_distinguishes_serious_missions_from_normal_info() -> None:
    detector = SeriousMissionDetector()

    solve_cancer = detector.assess(
        "solve cancer",
        turn_intent=_intent("solve cancer"),
    )
    assert solve_cancer.is_serious is True
    assert solve_cancer.domain == "medical_scientific"
    assert solve_cancer.requires_truthfulness_guardrails is True

    startup_os = detector.assess(
        "build startup OS",
        turn_intent=_intent("build startup OS"),
    )
    assert startup_os.is_serious is True
    assert startup_os.domain == "product_system"

    messy_data = detector.assess(
        "analyze messy data",
        turn_intent=_intent("analyze messy data"),
    )
    assert messy_data.is_serious is True
    assert messy_data.status == "needs_input"
    assert messy_data.should_pause_before_dispatch is True

    research_pipeline = detector.assess(
        "create research pipeline",
        turn_intent=_intent("create research pipeline"),
    )
    assert research_pipeline.is_serious is True
    assert research_pipeline.requires_capability_check is True
    assert research_pipeline.capability_need == "research_pipeline_workspace"

    plain_info = detector.assess(
        "tell me about cancer",
        turn_intent=_intent("tell me about cancer"),
    )
    assert plain_info.is_serious is False


def test_phase14_forge_chooses_dispatches_serious_mission_with_context(
    monkeypatch,
    tmp_path: Path,
) -> None:
    agent_manager = _SeriousMissionAgentManager()
    service, runtime, turn_kernel = _service(monkeypatch, tmp_path, agent_manager)

    payload = service.query(
        "create research pipeline",
        {"session_id": "session.phase14.research", "project_id": "project.phase14"},
    )
    latest_turn = turn_kernel.get_latest_turn("session.phase14.research")

    assert agent_manager.calls
    context = agent_manager.calls[0]["context"]
    assert getattr(context, "action_class") == "governed_task_graph"
    assert getattr(context, "serious_mission")["domain"] == "scientific_research"
    assert getattr(context, "capability_creation_hint")["should_create_tool"] is True
    assert payload["serious_mission"]["is_serious"] is True
    assert payload["annotation"]["serious_mission"]["requires_capability_check"] is True
    assert payload["response_interaction"]["schema"] == "forge_irb_v2"
    assert _find_block(payload["response_interaction"], "serious_mission.state")
    assert any(
        action.get("action_id") == "action.serious.continue_mission"
        for action in payload["response_interaction"]["actions"]
    )
    assert runtime.tool_manager.context_store.created[0]["task"]["is_task"] is True
    assert latest_turn is not None
    assert latest_turn.intent_frame["serious_mission"]["is_serious"] is True


def test_phase14_i_choose_pauses_serious_startup_os_before_dispatch(
    monkeypatch,
    tmp_path: Path,
) -> None:
    agent_manager = _NoRuntimeAgentManager()
    service, _runtime, _turn_kernel = _service(monkeypatch, tmp_path, agent_manager)

    payload = service.query(
        "build startup OS",
        {
            "session_id": "session.phase14.i-choose",
            "project_id": "project.phase14",
            "control_policy": "i_choose",
        },
    )

    assert agent_manager.calls == []
    assert payload["status"] == "waiting"
    assert payload["serious_mission"]["status"] == "needs_user_choice"
    assert payload["response_interaction"]["status"] == "waiting"
    assert any(
        action.get("action_id") == "action.serious.choose_first_step"
        for action in payload["response_interaction"]["actions"]
    )
    action_truth_states = payload["action_truth"]["states"]
    assert any(state["state"] == "planned" for state in action_truth_states)
    assert any(state["state"] == "next" for state in action_truth_states)


def test_phase14_missing_messy_data_stops_with_clear_input_request(
    monkeypatch,
    tmp_path: Path,
) -> None:
    agent_manager = _NoRuntimeAgentManager()
    service, _runtime, _turn_kernel = _service(monkeypatch, tmp_path, agent_manager)

    payload = service.query(
        "analyze messy data",
        {"session_id": "session.phase14.data", "project_id": "project.phase14"},
    )

    assert agent_manager.calls == []
    assert payload["status"] == "waiting"
    assert "No dataset" in payload["public_text"]
    assert payload["serious_mission"]["status"] == "needs_input"
    assert _find_block(payload["response_interaction"], "serious_mission.state")


def test_phase14_solve_cancer_gets_truthfulness_guardrails(
    monkeypatch,
    tmp_path: Path,
) -> None:
    agent_manager = _SeriousMissionAgentManager()
    service, _runtime, _turn_kernel = _service(monkeypatch, tmp_path, agent_manager)

    payload = service.query(
        "solve cancer",
        {"session_id": "session.phase14.cancer", "project_id": "project.phase14"},
    )

    assert agent_manager.calls
    serious = payload["serious_mission"]
    assert serious["domain"] == "medical_scientific"
    assert serious["requires_truthfulness_guardrails"] is True
    assert any("cures" in item for item in serious["truthfulness_guardrails"])
