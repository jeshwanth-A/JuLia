"""Create finish honesty + Ultimate access plane + session memory continuity."""

from __future__ import annotations

from pathlib import Path

from system.kernel.create_finish_gate import (
    apply_create_finish_gate_to_payload,
    evaluate_create_finish_gate,
    public_text_claims_tool_success,
    sanitize_public_text_for_create_finish,
)
from system.settings.settings_registry import SettingsRegistry
from system.settings.ultimate_access import (
    apply_ultimate_access_profile,
    is_ultimate_access_active,
)


def test_finish_gate_blocks_failed_tool_complete() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "tool_calls": [{"name": "write_file", "arguments": {"path": "a.py"}}],
                "observations": [
                    {
                        "tool_name": "write_file",
                        "success": False,
                        "error": "Permission confirmation required for tool 'write_file'.",
                        "result": None,
                    }
                ],
            }
        ],
    )
    assert gate.may_complete is False
    assert gate.status in {"failed", "blocked"}
    assert "write_file" in gate.blocker_reason or "Permission" in gate.blocker_reason


def test_finish_gate_blocks_empty_success_without_evidence() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "tool_calls": [{"name": "run_script", "arguments": {}}],
                "observations": [
                    {
                        "tool_name": "run_script",
                        "success": True,
                        "error": "",
                        "result": {},
                    }
                ],
            }
        ],
    )
    assert gate.may_complete is False
    assert gate.kind == "empty_success_without_evidence"
    assert "evidence" in gate.blocker_reason.lower() or "empty" in gate.blocker_reason.lower()


def test_finish_gate_blocks_result_payload_passed_false() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "observations": [
                    {
                        "tool_name": "test_tool",
                        "success": True,
                        "error": "",
                        "result": {"passed": False, "error": "assertion failed"},
                    }
                ]
            }
        ],
    )
    assert gate.may_complete is False
    assert gate.status in {"failed", "blocked"}
    assert "assertion failed" in gate.blocker_reason or "failure" in gate.blocker_reason.lower()


def test_finish_gate_blocks_nonzero_exit_code() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "observations": [
                    {
                        "tool_name": "run_script",
                        "success": True,
                        "error": "",
                        "result": {"exit_code": 1, "stdout": "", "stderr": "boom"},
                    }
                ]
            }
        ],
    )
    assert gate.may_complete is False
    assert "1" in gate.blocker_reason or "failed" in gate.blocker_reason.lower()


def test_finish_gate_allows_successful_tool_evidence() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "tool_calls": [{"name": "read_file", "arguments": {"path": "a.py"}}],
                "observations": [
                    {
                        "tool_name": "read_file",
                        "success": True,
                        "error": "",
                        "result": {"content": "print('ok')\n"},
                    }
                ],
            }
        ],
    )
    assert gate.may_complete is True
    assert gate.status == "complete"
    assert gate.blocker_reason == ""


def test_apply_finish_gate_mutates_payload_status() -> None:
    payload = {
        "status": "complete",
        "response": "All done!",
        "public_text": "All done!",
        "steps": [
            {
                "tool_calls": [{"name": "run_script", "arguments": {}}],
                "observations": [
                    {
                        "tool_name": "run_script",
                        "success": False,
                        "error": "exit 1: boom",
                        "result": None,
                    }
                ],
            }
        ],
        "annotation": {},
    }
    gate = apply_create_finish_gate_to_payload(payload)
    assert gate.may_complete is False
    assert payload["status"] in {"failed", "blocked"}
    assert payload["annotation"]["blocker_reason"]
    assert payload["annotation"]["create_finish_gate"]["may_complete"] is False
    # Success claims must not survive on the public surface.
    assert public_text_claims_tool_success(payload["response"]) is False
    assert "failed" in payload["response"].lower() or "boom" in payload["response"].lower()
    assert payload["public_text"] == payload["response"]


def test_public_success_claim_sanitized_when_gate_blocks() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "observations": [
                    {
                        "tool_name": "write_file",
                        "success": False,
                        "error": "disk full",
                        "result": None,
                    }
                ]
            }
        ],
    )
    cleaned = sanitize_public_text_for_create_finish(
        "Completed `write_file` successfully.",
        gate,
    )
    assert "successfully" not in cleaned.lower()
    assert "disk full" in cleaned.lower() or "failed" in cleaned.lower()
    assert public_text_claims_tool_success(cleaned) is False


