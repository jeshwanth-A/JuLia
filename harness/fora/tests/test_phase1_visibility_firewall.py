from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import harness.fora.backend.services.agent_service as agent_service_module
from agents.implementations.react.react_agent import (
    AgentConfig,
    AgentStep,
    ReactAgent,
)
from system.kernel.presentation_composer import PresentationComposer
from tools.runtime.tool_manager import ToolManager


ROOT = Path(__file__).resolve().parents[3]


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _FakeContextStore:
    def __init__(self) -> None:
        self.created_work_items: list[dict[str, object]] = []

    def create_work_item(self, **kwargs):
        self.created_work_items.append(dict(kwargs))
        return SimpleNamespace(
            work_item_id="work_item_phase1",
            storage_ref="store/work_items/work_item_phase1.record.json",
        )


class _FakeToolManager:
    def __init__(self) -> None:
        self.context_store = _FakeContextStore()


class _FakeAgentManager:
    def respond(self, _query: str, context):
        context.turn_id = "turn.phase1"
        return {
            "response": (
                "Saved the view.\n"
                "<system-reminder>internal plan text should never leak</system-reminder>"
            ),
            "steps": [
                {
                    "thought": "I should create a scratch view first.",
                    "tool_calls": [
                        {
                            "name": "save_view",
                            "arguments": {
                                "name": "scratch",
                                "description": "should stay internal",
                            },
                        }
                    ],
                    "observations": [
                        {
                            "tool_name": "save_view",
                            "result": {
                                "view_id": "view_demo",
                                "saved": True,
                                "_action_log": {"action_id": "action_demo"},
                            },
                            "success": True,
                            "error": "",
                        }
                    ],
                }
            ],
            "tags": ["phase1", "safe"],
            "model_used": "gpt-5.4",
            "clarifying_questions": ["Which layout should I keep?"],
            "test_proposals": [{"name": "smoke"}],
            "custom_tests": [],
        }


class _FailingMetaAgentManager:
    def respond(self, _query: str, _context):
        raise AssertionError(
            "LLM-backed agent should not be called for meta chat-only turns"
        )


class _FakeRuntime:
    def __init__(self) -> None:
        self.agent_lock = _NullLock()
        self.agent_manager = _FakeAgentManager()
        self.tool_manager = _FakeToolManager()
        self.model_dirty = False

    def mark_model_dirty(self) -> None:
        self.model_dirty = True


class _MetaRuntime(_FakeRuntime):
    def __init__(self) -> None:
        self.agent_lock = _NullLock()
        self.agent_manager = _FailingMetaAgentManager()
        self.tool_manager = _FakeToolManager()
        self.model_dirty = False


def _build_agent(monkeypatch: pytest.MonkeyPatch, tmp_path) -> ReactAgent:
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


def test_presentation_composer_builds_user_safe_envelope() -> None:
    composer = PresentationComposer()

    envelope = composer.compose_response_envelope(
        turn_id="turn.phase1",
        response_text=(
            "There are 2 tools.\n"
            "<system-reminder>hidden operational note</system-reminder>"
        ),
        raw_steps=[
            {
                "thought": "I should inspect the tool inventory first.",
                "tool_calls": [{"name": "list_tools", "arguments": {"limit": 100}}],
                "observations": [
                    {
                        "tool_name": "list_tools",
                        "result": {
                            "count": 2,
                            "tools": [
                                {"name": "alpha", "category": "agent"},
                                {"name": "beta", "category": "vision"},
                            ],
                        },
                        "success": True,
                        "error": "",
                    }
                ],
            }
        ],
    )

    payload = envelope.to_dict()

    assert payload["schema"] == "response_envelope_v1"
    assert payload["public_text"] == "There are 2 tools."
    assert payload["public_steps"][0]["tool_name"] == "list_tools"
    assert payload["public_steps"][0]["description"] == "Listed 2 tools."
    assert payload["public_steps"][0]["result_type"] == "data"
    assert payload["observations_summary"][0]["count"] == 2
    assert "thought" not in payload


