"""Written opencode.json blocks refer to secrets as {env:NAME}; they never carry the value."""

from __future__ import annotations

import json

from agents.providers.cliproxy_catalog import (
    build_opencode_config,
    build_opencode_provider_block,
    write_opencode_config,
)
from agents.providers.grok_build_provider import build_opencode_grok_build_provider_block

GROK_VALUE = "grok-session-value-for-test"
CLIPROXY_VALUE = "sk-cliproxy-value-for-test"


def _auth(tmp_path, monkeypatch):
    auth = tmp_path / "auth.json"
    auth.write_text(json.dumps({"https://auth.x.ai::x": {"key": GROK_VALUE}}), encoding="utf-8")
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(auth))
    monkeypatch.setenv("GROK_BUILD_CLIENT_VERSION", "0.2.101")
    monkeypatch.setenv("CLIPROXYAPI_API_KEY", CLIPROXY_VALUE)


def test_grok_build_block_refers_to_the_session_by_env_name(tmp_path, monkeypatch):
    _auth(tmp_path, monkeypatch)
    block = build_opencode_grok_build_provider_block(models=["grok-4.6"], client_version="0.2.101")
    assert block is not None
    assert block["options"]["apiKey"] == "{env:GROK_BUILD_SESSION_TOKEN}"
    assert block["env"] == ["GROK_BUILD_SESSION_TOKEN"]
    assert GROK_VALUE not in json.dumps(block)


def test_grok_build_block_is_still_skipped_without_a_session(tmp_path, monkeypatch):
    monkeypatch.setenv("GROK_BUILD_AUTH_JSON", str(tmp_path / "missing.json"))
    assert build_opencode_grok_build_provider_block(models=["grok-4.6"]) is None


def test_cliproxy_block_refers_to_the_key_by_env_name(monkeypatch):
    monkeypatch.setenv("CLIPROXYAPI_API_KEY", CLIPROXY_VALUE)
    block = build_opencode_provider_block(["gemini-3-flash"])
    assert block["options"]["apiKey"] == "{env:CLIPROXYAPI_API_KEY}"
    assert block["env"] == ["CLIPROXYAPI_API_KEY"]
    assert CLIPROXY_VALUE not in json.dumps(block)


def test_written_config_holds_no_secret_value(tmp_path, monkeypatch):
    _auth(tmp_path, monkeypatch)
    out = tmp_path / "opencode.json"
    write_opencode_config(out, merge_existing=False)
    text = out.read_text(encoding="utf-8")
    assert GROK_VALUE not in text and CLIPROXY_VALUE not in text
    providers = json.loads(text)["provider"]
    assert providers["gb"]["options"]["apiKey"] == "{env:GROK_BUILD_SESSION_TOKEN}"
    assert providers["cp"]["options"]["apiKey"] == "{env:CLIPROXYAPI_API_KEY}"


def test_rewriting_over_an_old_literal_file_replaces_the_literals(tmp_path, monkeypatch):
    _auth(tmp_path, monkeypatch)
    out = tmp_path / "opencode.json"
    old = build_opencode_config(models=["gemini-3-flash"])
    for name in ("cp", "cliproxyapi"):
        old["provider"][name]["options"]["apiKey"] = "sk-old-literal"
    for name in ("gb", "grok_build"):
        old["provider"][name]["options"]["apiKey"] = "old-literal-token"
    out.write_text(json.dumps(old), encoding="utf-8")
    write_opencode_config(out, merge_existing=True)
    text = out.read_text(encoding="utf-8")
    assert "old-literal" not in text and "sk-old-literal" not in text
