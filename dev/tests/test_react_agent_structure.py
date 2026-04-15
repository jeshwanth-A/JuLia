from __future__ import annotations

from copy import deepcopy
import json
import pytest
import system
from agents.implementations.react import runtime_agent

from agents.implementations.react.react_agent import (
    DEFAULT_PROXY_MODEL,
    FALLBACK_CHAIN,
    AgentConfig,
    AgentContext,
    LLMResponse,
    ReactAgent,
    ToolCall,
)
from tools.runtime.tool_manager import ToolDefinition, ToolManager


RUNTIME_SCHEMA_NAMES_V1 = getattr(system, "RUNTIME_SCHEMA_NAMES_V1")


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


def _extract_prompt_json(system_text: str, prefix: str) -> dict:
    for line in system_text.splitlines():
        if line.startswith(prefix):
            return json.loads(line[len(prefix) :])
    raise AssertionError(f"Missing prompt block: {prefix}")


def test_openai_defaults_prefer_gpt_5() -> None:
    config = AgentConfig()

    assert DEFAULT_PROXY_MODEL == "gpt-5"
    assert config.active_model == "gpt-5"
    assert config.model_presets["reasoning"] == "gpt-5"
    assert FALLBACK_CHAIN[0] == "gpt-5"


def test_call_llm_with_fallback_tries_next_provider_candidate(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    attempts: list[str] = []

    def fake_call_llm_single(*, messages, model, tools, context):
        del messages, tools, context
        attempts.append(model)
        if model == "gpt-5":
            raise RuntimeError("connection error")
        return LLMResponse(text="provider-ok", tool_calls=[], raw={}, model=model)

    monkeypatch.setattr(agent, "_call_llm_single", fake_call_llm_single)

    response = agent._call_llm_with_fallback(
        messages=[{"role": "user", "content": "hello"}],
        model="gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert attempts == ["gpt-5", "gpt-5-mini"]
    assert response.text == "provider-ok"
    assert response.model == "gpt-5-mini"


def test_call_llm_with_fallback_hides_internal_provider_error_details(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fail_provider(*, messages, model, tools, context):
        del messages, model, tools, context
        raise RuntimeError("connection error")

    monkeypatch.setattr(agent, "_call_llm_single", fail_provider)

    response = agent._call_llm_with_fallback(
        messages=[{"role": "user", "content": "hello"}],
        model="gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert response.model == "deterministic"
    assert "LLM fallback reason:" not in response.text
    assert "compatible model provider" not in response.text


def test_call_llm_single_falls_back_to_proxy_when_openai_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fake_get_setting(path: str, default=None):
        values = {
            "plugin.providers.active": ["openai"],
            "plugin.providers.openai.base_url": "https://api.openai.com/v1",
            "plugin.providers.openai.api_key": "",
        }
        return values.get(path, default)

    calls: list[str] = []

    def fake_openai_compatible(**kwargs):
        calls.append(str(kwargs.get("provider_name", "")))
        raise RuntimeError("connection error")

    def fake_via_proxy(*, messages, model, tools, context):
        del messages, model, tools, context
        return LLMResponse(text="proxy-ok", tool_calls=[], raw={}, model="proxy")

    monkeypatch.setattr(agent.plugin_manager, "get_setting", fake_get_setting)
    monkeypatch.setattr(agent, "_call_openai_compatible", fake_openai_compatible)
    monkeypatch.setattr(agent, "_call_via_proxy", fake_via_proxy)

    response = agent._call_llm_single(
        messages=[{"role": "user", "content": "hello"}],
        model="gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert response.text == "proxy-ok"
    assert calls == ["OpenAI"]


def test_call_llm_single_uses_nvidia_after_openai_failure_when_active(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fake_get_setting(path: str, default=None):
        values = {
            "plugin.providers.active": ["openai", "nvidia_nim"],
            "plugin.providers.openai.api_key": "openai-key",
            "plugin.providers.openai.base_url": "https://api.openai.com/v1",
            "plugin.providers.nvidia_nim.api_key": "nvidia-key",
            "plugin.providers.nvidia_nim.base_url": "https://integrate.api.nvidia.com/v1",
        }
        return values.get(path, default)

    calls: list[str] = []

    def fake_openai_compatible(**kwargs):
        provider_name = str(kwargs.get("provider_name", ""))
        calls.append(provider_name)
        if provider_name == "OpenAI":
            raise RuntimeError("connection error")
        return LLMResponse(text="nvidia-ok", tool_calls=[], raw={}, model="nvidia")

    def fail_proxy(*, messages, model, tools, context):
        del messages, model, tools, context
        raise AssertionError("proxy should not be used when OpenAI succeeds")

    monkeypatch.setattr(agent.plugin_manager, "get_setting", fake_get_setting)
    monkeypatch.setattr(agent, "_call_openai_compatible", fake_openai_compatible)
    monkeypatch.setattr(
        agent, "_call_openai_compatible_streaming", fake_openai_compatible
    )
    monkeypatch.setattr(agent, "_call_via_proxy", fail_proxy)

    response = agent._call_llm_single(
        messages=[{"role": "user", "content": "hello"}],
        model="gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert response.text == "nvidia-ok"
    assert calls == ["OpenAI", "NVIDIA"]


def test_call_llm_single_normalizes_provider_scoped_model_tokens(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fake_get_setting(path: str, default=None):
        values = {
            "plugin.providers.active": ["openai"],
            "plugin.providers.openai.base_url": "https://api.openai.com/v1",
            "plugin.providers.openai.api_key": "openai-key",
        }
        return values.get(path, default)

    captured: list[dict[str, str]] = []

    def fake_openai_compatible(**kwargs):
        captured.append(
            {
                "provider_name": str(kwargs.get("provider_name", "")),
                "model": str(kwargs.get("model", "")),
            }
        )
        return LLMResponse(text="codex-ok", tool_calls=[], raw={}, model="codex")

    def fail_proxy(*, messages, model, tools, context):
        del messages, model, tools, context
        raise AssertionError("proxy should not be used when OpenAI succeeds")

    monkeypatch.setattr(agent.plugin_manager, "get_setting", fake_get_setting)
    monkeypatch.setattr(agent, "_call_openai_compatible", fake_openai_compatible)
    monkeypatch.setattr(agent, "_call_via_proxy", fail_proxy)

    response = agent._call_llm_single(
        messages=[{"role": "user", "content": "hello"}],
        model="openai/gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert response.text == "codex-ok"
    assert captured == [{"provider_name": "OpenAI", "model": "gpt-5"}]


def test_call_llm_single_respects_engine_disconnect_over_legacy_provider_setting(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    auth_path = tmp_path / "auth.json"
    auth_path.write_text(
        json.dumps(
            {
                "openai": {
                    "type": "api",
                    "key": "engine-openai-key",
                    "disconnected": True,
                }
            }
        ),
        encoding="utf-8",
    )

    def fake_get_setting(path: str, default=None):
        values = {
            "plugin.providers.active": ["openai"],
            "plugin.providers.openai.base_url": "https://api.openai.com/v1",
            "plugin.providers.openai.api_key": "legacy-openai-key",
        }
        return values.get(path, default)

    captured_api_keys: list[str] = []

    def fake_openai_compatible(**kwargs):
        captured_api_keys.append(str(kwargs.get("api_key", "")))
        raise RuntimeError(
            str(kwargs.get("missing_api_key_message", "api key is required"))
        )

    def fake_via_proxy(*, messages, model, tools, context):
        del messages, model, tools, context
        return LLMResponse(text="proxy-ok", tool_calls=[], raw={}, model="proxy")

    monkeypatch.setattr(
        runtime_agent, "_opencode_auth_json_path", lambda: str(auth_path)
    )
    monkeypatch.setattr(agent.plugin_manager, "get_setting", fake_get_setting)
    monkeypatch.setattr(agent, "_call_openai_compatible", fake_openai_compatible)
    monkeypatch.setattr(agent, "_call_via_proxy", fake_via_proxy)

    response = agent._call_llm_single(
        messages=[{"role": "user", "content": "hello"}],
        model="openai/gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert response.text == "proxy-ok"
    assert captured_api_keys == [""]


def test_call_llm_single_uses_codex_oauth_transport_for_openai_oauth(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    auth_path = tmp_path / "auth.json"
    auth_path.write_text(
        json.dumps(
            {
                "openai": {
                    "type": "oauth",
                    "access": "oauth-access-token",
                    "refresh": "oauth-refresh-token",
                    "expires": 9999999999999,
                    "accountId": "acct_123",
                    "disconnected": False,
                }
            }
        ),
        encoding="utf-8",
    )

    def fake_get_setting(path: str, default=None):
        values = {
            "plugin.providers.active": ["openai"],
            "plugin.providers.openai.api_key": "",
            "plugin.providers.openai.base_url": "https://api.openai.com/v1",
        }
        return values.get(path, default)

    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        text = ""

        def __init__(self):
            self.content = b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","delta":"oauth-ok"}\n'

        def iter_lines(self, decode_unicode=False):
            lines = [
                "event: response.output_text.delta",
                'data: {"type":"response.output_text.delta","delta":"oauth-ok"}',
            ]
            if decode_unicode:
                return iter(lines)
            return iter([line.encode("utf-8") for line in lines])

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        captured["url"] = url
        captured["headers"] = headers or {}
        captured["json"] = json or {}
        captured["timeout"] = timeout
        captured["kwargs"] = kwargs
        return _Response()

    def fail_standard_openai(**kwargs):
        raise AssertionError(f"standard OpenAI path should not be used: {kwargs}")

    def fail_proxy(*, messages, model, tools, context):
        del messages, model, tools, context
        raise AssertionError("proxy should not be used when OpenAI OAuth succeeds")

    monkeypatch.setattr(
        runtime_agent, "_opencode_auth_json_path", lambda: str(auth_path)
    )
    monkeypatch.setattr(agent.plugin_manager, "get_setting", fake_get_setting)
    monkeypatch.setattr(runtime_agent.requests, "post", fake_post)
    monkeypatch.setattr(agent, "_call_openai_compatible", fail_standard_openai)
    monkeypatch.setattr(agent, "_call_via_proxy", fail_proxy)

    response = agent._call_llm_single(
        messages=[
            {
                "role": "user",
                "content": "Write three short taglines for a note-taking app.",
            }
        ],
        model="openai/gpt-5",
        tools=[],
        context=AgentContext(session_id="session.oauth"),
    )

    assert response.text == "oauth-ok"
    assert captured["url"] == runtime_agent.OPENAI_CODEX_API_ENDPOINT
    headers = captured["headers"]
    assert isinstance(headers, dict)
    assert headers["authorization"] == "Bearer oauth-access-token"
    assert headers["ChatGPT-Account-Id"] == "acct_123"
    assert headers["session_id"] == "session.oauth"
    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["model"] == "gpt-5.3-codex"
    assert payload["stream"] is True
    assert payload["store"] is False
    assert "instructions" in payload


def test_call_llm_with_fallback_reports_live_local_mode_when_provider_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fail_provider(*, messages, model, tools, context):
        del messages, model, tools, context
        raise RuntimeError("connection error")

    monkeypatch.setattr(agent, "_call_llm_single", fail_provider)

    response = agent._call_llm_with_fallback(
        messages=[{"role": "user", "content": "in live and local"}],
        model="gpt-5",
        tools=[],
        context=AgentContext(),
    )

    assert response.model == "deterministic"
    assert "Mode status: live unavailable; local guidance available." in response.text
    assert "I need these clarifications:" not in response.text
    assert agent._last_deterministic_payload is not None
    _, clarifiers, _, _ = agent._last_deterministic_payload
    assert clarifiers == []


def test_post_messages_rejects_non_http_proxy_urls(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    agent.config.api_key = "test-proxy-key"
    agent.config.base_url = "file:///tmp/julia-proxy"

    with pytest.raises(RuntimeError, match="Only http/https URLs are supported"):
        agent._post_messages({"model": "gpt-5"})


def test_build_prompt_includes_context_and_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    context = AgentContext(
        attached_context_items=2,
        unresolved_vagueness_count=1,
        test_catalog="smoke_test_catalog",
    )

    messages = agent._build_prompt("Design a small chair", context)

    assert messages[0]["role"] == "system"
    system_text = str(messages[0]["content"])
    assert "PROJECT_STATE_JSON:" in system_text
    assert "IDENTITY_BLOCK (julia_identity_v2):" in system_text
    assert (
        f"CAPABILITY_BLOCK ({RUNTIME_SCHEMA_NAMES_V1['capability_matrix']}):"
        in system_text
    )
    assert (
        f"CONFIRMATION_POLICY_BLOCK ({RUNTIME_SCHEMA_NAMES_V1['confirmation_policy']}):"
        in system_text
    )
    assert "RUNTIME_STATE_BLOCK:" in system_text
    assert "OUTPUT_DISCIPLINE_BLOCK:" in system_text
    assert "TEST_CATALOG:\nsmoke_test_catalog" in system_text
    assert "Current message has 2 file(s) attached by the user." in system_text
    assert (
        "THIS IS NOT the total vision or file count in the project store" in system_text
    )
    assert "attached_visions_count" not in system_text
    assert "There are 1 unresolved clarification item(s)." in system_text
    assert (
        "counts, quantities, or lists of visions/files/tools/agents/saved views"
        in system_text
    )
    assert "If a tool call fails, report the failure honestly." in system_text
    assert (
        "Vision = durable meaningful artifact (the primary JuLia content object)."
        in system_text
    )
    assert (
        "Do not use asset or artifact as JuLia's preferred primary nouns; use vision, item, and tool instead."
        in system_text
    )
    assert (
        "Do not claim created, saved, imported, promoted, or updated unless a tool observation confirms a durable write plus a machine-readable record."
        in system_text
    )
    assert "Do not emit CLARIFY:, PROPOSE_TEST:, or CUSTOM_TEST:" in system_text
    assert "runtime spine owns interaction canvases" in system_text
    assert "When clarification is required, add a CLARIFY:" not in system_text
    assert "When proposing catalog tests, add PROPOSE_TEST:" not in system_text
    assert "When proposing custom tests, add CUSTOM_TEST:" not in system_text

    capability_payload = _extract_prompt_json(system_text, "CAPABILITY_MATRIX_JSON:")
    assert capability_payload["schema"] == RUNTIME_SCHEMA_NAMES_V1["capability_matrix"]
    assert capability_payload["scope"]["storage_roots"]["files"].endswith(
        "user/profiles/local/files"
    )
    assert capability_payload["scope"]["storage_roots"]["visions"].endswith(
        "user/profiles/local/visions"
    )
    assert (
        capability_payload["permissions"]["agent_capabilities"]["can_manage_visions"]
        is True
    )
    assert capability_payload["backend_api_exposure"]["files"] == "/api/runtime/files"
    assert (
        capability_payload["backend_api_exposure"]["action_logs"]
        == "/api/runtime/action-logs"
    )
    assert (
        capability_payload["ui_exposure"]["attachment_contract"]["files"][
            "query_bar_attach"
        ]
        is True
    )
    assert capability_payload["current_availability"]["tools"]["available"] is False
    assert capability_payload["capability_toggles"]["can_manage_visions"] is True

    confirmation_policy = _extract_prompt_json(system_text, "CONFIRMATION_POLICY_JSON:")
    assert (
        confirmation_policy["schema"] == RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"]
    )
    assert confirmation_policy["mode"] == "tiered"
    assert isinstance(confirmation_policy["rules"], list)

    runtime_state = _extract_prompt_json(system_text, "RUNTIME_STATE_JSON:")
    assert runtime_state["current_turn_attached_files"] == 2
    assert runtime_state["attached_readable_documents"] == 0
    assert runtime_state["unresolved_clarification_items"] == 1
    assert runtime_state["allow_custom_tests"] is False
    assert messages[-1] == {"role": "user", "content": "Design a small chair"}


def test_build_prompt_includes_extracted_attachment_content(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    context = AgentContext(
        attachment_documents=[
            {
                "filename": "notes.md",
                "media_type": "text/markdown",
                "format": "text",
                "content": "# Notes\nUse the attached checklist.",
                "truncated": False,
            }
        ]
    )

    messages = agent._build_prompt("Summarize the note", context)

    system_text = str(messages[0]["content"])
    assert "ATTACHED_FILE_CONTENT_BLOCK:" in system_text
    assert "FILE: notes.md (format=text, media_type=text/markdown)" in system_text
    assert "Use the attached checklist." in system_text


def test_build_prompt_includes_visual_attachment_response_block(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    messages = agent._build_prompt(
        "can you solve this",
        AgentContext(image_bytes=[b"fake-image"], has_images=True),
    )

    system_text = str(messages[0]["content"])
    assert "VISUAL_ATTACHMENT_RESPONSE_BLOCK:" in system_text
    assert "Prefer answering directly from the image content" in system_text


def test_build_prompt_includes_workspace_and_project_instructions(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    context = AgentContext(
        personalization={
            "user_profile_slice": {
                "coding_style": {
                    "extra_notes": "Prefer minimal diffs and preserve public APIs.",
                }
            },
            "project_profile_slice": {
                "project_conventions": {
                    "description": "Keep checkout flows PCI-safe and avoid client-side secrets.",
                },
                "verification_flow": {
                    "local_test_command": "pnpm test -- checkout",
                },
            },
        }
    )

    messages = agent._build_prompt("Update the billing form", context)

    system_text = str(messages[0]["content"])
    assert "PERSONALIZATION_CONTEXT_BLOCK:" in system_text
    assert "Workspace instructions:" in system_text
    assert "Prefer minimal diffs and preserve public APIs." in system_text
    assert "Project instructions:" in system_text
    assert "Keep checkout flows PCI-safe and avoid client-side secrets." in system_text
    assert "Preferred local verification command: pnpm test -- checkout" in system_text


def test_call_via_proxy_retries_text_only_when_multimodal_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    attempts: list[dict] = []

    def fake_post(payload: dict) -> dict:
        attempts.append(deepcopy(payload))
        payload_json = json.dumps(payload)
        if '"type": "image"' in payload_json:
            raise RuntimeError("unsupported image input for this model")
        return {"content": [{"type": "text", "text": "fallback ok"}]}

    monkeypatch.setattr(agent, "_post_messages", fake_post)

    response = agent._call_via_proxy(
        messages=[
            {"role": "system", "content": "system"},
            {"role": "user", "content": "what is in the image?"},
        ],
        model="text-only-model",
        tools=[],
        context=AgentContext(image_bytes=[b"fake-image"], has_images=True),
    )

    assert response.text == "fallback ok"
    assert len(attempts) == 2
    assert '"type": "image"' in json.dumps(attempts[0]["messages"])
    assert "Multimodal context unavailable for this model" in json.dumps(
        attempts[1]["messages"]
    )


def test_visual_analysis_turn_suppresses_tool_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    agent.config.tool_mode = "function_calling"
    executed: list[dict] = []

    agent.tool_manager.register(
        ToolDefinition(
            name="create_item",
            description="Create an item",
            parameters={},
            handler=lambda args: executed.append(dict(args)) or {"item_id": "item-1"},
        )
    )

    def fake_llm(**kwargs):
        return LLMResponse(
            text="It looks like a visual puzzle with three marked regions.",
            tool_calls=[ToolCall(name="create_item", arguments={"title": "wrong"})],
            raw={},
            model=str(kwargs.get("model", "")),
        )

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fake_llm)

    output = agent.respond(
        "can you solve this",
        AgentContext(image_bytes=[b"fake-image"], has_images=True),
    )

    assert output.response == "It looks like a visual puzzle with three marked regions."
    assert executed == []
    assert output.steps[0]["tool_calls"] == []


@pytest.mark.parametrize(
    ("query", "expected_tool", "tool_result", "expected_response"),
    [
        (
            "How many visions do we have?",
            "list_visions",
            {"count": 3, "visions": [{"vision_id": "vision-1"}]},
            "There are 3 visions.",
        ),
        (
            "How many files are in the workspace?",
            "list_files",
            {"count": 2, "files": [{"file_id": "file-1"}]},
            "There are 2 files.",
        ),
        (
            "How many tools are available?",
            "list_tools",
            {"count": 4, "tools": [{"name": "alpha"}]},
            "There are 4 tools.",
        ),
        (
            "How many agents are registered?",
            "list_agents",
            {
                "active_agent_id": "agent.alpha",
                "agents": [{"agent_id": "agent.alpha"}, {"agent_id": "agent.beta"}],
            },
            "There are 2 agents.",
        ),
        (
            "How many saved views exist?",
            "list_saved_views",
            {"count": 1, "views": [{"view_id": "view-1"}]},
            "There is 1 saved view.",
        ),
    ],
)
def test_inventory_queries_bypass_llm_and_force_list_tools(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    query: str,
    expected_tool: str,
    tool_result: dict,
    expected_response: str,
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    executed: list[tuple[str, dict]] = []

    def fail_llm(*_args, **_kwargs):
        raise AssertionError(
            "LLM should not be called for deterministic inventory queries"
        )

    def fake_execute(name: str, arguments: dict):
        executed.append((name, dict(arguments)))
        return deepcopy(tool_result)

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fail_llm)
    monkeypatch.setattr(agent.tool_manager, "execute", fake_execute)

    output = agent.respond(query, AgentContext())

    assert executed[0][0] == expected_tool
    assert output.response == expected_response
    assert output.model_used == "deterministic"
    assert output.steps[0]["tool_calls"][0]["name"] == expected_tool


def test_inventory_list_queries_return_observation_summary_without_llm(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    executed: list[tuple[str, dict]] = []

    def fail_llm(*_args, **_kwargs):
        raise AssertionError(
            "LLM should not be called for deterministic inventory queries"
        )

    def fake_execute(name: str, arguments: dict):
        executed.append((name, dict(arguments)))
        return {
            "count": 2,
            "tools": [
                {"name": "alpha_tool", "description": "Alpha"},
                {"name": "beta_tool", "description": "Beta"},
            ],
        }

    monkeypatch.setattr(agent, "_call_llm_with_fallback", fail_llm)
    monkeypatch.setattr(agent.tool_manager, "execute", fake_execute)

    output = agent.respond("List all tools in this workspace", AgentContext())

    assert executed == [("list_tools", {"include_disabled": True, "limit": 100})]
    assert "Found 2 tools:" in output.response
    assert "alpha_tool" in output.response
    assert output.steps[0]["tool_calls"][0]["name"] == "list_tools"


def test_parse_text_tool_calls_from_marker_and_fenced_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    text = """
Reasoning here.
TOOL_CALLS: [{"name":"set_parameter","arguments":{"name":"seat_width","value":55}}]
```json
{"name":"run_test","arguments":{"test_id":"stress-seat"}}
```
"""
    calls = agent._parse_text_tool_calls(text)

    assert [call.name for call in calls] == ["set_parameter", "run_test"]
    assert calls[0].arguments["name"] == "seat_width"
    assert calls[1].arguments["test_id"] == "stress-seat"


def test_extract_tool_calls_prefers_structured_tool_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    structured = [ToolCall(name="run_test", arguments={"test_id": "load-1"})]
    response = LLMResponse(text="ignored", tool_calls=structured)

    calls = agent._extract_tool_calls(response)

    assert calls == structured


def test_sanitize_openai_tool_schema_recursively_fills_array_items(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    sanitized = agent._sanitize_openai_tool_schema(
        {
            "type": "object",
            "properties": {
                "attachments": {
                    "type": "array",
                },
                "options": {
                    "type": "object",
                    "properties": {
                        "tags": {
                            "type": "array",
                        }
                    },
                },
            },
        }
    )

    assert sanitized["properties"]["attachments"]["items"] == {"type": "string"}
    assert sanitized["properties"]["options"]["properties"]["tags"]["items"] == {
        "type": "string"
    }


def test_execute_tools_records_errors_as_failed_observations(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    def fail_tool(_args):
        raise RuntimeError("tool exploded")

    agent.tool_manager.register(
        ToolDefinition(
            name="explode",
            description="always fails",
            parameters={},
            handler=fail_tool,
        )
    )
    observations = agent._execute_tools([ToolCall(name="explode", arguments={})])

    assert len(observations) == 1
    assert observations[0].tool_name == "explode"
    assert observations[0].success is False
    assert "tool exploded" in observations[0].error


def test_proactive_decision_block_present_in_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)
    context = AgentContext()
    messages = agent._build_prompt("create a simulation of 2 atoms colliding", context)
    system_text = str(messages[0]["content"])

    assert "PROACTIVE_DECISION_BLOCK:" in system_text
    assert "search_store" in system_text
    assert "register_tool" in system_text
    assert "create_vision" in system_text
    assert "Act:" in system_text
    assert "Ask: ONLY if" in system_text


def test_create_simulate_not_flagged_as_vague(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    # Clear, specific build requests must NOT be vague
    assert agent._looks_vague("create a simulation of 2 atoms colliding") is False
    assert agent._looks_vague("simulate fluid dynamics in a 3D box") is False
    assert agent._looks_vague("generate an image of a sunset over the ocean") is False
    assert agent._looks_vague("build a particle physics visualizer") is False

    # Bare one/two-word requests ARE vague
    assert agent._looks_vague("create") is True
    assert agent._looks_vague("help") is True


def test_build_clarifiers_suppressed_for_specific_build_requests(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    agent = _build_agent(monkeypatch, tmp_path)

    # Specific build requests should produce zero clarifiers
    clarifiers = agent._build_clarifiers("create a simulation of 2 atoms colliding")
    assert len(clarifiers) == 0

    clarifiers = agent._build_clarifiers("build a particle visualizer in python")
    assert len(clarifiers) == 0
