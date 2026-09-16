"""Credential resolution cascade for LLM providers."""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Any, Dict, List
import json
import os
import sys
import time

import requests

from system.kernel.paths import (
    USER_STATE_ROOT,
    user_opencode_auth_json_path,
    user_opencode_working_directory,
)

OPENAI_OAUTH_ISSUER = "https://auth.openai.com"
OPENAI_OAUTH_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"

PROVIDER_ID_ALIASES: Dict[str, str] = {
    "openai": "openai",
    "nvidia": "nvidia_nim",
    "nvidia_nim": "nvidia_nim",
    "netmind": "netmind_nim",
    "netmind_nim": "netmind_nim",
    "proxy": "proxy",
    "dev": "dev",
    "groq": "groq",
    "mistral": "mistral",
    "openrouter": "openrouter",
    "xai": "xai",
    "together": "together",
    "tokenharbor": "tokenharbor",
    "th": "tokenharbor",
    "cliproxyapi": "cliproxyapi",
    "cliproxy": "cliproxyapi",
    "cli-proxy-api": "cliproxyapi",
    "cli_proxy_api": "cliproxyapi",
    # Short alias: CLIProxyAPI multi-provider OAuth proxy
    "cp": "cliproxyapi",
    "grok_build": "grok_build",
    "grokbuild": "grok_build",
    "grok-build": "grok_build",
    "grokbuild-sub": "grok_build",
    # Short alias: real Grok Build SuperGrok subscription
    "gb": "grok_build",
}

SUPPORTED_PROVIDER_IDS: set[str] = {
    "openai",
    "nvidia_nim",
    "netmind_nim",
    "proxy",
    "dev",
    "groq",
    "mistral",
    "openrouter",
    "xai",
    "together",
    "tokenharbor",
    "cliproxyapi",
    "grok_build",
}

_SCOPED_AUTH_JSON_PATH: ContextVar[str] = ContextVar(
    "forge_provider_auth_json_path", default=""
)
_SCOPED_ENGINE_DIRECTORY: ContextVar[str] = ContextVar(
    "forge_provider_engine_directory", default=""
)


def bind_provider_runtime_scope(user_id: Any) -> tuple[Token[str], Token[str]]:
    token = str(user_id or "").strip()
    auth_path = ""
    engine_directory = ""
    if token:
        auth_path = str(user_opencode_auth_json_path(token))
        engine_directory = str(user_opencode_working_directory(token))
    return (
        _SCOPED_AUTH_JSON_PATH.set(auth_path),
        _SCOPED_ENGINE_DIRECTORY.set(engine_directory),
    )


def reset_provider_runtime_scope(tokens: tuple[Token[str], Token[str]]) -> None:
    auth_token, directory_token = tokens
    _SCOPED_AUTH_JSON_PATH.reset(auth_token)
    _SCOPED_ENGINE_DIRECTORY.reset(directory_token)


def scoped_engine_directory() -> str:
    return str(_SCOPED_ENGINE_DIRECTORY.get() or "").strip()


def auth_json_path() -> str:
    """Return the repo-local OpenCode auth.json path used by Forge."""
    runtime_mod = sys.modules.get("agents.implementations.react.runtime_agent")
    override = getattr(runtime_mod, "_opencode_auth_json_path", None)
    if callable(override) and override is not auth_json_path:
        try:
            return str(override())
        except RecursionError:
            pass
    scoped = str(_SCOPED_AUTH_JSON_PATH.get() or "").strip()
    if scoped:
        return scoped
    if os.getenv("PYTEST_CURRENT_TEST"):
        return str(USER_STATE_ROOT / "opencode" / "__pytest_no_auth__.json")
    return str(USER_STATE_ROOT / "opencode" / "auth.json")


