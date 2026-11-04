"""Settings service."""

from __future__ import annotations

import copy
from typing import Any, Dict, Set

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.persistence_service import PersistenceService


def _deep_merge(target: Dict[str, Any], patch: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(target)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _sync_agent_settings(runtime: Any) -> None:
    payload = runtime.settings_registry.load()
    runtime.agent_manager.update_config(**runtime.settings_registry.to_legacy(payload))


LEGACY_SETTING_KEYS: Set[str] = {
    "font_family",
    "font_family_content",
    "font_family_code",
    "font_size",
    "font_size_query",
    "font_size_response",
    "accent_color",
    "theme",
    "model",
    "nvidia_api_key",
    "nvidia_base_url",
    "netmind_api_key",
    "netmind_base_url",
    "openai_api_key",
    "openai_base_url",
    "anthropic_api_key",
    "anthropic_base_url",
    "groq_api_key",
    "groq_base_url",
    "mistral_api_key",
    "mistral_base_url",
    "openrouter_api_key",
    "openrouter_base_url",
    "xai_api_key",
    "xai_base_url",
    "together_api_key",
    "together_base_url",
    "cliproxyapi_api_key",
    "cliproxyapi_base_url",
    "grok_build_base_url",
    "grok_build_reasoning_effort",
    "agent_model_presets",
    "agent_routing_mode",
    "agent_active_model",
    "agent_enabled_tools",
    "permission",
    "compaction",
    "mcp",
    "agent",
}


def _normalize_permission_values(payload: Dict[str, Any]) -> None:
    plugin_payload = payload.get("plugin")
    if not isinstance(plugin_payload, dict):
        return
    tools_payload = plugin_payload.get("tools")
    if not isinstance(tools_payload, dict):
        return
    permissions = tools_payload.get("permissions")
    if not isinstance(permissions, dict):
        return
    for key, value in list(permissions.items()):
        token = str(value).strip().lower()
        permissions[key] = token if token in {"allow", "ask", "deny"} else "ask"


def _apply_ultimate_access_policy(payload: Dict[str, Any]) -> None:
    """Materialize Ultimate when allowed; force-off under publish/production."""
    from system.settings.ultimate_access import (
        apply_ultimate_access_profile,
        clamp_ultimate_for_publish,
    )

    clamp_ultimate_for_publish(payload)
    apply_ultimate_access_profile(payload)


class SettingsService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()

    @staticmethod
    def _runtime(user_id: str | None = None) -> Any:
        token = str(user_id or "").strip()
        return get_runtime(user_id=token or None)

    def get_settings(self, user_id: str) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
        with runtime.lock:
            defaults = runtime.settings_registry.load()
            stored = self.persistence.get_user_settings(user_id)
            merged = (
                _deep_merge(defaults, stored) if isinstance(stored, dict) else defaults
            )
            # Normalize for the active runtime mode (Ultimate materializes only in Dev).
            try:
                return runtime.settings_registry._normalize(copy.deepcopy(merged))
            except Exception:
                payload = copy.deepcopy(merged)
                _normalize_permission_values(payload)
                _apply_ultimate_access_policy(payload)
                return payload

    def get_schema(self) -> Dict[str, Any]:
        runtime = self._runtime()
        with runtime.lock:
            runtime.plugin_manager.discover()
            return {"schema": runtime.plugin_manager.get_settings_schema()}

    def update_settings(self, user_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(changes, dict):
            raise ValueError("settings payload must be an object.")

        runtime = self._runtime(user_id)
        with runtime.lock:
            defaults = runtime.settings_registry.load()
            stored = self.persistence.get_user_settings(user_id)
            current = (
                _deep_merge(defaults, stored) if isinstance(stored, dict) else defaults
            )
            contains_legacy_shape = any(key in LEGACY_SETTING_KEYS for key in changes)
            if contains_legacy_shape:
                merged = runtime.settings_registry.merge_legacy(changes, base=current)
            else:
                merged = _deep_merge(current, changes)
            _normalize_permission_values(merged)
            _apply_ultimate_access_policy(merged)
            runtime.settings_registry.save(merged)
            self.persistence.set_user_settings(user_id, merged)
            _sync_agent_settings(runtime)
            return merged

    def reset_settings(self, user_id: str) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
        with runtime.lock:
            payload = runtime.settings_registry.default_payload()
            runtime.settings_registry.save(payload)
            self.persistence.set_user_settings(user_id, payload)
            _sync_agent_settings(runtime)
            return payload

