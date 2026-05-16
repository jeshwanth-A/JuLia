from __future__ import annotations

import pytest
import requests

from agents.providers.base import LLMResponse, ProviderCredentials
from agents.providers.engine_provider import EngineProvider
from agents.providers import openai_provider
from agents.providers.openai_provider import OPENAI_MODELS, OpenAIProvider
from agents.providers import nvidia_provider
from agents.providers.nvidia_provider import GenericOpenAIProvider, NvidiaProvider
from agents.providers.provider_registry import ProviderRegistry
from agents.providers.tool_capabilities import (
    NATIVE_TOOLS,
    TEXT_ONLY,
    TEXT_TOOL_PROTOCOL,
    UNKNOWN,
)


def _settings_with_catalog(catalog: dict):
    def getter(key: str, default=None):
        if key == "plugin.providers.engine.catalog":
            return catalog
        return default

    return getter


def test_provider_registry_fallback_honors_explicit_provider_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    attempts: list[str] = []

    def fake_call_single(*, messages, model, tools, timeout_seconds, session_id):
        del messages, tools, timeout_seconds, session_id
        attempts.append(model)
        raise RuntimeError("NVIDIA API key is required.")

    monkeypatch.setattr(registry, "call_single", fake_call_single)

    with pytest.raises(RuntimeError, match="NVIDIA API key"):
        registry.call_with_fallback(
            messages=[{"role": "user", "content": "hello"}],
            model="gpt-5",
            tools=[],
            session_overrides={
                "selected_model_token": "nvidia/minimaxai/minimax-m2"
            },
        )

    assert attempts == ["nvidia/minimaxai/minimax-m2"]


def test_provider_registry_fallback_honors_explicit_openai_provider_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    attempts: list[str] = []

    def fake_call_single(*, messages, model, tools, timeout_seconds, session_id):
        del messages, tools, timeout_seconds, session_id
        attempts.append(model)
        raise RuntimeError("OpenAI API key is required.")

    monkeypatch.setattr(registry, "call_single", fake_call_single)

    with pytest.raises(RuntimeError, match="OpenAI API key"):
        registry.call_with_fallback(
            messages=[{"role": "user", "content": "hello"}],
            model="gpt-5",
            tools=[],
            session_overrides={"selected_model_token": "openai/gpt-5"},
        )

    assert attempts == ["openai/gpt-5"]


def test_provider_registry_call_single_does_not_fall_through_for_scoped_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    providers: list[str] = []

    class FakeNvidiaProvider:
        def call(self, **_kwargs):
            raise RuntimeError("NVIDIA API key is required.")

    def fake_get_provider(provider_id: str):
        providers.append(provider_id)
        if provider_id != "nvidia_nim":
            raise AssertionError("unexpected provider fallback")
        return FakeNvidiaProvider()

    monkeypatch.setattr(registry, "get_provider", fake_get_provider)

    with pytest.raises(RuntimeError, match="NVIDIA API key"):
        registry.call_single(
            messages=[{"role": "user", "content": "hello"}],
            model="nvidia/minimaxai/minimax-m2",
            tools=[],
        )

    assert providers == ["nvidia_nim"]


def test_provider_registry_call_single_does_not_fall_through_for_scoped_openai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    providers: list[str] = []

    class FakeOpenAIProvider:
        def call(self, **_kwargs):
            raise RuntimeError("OpenAI API key is required.")

    def fake_get_provider(provider_id: str):
        providers.append(provider_id)
        if provider_id != "openai":
            raise AssertionError("unexpected provider fallback")
        return FakeOpenAIProvider()

    monkeypatch.setattr(registry, "get_provider", fake_get_provider)

    with pytest.raises(RuntimeError, match="OpenAI API key"):
        registry.call_single(
            messages=[{"role": "user", "content": "hello"}],
            model="openai/gpt-5",
            tools=[],
        )

    assert providers == ["openai"]


