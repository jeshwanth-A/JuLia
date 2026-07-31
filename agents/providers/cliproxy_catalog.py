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

# Fallback catalog when the proxy is offline (matches management panel).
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
    "gemini-pro-agent",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.5",
    "gpt-5.6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-image-2",
    "gpt-oss-120b-medium",
    "grok-3-mini",
    "grok-3-mini-fast",
    "grok-4.20-0309-non-reasoning",
    "grok-4.20-0309-reasoning",
    "grok-4.20-multi-agent-0309",
    "grok-4.3",
    "grok-4.5",
    "grok-build-0.1",
    "grok-composer-2.5-fast",
    "grok-imagine-image",
    "grok-imagine-image-quality",
    "grok-imagine-video",
]

CLIPROXY_DEFAULT_MODEL = "grok-4.5"
CLIPROXY_DEFAULT_SMALL_MODEL = "grok-3-mini-fast"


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


def _reasoning_variants(model_id: str) -> Dict[str, Dict[str, str]] | None:
    """OpenCode UI low/medium/high chips for Grok reasoning models."""
    token = str(model_id or "").lower()
    if _is_media_model(token):
        return None
    if "grok-3-mini" in token:
        return {
            "low": {"reasoningEffort": "low"},
            "high": {"reasoningEffort": "high"},
        }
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
        efforts = ("low", "medium", "high", "xhigh") if "multi-agent" in token else ("low", "medium", "high")
        return {effort: {"reasoningEffort": effort} for effort in efforts}
    return None


def opencode_model_entry(model_id: str) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "id": model_id,
        "name": _nice_name(model_id),
        "tool_call": not _is_media_model(model_id),
    }
    if not _is_media_model(model_id):
        entry["reasoning"] = True
    variants = _reasoning_variants(model_id)
    if variants:
        entry["variants"] = variants
    return entry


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
        "options": {
            "baseURL": cliproxy_base_url(),
            "apiKey": cliproxy_api_key(),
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
        # Default reasoning effort for agents using the configured model.
        # Grok 4.5 supports low | medium | high (API default is high).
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
