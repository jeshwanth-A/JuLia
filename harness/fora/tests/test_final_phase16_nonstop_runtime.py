from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.nonstop_service import NonstopRunService
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


USER_ID = "phase16-user"


class _FakeAgentService:
    def __init__(
        self,
        *,
        progress: bool = True,
        fail: bool = False,
        status: str = "complete",
    ) -> None:
        self.progress = progress
        self.fail = fail
        self.status = status
        self.calls: list[dict[str, Any]] = []

    def query(self, text: str, context: Dict[str, Any] | None = None) -> Dict[str, Any]:
        if self.fail:
            raise RuntimeError("provider unavailable for phase 16 test")
        context_payload = dict(context or {})
        self.calls.append({"text": text, "context": context_payload})
        iteration = len(self.calls)
        states = [
            {
                "state": "attempted",
                "description": f"Dispatched iteration {iteration}.",
                "metadata": {
                    "nonstop_run_id": context_payload.get("nonstop_run_id"),
                },
            }
        ]
        if self.progress:
            states.append(
                {
                    "state": "changed",
                    "description": f"Recorded useful progress {iteration}.",
                    "metadata": {"iteration": iteration},
                }
            )
            states.append(
                {
                    "state": "verified",
                    "description": f"Verified useful progress {iteration}.",
                    "metadata": {"iteration": iteration},
                }
            )
        return {
            "turn_id": f"turn-{iteration}",
            "status": self.status,
            "public_text": f"Iteration {iteration} made a bounded step.",
            "response": f"Iteration {iteration} made a bounded step.",
            "action_truth": {
                "schema": "action_truth_v1",
                "turn_id": f"turn-{iteration}",
                "session_id": context_payload.get("session_id"),
                "project_id": context_payload.get("project_id"),
                "states": states,
                "summary": f"Iteration {iteration} checkpoint.",
            },
            "irb": {
                "schema": "forge_irb_v2",
                "resources": [
                    {
                        "resource_id": f"file.phase16-{iteration}",
                        "kind": "file",
                        "label": f"phase16-{iteration}.md",
                    }
                ],
            },
            "usage": {"total_tokens": 12, "cost_usd": 0.01},
        }


