"""Dev-only Ultimate access profile for Create / high-authority local work.

Ultimate is a master authority switch: when active it materializes full tool
permissions, network, cost auto-approve, and related Create-side gates.

Publish / production must never honor this profile even if the stored flag is on.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Mapping, MutableMapping, Optional

ULTIMATE_ACCESS_PATH = "plugin.tools.ultimate_access"

# Ultimate = unlimited Dev: access envelope plus Don't Stop, full capability
# selection, and letter-kit power. God/parent/child structure stays user-owned.
ULTIMATE_AUTO_APPROVE_USD = 1_000_000.0
ULTIMATE_ASK_USER_OVER_USD = 1_000_000.0
ULTIMATE_SESSION_BUDGET_USD = 1_000_000.0
ULTIMATE_SANDBOX_TIMEOUT_SECONDS = 600
ULTIMATE_SANDBOX_MEMORY_MB = 2048
ULTIMATE_CAPABILITY_SELECTION = [
    "use_existing_tools",
    "create_tools",
    "use_store",
]


def _is_truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    token = str(value or "").strip().lower()
    return token in {"1", "true", "yes", "on"}


def _tools_payload(payload: Mapping[str, Any] | None) -> Dict[str, Any]:
    if not isinstance(payload, Mapping):
        return {}
    plugin = payload.get("plugin")
    if not isinstance(plugin, Mapping):
        return {}
    tools = plugin.get("tools")
    return dict(tools) if isinstance(tools, Mapping) else {}


def is_ultimate_access_requested(payload: Mapping[str, Any] | None) -> bool:
    """True when the stored settings flag is on (ignores runtime mode)."""
    tools = _tools_payload(payload)
    return _is_truthy(tools.get("ultimate_access", False))


def _runtime_mode_blocks_ultimate() -> bool:
    """Publish / production must never grant Ultimate authority."""
    try:
        from harness.fora.backend.config.dynamic_env import (
            IS_PRODUCTION_DEPLOYMENT,
            active_runtime_mode,
        )
    except ImportError:
        return True

    if IS_PRODUCTION_DEPLOYMENT:
        return True
    try:
        mode = active_runtime_mode.get()
    except LookupError:
        mode = None
    if mode == "publish":
        return True

    env = str(os.getenv("JULIA_ENV", "")).strip().lower()
    return env in {"prod", "production"}


def is_ultimate_access_active(payload: Mapping[str, Any] | None) -> bool:
    """True when Ultimate should actually lift product gates right now."""
    if not is_ultimate_access_requested(payload):
        return False
    return not _runtime_mode_blocks_ultimate()


def apply_ultimate_access_profile(
    payload: MutableMapping[str, Any],
    *,
    force_active: Optional[bool] = None,
) -> bool:
    """Materialize full-power tool settings onto *payload* when Ultimate is active.

    Returns whether Ultimate was applied.
    """
    plugin = payload.get("plugin")
    if not isinstance(plugin, dict):
        plugin = {}
        payload["plugin"] = plugin
    tools = plugin.get("tools")
    if not isinstance(tools, dict):
        tools = {}
        plugin["tools"] = tools

    requested = _is_truthy(tools.get("ultimate_access", False))
    tools["ultimate_access"] = bool(requested)

    active = is_ultimate_access_active(payload)
    if force_active is not None:
        active = active and bool(force_active)

    if not active:
        return False

    tools["ultimate_access"] = True
    tools["permissions"] = {"*": "allow"}
    tools["sandbox_allow_network"] = True
    tools["enabled_tools"] = ["all"]
    tools["tool_confirmation"] = "auto"
    tools["capability_selection"] = list(ULTIMATE_CAPABILITY_SELECTION)
    tools["auto_approve_under_usd"] = float(ULTIMATE_AUTO_APPROVE_USD)
    tools["ask_user_over_usd"] = float(ULTIMATE_ASK_USER_OVER_USD)
    try:
        current_budget = float(tools.get("session_budget_usd", 0) or 0)
    except Exception:
        current_budget = 0.0
    tools["session_budget_usd"] = max(current_budget, float(ULTIMATE_SESSION_BUDGET_USD))
    try:
        current_timeout = int(tools.get("sandbox_timeout_seconds") or 0)
    except (TypeError, ValueError):
        current_timeout = 0
    tools["sandbox_timeout_seconds"] = max(current_timeout, int(ULTIMATE_SANDBOX_TIMEOUT_SECONDS))
    try:
        current_memory = int(tools.get("sandbox_memory_mb") or 0)
    except (TypeError, ValueError):
        current_memory = 0
    tools["sandbox_memory_mb"] = max(current_memory, int(ULTIMATE_SANDBOX_MEMORY_MB))
    loop = plugin.get("loop")
    if not isinstance(loop, dict):
        loop = {}
        plugin["loop"] = loop
    loop["dont_stop"] = True

    return True


def clamp_ultimate_for_publish(payload: MutableMapping[str, Any]) -> None:
    """Force Ultimate off for publish/production request contexts."""
    if not _runtime_mode_blocks_ultimate():
        return
    plugin = payload.get("plugin")
    if not isinstance(plugin, dict):
        return
    tools = plugin.get("tools")
    if not isinstance(tools, dict):
        return
    tools["ultimate_access"] = False
    if tools.get("permissions") == {"*": "allow"}:
        tools.pop("permissions", None)
    tools["sandbox_allow_network"] = False
    if tools.get("enabled_tools") == ["all"]:
        tools["enabled_tools"] = []
    if tools.get("tool_confirmation") == "auto":
        tools["tool_confirmation"] = "ask"
    tools.pop("capability_selection", None)
    tools.pop("auto_approve_under_usd", None)
    tools.pop("ask_user_over_usd", None)
    loop = plugin.get("loop")
    if isinstance(loop, dict):
        loop["dont_stop"] = False
