"""Grok Build subscription provider (SuperGrok / X Premium session).

Uses the same path as the official `grok` CLI:
  - session token from ``~/.grok/auth.json`` (``grok login``)
  - ``https://cli-chat-proxy.grok.com/v1/chat/completions``
  - CLI session headers (``X-XAI-Token-Auth``, ``x-grok-client-version``, …)

This is intentionally separate from:
  - CLIProxyAPI (local multi-provider OAuth proxy)
  - pay-per-token ``xai`` / ``api.x.ai`` API keys
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List

import requests

from .base import LLMResponse, ProviderAdapter, ProviderCredentials
from .nvidia_provider import parse_openai_compatible_chat_response
from .openai_provider import to_openai_message, to_openai_tools

GROK_BUILD_PROVIDER_ID = "grok_build"
# Short selectable id in OpenCode / model tokens: gb/grok-4.5
GROK_BUILD_SHORT_ID = "gb"
GROK_BUILD_DISPLAY_NAME = "Grok Build (gb)"
GROK_BUILD_DEFAULT_BASE_URL = "https://cli-chat-proxy.grok.com/v1"
GROK_BUILD_DEFAULT_MODEL = "grok-4.6"
GROK_BUILD_DEFAULT_SMALL_MODEL = "grok-composer-2.5-fast"
GROK_BUILD_DEFAULT_REASONING_EFFORT = "high"
GROK_BUILD_TOKEN_AUTH = "xai-grok-cli"
# opencode.json carries {env:GROK_BUILD_SESSION_TOKEN}, never the token; the engine's serve.ts fills it from ~/.grok/auth.json.
GROK_BUILD_ENV_VAR = "GROK_BUILD_SESSION_TOKEN"
GROK_BUILD_CLIENT_SURFACE = "grok-build"
GROK_BUILD_FALLBACK_VERSION = "0.2.101"

GROK_BUILD_STATIC_MODELS: List[str] = [
    "grok-4.6",
    "grok-4.5",
    "grok-build-0.1",
    "grok-composer-2.5-fast",
]


def grok_home() -> Path:
    override = str(os.getenv("GROK_HOME") or "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".grok"


def grok_auth_json_path() -> Path:
    override = str(
        os.getenv("GROK_BUILD_AUTH_JSON") or os.getenv("JULIA_GROK_BUILD_AUTH_JSON") or ""
    ).strip()
    if override:
        return Path(override).expanduser()
    return grok_home() / "auth.json"


def grok_version_json_path() -> Path:
    return grok_home() / "version.json"


def read_grok_client_version() -> str:
    env = str(os.getenv("GROK_BUILD_CLIENT_VERSION") or "").strip()
    if env:
        return env
    path = grok_version_json_path()
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeError):
            payload = None
        if isinstance(payload, dict):
            for key in ("version", "stable_version"):
                value = str(payload.get(key) or "").strip()
                if value:
                    return value
    binary = shutil.which("grok")
    if binary:
        try:
            completed = subprocess.run(
                [binary, "--version"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            text = (completed.stdout or completed.stderr or "").strip()
            # e.g. "grok 0.2.101 (5bc4b5dfad) [stable]"
            for part in text.replace(",", " ").split():
                if part and part[0].isdigit() and "." in part:
                    return part
        except (OSError, subprocess.SubprocessError):
            pass
    return GROK_BUILD_FALLBACK_VERSION


def read_grok_session_token(auth_path: Path | None = None) -> str:
    """Return the current Grok Build CLI session bearer token, if any."""
    path = auth_path or grok_auth_json_path()
    if not path.is_file():
        return ""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    # Prefer entries that look like live session auth.
    candidates: List[Dict[str, Any]] = []
    for value in payload.values():
        if isinstance(value, dict):
            candidates.append(value)
    for entry in candidates:
        key = str(entry.get("key") or "").strip()
        if key:
            return key
    return ""


def grok_build_base_url() -> str:
    return (
        str(
            os.getenv("GROK_BUILD_BASE_URL")
            or os.getenv("GROK_CLI_CHAT_PROXY_BASE_URL")
            or os.getenv("JULIA_GROK_BUILD_BASE_URL")
            or ""
        ).strip()
        or GROK_BUILD_DEFAULT_BASE_URL
    )


def grok_build_request_headers(
    *,
    token: str,
    model: str = GROK_BUILD_DEFAULT_MODEL,
    client_version: str | None = None,
) -> Dict[str, str]:
    version = (client_version or read_grok_client_version()).strip() or GROK_BUILD_FALLBACK_VERSION
    model_id = str(model or GROK_BUILD_DEFAULT_MODEL).strip() or GROK_BUILD_DEFAULT_MODEL
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-XAI-Token-Auth": GROK_BUILD_TOKEN_AUTH,
        "x-grok-client-version": version,
        "x-grok-client-surface": GROK_BUILD_CLIENT_SURFACE,
        "x-grok-model-override": model_id,
        "User-Agent": f"grok/{version}",
    }


def fetch_grok_build_model_ids(
    *,
    token: str | None = None,
    base_url: str | None = None,
    timeout: float = 3.0,
) -> List[str]:
    session_token = (token if token is not None else read_grok_session_token()).strip()
    if not session_token:
        return []
    root = (base_url or grok_build_base_url()).rstrip("/")
    try:
        response = requests.get(
            f"{root}/models",
            headers=grok_build_request_headers(token=session_token),
            timeout=timeout,
        )
    except requests.RequestException:
        return []
    if response.status_code >= 400:
        return []
    try:
        payload = response.json()
    except ValueError:
        return []
    models = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return []
    ids: List[str] = []
    for item in models:
        if not isinstance(item, dict):
            continue
        model_id = str(item.get("id") or item.get("model") or "").strip()
        if model_id and model_id not in ids:
            ids.append(model_id)
    return ids


def list_grok_build_models(*, prefer_live: bool = True) -> List[str]:
    if prefer_live:
        live = fetch_grok_build_model_ids()
        if live:
            return live
    return list(GROK_BUILD_STATIC_MODELS)


def session_auth_available() -> bool:
    return bool(read_grok_session_token())


class GrokBuildProvider(ProviderAdapter):
    """Forge chat transport for the official Grok Build subscription proxy."""

    provider_id = GROK_BUILD_PROVIDER_ID
    display_name = GROK_BUILD_DISPLAY_NAME
    DEFAULT_REASONING_EFFORT = GROK_BUILD_DEFAULT_REASONING_EFFORT

    def __init__(self, *, settings_getter: Callable[[str, Any], Any]):
        self._get_setting = settings_getter

    def resolve_credentials(self) -> ProviderCredentials:
        token = read_grok_session_token()
        configured_base = str(
            self._get_setting(f"plugin.providers.{self.provider_id}.base_url", "")
            or ""
        ).strip()
        return ProviderCredentials(
            api_key="",
            access_token=token,
            base_url=configured_base or grok_build_base_url(),
            auth_type="session",
            is_connected=bool(token),
            is_disconnected=not bool(token),
        )

    def _reasoning_effort_for_model(self, model: str) -> str | None:
        token = str(model or "").strip().lower()
        if not token.startswith("grok-"):
            return None
        if any(marker in token for marker in ("imagine", "image", "video")):
            return None
        if "non-reasoning" in token:
            return None
        configured = str(
            self._get_setting(
                f"plugin.providers.{self.provider_id}.reasoning_effort",
                self.DEFAULT_REASONING_EFFORT,
            )
            or self.DEFAULT_REASONING_EFFORT
        ).strip().lower()
        if configured not in {"low", "medium", "high", "xhigh"}:
            configured = self.DEFAULT_REASONING_EFFORT
        if configured == "xhigh" and not ("4.6" in token or "multi-agent" in token or "grok-build" in token):
            configured = "high"
        return configured

    def call(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_id: str = "",
    ) -> LLMResponse:
        del session_id
        creds = self.resolve_credentials()
        if not creds.access_token:
            raise RuntimeError(
                "Grok Build session is required. Run `grok login` (SuperGrok / X Premium), "
                "then retry. This path uses the Grok Build subscription proxy, not CLIProxyAPI "
                "and not an XAI_API_KEY."
            )
        provider_model = (
            str(model or "").strip()
            or GROK_BUILD_DEFAULT_MODEL
        )
        payload: Dict[str, Any] = {
            "model": provider_model,
            "messages": [to_openai_message(message) for message in messages],
            "max_tokens": 8192,
            "stream": False,
        }
        effort = self._reasoning_effort_for_model(provider_model)
        if effort:
            payload["reasoning_effort"] = effort
        openai_tools = to_openai_tools(tools)
        if openai_tools:
            payload["tools"] = openai_tools
            payload["tool_choice"] = "auto"

        base_url = (creds.base_url or grok_build_base_url()).rstrip("/")
        try:
            response = requests.post(
                f"{base_url}/chat/completions",
                headers=grok_build_request_headers(
                    token=creds.access_token,
                    model=provider_model,
                ),
                json=payload,
                timeout=(10, max(30, int(timeout_seconds or 60))),
            )
        except requests.Timeout as exc:
            raise RuntimeError(
                f"{self.display_name} timed out waiting for model {provider_model}."
            ) from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"{self.display_name} unavailable: {exc}") from exc

        if response.status_code >= 400:
            detail = " ".join((response.text or "").split())
            detail = detail.replace(creds.access_token, "[redacted]")[:500]
            if response.status_code in {401, 403}:
                raise RuntimeError(
                    f"{self.display_name} auth failed ({response.status_code}). "
                    "Re-run `grok login` to refresh the SuperGrok session token."
                )
            if response.status_code == 426:
                raise RuntimeError(
                    f"{self.display_name} rejected the CLI client version. "
                    "Update Grok Build with `grok update`, then retry."
                )
            raise RuntimeError(
                f"{self.display_name} unavailable: "
                f"{detail or f'HTTP {response.status_code}'}"
            )

        try:
            response_json = response.json()
        except ValueError as exc:
            raise RuntimeError(f"{self.display_name} returned a non-JSON response") from exc
        if not isinstance(response_json, dict):
            raise RuntimeError(f"{self.display_name} returned a malformed response")

        text, tool_calls, has_choices = parse_openai_compatible_chat_response(
            response_json
        )
        if not has_choices:
            raise RuntimeError(f"{self.display_name} returned no choices")
        if not text and not tool_calls:
            raise RuntimeError(f"{self.display_name} returned an empty response")
        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            raw=response_json,
            model=provider_model,
        )

    def supports_model(self, model: str) -> bool:
        token = str(model or "").strip()
        if not token:
            return False
        if token in self.list_models():
            return True
        return token.startswith("grok-")

    def default_model(self) -> str:
        models = self.list_models()
        if GROK_BUILD_DEFAULT_MODEL in models:
            return GROK_BUILD_DEFAULT_MODEL
        return models[0] if models else GROK_BUILD_DEFAULT_MODEL

    def list_models(self) -> List[str]:
        return list_grok_build_models(prefer_live=True)


def build_opencode_grok_build_provider_block(
    *,
    models: List[str] | None = None,
    token: str | None = None,
    base_url: str | None = None,
    client_version: str | None = None,
) -> Dict[str, Any] | None:
    """OpenCode provider block for the real Grok Build subscription.

    Returns None when no session token is available.
    """
    session_token = (token if token is not None else read_grok_session_token()).strip()
    if not session_token:
        return None
    model_ids = models if models is not None else list_grok_build_models(prefer_live=False)
    if not model_ids:
        model_ids = list(GROK_BUILD_STATIC_MODELS)
    version = (client_version or read_grok_client_version()).strip() or GROK_BUILD_FALLBACK_VERSION
    root = (base_url or grok_build_base_url()).rstrip("/")
    model_entries: Dict[str, Any] = {}
    for model_id in model_ids:
        lower = model_id.lower()
        is_media = any(m in lower for m in ("image", "video", "imagine"))
        entry: Dict[str, Any] = {
            "id": model_id,
            "name": model_id.replace("-", " ").title(),
            "tool_call": not is_media,
            "reasoning": not is_media,
        }
        if not is_media:
            efforts = ("low", "medium", "high", "xhigh") if ("grok-4.6" in lower or "grok-build" in lower) else ("low", "medium", "high")
            entry["variants"] = {
                effort: {"reasoningEffort": effort}
                for effort in efforts
            }
        model_entries[model_id] = entry
    return {
        "npm": "@ai-sdk/openai-compatible",
        "name": GROK_BUILD_DISPLAY_NAME,
        "env": [GROK_BUILD_ENV_VAR],
        "options": {
            "baseURL": root,
            "apiKey": "{" + f"env:{GROK_BUILD_ENV_VAR}" + "}",
            "headers": {
                "X-XAI-Token-Auth": GROK_BUILD_TOKEN_AUTH,
                "x-grok-client-version": version,
                "x-grok-client-surface": GROK_BUILD_CLIENT_SURFACE,
            },
        },
        "models": model_entries,
    }
