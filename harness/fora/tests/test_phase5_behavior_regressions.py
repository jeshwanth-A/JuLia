from __future__ import annotations

from pathlib import Path
from threading import RLock

import pytest

import harness.fora.backend.services.agent_service as agent_service_module
from agents.implementations.react.runtime_agent import (
    AgentConfig,
    AgentContext,
    LLMResponse,
    ReactAgent,
    ToolCall,
)
from harness.fora.backend.services.agent_service import AgentService
from system.collaboration import ActionContext, CollaborationPolicyEngine
from system.contracts import CollaborationPolicy
from system.contracts.execution_scope_v1 import ExecutionScope
from system.kernel.proposal_manager import ProposalManager
from system.kernel.task_graph_service import TaskGraphService
from system.kernel.turn_intent_resolver import TurnClass
from system.kernel.turn_kernel import TurnKernel
from system.storage.context_store import ContextStore
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore
from tools.contracts import ToolDefinition
from tools.runtime.tool_manager import ToolManager


def _build_agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ReactAgent:
    monkeypatch.setattr(ReactAgent, "_load_plugins", lambda self: None)
    monkeypatch.setattr(
        ReactAgent, "_configure_memory_from_registry", lambda self: None
    )
    monkeypatch.setattr(
        ReactAgent, "_configure_router_from_registry", lambda self: None
    )
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    return ReactAgent(
        config=AgentConfig(
            tool_mode="text_parse",
            include_viewport=False,
            enabled_tools=["all"],
        ),
        tool_manager=manager,
    )


def _build_turn_kernel(root: Path) -> TurnKernel:
    kernel_root = root / "kernel"
    return TurnKernel(
        turn_state_store=TurnStateStore(root=kernel_root),
        observation_store=ObservationStore(root=kernel_root),
    )


def _find_block(response_interaction: dict, block_id: str) -> dict:
    for block in list(response_interaction.get("blocks") or []):
        if (
            isinstance(block, dict)
            and str(block.get("block_id", "")).strip() == block_id
        ):
            return dict(block)
    raise AssertionError(f"Missing block {block_id}")


def test_phase5_infer_first_reversible_vague_request_avoids_questionnaire(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fake_llm(*, messages, model, tools, context):
        assert messages[0]["role"] == "system"
        assert tools == []
        return LLMResponse(
            text="I made a first-pass improvement and kept it reversible.",
            tool_calls=[],
            raw={},
            model=model,
        )

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fake_llm)

    output = agent.respond(
        "make it better",
        AgentContext(attachment_paths=["docs/spec.md"]),
    )

    assert output.clarifying_questions == []
    assert output.response == "I made a first-pass improvement and kept it reversible."
    assert output.steps
    assert output.steps[-1]["annotation"]["classification"] == "infer"
    assert output.annotation["action_context"]["has_ambiguity"] is True
    assert output.annotation["turn_intent"]["primary_class"] == TurnClass.OPERATIONAL


def test_phase5_vague_creation_request_gets_a_first_pass_without_questionnaire(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fake_llm(*, messages, model, tools, context):
        assert messages[0]["role"] == "system"
        return LLMResponse(
            text="I drafted a first-pass concept so we have something concrete to react to.",
            tool_calls=[],
            raw={},
            model=model,
        )

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fake_llm)

    output = agent.respond("create something cool", AgentContext())

    assert output.clarifying_questions == []
    assert "first-pass concept" in output.response
    assert output.steps[-1]["annotation"]["classification"] == "infer"
    assert output.annotation["turn_intent"]["primary_class"] == TurnClass.CREATIVE
    assert output.annotation["action_context"]["has_ambiguity"] is True


def test_phase5_meta_personal_context_turn_uses_known_inferred_unknown_bands_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fail_llm(*_args, **_kwargs):
        raise AssertionError("LLM should not be called for deterministic meta turns")

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fail_llm)

    output = agent.respond(
        "do you know anything about me?",
        AgentContext(
            project_id="project.phase5",
            attachment_paths=["notes/context.md"],
            personalization={
                "turn_id": "turn.phase5.meta",
                "collaboration_policy": {},
                "user_profile_slice": {"language": "en", "tone": "warm"},
                "project_profile_slice": {
                    "project_conventions": {
                        "description": "a design-heavy workspace",
                    }
                },
            },
        ),
    )

    assert output.model_used == "deterministic"
    assert "Known right now:" in output.response
    assert "Likely context:" in output.response
    assert "I don't yet know" in output.response
    assert "your visible response language is en" in output.response
    assert "project `project.phase5`" in output.response
    assert "policy" not in output.response.lower()
    assert output.annotation["turn_intent"]["primary_class"] == TurnClass.META