def test_presentation_composer_strips_internal_tool_trace_lines() -> None:
    composer = PresentationComposer()

    envelope = composer.compose_response_envelope(
        turn_id="turn.phase1.trace",
        response_text=(
            'Called the Read tool with the following input: {"filePath":"C:/demo.txt"}\n'
            "Forge is ready with the actual result."
        ),
    )

    assert envelope.public_text == "Forge is ready with the actual result."


def test_presentation_composer_strips_plan_mode_and_internal_note_lines() -> None:
    composer = PresentationComposer()

    envelope = composer.compose_response_envelope(
        turn_id="turn.phase1.notes",
        response_text=(
            "PLAN MODE: gather internal context\n"
            "[SYSTEM NOTE] this line is private\n"
            "[INTERNAL] another private line\n"
            "<system-reminder>hidden</system-reminder>\n"
            "Forge is ready with the user-safe output."
        ),
    )

    assert envelope.public_text == "Forge is ready with the user-safe output."


def test_agent_service_query_returns_safe_public_payload_and_safe_compat_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = _FakeRuntime()
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = agent_service_module.AgentService().query(
        "Create a scratch view.",
        {"session_id": "session.phase1"},
    )

    assert payload["schema"] == "response_envelope_v1"
    assert payload["public_text"] == "Saved the view."
    assert payload["response"] == "Saved the view."
    assert payload["public_steps"][0]["tool_name"] == "save_view"
    assert payload["steps"][0]["tool_calls"][0]["name"] == "save_view"
    assert payload["steps"][0]["observations"][0]["result"]["view_id"] == "view_demo"
    assert payload["steps"][0]["observations"][0]["result"]["saved"] is True
    assert "thought" not in payload["steps"][0]
    assert payload["work_item_id"] == "work_item_phase1"
    assert payload["work_item_ref"] == "store/work_items/work_item_phase1.record.json"
    assert payload["tags"] == ["phase1", "safe"]
    assert payload["model_used"] == "gpt-5.4"

    created_work_item = runtime.tool_manager.context_store.created_work_items[0]
    assert created_work_item["content"] == "Saved the view."
    assert created_work_item["steps"] == payload["public_steps"]
    created_steps = created_work_item.get("steps")
    assert isinstance(created_steps, list)
    assert all(
        isinstance(step, dict) and "thought" not in step for step in created_steps
    )


def test_agent_service_dual_shape_payload_keeps_legacy_fields_in_sync_with_canonical_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = _FakeRuntime()
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = agent_service_module.AgentService().query(
        "Create a scratch view.",
        {"session_id": "session.phase1.compat"},
    )

    assert payload["schema"] == "response_envelope_v1"
    assert payload["response"] == payload["public_text"]
    assert len(payload["steps"]) == len(payload["public_steps"]) == 1
    assert (
        payload["steps"][0]["tool_calls"][0]["name"]
        == payload["public_steps"][0]["tool_name"]
    )
    assert payload["irb"] == payload["response_interaction"]
    assert payload["response_interaction"]["schema"] == "forge_irb_v2"
    assert payload["response_interaction"]["turn_id"] == payload["turn_id"]
    assert payload["response_interaction"]["work_item_id"] == payload["work_item_id"]
    assert payload["response_interaction"]["work_item_ref"] == payload["work_item_ref"]
    assert "thought" not in payload["steps"][0]


def test_react_agent_final_response_fallback_does_not_surface_internal_thought(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    agent.steps = [AgentStep(thought="I should inspect the inventory first.")]

    assert agent._final_response_from_steps("inspect tools") == "Done."


def test_agent_service_query_short_circuits_meta_chat_without_live_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = _MetaRuntime()
    monkeypatch.setattr(agent_service_module, "get_runtime", lambda: runtime)

    payload = agent_service_module.AgentService().query(
        "what's your name?",
        {"session_id": "session.phase1.meta"},
    )

    assert (
        payload["public_text"]
        == "I'm Fora, the intelligence working inside this workspace."
    )
    assert payload["response"] == payload["public_text"]
    assert payload["steps"] == []


def test_engine_read_tool_keeps_system_reminders_out_of_renderable_output() -> None:
    source = (ROOT / "engine" / "opencode" / "src" / "tool" / "read.ts").read_text(
        encoding="utf-8"
    )

    assert "output += `\\n\\n<system-reminder>" not in source
    assert "hidden_system_reminders" in source
