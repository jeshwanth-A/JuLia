"""CLIProxy thinking / reasoning_effort catalog + provider defaults.

Probes (2026-08-08) showed Claude and Gemini need reasoning_effort on
chat/completions or thinking text does not surface through the proxy.
"""

from __future__ import annotations

from agents.providers.cliproxy_catalog import (
    default_reasoning_effort,
    model_supports_reasoning,
    opencode_model_entry,
)
from agents.providers.cliproxy_provider import CliproxyProvider


def test_media_and_non_reasoning_skip_effort() -> None:
    assert model_supports_reasoning("grok-imagine-image") is False
    assert model_supports_reasoning("gpt-image-2") is False
    assert model_supports_reasoning("grok-4.20-0309-non-reasoning") is False
    assert default_reasoning_effort("grok-imagine-image") is None
    assert default_reasoning_effort("grok-4.20-0309-non-reasoning") is None


def test_claude_defaults_high_and_has_variants() -> None:
    assert model_supports_reasoning("claude-opus-4-6-thinking") is True
    assert default_reasoning_effort("claude-opus-4-6-thinking") == "high"
    assert default_reasoning_effort("claude-sonnet-4-6", configured="medium") == "medium"
    entry = opencode_model_entry("claude-opus-4-6-thinking")
    assert entry.get("reasoning") is True
    assert set(entry.get("variants") or {}) == {"low", "medium", "high", "xhigh"}
    assert entry["variants"]["high"] == {"reasoningEffort": "high"}


def test_gemini_baked_suffix_and_config_override() -> None:
    assert default_reasoning_effort("gemini-3.6-flash-high") == "high"
    assert default_reasoning_effort("gemini-3.7-flash-high") == "high"
    assert default_reasoning_effort("gemini-3.5-flash-low") == "low"
    # 3.5 extra-low has no "minimal" on the Antigravity catalog.
    assert default_reasoning_effort("gemini-3.5-flash-extra-low") == "low"
    # Explicit config wins over baked suffix.
    assert default_reasoning_effort("gemini-3.6-flash-high", configured="low") == "low"
    entry = opencode_model_entry("gemini-3.6-flash-high")
    assert "minimal" in (entry.get("variants") or {})
    assert "high" in (entry.get("variants") or {})
    flash37 = opencode_model_entry("gemini-3.7-flash-high")
    assert flash37.get("default_variant") == "high"
    assert "minimal" in (flash37.get("variants") or {})


def test_gpt_default_medium() -> None:
    assert default_reasoning_effort("gpt-5.5") == "medium"
    assert default_reasoning_effort("gpt-5.5", configured="xhigh") == "xhigh"
    entry = opencode_model_entry("gpt-5.5")
    assert set(entry.get("variants") or {}) == {"low", "medium", "high", "xhigh"}


def test_grok_default_high() -> None:
    assert default_reasoning_effort("grok-4.5") == "high"
    assert default_reasoning_effort("grok-4.6") == "high"
    assert default_reasoning_effort("grok-4.5", configured="low") == "low"


def test_provider_sends_effort_for_claude_not_only_grok() -> None:
    settings = {"plugin.providers.cliproxyapi.reasoning_effort": "high"}

    def getter(key: str, default=None):
        return settings.get(key, default)

    provider = CliproxyProvider(settings_getter=getter)
    assert provider._reasoning_effort_for_model("claude-opus-4-6-thinking") == "high"
    assert provider._reasoning_effort_for_model("gemini-3.6-flash-high") == "high"
    assert provider._reasoning_effort_for_model("gpt-5.5") == "high"  # configured high wins
    assert provider._reasoning_effort_for_model("grok-imagine-image") is None
    assert provider._reasoning_effort_for_model("grok-4.20-0309-non-reasoning") is None