def auth_provider_candidates(provider_id: str) -> List[str]:
    token = str(provider_id or "").strip().lower()
    if not token:
        return []
    normalized = PROVIDER_ID_ALIASES.get(token, token)
    primary = {
        "nvidia_nim": "nvidia",
        "netmind_nim": "netmind",
    }.get(normalized, normalized)
    candidates: List[str] = []
    for candidate in (primary, normalized, token):
        value = str(candidate or "").strip().lower()
        if value and value not in candidates:
            candidates.append(value)
    return candidates


def read_auth_state(provider_id: str) -> Dict[str, Any]:
    """Read the OpenCode auth state for a provider, including disconnect state."""
    try:
        path = auth_json_path()
        if not os.path.isfile(path):
            return {"present": False, "disconnected": False, "token": ""}
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for candidate in auth_provider_candidates(provider_id):
            entry = data.get(candidate)
            if not isinstance(entry, dict):
                continue
            auth_type = str(entry.get("type", "")).strip()
            token = ""
            if auth_type in {"api", "wellknown"}:
                token = str(entry.get("key", "")).strip()
            elif auth_type == "oauth":
                token = str(entry.get("access", "")).strip()
            return {
                "present": True,
                "disconnected": bool(entry.get("disconnected", False)),
                "type": auth_type,
                "token": token,
                "access": str(entry.get("access", "")).strip(),
                "refresh": str(entry.get("refresh", "")).strip(),
                "expires": int(entry.get("expires", 0) or 0),
                "account_id": str(entry.get("accountId", "")).strip(),
            }
    except Exception:
        pass
    return {
        "present": False,
        "disconnected": False,
        "type": "",
        "token": "",
        "access": "",
        "refresh": "",
        "expires": 0,
        "account_id": "",
    }


def write_auth_entry(provider_id: str, entry: Dict[str, Any]) -> None:
    path = auth_json_path()
    auth_dir = os.path.dirname(path)
    if auth_dir:
        os.makedirs(auth_dir, exist_ok=True)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data[str(provider_id).strip().lower()] = entry
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def refresh_openai_oauth(auth_state: Dict[str, Any]) -> Dict[str, Any]:
    refresh_token = str(auth_state.get("refresh", "") or "").strip()
    if not refresh_token:
        return auth_state

    response = requests.post(
        f"{OPENAI_OAUTH_ISSUER}/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": OPENAI_OAUTH_CLIENT_ID,
        },
        timeout=20,
    )
    response.raise_for_status()
    tokens = response.json() if response.content else {}
    next_state = {
        "type": "oauth",
        "refresh": str(tokens.get("refresh_token") or refresh_token).strip(),
        "access": str(
            tokens.get("access_token") or auth_state.get("access") or ""
        ).strip(),
        "expires": int(time.time() * 1000)
        + int(tokens.get("expires_in") or 3600) * 1000,
        "accountId": str(
            auth_state.get("account_id") or auth_state.get("accountId") or ""
        ).strip(),
        "disconnected": False,
    }
    write_auth_entry("openai", next_state)
    return {
        "present": True,
        "disconnected": False,
        "type": "oauth",
        "token": next_state["access"],
        "access": next_state["access"],
        "refresh": next_state["refresh"],
        "expires": next_state["expires"],
        "account_id": next_state["accountId"],
    }


def read_auth_key(provider_id: str) -> str:
    auth = read_auth_state(provider_id)
    if bool(auth.get("disconnected")):
        return ""
    return str(auth.get("token", "") or "").strip()


def resolve_provider_key(
    provider_id: str,
    *env_values: Any,
    legacy_key: Any = "",
) -> str:
    for value in env_values:
        token = str(value or "").strip()
        if token:
            return token

    auth = read_auth_state(provider_id)
    if bool(auth.get("present")):
        if bool(auth.get("disconnected")):
            return ""
        return str(auth.get("token", "") or "").strip()

    return str(legacy_key or "").strip()


def normalize_provider_id(provider_id: Any) -> str:
    token = str(provider_id or "").strip().lower()
    if not token:
        return ""
    return PROVIDER_ID_ALIASES.get(token, token)