def test_provider_registry_preserves_future_scoped_openai_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    calls: list[str] = []

    class FakeOpenAIProvider:
        def resolve_credentials(self):
            return ProviderCredentials(api_key="sk-test", is_connected=True)

        def call(self, **kwargs):
            calls.append(str(kwargs.get("model", "")))
            return LLMResponse(
                text="future-ok",
                tool_calls=[],
                raw={},
                model=str(kwargs.get("model", "")),
            )

    def fake_get_provider(provider_id: str):
        if provider_id != "openai":
            raise AssertionError("unexpected provider fallback")
        return FakeOpenAIProvider()

    monkeypatch.setattr(registry, "get_provider", fake_get_provider)

    response = registry.call_single(
        messages=[{"role": "user", "content": "hello"}],
        model="openai/gpt-future-launch",
        tools=[],
        session_id="session.future",
    )

    assert response.text == "future-ok"
    assert calls == ["gpt-future-launch"]


def test_provider_registry_routes_scoped_generic_provider_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    calls: list[dict[str, str]] = []

    class FakeGenericProvider:
        def call(self, **kwargs):
            calls.append(
                {
                    "model": str(kwargs.get("model", "")),
                    "session_id": str(kwargs.get("session_id", "")),
                }
            )
            return LLMResponse(
                text="generic-ok",
                tool_calls=[],
                raw={},
                model=str(kwargs.get("model", "")),
            )

    def fake_get_provider(provider_id: str):
        if provider_id != "groq":
            raise AssertionError("unexpected provider fallback")
        return FakeGenericProvider()

    monkeypatch.setattr(registry, "get_provider", fake_get_provider)

    response = registry.call_single(
        messages=[{"role": "user", "content": "hello"}],
        model="groq/llama-3.3-70b-versatile",
        tools=[],
        session_id="session.generic",
    )

    assert response.text == "generic-ok"
    assert calls == [
        {"model": "llama-3.3-70b-versatile", "session_id": "session.generic"}
    ]


def test_provider_registry_routes_unknown_scoped_provider_through_engine_bridge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    calls: list[dict[str, str]] = []

    class FakeEngineProvider:
        def call(self, **kwargs):
            calls.append(
                {
                    "model": str(kwargs.get("model", "")),
                    "session_id": str(kwargs.get("session_id", "")),
                }
            )
            return LLMResponse(
                text="engine-ok",
                tool_calls=[],
                raw={},
                model=f"anthropic/{kwargs.get('model', '')}",
            )

    def fake_get_provider(provider_id: str):
        if provider_id != "anthropic":
            raise AssertionError("unexpected provider fallback")
        return FakeEngineProvider()

    monkeypatch.setattr(registry, "get_provider", fake_get_provider)

    response = registry.call_single(
        messages=[{"role": "user", "content": "hello"}],
        model="anthropic/claude-sonnet-4-5",
        tools=[],
        session_id="session.engine",
    )

    assert response.text == "engine-ok"
    assert calls == [{"model": "claude-sonnet-4-5", "session_id": "session.engine"}]


def test_provider_registry_auto_discovers_only_callable_generic_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    monkeypatch.setenv("GROQ_API_KEY", "groq-key")
    monkeypatch.setenv("GOOGLE_API_KEY", "google-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-key")

    sequence = registry.provider_sequence_for_model("gpt-5")

    assert "groq" in sequence
    assert "google" not in sequence
    assert "anthropic" not in sequence


def test_provider_registry_keeps_generic_fallback_for_unscoped_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)
    attempts: list[str] = []

    def fake_call_single(*, messages, model, tools, timeout_seconds, session_id):
        del messages, tools, timeout_seconds, session_id
        attempts.append(model)
        if model == "gpt-5":
            raise RuntimeError("connection error")
        return LLMResponse(text="ok", tool_calls=[], raw={}, model=model)

    monkeypatch.setattr(registry, "call_single", fake_call_single)

    response = registry.call_with_fallback(
        messages=[{"role": "user", "content": "hello"}],
        model="gpt-5",
        tools=[],
    )

    assert response.text == "ok"
    assert attempts == ["gpt-5", "gpt-5-mini"]