@pytest.fixture()
def phase16_stack(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    persistence = PersistenceService()
    project = persistence.create_project(USER_ID, "Nonstop", "chair", {}, {})
    conversation = persistence.create_conversation(USER_ID, project["id"], messages=[])
    agent = _FakeAgentService()
    service = NonstopRunService(persistence=persistence, agent_service=agent)
    return service, persistence, agent, project, conversation


def _start_payload(project: Dict[str, Any], conversation: Dict[str, Any], **extra):
    payload = {
        "project_id": project["id"],
        "session_id": conversation["id"],
        "objective": "Build a compact Nonstop proof.",
        "selected_model_token": "openai/gpt-5.5-test",
        "agent_structure": "single_agent",
        "capability_selection": ["use_existing_tools"],
        "control_policy": "forge_chooses",
        "memory_scope": "current_session",
        "access_scope": "project",
        "budget": {"max_iterations": 2, "max_no_progress_iterations": 5},
    }
    payload.update(extra)
    return payload


def test_phase16_start_persists_scoped_run_identity(phase16_stack) -> None:
    service, _persistence, _agent, project, conversation = phase16_stack

    result = service.start(USER_ID, _start_payload(project, conversation))

    run = result["run"]
    assert run["run_id"].startswith("nsr_")
    assert run["user_id"] == USER_ID
    assert run["project_id"] == project["id"]
    assert run["session_id"] == conversation["id"]
    assert run["status"] == "active"
    assert run["selected_model_token"] == "openai/gpt-5.5-test"
    assert run["continuation_mode"] == "nonstop"
    assert run["agent_structure"] == "single_agent"
    assert run["capability_selection"] == ["use_existing_tools"]
    assert {control["action_type"] for control in result["controls"]} >= {
        "pause",
        "stop",
        "recover",
    }

    fetched = service.get(USER_ID, run["run_id"])["run"]
    assert fetched["run_id"] == run["run_id"]
    with pytest.raises(KeyError):
        service.get("other-user", run["run_id"])


def test_phase16_bounded_loop_uses_forge_context_and_checkpoints(
    phase16_stack,
) -> None:
    service, _persistence, agent, project, conversation = phase16_stack
    run_id = service.start(USER_ID, _start_payload(project, conversation))["run"][
        "run_id"
    ]

    result = service.run_until_idle(USER_ID, run_id, max_iterations=2)

    run = result["run"]
    assert len(agent.calls) == 2
    assert run["status"] == "budget_exhausted"
    assert run["stop_reason"] == "budget_exhausted"
    assert run["budget"]["iterations_used"] == 2
    assert run["budget"]["tokens_used"] == 24
    assert len(run["checkpoints"]) == 2
    assert run["last_action_truth"]["schema"] == "action_truth_v1"
    assert {row["state"] for row in run["last_action_truth"]["states"]} >= {
        "planned",
        "attempted",
        "changed",
        "verified",
        "next",
    }

    first_context = agent.calls[0]["context"]
    assert first_context["continuation_mode"] == "nonstop"
    assert first_context["selected_model_token"] == "openai/gpt-5.5-test"
    assert first_context["taskation_mode"] == "single_agent"
    assert first_context["capability_selection"] == ["use_existing_tools"]
    assert first_context["continuation"]["source"] == "nonstop"
    assert first_context["captured_turn_context"]["nonstop_run_id"] == run_id


def test_phase16_pause_resume_and_stop_controls_are_durable(phase16_stack) -> None:
    service, _persistence, agent, project, conversation = phase16_stack
    run_id = service.start(
        USER_ID,
        _start_payload(
            project,
            conversation,
            budget={"max_iterations": 3, "max_no_progress_iterations": 5},
        ),
    )["run"]["run_id"]

    paused = service.pause(USER_ID, run_id, client_action_id="pause-1")["run"]
    assert paused["status"] == "paused"
    assert paused["pause_requested"] is True
    assert paused["stop_reason"] == "user_paused"
    assert len(paused["checkpoints"]) == 1

    still_paused = service.run_one_iteration(USER_ID, run_id)["run"]
    assert still_paused["status"] == "paused"
    assert agent.calls == []

    resumed = service.resume(
        USER_ID,
        run_id,
        client_action_id="resume-1",
        max_iterations=1,
    )["run"]
    assert resumed["status"] == "active"
    assert resumed["pause_requested"] is False
    assert len(agent.calls) == 1

    stopped = service.stop(USER_ID, run_id, client_action_id="stop-1")["run"]
    assert stopped["status"] == "stopped"
    assert stopped["stopped"] is True
    assert stopped["stop_reason"] == "user_stopped"

    after_stop = service.resume(USER_ID, run_id, max_iterations=1)["run"]
    assert after_stop["status"] == "stopped"
    assert len(agent.calls) == 1


def test_phase16_recover_reconstructs_from_latest_checkpoint(
    phase16_stack,
) -> None:
    service, _persistence, _agent, project, conversation = phase16_stack
    run_id = service.start(USER_ID, _start_payload(project, conversation))["run"][
        "run_id"
    ]
    service.run_one_iteration(USER_ID, run_id)

    recovered = service.recover(USER_ID, run_id, client_action_id="recover-1")["run"]

    assert recovered["status"] == "paused"
    assert recovered["pause_requested"] is True
    assert recovered["current_state"]["last_checkpoint_summary"]
    assert recovered["current_state"]["last_verified_result"] == "Verified useful progress 1."
    assert len(recovered["checkpoints"]) == 2
    assert any(
        control["action_type"] == "resume"
        for control in service.get(USER_ID, run_id)["controls"]
    )


def test_phase16_no_progress_pauses_honestly(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    persistence = PersistenceService()
    project = persistence.create_project(USER_ID, "No progress", "chair", {}, {})
    conversation = persistence.create_conversation(USER_ID, project["id"], messages=[])
    service = NonstopRunService(
        persistence=persistence,
        agent_service=_FakeAgentService(progress=False),
    )
    run_id = service.start(
        USER_ID,
        _start_payload(
            project,
            conversation,
            budget={"max_iterations": 5, "max_no_progress_iterations": 1},
        ),
    )["run"]["run_id"]

    result = service.run_one_iteration(USER_ID, run_id)["run"]

    assert result["status"] == "paused"
    assert result["stop_reason"] == "no_useful_next_step"
    assert result["budget"]["no_progress_iterations"] == 1
    assert result["last_action_truth"]["schema"] == "action_truth_v1"


def test_phase16_iteration_idempotency_prevents_duplicate_dispatch(
    phase16_stack,
) -> None:
    service, _persistence, agent, project, conversation = phase16_stack
    run_id = service.start(USER_ID, _start_payload(project, conversation))["run"][
        "run_id"
    ]

    first = service.run_one_iteration(
        USER_ID,
        run_id,
        client_action_id="iteration-1",
    )["run"]
    duplicate = service.run_one_iteration(
        USER_ID,
        run_id,
        client_action_id="iteration-1",
    )["run"]

    assert len(agent.calls) == 1
    assert first["iteration"] == 1
    assert duplicate["iteration"] == 1
    assert duplicate["continuation_state"]["idempotency_keys"]


def test_phase16_failed_turn_payload_blocks_for_retry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    persistence = PersistenceService()
    project = persistence.create_project(USER_ID, "Failed payload", "chair", {}, {})
    conversation = persistence.create_conversation(USER_ID, project["id"], messages=[])
    service = NonstopRunService(
        persistence=persistence,
        agent_service=_FakeAgentService(progress=False, status="failed"),
    )
    run_id = service.start(
        USER_ID,
        _start_payload(
            project,
            conversation,
            budget={"max_iterations": 5, "max_no_progress_iterations": 5},
        ),
    )["run"]["run_id"]

    result = service.run_one_iteration(USER_ID, run_id)["run"]

    assert result["status"] == "blocked"
    assert result["stop_reason"] == "protocol_failed"
    assert result["failure_state"]["kind"] == "protocol"
    assert any(
        control["action_type"] == "retry"
        for control in service.get(USER_ID, run_id)["controls"]
    )