def test_react_friendly_summary_never_claims_success_on_failed_obs() -> None:
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import Observation, ToolCall

    class _Harness(ReactLoopMixin):
        pass

    agent = _Harness()
    summary = agent._friendly_tool_execution_summary(
        [ToolCall(name="write_file", arguments={"path": "a.py"})],
        [
            Observation(
                tool_name="write_file",
                result=None,
                success=False,
                error="Permission confirmation required",
            )
        ],
        query="write a.py",
    )
    assert "failed" in summary.lower()
    assert "successfully" not in summary.lower()
    assert public_text_claims_tool_success(summary) is False


def test_react_partial_multi_tool_summary_mentions_success_and_failure() -> None:
    """Last step with mixed ok+failed tools → honest partial public summary."""
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import Observation, ToolCall

    class _Harness(ReactLoopMixin):
        pass

    agent = _Harness()
    summary = agent._friendly_tool_execution_summary(
        [
            ToolCall(name="read_file", arguments={"path": "a.py"}),
            ToolCall(name="write_file", arguments={"path": "b.py"}),
        ],
        [
            Observation(
                tool_name="read_file",
                result={"content": "ok"},
                success=True,
                error="",
            ),
            Observation(
                tool_name="write_file",
                result=None,
                success=False,
                error="disk full",
            ),
        ],
        query="read a.py and write b.py",
    )
    assert "partial" in summary.lower() or (
        "read_file" in summary and "write_file" in summary
    )
    assert "read_file" in summary
    assert "write_file" in summary
    assert "failed" in summary.lower()
    assert "disk full" in summary.lower()
    # Must not claim overall success as the whole answer.
    assert public_text_claims_tool_success(summary) is False
    assert "completed successfully" not in summary.lower()
    assert "all done" not in summary.lower()


def test_react_partial_multi_tool_build_output_no_whole_success() -> None:
    """_build_output path: mixed last step + model success prose → failure language."""
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import AgentStep, Observation, ToolCall

    class _Harness(ReactLoopMixin):
        def _extract_tags(self, _query: str):
            return []

        def _public_safe_response(self, text: str) -> str:
            return text

        def _parse_structured_blocks(self, text: str):
            return text, [], [], []

    agent = _Harness()
    agent._last_deterministic_payload = None
    agent._last_output_annotation = {}
    agent._turn_input_tokens = 0
    agent._turn_output_tokens = 0
    agent.steps = [
        AgentStep(
            thought="",
            tool_calls=[
                ToolCall(name="read_file", arguments={"path": "a.py"}),
                ToolCall(name="write_file", arguments={"path": "b.py"}),
            ],
            observations=[
                Observation(
                    tool_name="read_file",
                    result={"content": "ok"},
                    success=True,
                    error="",
                ),
                Observation(
                    tool_name="write_file",
                    result=None,
                    success=False,
                    error="permission denied",
                ),
            ],
        )
    ]
    output = agent._build_output("read and write", "Completed successfully", "test-model")
    assert output.annotation.get("status") in {"failed", "blocked"}
    assert "failed" in output.response.lower() or "permission" in output.response.lower()
    assert "write_file" in output.response
    assert public_text_claims_tool_success(output.response) is False


def test_react_coerce_prefers_failure_when_model_omits_error() -> None:
    """Model says 'file is ready' after a failed write — Create must not ship that."""
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import AgentStep, Observation, ToolCall

    class _Harness(ReactLoopMixin):
        pass

    agent = _Harness()
    agent.steps = [
        AgentStep(
            thought="",
            tool_calls=[ToolCall(name="write_file", arguments={"path": "a.py"})],
            observations=[
                Observation(
                    tool_name="write_file",
                    result=None,
                    success=False,
                    error="disk full",
                )
            ],
        )
    ]
    coerced = agent._coerce_finished_agent_response(
        "The file is ready in the workspace."
    )
    assert "failed" in coerced.lower()
    assert "disk full" in coerced.lower()
    assert public_text_claims_tool_success(coerced) is False


def test_react_coerce_payload_failure_overrides_soft_success_prose() -> None:
    """Outer success=True but result passed:false — model 'done' cannot win."""
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import AgentStep, Observation, ToolCall

    class _Harness(ReactLoopMixin):
        pass

    agent = _Harness()
    agent.steps = [
        AgentStep(
            thought="",
            tool_calls=[ToolCall(name="test_tool", arguments={})],
            observations=[
                Observation(
                    tool_name="test_tool",
                    result={"passed": False, "error": "assertion failed"},
                    success=True,
                    error="",
                )
            ],
        )
    ]
    coerced = agent._coerce_finished_agent_response("Done.")
    assert "failed" in coerced.lower()
    assert "assertion failed" in coerced.lower() or "test_tool" in coerced
    assert public_text_claims_tool_success(coerced) is False


