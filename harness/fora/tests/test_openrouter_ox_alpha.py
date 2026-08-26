"""OpenRouter catalog: only stealth/ox-alpha, with reasoning variants."""

from __future__ import annotations

from agents.providers.cliproxy_catalog import build_opencode_config
from agents.providers.openrouter_catalog import (
    OPENROUTER_DEFAULT_EFFORT,
    OPENROUTER_EFFORTS,
    OPENROUTER_MODEL_ID,
    OPENROUTER_PROVIDER_ID,
    build_openrouter_provider_block,
    openrouter_model_entry,
)


def test_openrouter_block_is_ox_alpha_only_with_reasoning() -> None:
    block = build_openrouter_provider_block()
    assert block["npm"] == "@openrouter/ai-sdk-provider"
    assert block["whitelist"] == [OPENROUTER_MODEL_ID]
    assert "apiKey" not in (block.get("options") or {})
    assert list(block["models"]) == [OPENROUTER_MODEL_ID]
    entry = openrouter_model_entry()
    assert entry["reasoning"] is True
    assert entry["default_variant"] == OPENROUTER_DEFAULT_EFFORT
    assert entry["interleaved"] == {"field": "reasoning_details"}
    assert set(entry["variants"]) == set(OPENROUTER_EFFORTS)
    assert entry["variants"]["high"] == {
        "reasoning": {"enabled": True, "effort": "high"}
    }


def test_opencode_config_always_includes_openrouter_ox_alpha() -> None:
    cfg = build_opencode_config(models=["grok-4.5"], prefer_grok_build_subscription=False)
    providers = cfg["provider"]
    assert OPENROUTER_PROVIDER_ID in providers
    block = providers[OPENROUTER_PROVIDER_ID]
    assert block["whitelist"] == ["stealth/ox-alpha"]
    assert "stealth/ox-alpha" in block["models"]
    assert block["models"]["stealth/ox-alpha"]["variants"]["max"]["reasoning"]["enabled"] is True