def test_provider_registry_preserves_current_openai_catalog_models() -> None:
    registry = ProviderRegistry(settings_getter=lambda _key, default=None: default)

    assert "gpt-5.5" in OPENAI_MODELS
    assert "gpt-5.3-codex-spark" in OPENAI_MODELS
    assert registry.model_for_provider("openai", "gpt-5.5") == "gpt-5.5"
    assert (
        registry.model_for_provider("openai", "gpt-5.3-codex-spark")
        == "gpt-5.3-codex-spark"
    )


def test_provider_registry_tool_capability_preserves_future_scoped_openai_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "openai",
                        "models": {
                            "gpt-future-launch": {
                                "capabilities": {"toolcall": True}
                            }
                        },
                    }
                ]
            }
        )
    )

    capability = registry.resolve_model_tool_capability(
        "openai/gpt-future-launch"
    )

    assert capability.model == "gpt-future-launch"
    assert capability.tool_protocol == NATIVE_TOOLS
    assert capability.receives_native_schemas is True


def test_provider_tool_capability_matrix_openai_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "openai",
                        "models": {
                            "gpt-5": {"capabilities": {"toolcall": True}},
                            "gpt-5.5": {"capabilities": {"toolcall": True}},
                        },
                    }
                ]
            }
        )
    )

    capability = registry.resolve_model_tool_capability("openai/gpt-5")

    assert capability.tool_protocol == NATIVE_TOOLS
    assert capability.receives_native_schemas is True
    assert capability.can_execute_tools is True
    assert capability.available is True

    gpt55_capability = registry.resolve_model_tool_capability("openai/gpt-5.5")

    assert gpt55_capability.tool_protocol == NATIVE_TOOLS
    assert gpt55_capability.receives_native_schemas is True


def test_provider_tool_capability_matrix_openai_oauth_uses_engine_truth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "openai",
                        "models": {
                            "gpt-5.3-codex": {
                                "capabilities": {"toolcall": True}
                            }
                        },
                    }
                ]
            }
        )
    )

    class FakeOpenAIOAuthProvider:
        def resolve_credentials(self):
            return ProviderCredentials(
                auth_type="oauth",
                access_token="chatgpt-token",
                is_connected=True,
            )

    monkeypatch.setattr(registry, "get_provider", lambda _provider_id: FakeOpenAIOAuthProvider())

    capability = registry.resolve_model_tool_capability("openai/gpt-5.3-codex")

    assert capability.tool_protocol == TEXT_TOOL_PROTOCOL
    assert capability.receives_native_schemas is False
    assert capability.can_execute_tools is True
    assert capability.available is True


def test_provider_registry_passes_tools_to_openai_oauth_text_protocol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    registry = ProviderRegistry(settings_getter=_settings_with_catalog({"all": []}))
    captured: dict[str, object] = {}

    class FakeOpenAIOAuthProvider:
        def resolve_credentials(self):
            return ProviderCredentials(
                auth_type="oauth",
                access_token="chatgpt-token",
                is_connected=True,
            )

        def call(self, **kwargs):
            captured["tools"] = kwargs.get("tools")
            return LLMResponse(
                text='TOOL_CALLS: [{"name":"write_file","arguments":{"path":"a.txt","content":""}}]',
                tool_calls=[],
                raw={},
                model=str(kwargs.get("model", "")),
            )

    monkeypatch.setattr(registry, "get_provider", lambda _provider_id: FakeOpenAIOAuthProvider())

    registry.call_single(
        messages=[{"role": "user", "content": "create a.txt"}],
        model="openai/gpt-5.3-codex",
        tools=[{"name": "write_file", "input_schema": {"type": "object"}}],
    )

    assert captured["tools"] == [
        {"name": "write_file", "input_schema": {"type": "object"}}
    ]