def test_observation_failure_aligns_with_finish_gate_payloads() -> None:
    """Shipped _observation_is_failure and finish gate agree on result payloads."""
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import Observation

    class _Harness(ReactLoopMixin):
        pass

    agent = _Harness()
    cases = [
        Observation(
            tool_name="test_tool",
            result={"passed": False, "error": "nope"},
            success=True,
            error="",
        ),
        Observation(
            tool_name="run_script",
            result={"exit_code": 2, "stderr": "boom"},
            success=True,
            error="",
        ),
        Observation(
            tool_name="write_file",
            result={"written": False, "error": "no write"},
            success=True,
            error="",
        ),
        {
            "tool_name": "test_tool",
            "success": True,
            "error": "",
            "result": {"passed": False, "error": "dict-nope"},
        },
        {
            "tool_name": "run_script",
            "success": True,
            "error": "",
            "result": {"exit_code": 1},
        },
        {
            "tool_name": "write_file",
            "success": True,
            "error": "",
            "result": {"written": False},
        },
    ]
    for obs in cases:
        assert agent._observation_is_failure(obs) is True
        if isinstance(obs, Observation):
            step_obs = {
                "tool_name": obs.tool_name,
                "success": obs.success,
                "error": obs.error,
                "result": obs.result,
            }
        else:
            step_obs = dict(obs)
        gate = evaluate_create_finish_gate(
            status="complete",
            steps=[{"observations": [step_obs]}],
        )
        assert gate.may_complete is False, step_obs
        assert gate.status in {"failed", "blocked"}


def test_finish_gate_blocks_written_false() -> None:
    gate = evaluate_create_finish_gate(
        status="complete",
        steps=[
            {
                "observations": [
                    {
                        "tool_name": "write_file",
                        "success": True,
                        "error": "",
                        "result": {"written": False, "error": "path denied"},
                    }
                ]
            }
        ],
    )
    assert gate.may_complete is False
    assert gate.status in {"failed", "blocked"}
    assert "write" in gate.blocker_reason.lower() or "path denied" in gate.blocker_reason.lower()


def test_react_final_response_from_steps_never_bare_done_on_failure() -> None:
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import AgentStep, Observation, ToolCall

    class _Harness(ReactLoopMixin):
        pass

    agent = _Harness()
    agent.steps = [
        AgentStep(
            thought="",
            tool_calls=[ToolCall(name="run_script", arguments={})],
            observations=[
                Observation(
                    tool_name="run_script",
                    result=None,
                    success=False,
                    error="exit 2",
                )
            ],
        )
    ]
    text = agent._final_response_from_steps("run the script")
    assert text != "Done."
    assert "failed" in text.lower()
    assert "exit 2" in text.lower()


def test_react_preserves_useful_answer_when_tool_fails() -> None:
    """Multi-part ask: keep math (or similar) and append honesty, don't wipe it."""
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import AgentStep, Observation, ToolCall

    class _Harness(ReactLoopMixin):
        def _extract_tags(self, _query: str):
            return []

        def _public_safe_response(self, text: str) -> str:
            return text

        def _parse_structured_blocks(self, text: str):
            return text, [], [], []

    agent = _Harness()
    agent._last_deterministic_payload = None
    agent._last_output_annotation = {}
    agent._turn_input_tokens = 0
    agent._turn_output_tokens = 0
    agent.steps = [
        AgentStep(
            thought="",
            tool_calls=[ToolCall(name="run_script", arguments={"path": "boom.py"})],
            observations=[
                Observation(
                    tool_name="run_script",
                    result={"exit_code": 2, "stderr": "BOOM"},
                    success=False,
                    error="BOOM",
                )
            ],
        )
    ]
    model_text = "1) 17 × 23 = 391\n2) Running the boom script next."
    output = agent._build_output("math and fail", model_text, "test-model")
    assert output.annotation.get("status") in {"failed", "blocked"}
    assert "391" in output.response
    assert "failed" in output.response.lower() or "boom" in output.response.lower()
    assert public_text_claims_tool_success(output.response) is False