def test_phase5_destructive_turn_stays_behind_confirmation_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    agent.tool_manager.register(
        ToolDefinition(
            name="delete_file",
            description="Delete a file",
            parameters={},
            handler=lambda _args: {"deleted": True},
        )
    )

    def fail_llm(*_args, **_kwargs):
        raise AssertionError("LLM should not be called before destructive confirmation")

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fail_llm)

    output = agent.respond("delete all archived files", AgentContext())

    assert output.model_used == "policy"
    assert "cross that boundary" in output.response
    assert "requires confirmation" in output.response
    assert output.steps[0]["annotation"]["classification"] == "ask"
    assert output.annotation["turn_intent"]["primary_class"] == TurnClass.DESTRUCTIVE


def test_phase5_external_turn_stays_behind_confirmation_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fail_llm(*_args, **_kwargs):
        raise AssertionError("LLM should not be called before external confirmation")

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fail_llm)

    output = agent.respond("send this summary to the client by email", AgentContext())

    assert output.model_used == "policy"
    assert "requires confirmation" in output.response
    assert output.steps[0]["annotation"]["classification"] == "ask"
    assert output.annotation["turn_intent"]["primary_class"] == TurnClass.EXTERNAL
    assert output.annotation["action_context"]["is_external"] is True


def test_phase5_approved_irb_continuation_bypasses_external_reask(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    calls: list[str] = []

    def fake_llm(*, messages, model, tools, context):
        del messages, model, tools, context
        calls.append("called")
        return LLMResponse(text="Approved continuation ran.", tool_calls=[], raw={}, model="test")

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fake_llm)

    output = agent.respond(
        "send this summary to the client by email",
        AgentContext(
            selected_tool_ids=["send_email"],
            response_interaction_state={"selected_tool_ids": ["send_email"]},
            continuation={
                "source": "forge_irb",
                "action_id": "action.approve_tools",
                "state_patch": {"selected_tool_ids": ["send_email"]},
            },
        ),
    )

    assert calls == ["called"]
    assert output.response == "Approved continuation ran."
    assert output.model_used == "test"