def test_openai_text_tool_parser_uses_latest_call_after_tool_results() -> None:
    calls = openai_provider.parse_text_tool_calls(
        """
TOOL_CALLS:
[{"name":"list_tools_v2","arguments":{"page_size":100}}]
TOOL_RESULTS:
[{"name":"list_tools_v2","ok":true,"result":{"items":[]}}]
TOOL_CALLS:
[{"name":"register_tool","arguments":{"name":"word_to_binary"}}]
"""
    )

    assert [call.name for call in calls] == ["register_tool"]
    assert calls[0].arguments == {"name": "word_to_binary"}


def test_openai_oauth_provider_retries_codex_fallback_when_chatgpt_account_rejects_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = OpenAIProvider(settings_getter=lambda _key, default=None: default)
    calls: list[str] = []

    class _ErrorResponse:
        status_code = 400
        text = (
            "The 'gpt-5' model is not supported when using Codex with a "
            "ChatGPT account."
        )

    class _SuccessResponse:
        status_code = 200
        text = ""

        def iter_lines(self, decode_unicode=False):
            lines = [
                'data: {"type":"response.output_text.delta","delta":"fallback-ok"}',
            ]
            if decode_unicode:
                return iter(lines)
            return iter([line.encode("utf-8") for line in lines])

    def fake_post(_url, headers=None, json=None, timeout=None, **_kwargs):
        del headers, timeout
        payload = json or {}
        model = str(payload.get("model", ""))
        calls.append(model)
        if model == "gpt-5":
            return _ErrorResponse()
        return _SuccessResponse()

    monkeypatch.setattr(
        provider,
        "resolve_credentials",
        lambda: ProviderCredentials(
            auth_type="oauth",
            access_token="oauth-access-token",
            refresh_token="oauth-refresh-token",
            expires=9999999999999,
            account_id="acct_123",
            is_connected=True,
        ),
    )
    monkeypatch.setattr(openai_provider.requests, "post", fake_post)

    response = provider.call(
        messages=[{"role": "user", "content": "hello"}],
        model="gpt-5",
        tools=[],
        session_id="session.oauth",
    )

    assert calls == ["gpt-5", "gpt-5.3-codex"]
    assert response.text == "fallback-ok"
    assert response.model == "gpt-5.3-codex"


def test_openai_oauth_provider_does_not_retry_codex_fallback_for_generic_400(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = OpenAIProvider(settings_getter=lambda _key, default=None: default)
    calls: list[str] = []

    class _ErrorResponse:
        status_code = 400
        text = "Bad Request"

    def fake_post(_url, headers=None, json=None, timeout=None, **_kwargs):
        del headers, timeout
        payload = json or {}
        model = str(payload.get("model", ""))
        calls.append(model)
        return _ErrorResponse()

    monkeypatch.setattr(
        provider,
        "resolve_credentials",
        lambda: ProviderCredentials(
            auth_type="oauth",
            access_token="oauth-access-token",
            refresh_token="oauth-refresh-token",
            expires=9999999999999,
            account_id="acct_123",
            is_connected=True,
        ),
    )
    monkeypatch.setattr(openai_provider.requests, "post", fake_post)

    with pytest.raises(RuntimeError, match="Bad Request"):
        provider.call(
            messages=[{"role": "user", "content": "hello"}],
            model="gpt-5",
            tools=[],
            session_id="session.oauth",
        )

    assert calls == ["gpt-5"]


def test_provider_tool_capability_matrix_respects_engine_toolcall_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "openai",
                        "models": {
                            "gpt-image-1": {"tool_call": False}
                        },
                    }
                ]
            }
        )
    )

    capability = registry.resolve_model_tool_capability("openai/gpt-image-1")

    assert capability.tool_protocol == TEXT_ONLY
    assert capability.can_execute_tools is False
    assert capability.verified is True