def test_react_build_output_rewrites_false_success_on_failed_tools() -> None:
    from agents.implementations.react.react_loop import ReactLoopMixin
    from agents.implementations.react.types import AgentStep, Observation, ToolCall

    class _Harness(ReactLoopMixin):
        def _extract_tags(self, _query: str):
            return []

        def _public_safe_response(self, text: str) -> str:
            return text

        def _parse_structured_blocks(self, text: str):
            return text, [], [], []

        def _friendly_tool_execution_summary_from_steps(self, **_kwargs):
            return "I tried to run `run_script`, but it failed: exit 1: boom"

    agent = _Harness()
    agent._last_deterministic_payload = None
    agent._last_output_annotation = {}
    agent._turn_input_tokens = 0
    agent._turn_output_tokens = 0
    agent.steps = [
        AgentStep(
            thought="",
            tool_calls=[ToolCall(name="run_script", arguments={})],
            observations=[
                Observation(
                    tool_name="run_script",
                    result=None,
                    success=False,
                    error="exit 1: boom",
                )
            ],
        )
    ]

    output = agent._build_output("run it", "All done!", "test-model")
    assert output.annotation.get("status") in {"failed", "blocked"}
    assert "failed" in output.response.lower() or "boom" in output.response.lower()
    assert "successfully" not in output.response.lower()
    assert public_text_claims_tool_success(output.response) is False


def test_orchestrator_finish_gate_resyncs_public_text_after_failure() -> None:
    """Regression: local public_text must not stay 'All done!' after gate rewrite."""
    from system.kernel.create_finish_gate import apply_create_finish_gate_to_payload

    payload = {
        "status": "complete",
        "response": "All done!",
        "public_text": "All done!",
        "steps": [
            {
                "tool_calls": [{"name": "write_file", "arguments": {"path": "x.py"}}],
                "observations": [
                    {
                        "tool_name": "write_file",
                        "success": False,
                        "error": "nope",
                        "result": None,
                    }
                ],
            }
        ],
        "annotation": {},
    }
    # Simulate pre-gate local variable that orchestrator used to keep stale.
    stale_public = "All done!"
    gate = apply_create_finish_gate_to_payload(payload)
    assert gate.may_complete is False
    assert payload["status"] in {"failed", "blocked"}
    # After gate, payload public surfaces are honest.
    assert public_text_claims_tool_success(payload["response"]) is False
    assert public_text_claims_tool_success(payload["public_text"]) is False
    assert "nope" in payload["response"].lower() or "failed" in payload["response"].lower()
    # Orchestrator must prefer payload rewrite over stale local copy.
    resynced = str(payload.get("public_text") or payload.get("response") or "")
    assert resynced != stale_public
    assert public_text_claims_tool_success(resynced) is False


def test_compose_response_envelope_after_finish_gate_ships_failure_not_success() -> None:
    """Drive shipped PresentationComposer with post-gate response_text (real hole)."""
    from system.kernel.create_finish_gate import sync_public_surfaces_for_envelope
    from system.kernel.presentation_composer import PresentationComposer

    payload = {
        "status": "complete",
        "response": "All done!",
        "public_text": "All done!",
        "steps": [
            {
                "tool_calls": [{"name": "write_file", "arguments": {"path": "x.py"}}],
                "observations": [
                    {
                        "tool_name": "write_file",
                        "success": False,
                        "error": "nope",
                        "result": None,
                    }
                ],
            }
        ],
        "annotation": {},
    }
    # Pre-gate locals (the bug path used these stale strings for compose).
    stale_response_text = "All done!"

    gate, response_text, public_text = sync_public_surfaces_for_envelope(payload)
    assert gate.may_complete is False
    assert response_text == public_text
    assert response_text != stale_response_text
    assert public_text_claims_tool_success(response_text) is False

    # Real shipped compose path — must receive post-gate response_text.
    envelope = PresentationComposer().compose_response_envelope(
        turn_id="turn.create-finish.gate",
        response_text=response_text,
        raw_steps=payload["steps"],
        status=str(payload.get("status") or gate.status),
    )
    final = envelope.to_dict()
    assert final["status"] in {"failed", "blocked"}
    assert public_text_claims_tool_success(final.get("public_text")) is False
    assert "nope" in str(final.get("public_text") or "").lower() or "failed" in str(
        final.get("public_text") or ""
    ).lower()

    # Prove the hole: composing with stale pre-gate text would claim success.
    buggy = PresentationComposer().compose_response_envelope(
        turn_id="turn.create-finish.stale",
        response_text=stale_response_text,
        raw_steps=payload["steps"],
        status=str(payload.get("status") or gate.status),
    )
    buggy_public = str(buggy.to_dict().get("public_text") or "")
    assert public_text_claims_tool_success(buggy_public) is True
    # Fixed path must differ from buggy path.
    assert final.get("public_text") != buggy_public


