from __future__ import annotations

import pytest
from agents.implementations.react.react_agent import (
    AgentConfig,
    AgentContext,
    LLMResponse,
    ReactAgent,
)
from agents.providers.tool_capabilities import text_tool_protocol_capability
from tools.runtime.tool_manager import ToolDefinition, ToolManager


def main() -> None:
    monkeypatch = pytest.MonkeyPatch()
    tmp = pytest.TempPathFactory.mktemp(pytest.TempdirFactory(), "t") if False else None
    from pathlib import Path
    import tempfile

    root = Path(tempfile.mkdtemp())
    monkeypatch.setattr(ReactAgent, "_load_plugins", lambda self: None)
    monkeypatch.setattr(ReactAgent, "_configure_memory_from_registry", lambda self: None)
    monkeypatch.setattr(ReactAgent, "_configure_router_from_registry", lambda self: None)
    manager = ToolManager(working_dir=root, register_builtin=False)
    agent = ReactAgent(
        config=AgentConfig(tool_mode="function_calling", include_viewport=False, enabled_tools=["all"]),
        tool_manager=manager,
    )
    agent.config.self_correct = True
    agent.tool_manager.register(
        ToolDefinition(
            name="web_search",
            description="Search the web",
            parameters={},
            handler=lambda args: {
                "query": args.get("query"),
                "count": 1,
                "results": [{"title": "Match done", "snippet": "2-1"}],
            },
        )
    )
    monkeypatch.setattr(
        agent.tool_manager,
        "_resolve_tool_permission_mode",
        lambda *args, **kwargs: "allow",
    )
    capability = text_tool_protocol_capability(
        provider_id="openai", model="gpt-5.5", available=True
    )
    monkeypatch.setattr(agent, "_provider_tool_capability_for_model", lambda _model: capability)
    llm_calls: list[dict] = []

    def fake_llm_with_fallback(**kwargs):
        llm_calls.append(dict(kwargs))
        if len(llm_calls) == 1:
            text = (
                'TOOL_CALLS: [{"name":"web_search",'
                '"arguments":{"query":"Argentina match"}}]'
            )
        else:
            text = "Ippudu clean ga retry chestunna."
        return LLMResponse(text=text, tool_calls=[], raw={}, model=str(kwargs.get("model", "")))

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fake_llm_with_fallback)
    output = agent.respond(
        "who won yesterday's match argentina result",
        AgentContext(session_overrides={"selected_model_token": "openai/gpt-5.5"}),
    )
    print("calls", len(llm_calls))
    print("response", repr(output.response))
    print("steps", len(output.steps))
    for i, step in enumerate(output.steps):
        print(" step", i, "tools", [c.get("name") if isinstance(c, dict) else c for c in (step.get("tool_calls") or [])], "obs", bool(step.get("observations")), "thought", (step.get("thought") or "")[:80])


if __name__ == "__main__":
    main()