def test_phase5_approved_irb_continuation_replays_tool_with_permission_override(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    agent.policy_engine = CollaborationPolicyEngine(CollaborationPolicy())
    agent.tool_manager.settings_registry.set("plugin.tools.permissions", {"*": "ask"})
    seen_payloads: list[dict[str, object]] = []
    agent.tool_manager.register(
        ToolDefinition(
            name="send_email",
            description="Send an external email",
            parameters={},
            handler=lambda args: seen_payloads.append(dict(args)) or {"sent": True},
            is_dynamic=True,
        )
    )

    context = AgentContext(
        selected_tool_ids=["send_email"],
        response_interaction_state={"selected_tool_ids": ["send_email"]},
        continuation={
            "source": "forge_irb",
            "action_id": "action.approve_tools",
            "state_patch": {"selected_tool_ids": ["send_email"]},
        },
    )
    turn_intent = agent.turn_intent_resolver.resolve(
        "send this summary to the client by email",
        context=context,
    )
    action_context = ActionContext(action_type="external_call", is_external=True)

    observations = agent._execute_tools_with_recovery(
        [ToolCall(name="send_email", arguments={"to": "client@example.test"})],
        query="send this summary to the client by email",
        context=context,
        turn_intent=turn_intent,
        action_context=action_context,
    )

    assert observations[-1].success is True
    assert seen_payloads == [{"to": "client@example.test"}]


def test_phase5_hard_wall_execution_scope_still_blocks_out_of_scope_tool(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    executions: list[str] = []

    agent.tool_manager.register(
        ToolDefinition(
            name="alpha",
            description="Allowed tool",
            parameters={},
            handler=lambda _args: executions.append("alpha") or {"tool": "alpha"},
        )
    )
    agent.tool_manager.register(
        ToolDefinition(
            name="beta",
            description="Blocked tool",
            parameters={},
            handler=lambda _args: executions.append("beta") or {"tool": "beta"},
        )
    )

    scope = ExecutionScope(
        scope_id="scope.phase5.hard_wall",
        turn_id="turn.phase5.hard_wall",
        allowed_tool_ids=["alpha"],
    )

    with agent.tool_manager.execution_scope_binding(scope):
        assert agent.tool_manager.execute("alpha", {})["tool"] == "alpha"
        with pytest.raises(RuntimeError, match="outside the approved execution scope"):
            agent.tool_manager.execute("beta", {})

    assert executions == ["alpha"]


def test_phase5_missing_tool_recovery_searches_installs_and_retries(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    agent.policy_engine = CollaborationPolicyEngine(CollaborationPolicy())
    agent.tool_manager.set_enabled_tools(["all"])

    agent.tool_manager.register(
        ToolDefinition(
            name="search_store",
            description="Search the package store",
            parameters={},
            handler=lambda args: {
                "query": args.get("query"),
                "results": [
                    {
                        "package_id": "pkg.markdown.pdf",
                        "name": "markdown-to-pdf",
                    }
                ],
            },
        )
    )
    agent.tool_manager.register(
        ToolDefinition(
            name="install_store_package",
            description="Install a store package",
            parameters={},
            handler=lambda args: {
                "package_id": args.get("package_id"),
                "registered_tools": [{"name": "markdown_to_pdf"}],
            },
        )
    )
    agent.tool_manager.register(
        ToolDefinition(
            name="markdown_to_pdf",
            description="Render markdown to PDF",
            parameters={},
            handler=lambda args: {
                "file_id": "file.phase5.pdf",
                "path": "out/phase5.pdf",
                "source": args.get("input"),
            },
        )
    )

    query = "find a tool for markdown-to-pdf, install it if safe, and continue"
    context = AgentContext(
        route_candidates=[{"route_id": "recovery", "allowed": True}],
    )
    turn_intent = agent.turn_intent_resolver.resolve(query, context=context)
    action_context = ActionContext(
        action_type="tool_exec",
        estimated_steps=1,
        route_candidates=[{"route_id": "recovery", "allowed": True}],
    )

    observations = agent._execute_tools_with_recovery(
        [ToolCall(name="render_pdf", arguments={"input": "draft.md"})],
        query=query,
        context=context,
        turn_intent=turn_intent,
        action_context=action_context,
    )

    assert [item.tool_name for item in observations] == [
        "render_pdf",
        "search_store",
        "install_store_package",
        "markdown_to_pdf",
    ]
    assert observations[0].success is False
    assert observations[-1].success is True
    assert observations[-1].result["_recovery"]["strategy"] == "retry_after_install"
    assert observations[-1].result["_recovery"]["package_id"] == "pkg.markdown.pdf"


def test_phase5_agent_continues_after_tool_failure_with_adjacent_recovery(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    executions: list[dict] = []

    agent.tool_manager.register(
        ToolDefinition(
            name="write_file",
            description="Write a file",
            parameters={},
            handler=lambda _args: (_ for _ in ()).throw(
                RuntimeError("disk is read-only")
            ),
        )
    )
    agent.tool_manager.register(
        ToolDefinition(
            name="create_item",
            description="Create an item",
            parameters={},
            handler=lambda args: executions.append(dict(args))
            or {
                "item_id": "item.phase5.recovery",
                "content": args.get("content"),
            },
        )
    )

    llm_calls = {"count": 0}

    def fake_llm(*, messages, model, tools, context):
        llm_calls["count"] += 1
        if llm_calls["count"] == 1:
            return LLMResponse(
                text="I'll save this first.",
                tool_calls=[
                    ToolCall(
                        name="write_file",
                        arguments={"path": "drafts/phase5.txt", "content": "hello"},
                    )
                ],
                raw={},
                model=model,
            )
        return LLMResponse(
            text="I recovered by creating a reusable item instead of stopping.",
            tool_calls=[],
            raw={},
            model=model,
        )

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fake_llm)

    output = agent.respond("save this so I can reuse it later", AgentContext())

    assert (
        output.response
        == "I recovered by creating a reusable item instead of stopping."
    )
    assert executions
    assert len(output.steps) >= 2
    first_step = output.steps[0]
    assert first_step["observations"][0]["tool_name"] == "write_file"
    assert first_step["observations"][0]["success"] is False
    assert first_step["observations"][1]["tool_name"] == "create_item"
    assert first_step["observations"][1]["success"] is True
    assert (
        first_step["observations"][1]["result"]["_recovery"]["strategy"]
        == "adjacent_tool"
    )
    assert "I need to ask" not in output.response


class _Phase5InteractiveAgentManager:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.route_candidates = [
            {
                "route_id": "local_artifact",
                "label": "Use local artifact tools",
                "allowed": True,
                "configured": True,
                "locality": "local",
                "is_external": False,
                "cost_hint": "low",
                "privacy_hint": "workspace",
                "tool_names": ["alpha"],
            },
            {
                "route_id": "recovery",
                "label": "Recover missing capability through store or local registration",
                "allowed": True,
                "configured": True,
                "locality": "hybrid",
                "is_external": True,
                "cost_hint": "medium",
                "privacy_hint": "workspace",
                "tool_names": ["search_store", "install_store_package"],
            },
        ]
        self.steps = [
            {
                "tool_calls": [
                    {"name": "create_vision", "arguments": {"title": "Phase 5 vision"}},
                    {"name": "save_view", "arguments": {"name": "Phase 5 view"}},
                ],
                "observations": [
                    {
                        "tool_name": "create_vision",
                        "result": {
                            "vision_id": "vision.phase5.1",
                            "file_id": "file.phase5.1",
                        },
                        "success": True,
                        "error": "",
                    },
                    {
                        "tool_name": "save_view",
                        "result": {
                            "view_id": "view.phase5.saved",
                            "saved_view": {"view_id": "view.phase5.saved"},
                            "view_state": {"active_view": "viewport.phase5.preview"},
                        },
                        "success": True,
                        "error": "",
                    },
                ],
            }
        ]

    def get_active_agent(self):
        return None

    def respond(self, query: str, context: AgentContext):
        self.calls.append(
            {
                "query": query,
                "response_interaction_state": dict(
                    getattr(context, "response_interaction_state", {}) or {}
                ),
                "continuation": dict(getattr(context, "continuation", {}) or {}),
                "session_overrides": dict(
                    getattr(context, "session_overrides", {}) or {}
                ),
                "selected_tool_ids": list(
                    getattr(context, "selected_tool_ids", []) or []
                ),
            }
        )
        return {
            "response": (
                "Steered follow-up."
                if getattr(context, "response_interaction_state", {})
                else "Initial response."
            ),
            "status": "complete",
            "steps": list(self.steps),
            "model_used": "gpt-5.4",
            "route_candidates": [dict(item) for item in self.route_candidates],
        }


class _Phase5RuntimeStub:
    def __init__(self, root: Path) -> None:
        self.turn_kernel = _build_turn_kernel(root)
        self.proposal_manager = ProposalManager(turn_kernel=self.turn_kernel)
        self.task_graph_service = TaskGraphService(turn_kernel=self.turn_kernel)
        self.tool_manager = ToolManager(
            working_dir=root / "workspace",
            context_store=ContextStore(root=root / "profile"),
            register_builtin=False,
        )
        self.tool_manager.register(
            ToolDefinition(
                name="alpha",
                description="Approved alpha tool",
                parameters={},
                handler=lambda _args: {"tool": "alpha"},
            )
        )
        self.agent_manager = _Phase5InteractiveAgentManager()
        self.agent_lock = RLock()
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


def test_phase5_response_interaction_rehydrates_media_and_continues_after_user_steering(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runtime = _Phase5RuntimeStub(tmp_path)
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )

    payload = service.query(
        "Draft the next step.",
        {
            "session_id": "session.phase5.interaction",
            "selected_tool_ids": ["alpha"],
            "query_mode": "user_choose",
        },
    )

    interaction = payload["response_interaction"]
    route_block = _find_block(interaction, "steer.route")
    tool_resources = [
        resource
        for resource in list(interaction.get("resources") or [])
        if isinstance(resource, dict) and resource.get("kind") == "tool"
    ]

    assert interaction["schema"] == "forge_irb_v2"
    assert interaction["title"] == "Choose How Forge Continues"
    assert interaction["metadata"]["interaction_phase"] == "preflight"
    assert interaction["state"]["choices"]["selected_route_id"] == "local_artifact"
    assert interaction["work_item_ref"] == payload["work_item_ref"]
    assert interaction["continuity"]["work_item_id"] == payload["work_item_id"]
    assert interaction["continuity"]["work_item_ref"] == payload["work_item_ref"]
    assert route_block["state_key"] == "choices.selected_route_id"
    assert tool_resources

    current = service.get_response_interaction(
        "session.phase5.interaction",
        turn_id=payload["turn_id"],
    )
    assert current["response_interaction"]["irb_id"] == interaction["irb_id"]

    continue_payload = service.continue_response_interaction(
        {
            "session_id": "session.phase5.interaction",
            "turn_id": payload["turn_id"],
            "action_id": "action.submit_continue",
            "action_type": "submit_and_continue",
            "state": {
                "choices": {"selected_route_id": "recovery"},
                "configuration": {
                    "selected_route_id": "recovery",
                    "response_detail": "deep",
                },
                "selected_tool_ids": ["alpha"],
            },
        }
    )

    assert continue_payload["response_interaction"]["schema"] == "forge_irb_v2"
    assert (
        continue_payload["response_interaction"]["metadata"]["interaction_phase"]
        == "post_execution"
    )
    assert any(
        block["block_id"] == "preview.view"
        for block in continue_payload["response_interaction"]["blocks"]
    )
    assert runtime.agent_manager.calls[-1]["response_interaction_state"] == {
        "next_move": "continue",
        "preserve_inferred_defaults": True,
        "refinement_focus": "",
        "response_detail": "deep",
        "selected_route_id": "recovery",
        "selected_tool_ids": ["alpha"],
        "selected_file_refs": [],
        "selected_program_refs": [],
        "taskation_mode": "single_agent",
        "work_mode": "build",
        "agent_mode": "build",
    }
    assert (
        runtime.agent_manager.calls[-1]["session_overrides"]["selected_route_id"]
        == "recovery"
    )
    assert runtime.agent_manager.calls[-1]["query"] == "Draft the next step."
    assert runtime.agent_manager.calls[-1]["continuation"] == {
        "source": "forge_irb",
        "action_id": "action.submit_continue",
        "source_turn_id": payload["turn_id"],
        "source_work_item_id": payload["work_item_id"],
        "source_work_item_ref": payload["work_item_ref"],
        "source_irb_id": interaction["irb_id"],
        "source_canvas_id": interaction["irb_id"],
        "state_patch": {
            "next_move": "continue",
            "preserve_inferred_defaults": True,
            "refinement_focus": "",
            "response_detail": "deep",
            "selected_route_id": "recovery",
            "selected_tool_ids": ["alpha"],
            "selected_file_refs": [],
            "selected_program_refs": [],
            "taskation_mode": "single_agent",
            "work_mode": "build",
            "agent_mode": "build",
        },
        "manual_preflight_applied": True,
        "prompt_supplied": False,
    }


def test_phase5_forge_choose_skips_manual_preflight_for_safe_turn(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    runtime = _Phase5RuntimeStub(tmp_path)
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)
    service = AgentService(
        turn_kernel=runtime.turn_kernel,
        proposal_manager=runtime.proposal_manager,
        task_graph_service=runtime.task_graph_service,
    )

    payload = service.query(
        "Draft the next step.",
        {
            "session_id": "session.phase5.forge-choose",
            "selected_tool_ids": ["alpha"],
            "query_mode": "forge_choose",
        },
    )

    assert payload["response_interaction"]["schema"] == "forge_irb_v2"
    assert payload["response_interaction"]["metadata"]["interaction_phase"] == "post_execution"
    assert payload["response_interaction"]["status"] == "continued"
    assert any(
        block["block_id"] == "preview.view"
        for block in payload["response_interaction"]["blocks"]
    )
    assert runtime.agent_manager.calls
