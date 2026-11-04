"""Token Harbor catalog: OpenAI-compatible gateway with reasoning support.

Docs: https://tokenharbor.ai/docs/integrations/opencode
Base URL: https://tokenharbor.ai/v1 (OpenAI-compatible).

The API key lives in ``TOKENHARBOR_API_KEY`` (``.cli-proxy-api/tokenharbor.env``,
sourced by ``~/.bashrc``) / Fora settings / engine env. Never write the
literal key into tracked opencode.json files — use ``{env:TOKENHARBOR_API_KEY}``.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Tuple

TOKENHARBOR_PROVIDER_ID = "tokenharbor"
TOKENHARBOR_SHORT_ID = "th"
TOKENHARBOR_DISPLAY_NAME = "Token Harbor"
TOKENHARBOR_BASE_URL = "https://tokenharbor.ai/v1"
TOKENHARBOR_ENV_VAR = "TOKENHARBOR_API_KEY"

TOKENHARBOR_DEFAULT_MODEL = "deepseek-v4.1-flash"


def _max_variants() -> Dict[str, Dict[str, str]]:
    # DeepSeek V4.1 Flash thinking efforts: off/low/high/max
    return {
        "off": {"reasoningEffort": "off"},
        "low": {"reasoningEffort": "low"},
        "high": {"reasoningEffort": "high"},
        "max": {"reasoningEffort": "max"},
    }


def _luna_variants() -> Dict[str, Dict[str, str]]:
    # GPT-5.6 Luna (OpenAI-style): off/low/medium/high/xhigh/max
    return {
        "off": {"reasoningEffort": "off"},
        "low": {"reasoningEffort": "low"},
        "medium": {"reasoningEffort": "medium"},
        "high": {"reasoningEffort": "high"},
        "xhigh": {"reasoningEffort": "xhigh"},
        "max": {"reasoningEffort": "max"},
    }


def tokenharbor_model_entry(
    model_id: str,
    display: str,
    context: int,
    output: int,
    *,
    reasoning: bool = True,
    default_variant: str = "max",
    variants_func: Any = _max_variants,
) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "id": model_id,
        "name": display,
        "tool_call": True,
        "reasoning": reasoning,
        "temperature": True,
        "limit": {"context": context, "output": output},
    }
    if reasoning:
        entry["interleaved"] = {"field": "reasoning_content"}
        entry["default_variant"] = default_variant
        entry["variants"] = variants_func()
    return entry


TOKENHARBOR_PAID_MODELS: Dict[str, Dict[str, Any]] = {
    "th-orchestra": tokenharbor_model_entry(
        "th-orchestra",
        "Token Harbor Orchestra",
        1_048_576,
        65_536,
        reasoning=True,
    ),
    "deepseek-v4.1-flash": tokenharbor_model_entry(
        "deepseek-v4.1-flash",
        "DeepSeek V4.1 Flash",
        1_048_576,
        384_000,
        reasoning=True,
    ),
    "gpt-5.6-luna": tokenharbor_model_entry(
        "gpt-5.6-luna",
        "GPT-5.6 Luna",
        1_050_000,
        128_000,
        reasoning=True,
        default_variant="medium",
        variants_func=_luna_variants,
    ),
    "gpt-6-luna": tokenharbor_model_entry(
        "gpt-6-luna",
        "GPT-6 Luna",
        1_050_000,
        128_000,
        reasoning=True,
        default_variant="medium",
        variants_func=_luna_variants,
    ),
    "gpt-6-luna-fast": tokenharbor_model_entry(
        "gpt-6-luna-fast",
        "GPT-6 Luna Fast",
        1_050_000,
        128_000,
        reasoning=True,
        default_variant="medium",
        variants_func=_luna_variants,
    ),
}


TOKENHARBOR_FREE_MODELS: Dict[str, Dict[str, Any]] = {
    "deepseek-v4.1-flash:free": tokenharbor_model_entry(
        "deepseek-v4.1-flash:free",
        "DeepSeek V4.1 Flash (Free)",
        1_048_576,
        384_000,
        reasoning=True,
    ),
    "deepseek-v4-flash:free": tokenharbor_model_entry(
        "deepseek-v4-flash:free",
        "DeepSeek V4 Flash (Free)",
        128_000,
        16_384,
        reasoning=True,
    ),
    "mimo-v2.5:free": tokenharbor_model_entry(
        "mimo-v2.5:free",
        "MiMo V2.5 (Free)",
        1_048_576,
        32_768,
        reasoning=False,
    ),
}


def build_tokenharbor_provider_block(
    *, api_key: str | None = None
) -> Dict[str, Any]:
    """OpenCode provider block for Token Harbor."""
    options: Dict[str, Any] = {
        "baseURL": TOKENHARBOR_BASE_URL,
        "apiKey": "{" + f"env:{TOKENHARBOR_ENV_VAR}" + "}",
    }
    # NOTE: do NOT add a "compat" block here. OpenCode's config schema is
    # strict (z.strict()) and rejects unknown provider keys, which makes
    # Config.get() throw ConfigInvalidError and 500s every /provider call.
    # "compat" is a Pi-format key (see build_pi_models_file); its intent is
    # already covered for OpenCode by the model-level "interleaved" field and
    # per-model "variants" (reasoningEffort) set in tokenharbor_model_entry.
    return {
        "npm": "@ai-sdk/openai-compatible",
        "name": TOKENHARBOR_DISPLAY_NAME,
        "env": [TOKENHARBOR_ENV_VAR],
        "options": options,
        "models": copy.deepcopy({**TOKENHARBOR_PAID_MODELS, **TOKENHARBOR_FREE_MODELS}),
    }


def tokenharbor_model_ids() -> List[str]:
    return list(TOKENHARBOR_PAID_MODELS) + [
        model_id for model_id in TOKENHARBOR_FREE_MODELS
        if model_id not in TOKENHARBOR_PAID_MODELS
    ]