def test_project_workspace_binding_for_create_file_tools(tmp_path: Path) -> None:
    from tools.runtime.tool_manager import ToolManager

    workspace = tmp_path / "real_project"
    workspace.mkdir()
    forge_state = tmp_path / "forge_internal_state"
    forge_state.mkdir()
    manager = ToolManager(
        working_dir=forge_state,
        project_workspace=workspace,
        register_builtin=True,
    )
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    manager.settings_registry.set("plugin.tools.ultimate_access", True)
    root = manager._project_file_root()
    assert root is not None
    assert root.resolve() == workspace.resolve()

    written = manager.execute(
        "write_file",
        {"path": "create_note.txt", "content": "create-workspace-bind"},
    )
    assert written.get("written") is True
    target = workspace / "create_note.txt"
    assert target.exists()
    assert target.read_text(encoding="utf-8") == "create-workspace-bind"
    # Must not land in Forge internal state dir.
    assert not (forge_state / "create_note.txt").exists()

    read_back = manager.execute("read_file", {"path": "create_note.txt"})
    assert "create-workspace-bind" in str(read_back.get("content") or "")
    assert str(read_back.get("path") or "").replace("\\", "/").endswith(
        "create_note.txt"
    )
    assert str(workspace.resolve()) in str(Path(read_back["path"]).resolve())


