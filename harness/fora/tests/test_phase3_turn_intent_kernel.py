from __future__ import annotations

from pathlib import Path

import pytest

from agents.implementations.react.runtime_agent import (
    AgentConfig,
    AgentContext,
    ReactAgent,
)
from system.collaboration import (
    ActionClassification,
    ActionContext,
    CollaborationPolicyEngine,
)
from system.contracts import CollaborationPolicy
from system.kernel.turn_intent_resolver import TurnClass, TurnIntentResolver
from tools.runtime.tool_manager import ToolManager


def _build_agent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ReactAgent:
    monkeypatch.setattr(ReactAgent, "_load_plugins", lambda self: None)
    monkeypatch.setattr(
        ReactAgent, "_configure_memory_from_registry", lambda self: None
    )
    monkeypatch.setattr(
        ReactAgent, "_configure_router_from_registry", lambda self: None
    )
    manager = ToolManager(working_dir=tmp_path)
    return ReactAgent(
        config=AgentConfig(
            tool_mode="text_parse",
            include_viewport=False,
            enabled_tools=["all"],
        ),
        tool_manager=manager,
    )


def test_turn_intent_resolver_classifies_meta_and_retrieval_routes(
    tmp_path: Path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    resolver = TurnIntentResolver(tool_manager=manager)

    meta = resolver.resolve("what can you do for me?")
    retrieval = resolver.resolve("how many tools do we have?")

    assert meta.primary_class == TurnClass.META
    assert retrieval.primary_class == TurnClass.RETRIEVAL
    assert meta.route_candidates
    assert retrieval.route_candidates
    assert any(
        item["route_id"] == "local_inspect" for item in retrieval.route_candidates
    )


def test_policy_engine_asks_for_user_exclusive_missing_facts_even_when_infer_first() -> (
    None
):
    engine = CollaborationPolicyEngine(CollaborationPolicy(prefer_infer_over_ask=True))

    decision = engine.evaluate(
        ActionContext(
            action_type="file_delete",
            risk_level="destructive",
            missing_user_facts=["which file or files"],
            is_reversible=False,
            turn_class=TurnClass.DESTRUCTIVE,
        )
    )

    assert decision.classification == ActionClassification.ASK
    assert "user-exclusive" in decision.reason


def test_tool_manager_route_candidates_surface_fact_fields(tmp_path: Path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    candidates = manager.get_route_candidates(turn_class=TurnClass.CREATIVE)

    assert candidates
    creative_route = next(
        candidate
        for candidate in candidates
        if candidate["route_id"] == "local_artifact"
    )
    assert "allowed" in creative_route
    assert "configured" in creative_route
    assert "locality" in creative_route
    assert "privacy_hint" in creative_route
    assert "tool_names" in creative_route


def test_turn_intent_resolver_treats_scratch_saved_view_cleanup_as_operational(
    tmp_path: Path,
) -> None:
    resolver = TurnIntentResolver(tool_manager=ToolManager(working_dir=tmp_path))

    intent = resolver.resolve("Create and delete a scratch saved view.")

    assert intent.primary_class == TurnClass.OPERATIONAL
    assert intent.needs_confirmation is False


def test_turn_intent_local_website_is_not_external_gate(
    tmp_path: Path,
) -> None:
    """Creating a local HTML site must not trigger external/approval governance."""
    resolver = TurnIntentResolver(tool_manager=ToolManager(working_dir=tmp_path))

    intent = resolver.resolve(
        "create a html website thing in a new folder about gta 8"
    )

    assert intent.primary_class == TurnClass.OPERATIONAL
    assert intent.needs_confirmation is False
    assert TurnClass.EXTERNAL not in intent.matched_classes


def test_react_agent_meta_turn_uses_deterministic_context_answer(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    output = agent.respond(
        "who are you?",
        AgentContext(
            project_id="project.demo",
            attachment_paths=["notes/spec.md"],
            personalization={
                "turn_id": "turn.meta",
                "collaboration_policy": {},
                "user_profile_slice": {"language": "en", "tone": "professional"},
                "project_profile_slice": {
                    "project_conventions": {"description": "a code-first workspace"}
                },
            },
        ),
    )

    assert "I'm Fora" in output.response
    assert "Known right now:" in output.response
    assert output.annotation["turn_intent"]["primary_class"] == TurnClass.META


def test_react_agent_meta_turn_uses_ephemeral_chat_memory_for_known_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    output = agent.respond(
        "do you know my name?",
        AgentContext(
            personalization={
                "turn_id": "turn.meta.name",
                "collaboration_policy": {},
                "ephemeral_session_hints": {
                    "chat_memory_notes": ["I am Jeshwanth"],
                },
            },
        ),
    )

    assert "you told me your name is Jeshwanth" in output.response
