"""Grok Build SuperGrok subscription provider tests."""

from __future__ import annotations

import json
from pathlib import Path

import agents.providers.grok_build_provider as gbp
from agents.providers.grok_build_provider import (
    GROK_BUILD_DEFAULT_MODEL,
    GROK_BUILD_PROVIDER_ID,
    GrokBuildProvider,
    build_opencode_grok_build_provider_block,
    grok_build_request_headers,
    read_grok_session_token,
)
from agents.providers.provider_registry import ProviderRegistry


def test_read_grok_session_token(tmp_path: Path, monkeypatch) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps(
            {
                "https://auth.x.ai::example": {
                    "key": "session-token-abc",
                    "auth_mode": "oidc",
                    "refresh_token": "refresh-xyz",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(auth))
    assert read_grok_session_token() == "session-token-abc"


def test_request_headers_include_cli_session_markers() -> None:
    headers = grok_build_request_headers(
        token="tok",
        model="grok-4.5",
        client_version="0.2.101",
    )
    assert headers["Authorization"] == "Bearer tok"
    assert headers["X-XAI-Token-Auth"] == "xai-grok-cli"
    assert headers["x-grok-client-version"] == "0.2.101"
    assert headers["x-grok-client-surface"] == "grok-build"
    assert headers["x-grok-model-override"] == "grok-4.5"


def test_provider_call_uses_subscription_proxy(monkeypatch, tmp_path: Path) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps({"https://auth.x.ai::x": {"key": "session-token"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(auth))
    monkeypatch.setenv("GROK_BUILD_CLIENT_VERSION", "0.2.101")

    captured: dict = {}

    class _FakeResponse:
        status_code = 200
        text = "{}"

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "pong",
                            "tool_calls": [],
                        }
                    }
                ]
            }

    def fake_post(url, headers=None, json=None, timeout=None):  # noqa: A002
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return _FakeResponse()

    monkeypatch.setattr(gbp.requests, "post", fake_post)

    provider = GrokBuildProvider(settings_getter=lambda _k, d=None: d)
    response = provider.call(
        messages=[{"role": "user", "content": "say pong"}],
        model="grok-4.5",
        tools=[],
        timeout_seconds=30,
    )
    assert response.text == "pong"
    assert response.model == "grok-4.5"
    assert captured["url"].endswith("/chat/completions")
    assert "cli-chat-proxy.grok.com" in captured["url"]
    assert captured["headers"]["X-XAI-Token-Auth"] == "xai-grok-cli"
    assert captured["headers"]["x-grok-client-version"] == "0.2.101"
    assert captured["json"]["model"] == "grok-4.5"
    assert captured["json"]["reasoning_effort"] == "high"
    assert captured["json"]["stream"] is False


def test_registry_prefers_grok_build_over_cliproxy_when_session_present(
    monkeypatch, tmp_path: Path
) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps({"https://auth.x.ai::x": {"key": "session-token"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(auth))
    monkeypatch.setattr(
        "agents.providers.provider_registry.is_dev_execution",
        lambda: False,
    )
    monkeypatch.setattr(
        "agents.providers.provider_registry.list_cliproxy_models",
        lambda prefer_live=True: [],
    )

    registry = ProviderRegistry(settings_getter=lambda _k, d=None: d)
    sequence = registry.provider_sequence_for_model("grok-4.5")
    assert sequence[0] == GROK_BUILD_PROVIDER_ID
    # Both routes stay available via short aliases cp / gb.
    assert registry.split_provider_scoped_model("cp/grok-4.5") == (
        "cliproxyapi",
        "grok-4.5",
    )
    assert registry.split_provider_scoped_model("gb/grok-4.5") == (
        GROK_BUILD_PROVIDER_ID,
        "grok-4.5",
    )
    assert registry.provider_sequence_for_model("cp/grok-4.5")[0] == "cliproxyapi"
    assert registry.provider_sequence_for_model("gb/grok-4.5")[0] == GROK_BUILD_PROVIDER_ID


def test_opencode_config_registers_both_cp_and_gb(tmp_path: Path, monkeypatch) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps({"https://auth.x.ai::x": {"key": "session-token"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(auth))
    monkeypatch.setenv("GROK_BUILD_CLIENT_VERSION", "0.2.101")
    from agents.providers.cliproxy_catalog import build_opencode_config

    cfg = build_opencode_config(models=["grok-4.5", "grok-3-mini-fast"])
    providers = cfg["provider"]
    assert "cp" in providers
    assert "gb" in providers
    assert "cliproxyapi" in providers
    assert "grok_build" in providers
    assert providers["cp"]["name"] == "CLIProxy (cp)"
    assert providers["gb"]["name"] == "Grok Build (gb)"
    assert cfg["model"].startswith("gb/")
    assert "openrouter" in providers
    assert providers["openrouter"]["whitelist"] == ["stealth/ox-alpha"]
    assert "apiKey" not in (providers["openrouter"].get("options") or {})
    assert providers["cp"]["options"]["baseURL"].startswith("http://127.0.0.1:8317")
    assert providers["gb"]["options"]["baseURL"].startswith(
        "https://cli-chat-proxy.grok.com"
    )


def test_opencode_block_uses_session_and_high_variants(tmp_path: Path, monkeypatch) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps({"https://auth.x.ai::x": {"key": "session-token"}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(auth))
    monkeypatch.setenv("GROK_BUILD_CLIENT_VERSION", "0.2.101")
    block = build_opencode_grok_build_provider_block(
        models=[GROK_BUILD_DEFAULT_MODEL],
        client_version="0.2.101",
    )
    assert block is not None
    assert block["options"]["apiKey"] == "{env:GROK_BUILD_SESSION_TOKEN}"  # the token itself is never written (fix sweep 2026-11-04)
    assert "session-token" not in json.dumps(block)
    assert block["options"]["baseURL"].startswith("https://cli-chat-proxy.grok.com")
    assert block["options"]["headers"]["X-XAI-Token-Auth"] == "xai-grok-cli"
    assert "high" in block["models"][GROK_BUILD_DEFAULT_MODEL]["variants"]
    assert "xhigh" in block["models"][GROK_BUILD_DEFAULT_MODEL]["variants"]