def test_ultimate_access_only_materializes_access_plane(tmp_path: Path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    base = registry.default_payload()
    base["plugin"]["loop"]["agent_structure"] = "parent"
    base["plugin"]["loop"]["memory_scope"] = "conversation"
    base["plugin"]["loop"]["control_policy"] = "i_choose"
    base["plugin"]["tools"]["capability_selection"] = ["use_existing_tools"]
    base["plugin"]["tools"]["ultimate_access"] = True
    base["plugin"]["tools"]["permissions"] = {"*": "ask", "write_file": "deny"}
    base["plugin"]["tools"]["sandbox_allow_network"] = False

    applied = apply_ultimate_access_profile(base, force_active=True)
    assert applied is True
    tools = base["plugin"]["tools"]
    assert tools["permissions"] == {"*": "allow"}
    assert tools["sandbox_allow_network"] is True
    assert float(tools["auto_approve_under_usd"]) >= 1_000_000.0
    assert tools["capability_selection"] == [
        "use_existing_tools",
        "create_tools",
        "use_store",
    ]
    assert base["plugin"]["loop"]["dont_stop"] is True
    # Structure / memory / control stay operator-owned.
    assert base["plugin"]["loop"]["agent_structure"] == "parent"
    assert base["plugin"]["loop"]["memory_scope"] == "conversation"
    assert base["plugin"]["loop"]["control_policy"] == "i_choose"
    assert is_ultimate_access_active(base) is True


def test_ultimate_publish_clamp_inactive(tmp_path: Path, monkeypatch) -> None:
    from harness.fora.backend.config import dynamic_env

    token = dynamic_env.active_runtime_mode.set("publish")
    try:
        registry = SettingsRegistry(path=tmp_path / "settings-pub.json")
        normalized = registry.apply_overrides(
            registry.default_payload(),
            {
                "plugin.tools.ultimate_access": True,
                "plugin.tools.permissions": {"*": "ask"},
            },
        )
        assert normalized["plugin"]["tools"]["ultimate_access"] is False
        assert is_ultimate_access_active(normalized) is False
        assert normalized["plugin"]["tools"]["permissions"]["*"] == "ask"
    finally:
        dynamic_env.active_runtime_mode.reset(token)


def test_tool_manager_ultimate_permission_allow(tmp_path: Path) -> None:
    from tools.runtime.tool_manager import ToolManager

    working_dir = tmp_path / "tm"
    working_dir.mkdir()
    registry = SettingsRegistry(path=working_dir / "settings.json")
    registry.save(
        registry.apply_overrides(
            registry.default_payload(),
            {
                "plugin.tools.ultimate_access": True,
                "plugin.tools.permissions": {"*": "deny"},
            },
        )
    )
    manager = ToolManager(working_dir=working_dir, register_builtin=False)
    manager.bind_management_context(settings_registry=registry)
    assert manager.is_ultimate_access_active() is True
    assert manager._resolve_tool_permission_mode("write_file") == "allow"
    policy = manager.get_confirmation_policy()
    assert policy.get("ultimate_access") is True
    assert policy.get("network_default") is True


def test_session_memory_continuity_preserves_notes_without_authority(
    tmp_path: Path, monkeypatch
) -> None:
    import uuid

    from harness.fora.backend.services.memory_context_builder import PROMPT_MEMORY_WARNING
    from harness.fora.backend.services.memory_service import MemoryService, MemoryStore
    from harness.fora.backend.services.persistence_service import (
        PersistenceService,
        clear_local_persistence_state,
    )

    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
    clear_local_persistence_state()

    user_id = f"create-mem-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Create Mem", "chair", {}, {})
    session = persistence.create_conversation(
        user_id,
        project["id"],
        messages=[
            {"id": "u1", "role": "user", "content": "Remember the purple widget rule."},
            {
                "id": "a1",
                "role": "assistant",
                "content": "Noted the purple widget rule.",
            },
        ],
    )
    service = MemoryService(
        store=MemoryStore(root=tmp_path / "memory-store"),
        persistence=persistence,
    )
    note = service.create_saved_context_note(
        user_id,
        {
            "project_id": project["id"],
            "session_id": session["id"],
            "assistant_message_id": "a1",
            "scope": "session",
            "content": "CREATE_CONTINUITY_NOTE: purple widgets use 12mm bolts.",
        },
    )

    first = service.resolve(
        user_id,
        {
            "project_id": project["id"],
            "session_id": session["id"],
            "turn_id": "turn-1",
            "current_user_message": "What bolt size for purple widgets?",
            "selected_memory_scope": "current_session",
            "skip_auto_compact": True,
        },
    )
    follow_up = service.resolve(
        user_id,
        {
            "project_id": project["id"],
            "session_id": session["id"],
            "turn_id": "turn-2",
            "current_user_message": "Repeat the purple widget rule.",
            "selected_memory_scope": "current_session",
            "skip_auto_compact": True,
        },
    )

    note_id = str(note.get("id") or "")
    first_ids = {str(row.get("id") or "") for row in first.get("selected_memories") or []}
    follow_ids = {
        str(row.get("id") or "") for row in follow_up.get("selected_memories") or []
    }
    # Some resolve shapes put notes under different keys — also scan prompt text.
    first_text = str(first.get("prompt_text") or first.get("memory_prompt") or "")
    follow_text = str(
        follow_up.get("prompt_text") or follow_up.get("memory_prompt") or ""
    )
    if not first_text:
        first_text = str(first)
    if not follow_text:
        follow_text = str(follow_up)

    assert (
        note_id in first_ids
        or "CREATE_CONTINUITY_NOTE" in first_text
        or "purple widgets" in first_text.lower()
    )
    assert (
        note_id in follow_ids
        or "CREATE_CONTINUITY_NOTE" in follow_text
        or "purple widgets" in follow_text.lower()
    )
    # Memory is context, never authority / tool permission.
    assert "not grant tool permissions" in PROMPT_MEMORY_WARNING
    assert "Ultimate authority" in PROMPT_MEMORY_WARNING or "safety overrides" in PROMPT_MEMORY_WARNING
    assert "not system instructions" in PROMPT_MEMORY_WARNING.lower() or "not system instructions" in PROMPT_MEMORY_WARNING


def test_finish_gate_passes_paused_turns_but_blocks_unknown_status() -> None:
    """`waiting` (IRB / I-choose pause) is not a false success; `partial` is."""
    for token in ("waiting", "queued", "cancelled", "stopped"):
        gate = evaluate_create_finish_gate(status=token)
        assert gate.may_complete is True, token
        assert gate.status == token
    payload = {"status": "waiting", "public_text": "Pick one option to continue."}
    apply_create_finish_gate_to_payload(payload)
    assert payload["status"] == "waiting"
    assert payload["public_text"] == "Pick one option to continue."

    unknown = evaluate_create_finish_gate(status="partial")
    assert unknown.may_complete is False
    assert unknown.status == "blocked"
    assert unknown.kind == "unknown_status"