def test_provider_tool_capability_matrix_marks_nvidia_as_text_tools() -> None:
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "nvidia",
                        "models": {
                            "google/gemma-4-31b-it": {
                                "capabilities": {"toolcall": True}
                            }
                        },
                    }
                ]
            }
        ),
        legacy_nvidia_api_key="nvapi-test",
    )

    capability = registry.resolve_model_tool_capability(
        "nvidia/google/gemma-4-31b-it"
    )

    assert capability.tool_protocol == TEXT_TOOL_PROTOCOL
    assert capability.receives_native_schemas is False
    assert capability.can_execute_tools is True
    assert capability.available is True


def test_provider_tool_capability_matrix_marks_engine_bridge_without_metadata_as_chat_only() -> None:
    registry = ProviderRegistry(settings_getter=_settings_with_catalog({"all": []}))

    capability = registry.resolve_model_tool_capability(
        "anthropic/claude-sonnet-4-5"
    )

    assert capability.tool_protocol == UNKNOWN
    assert capability.receives_native_schemas is False
    assert capability.can_execute_tools is False
    assert capability.verified is False


def test_provider_tool_capability_matrix_marks_engine_toolcall_model_as_text_tools() -> None:
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "google",
                        "models": {
                            "gemini-2.5-pro": {
                                "capabilities": {"toolcall": True}
                            }
                        },
                    },
                    {
                        "id": "anthropic",
                        "models": {
                            "claude-haiku": {
                                "capabilities": {"toolcall": False}
                            }
                        },
                    },
                ]
            }
        )
    )

    google_capability = registry.resolve_model_tool_capability("google/gemini-2.5-pro")
    anthropic_capability = registry.resolve_model_tool_capability("anthropic/claude-haiku")

    assert google_capability.tool_protocol == TEXT_TOOL_PROTOCOL
    assert google_capability.can_execute_tools is True
    assert google_capability.receives_native_schemas is False
    assert anthropic_capability.tool_protocol == TEXT_ONLY
    assert anthropic_capability.can_execute_tools is False


def test_provider_tool_capability_matrix_marks_generic_openai_metadata_as_native() -> None:
    registry = ProviderRegistry(
        settings_getter=_settings_with_catalog(
            {
                "all": [
                    {
                        "id": "groq",
                        "models": {
                            "llama-3.3-70b-versatile": {
                                "tool_call": True,
                                "api": {"npm": "@ai-sdk/openai-compatible"},
                            }
                        },
                    }
                ]
            }
        )
    )
    registry._settings_getter = lambda key, default=None: {
        "plugin.providers.engine.catalog": {
            "all": [
                {
                    "id": "groq",
                    "models": {
                        "llama-3.3-70b-versatile": {
                            "tool_call": True,
                            "api": {"npm": "@ai-sdk/openai-compatible"},
                        }
                    },
                }
            ]
        },
        "plugin.providers.groq.api_key": "groq-key",
    }.get(key, default)

    capability = registry.resolve_model_tool_capability("groq/llama-3.3-70b-versatile")

    assert capability.tool_protocol == NATIVE_TOOLS
    assert capability.receives_native_schemas is True
    assert capability.can_execute_tools is True


def test_generic_openai_provider_uses_provider_base_url_setting() -> None:
    values = {
        "plugin.providers.groq.api_key": "groq-key",
        "plugin.providers.groq.base_url": "https://example.invalid/openai/v1",
    }
    provider = GenericOpenAIProvider(
        provider_id="groq",
        display_name="Groq",
        base_url=GenericOpenAIProvider.KNOWN_BASE_URLS["groq"],
        settings_getter=lambda key, default=None: values.get(key, default),
    )

    creds = provider.resolve_credentials()

    assert creds.api_key == "groq-key"
    assert creds.base_url == "https://example.invalid/openai/v1"


