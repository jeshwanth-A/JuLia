"""CLIProxyAPI model catalog and OpenCode provider config helpers.

Auth for SuperGrok / Antigravity / Codex lives on the local CLIProxyAPI
process (management panel / OAuth). Clients only need base URL + a dummy
API key — no second login in OpenCode or JuLia.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

CLIPROXY_PROVIDER_ID = "cliproxyapi"
# Short selectable id in OpenCode / model tokens: cp/grok-4.5
CLIPROXY_SHORT_ID = "cp"
CLIPROXY_DISPLAY_NAME = "CLIProxy (cp)"
CLIPROXY_DEFAULT_BASE_URL = "http://127.0.0.1:8317/v1"
CLIPROXY_DEFAULT_API_KEY = "sk-dummy"
# opencode.json carries {env:CLIPROXYAPI_API_KEY}; the engine's serve.ts fills it (config.yaml api-keys, else the placeholder).
CLIPROXY_ENV_VAR = "CLIPROXYAPI_API_KEY"

# Fallback catalog when the proxy is offline (matches management panel / live /v1/models).
CLIPROXY_STATIC_MODELS: List[str] = [
    "claude-opus-4-6-thinking",
    "claude-sonnet-4-6",
    "codex-auto-review",
    "gemini-3-flash",
    "gemini-3-flash-agent",
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite",
    "gemini-3.1-pro-low",
    "gemini-3.5-flash-extra-low",
    "gemini-3.5-flash-low",
    "gemini-3.6-flash-high",
    "gemini-3.7-flash-high",
    "gemini-pro-agent",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.5",
    "gpt-5.6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-image-1.5",
    "gpt-image-2",
    "gpt-oss-120b-medium",
    "grok-3-mini",
    "grok-3-mini-fast",
    "grok-4.20-0309-non-reasoning",
    "grok-4.20-0309-reasoning",
    "grok-4.20-multi-agent-0309",
    "grok-4.3",
    "grok-4.5",
    "grok-4.6",
    "grok-build-0.1",
    "grok-composer-2.5-fast",
    "grok-imagine-image",
    "grok-imagine-image-2.0",
    "grok-imagine-image-quality",
    "grok-imagine-video",
    "grok-imagine-video-1.5",
    "grok-imagine-video-1.5-preview",
]

CLIPROXY_DEFAULT_MODEL = "grok-4.6"
CLIPROXY_DEFAULT_SMALL_MODEL = "grok-3-mini-fast"

# Canonical effort tokens JuLia/OpenCode may surface.
CLIPROXY_EFFORTS_MINIMAL = ("minimal", "low", "medium", "high")
CLIPROXY_EFFORTS_STANDARD = ("low", "medium", "high")
CLIPROXY_EFFORTS_XHIGH = ("low", "medium", "high", "xhigh")
CLIPROXY_EFFORTS_CLAUDE = ("low", "medium", "high", "xhigh")  # xhigh → Anthropic "max" on messages


def cliproxy_base_url() -> str:
    return (
        str(os.getenv("CLIPROXYAPI_BASE_URL") or os.getenv("JULIA_CLIPROXY_BASE_URL") or "")
        .strip()
        or CLIPROXY_DEFAULT_BASE_URL
    )


def cliproxy_api_key() -> str:
    return (
        str(
            os.getenv("CLIPROXYAPI_API_KEY")
            or os.getenv("JULIA_CLIPROXY_API_KEY")
            or ""
        ).strip()
        or CLIPROXY_DEFAULT_API_KEY
    )


def _nice_name(model_id: str) -> str:
    token = str(model_id or "").strip()
    if not token:
        return "Unknown"
    parts = token.replace("_", "-").split("-")
    pretty: List[str] = []
    for part in parts:
        lower = part.lower()
        if lower in {"gpt", "oss"}:
            pretty.append(part.upper())
        elif lower.startswith("gpt") and len(part) > 3:
            pretty.append("GPT" + part[3:])
        else:
            pretty.append(part.capitalize() if part else part)
    return " ".join(pretty)


def _is_media_model(model_id: str) -> bool:
    token = str(model_id or "").lower()
    return any(marker in token for marker in ("image", "video", "imagine"))


def model_supports_reasoning(model_id: str) -> bool:
    """True when CLIProxy should receive reasoning_effort for this model.

    Live probes (2026-08-08): without reasoning_effort, Claude returns no
    thinking text and Gemini may burn reasoning_tokens with null
    reasoning_content. Media / non-reasoning variants never get effort.
    """
    token = str(model_id or "").strip().lower()
    if not token or _is_media_model(token):
        return False
    if "non-reasoning" in token:
        return False
    # Coding / chat families on the local multi-provider proxy.
    if token.startswith(
        (
            "claude-",
            "gemini-",
            "gpt-",
            "grok-",
            "codex-",
        )
    ):
        return True
    return False


def _efforts_for_model(model_id: str) -> tuple[str, ...] | None:
    """Selectable OpenCode Thinking chips for a CLIProxy model id."""
    token = str(model_id or "").strip().lower()
    if not model_supports_reasoning(token):
        return None

    # --- Claude (Antigravity) ---
    if token.startswith("claude-"):
        # Opus thinking + Sonnet 4.6 levels: low/medium/high/max (xhigh→max).
        return CLIPROXY_EFFORTS_CLAUDE

    # --- Gemini (Antigravity): often has level baked into id suffix ---
    if token.startswith("gemini-"):
        if any(s in token for s in ("flash-image", "image")):
            return ("minimal", "high")
        # 3.5 Antigravity ids bake a low/extra-low tier; remote catalog has no "minimal".
        if "3.5-flash" in token or "extra-low" in token:
            return CLIPROXY_EFFORTS_STANDARD
        # Pro / pro-agent: low/medium/high (no minimal).
        if "pro-agent" in token or "pro-low" in token:
            return CLIPROXY_EFFORTS_STANDARD
        # 3 / 3.1 flash / 3.6 / 3.7: minimal..high
        return CLIPROXY_EFFORTS_MINIMAL

    # --- GPT / Codex ---
    if token.startswith("gpt-") or token.startswith("codex-"):
        return CLIPROXY_EFFORTS_XHIGH

    # --- Grok (xAI via CLIProxy OAuth) ---
    if "grok-3-mini" in token:
        return ("low", "high")
    if "multi-agent" in token or "grok-4.6" in token:
        return CLIPROXY_EFFORTS_XHIGH
    if any(
        marker in token
        for marker in (
            "grok-4.5",
            "grok-4.3",
            "grok-4.20",
            "grok-build",
            "grok-composer",
        )
    ):
        return CLIPROXY_EFFORTS_STANDARD
    if token.startswith("grok-"):
        return CLIPROXY_EFFORTS_STANDARD
    return None


def default_reasoning_effort(model_id: str, *, configured: str | None = None) -> str | None:
    """Resolve wire reasoning_effort for a model.

    Priority:
    1. Non-reasoning / media → None
    2. Configured effort if valid for this model (and not contradicted by
       a hard baked suffix preference when config is empty)
    3. Baked id suffix for Antigravity Gemini (``-high``, ``-low``, …)
    4. Family defaults (Claude thinking → high, GPT → medium, Grok → high)
    """
    token = str(model_id or "").strip().lower()
    if not model_supports_reasoning(token):
        return None

    efforts = _efforts_for_model(token) or CLIPROXY_EFFORTS_STANDARD
    allowed = set(efforts)

    # Baked Antigravity Gemini level in model id (still send effort so text surfaces).
    baked: str | None = None
    if token.startswith("gemini-"):
        if token.endswith("-extra-low") or "extra-low" in token:
            baked = "minimal" if "minimal" in allowed else "low"
        elif token.endswith("-low") or token.endswith("-pro-low"):
            baked = "low"
        elif token.endswith("-high"):
            baked = "high"
        elif token.endswith("-medium") or "medium" in token.split("-")[-1:]:
            baked = "medium"

    cfg = str(configured or "").strip().lower()
    if cfg == "max":
        cfg = "xhigh"
    if cfg in allowed:
        # Prefer explicit user/config over baked id, so /thinking chips work.
        return cfg
    if cfg in {"low", "medium", "high", "xhigh", "minimal"} and cfg not in allowed:
        # Remap unknown high→nearest for limited menus (e.g. grok-3-mini).
        if cfg in {"medium", "xhigh", "high"} and "high" in allowed:
            return "high"
        if cfg in {"minimal", "low"} and "low" in allowed:
            return "low"

    if baked and baked in allowed:
        return baked

    if token.startswith("claude-"):
        return "high" if "high" in allowed else next(iter(efforts))
    if token.startswith("gpt-") or token.startswith("codex-"):
        return "medium" if "medium" in allowed else next(iter(efforts))
    if token.startswith("gemini-"):
        return "medium" if "medium" in allowed else next(iter(efforts))
    # Grok default high (matches historical CLIProxy provider default).
    return "high" if "high" in allowed else next(iter(efforts))


def _reasoning_variants(model_id: str) -> Dict[str, Dict[str, str]] | None:
    """OpenCode UI Thinking chips → wire ``reasoningEffort`` for CLIProxy models."""
    efforts = _efforts_for_model(model_id)
    if not efforts:
        return None
    return {effort: {"reasoningEffort": effort} for effort in efforts}


def opencode_model_entry(model_id: str) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "id": model_id,
        "name": _nice_name(model_id),
        "tool_call": not _is_media_model(model_id),
    }
    if model_supports_reasoning(model_id):
        entry["reasoning"] = True
        default_effort = default_reasoning_effort(model_id)
        if default_effort:
            # OpenCode agent default variant when user has not picked one.
            entry["default_variant"] = default_effort
    variants = _reasoning_variants(model_id)
    if variants:
        entry["variants"] = variants
    return entry


def cliproxy_api_backend(model_id: str) -> str:
    """Grok / CLIProxy transport for this wire id.

    Claude + Gemini + most Grok chat ids: ``chat_completions``.
    GPT/Codex and Grok 4.20 reasoning / multi-agent: ``responses``.
    """
    token = str(model_id or "").strip().lower()
    if token.startswith(("gpt-", "codex-")) and not _is_media_model(token):
        return "responses"
    if "grok-4.20" in token and "non-reasoning" not in token:
        return "responses"
    return "chat_completions"


def _context_limits(model_id: str) -> tuple[int, int]:
    """(context_window, max_output) for Pi / OpenCode local metadata."""
    token = str(model_id or "").strip().lower()
    if _is_media_model(token):
        return (128000, 16384)
    if token.startswith("gemini-"):
        return (1048576, 65536)
    if token.startswith("claude-opus"):
        return (200000, 64000)
    if token.startswith("claude-"):
        return (200000, 64000)
    if token.startswith("gpt-5.4-mini"):
        return (400000, 128000)
    if token.startswith("gpt-5.6"):
        return (372000, 128000)
    if token.startswith("gpt-5.5") or token.startswith("codex-"):
        return (272000, 128000)
    if token.startswith("gpt-5.4"):
        return (1050000, 128000)
    if token.startswith("gpt-oss"):
        return (114000, 32768)
    if "grok-4.20" in token:
        return (2000000, 65536)
    if token.startswith("grok-4.6") or token.startswith("grok-4.5"):
        return (500000, 65536)
    if token.startswith("grok-4.3"):
        return (1000000, 65536)
    if "grok-3-mini" in token:
        return (131072, 32768)
    if "grok-build" in token:
        return (256000, 256000)
    if "composer" in token:
        return (200000, 32768)
    return (128000, 16384)


def pi_thinking_level_map(model_id: str) -> Dict[str, str | None] | None:
    """Pi ``thinkingLevelMap`` so /think chips match CLIProxy effort tokens."""
    efforts = _efforts_for_model(model_id)
    if not efforts:
        return None
    allowed = set(efforts)
    mapping: Dict[str, str | None] = {"off": None}
    for level in ("minimal", "low", "medium", "high", "xhigh", "max"):
        mapping[level] = level if level in allowed else None
    return mapping


def pi_model_entry(model_id: str) -> Dict[str, Any]:
    """One ``~/.pi/agent/models.json`` model object for a CLIProxy wire id."""
    ctx, max_out = _context_limits(model_id)
    entry: Dict[str, Any] = {
        "id": model_id,
        "name": f"{_nice_name(model_id)} (CLIProxy)",
        "input": ["text"] if _is_media_model(model_id) else ["text", "image"],
        "contextWindow": ctx,
        "maxTokens": max_out,
        "reasoning": model_supports_reasoning(model_id),
    }
    if cliproxy_api_backend(model_id) == "responses":
        entry["api"] = "openai-responses"
    thinking = pi_thinking_level_map(model_id)
    if thinking:
        entry["thinkingLevelMap"] = thinking
    return entry


def build_pi_models_file(models: List[str] | None = None) -> Dict[str, Any]:
    """Full Pi custom-provider file pointing at local CLIProxy."""
    model_ids = models if models is not None else list_cliproxy_models()
    return {
        "providers": {
            CLIPROXY_SHORT_ID: {
                "baseUrl": cliproxy_base_url(),
                "api": "openai-completions",
                "apiKey": cliproxy_api_key(),
                "authHeader": True,
                "compat": {
                    "supportsDeveloperRole": False,
                    "supportsReasoningEffort": True,
                    "maxTokensField": "max_completion_tokens",
                },
                "models": [pi_model_entry(model_id) for model_id in model_ids],
            }
        }
    }


def fetch_live_model_ids(base_url: str | None = None, timeout: float = 3.0) -> List[str]:
    root = (base_url or cliproxy_base_url()).rstrip("/")
    url = f"{root}/models"
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {cliproxy_api_key()}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        return []
    models = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return []
    ids: List[str] = []
    for item in models:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or "").strip()
        if model_id and model_id not in ids:
            ids.append(model_id)
    return sorted(ids)


def list_cliproxy_models(*, prefer_live: bool = True) -> List[str]:
    if prefer_live:
        live = fetch_live_model_ids()
        if live:
            return live
    return list(CLIPROXY_STATIC_MODELS)


def build_opencode_provider_block(
    models: List[str] | None = None,
) -> Dict[str, Any]:
    model_ids = models if models is not None else list_cliproxy_models()
    return {
        "npm": "@ai-sdk/openai-compatible",
        "name": CLIPROXY_DISPLAY_NAME,
        "env": [CLIPROXY_ENV_VAR],
        "options": {
            "baseURL": cliproxy_base_url(),
            "apiKey": "{" + f"env:{CLIPROXY_ENV_VAR}" + "}",
        },
        "models": {model_id: opencode_model_entry(model_id) for model_id in model_ids},
    }


def build_opencode_config(
    *,
    existing: Dict[str, Any] | None = None,
    models: List[str] | None = None,
    prefer_grok_build_subscription: bool = True,
) -> Dict[str, Any]:
    """Build OpenCode config with both Grok routes side-by-side.

    Short provider ids (preferred in the model picker):

    - ``cp/*`` — CLIProxyAPI multi-provider OAuth proxy
    - ``gb/*`` — real Grok Build SuperGrok subscription (cli-chat-proxy)

    Long ids (``cliproxyapi``, ``grok_build``) are also registered as aliases
    of the same blocks so older saved selections keep working.
    """
    model_ids = models if models is not None else list_cliproxy_models()
    default_model = (
        CLIPROXY_DEFAULT_MODEL
        if CLIPROXY_DEFAULT_MODEL in model_ids
        else (model_ids[0] if model_ids else CLIPROXY_DEFAULT_MODEL)
    )
    small_model = (
        CLIPROXY_DEFAULT_SMALL_MODEL
        if CLIPROXY_DEFAULT_SMALL_MODEL in model_ids
        else default_model
    )
    cp_block = build_opencode_provider_block(model_ids)
    # Short display name for the picker.
    cp_block = {**cp_block, "name": CLIPROXY_DISPLAY_NAME}

    cfg: Dict[str, Any] = {
        "$schema": "https://opencode.ai/config.json",
        # Default stays on cp unless a live Grok Build session is available.
        "model": f"{CLIPROXY_SHORT_ID}/{default_model}",
        "small_model": f"{CLIPROXY_SHORT_ID}/{small_model}",
        # Default Thinking / reasoningEffort for agents (OpenCode variant chips).
        # Claude/Gemini/GPT via CLIProxy also need effort on the wire so thinking
        # text surfaces (see default_reasoning_effort / CliproxyProvider).
        "agent": {
            "build": {"variant": "high"},
            "plan": {"variant": "high"},
            "general": {"variant": "high"},
        },
        "provider": {
            # Primary short id + long-id alias (same transport).
            CLIPROXY_SHORT_ID: cp_block,
            CLIPROXY_PROVIDER_ID: cp_block,
        },
    }

    grok_build_block: Dict[str, Any] | None = None
    if prefer_grok_build_subscription:
        try:
            from .grok_build_provider import (
                GROK_BUILD_DEFAULT_MODEL,
                GROK_BUILD_DEFAULT_SMALL_MODEL,
                GROK_BUILD_PROVIDER_ID,
                GROK_BUILD_SHORT_ID,
                build_opencode_grok_build_provider_block,
                list_grok_build_models,
            )

            grok_models = list_grok_build_models(prefer_live=False)
            grok_build_block = build_opencode_grok_build_provider_block(
                models=grok_models
            )
            if grok_build_block is not None:
                cfg["provider"][GROK_BUILD_SHORT_ID] = grok_build_block
                cfg["provider"][GROK_BUILD_PROVIDER_ID] = grok_build_block
                preferred_default = (
                    GROK_BUILD_DEFAULT_MODEL
                    if GROK_BUILD_DEFAULT_MODEL in grok_models
                    else (grok_models[0] if grok_models else GROK_BUILD_DEFAULT_MODEL)
                )
                preferred_small = (
                    GROK_BUILD_DEFAULT_SMALL_MODEL
                    if GROK_BUILD_DEFAULT_SMALL_MODEL in grok_models
                    else preferred_default
                )
                # Default to subscription Grok when session exists; cp remains listed.
                cfg["model"] = f"{GROK_BUILD_SHORT_ID}/{preferred_default}"
                cfg["small_model"] = f"{GROK_BUILD_SHORT_ID}/{preferred_small}"
        except Exception:
            grok_build_block = None

    from .openrouter_catalog import (
        OPENROUTER_PROVIDER_ID,
        build_openrouter_provider_block,
    )

    openrouter_block = build_openrouter_provider_block()
    cfg["provider"][OPENROUTER_PROVIDER_ID] = openrouter_block

    from .tokenharbor_catalog import (
        TOKENHARBOR_PROVIDER_ID,
        TOKENHARBOR_SHORT_ID,
        build_tokenharbor_provider_block,
        tokenharbor_model_ids,
    )

    try:
        from pathlib import Path as _CfgPath

        from .credential_resolver import resolve_provider_key

        _harbor_key = resolve_provider_key(
            TOKENHARBOR_PROVIDER_ID,
            os.getenv("TOKENHARBOR_API_KEY"),
        )
    except Exception:
        _harbor_key = ""
    _harbor_block = build_tokenharbor_provider_block(
        api_key=_harbor_key or None
    )
    cfg["provider"][TOKENHARBOR_PROVIDER_ID] = _harbor_block
    cfg["provider"][TOKENHARBOR_SHORT_ID] = _harbor_block

    if isinstance(existing, dict):
        for key in ("plugin", "mcp", "keybinds"):
            if key in existing:
                cfg[key] = existing[key]
        existing_agent = existing.get("agent")
        if isinstance(existing_agent, dict):
            merged_agent = dict(existing_agent)
            for agent_id, agent_cfg in cfg["agent"].items():
                current = merged_agent.get(agent_id)
                if isinstance(current, dict):
                    merged_agent[agent_id] = {**current, **agent_cfg}
                else:
                    merged_agent[agent_id] = agent_cfg
            cfg["agent"] = merged_agent
        existing_providers = existing.get("provider")
        if isinstance(existing_providers, dict):
            merged = dict(existing_providers)
            merged[CLIPROXY_SHORT_ID] = cp_block
            merged[CLIPROXY_PROVIDER_ID] = cp_block
            if grok_build_block is not None:
                from .grok_build_provider import (
                    GROK_BUILD_PROVIDER_ID,
                    GROK_BUILD_SHORT_ID,
                )

                merged[GROK_BUILD_SHORT_ID] = grok_build_block
                merged[GROK_BUILD_PROVIDER_ID] = grok_build_block
            merged[OPENROUTER_PROVIDER_ID] = openrouter_block
            merged[TOKENHARBOR_PROVIDER_ID] = _harbor_block
            merged[TOKENHARBOR_SHORT_ID] = _harbor_block
            cfg["provider"] = merged
    return cfg


def write_opencode_config(path: Path, *, merge_existing: bool = True) -> Dict[str, Any]:
    path = Path(path)
    existing: Dict[str, Any] | None = None
    if merge_existing and path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except (OSError, json.JSONDecodeError):
            existing = None
    cfg = build_opencode_config(existing=existing)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return cfg
