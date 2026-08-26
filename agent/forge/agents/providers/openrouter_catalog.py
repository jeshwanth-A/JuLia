"""OpenRouter catalog: only stealth/ox-alpha, with reasoning enabled.

The API key lives in engine auth.json / Fora settings / OPENROUTER_API_KEY.
Do not write secrets into opencode.json.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

OPENROUTER_PROVIDER_ID = "openrouter"
OPENROUTER_MODEL_ID = "stealth/ox-alpha"
OPENROUTER_DISPLAY_NAME = "Ox Alpha"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_EFFORTS: Tuple[str, ...] = ("low", "medium", "high", "max")
OPENROUTER_DEFAULT_EFFORT = "high"
OPENROUTER_CONTEXT = 1_048_576
OPENROUTER_MAX_OUTPUT = 131_072


def openrouter_reasoning_variants() -> Dict[str, Dict[str, Any]]:
    """Fora thinking chips → OpenRouter ``reasoning`` body (not reasoning_effort)."""
    return {
        effort: {"reasoning": {"enabled": True, "effort": effort}}
        for effort in OPENROUTER_EFFORTS
    }


def openrouter_model_entry() -> Dict[str, Any]:
    return {
        "id": OPENROUTER_MODEL_ID,
        "name": OPENROUTER_DISPLAY_NAME,
        "tool_call": True,
        "reasoning": True,
        "attachment": True,
        "temperature": True,
        "default_variant": OPENROUTER_DEFAULT_EFFORT,
        "interleaved": {"field": "reasoning_details"},
        "limit": {
            "context": OPENROUTER_CONTEXT,
            "output": OPENROUTER_MAX_OUTPUT,
        },
        "modalities": {
            "input": ["text", "image", "video"],
            "output": ["text"],
        },
        "variants": openrouter_reasoning_variants(),
    }


def build_openrouter_provider_block() -> Dict[str, Any]:
    """OpenCode provider block: whitelist ox-alpha only. No API key."""
    return {
        "npm": "@openrouter/ai-sdk-provider",
        "name": "OpenRouter",
        "env": ["OPENROUTER_API_KEY"],
        "whitelist": [OPENROUTER_MODEL_ID],
        "options": {
            "baseURL": OPENROUTER_BASE_URL,
            "headers": {
                "HTTP-Referer": "https://forgefora.com",
                "X-Title": "Fora",
            },
        },
        "models": {OPENROUTER_MODEL_ID: openrouter_model_entry()},
    }