def test_engine_provider_posts_to_provider_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class Response:
        status_code = 200
        content = b"{}"
        text = ""

        def json(self) -> dict:
            return {
                "text": "pong",
                "providerID": "anthropic",
                "modelID": "claude-sonnet-4-5",
            }

    def fake_post(url, json=None, timeout=None, **kwargs):
        captured["url"] = url
        captured["json"] = json or {}
        captured["timeout"] = timeout
        captured["kwargs"] = kwargs
        return Response()

    monkeypatch.setattr("agents.providers.engine_provider.requests.post", fake_post)
    provider = EngineProvider(
        provider_id="anthropic",
        display_name="Anthropic",
        settings_getter=lambda _key, default=None: default,
        base_url="http://engine.test",
    )

    response = provider.call(
        messages=[{"role": "user", "content": "hello"}],
        model="claude-sonnet-4-5",
        tools=[{"name": "read_file"}],
        timeout_seconds=60,
        session_id="session.engine",
    )

    assert response.text == "pong"
    assert response.model == "anthropic/claude-sonnet-4-5"
    assert captured["url"] == "http://engine.test/provider/chat"
    assert captured["timeout"] == (10, 70)
    assert captured["json"] == {
        "providerID": "anthropic",
        "modelID": "claude-sonnet-4-5",
        "messages": [{"role": "user", "content": "hello"}],
        "timeoutSeconds": 60,
        "sessionID": "session.engine",
    }


def test_nvidia_provider_replaces_deprecated_minimax_model_and_uses_non_streaming(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class Response:
        status_code = 200
        text = ""

        def json(self) -> dict:
            return {
                "choices": [
                    {
                        "message": {
                            "content": "pong",
                            "tool_calls": [],
                        }
                    }
                ]
            }

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        captured["url"] = url
        captured["headers"] = headers or {}
        captured["json"] = json or {}
        captured["timeout"] = timeout
        captured["kwargs"] = kwargs
        return Response()

    monkeypatch.setattr(nvidia_provider.requests, "post", fake_post)
    provider = NvidiaProvider(
        settings_getter=lambda _key, default=None: default,
        legacy_api_key="nvapi-test",
    )

    response = provider.call(
        messages=[
            {"role": "system", "content": "large Forge system prompt"},
            {"role": "user", "content": "hello"},
        ],
        model="minimaxai/minimax-m2",
        tools=[
            {
                "name": "read_file",
                "description": "Read a file.",
                "input_schema": {"type": "object", "properties": {}},
            }
        ],
        timeout_seconds=60,
    )

    assert response.text == "pong"
    assert response.model == "minimaxai/minimax-m2.7"
    assert captured["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert captured["timeout"] == (10, 180)
    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["model"] == "minimaxai/minimax-m2.7"
    assert payload["max_tokens"] == 1024
    assert payload["stream"] is False
    assert "tools" not in payload
    assert payload["messages"] == [{"role": "user", "content": "hello"}]


def test_nvidia_provider_timeout_message_hides_raw_requests_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_post(*_args, **_kwargs):
        raise requests.Timeout(
            "HTTPSConnectionPool(host='integrate.api.nvidia.com', port=443): Read timed out."
        )

    monkeypatch.setattr(nvidia_provider.requests, "post", fake_post)
    provider = NvidiaProvider(
        settings_getter=lambda _key, default=None: default,
        legacy_api_key="nvapi-test",
    )

    with pytest.raises(RuntimeError) as exc_info:
        provider.call(
            messages=[{"role": "user", "content": "hello"}],
            model="deepseek-ai/deepseek-v3.2",
            tools=[],
            timeout_seconds=60,
        )

    message = str(exc_info.value)
    assert "NVIDIA timed out waiting for model deepseek-ai/deepseek-v3.2" in message
    assert "HTTPSConnectionPool" not in message
