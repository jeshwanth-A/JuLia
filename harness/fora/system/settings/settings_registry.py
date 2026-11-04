"""Schema-aware settings store with legacy migration."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from system import CapabilityEnvelope
from system.contracts.runtime_axes_v1 import (
    DEFAULT_CAPABILITY_SELECTION,
    DEFAULT_CONTROL_POLICY,
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.kernel.paths import USER_SETTINGS_ROOT, ensure_canonical_roots


class SettingsRegistry:
    """Loads, migrates, and stores JuLia settings."""

    DEFAULT_ACTIVE_MODEL = "grok-4.5"
    DEFAULT_ROUTING_MODEL_TOKEN = "cliproxyapi/grok-4.5"
    DEFAULT_ACTIVE_PROVIDERS = ["cliproxyapi", "openai", "nvidia_nim"]
    GENERIC_OPENAI_COMPATIBLE_PROVIDER_SETTINGS = (
        "groq",
        "mistral",
        "openrouter",
        "xai",
        "together",
        "tokenharbor",
        "cliproxyapi",
    )
    LEGACY_MODEL_ALIASES: Dict[str, str] = {}
    SUPPORTED_PROVIDER_SETTINGS = (
        "nvidia_nim",
        "netmind_nim",
        "openai",
        "anthropic",
        *GENERIC_OPENAI_COMPATIBLE_PROVIDER_SETTINGS,
    )
    DEFAULT_MODEL_PRESETS: Dict[str, str] = {
        "quick": "gpt-5-mini",
        "design": "gpt-5",
        "tools": "gpt-5",
        "reasoning": "gpt-5",
        "codegen": "gpt-5",
    }
    DEFAULT_TASK_ROUTING_HEADINGS: List[Dict[str, str]] = [
        {"name": "Frontend", "default_model": DEFAULT_ROUTING_MODEL_TOKEN},
        {"name": "Backend", "default_model": DEFAULT_ROUTING_MODEL_TOKEN},
        {"name": "Architecture", "default_model": DEFAULT_ROUTING_MODEL_TOKEN},
        {"name": "Threads", "default_model": DEFAULT_ROUTING_MODEL_TOKEN},
        {"name": "Artifacts", "default_model": DEFAULT_ROUTING_MODEL_TOKEN},
    ]
    CORE_DEFAULTS: Dict[str, Any] = {
        "font_family": "Sono",
        "font_family_content": "Roboto Mono",
        "font_family_code": "Roboto Mono",
        "font_size": 18,
        "font_size_query": 18,
        "font_size_response": 18,
        "accent_color": "#4e9ec7",
        "theme": "julia",
    }

    BASE_PLUGIN_IDS: List[str] = [
        "base-tools",
        "base-models",
        "base-memory",
        "base-router",
        "base-loop",
        "base-providers",
        "github",
        "preset-default",
        "preset-power-user",
        "preset-beginner",
        "preset-cost-saver",
        "preset-quality",
    ]
    SECRET_FIELD_HINTS = (
        "secret",
        "password",
        "token",
        "apikey",
        "api_key",
    )
    AGENT_CAPABILITY_DEFAULTS: Dict[str, bool] = CapabilityEnvelope().to_dict(
        include_custom=False
    )
    AGENT_SETTINGS_DEFAULTS: Dict[str, Any] = {
        "entries": {},
    }

    def __init__(self, path: Optional[Path] = None):
        ensure_canonical_roots()
        default_path = USER_SETTINGS_ROOT / "settings.json"
        self.path = Path(path) if path is not None else default_path

    @classmethod
    def model_preset_defaults(cls) -> Dict[str, str]:
        defaults = dict(cls.DEFAULT_MODEL_PRESETS)
        raw = str(os.getenv("JULIA_DEFAULT_MODEL_PRESETS", "")).strip()
        if not raw:
            return defaults
        try:
            parsed = json.loads(raw)
        except Exception:
            return defaults
        if not isinstance(parsed, dict):
            return defaults
        for key in defaults:
            value = str(parsed.get(key, "")).strip()
            if value:
                defaults[key] = value
        return defaults

    @classmethod
    def default_payload(cls) -> Dict[str, Any]:
        return {
            "core": {
                "font_family": cls.CORE_DEFAULTS["font_family"],
                "font_family_content": cls.CORE_DEFAULTS["font_family_content"],
                "font_family_code": cls.CORE_DEFAULTS["font_family_code"],
                "font_size": cls.CORE_DEFAULTS["font_size"],
                "font_size_query": cls.CORE_DEFAULTS["font_size_query"],
                "font_size_response": cls.CORE_DEFAULTS["font_size_response"],
                "accent_color": cls.CORE_DEFAULTS["accent_color"],
                "theme": cls.CORE_DEFAULTS["theme"],
            },
            "security": {
                "email_otp_on_login": False,
                "signup_email_otp_required": True,
            },
            "plugins": {
                "enabled": list(cls.BASE_PLUGIN_IDS),
                "disabled": [],
                "active_preset": "preset-default",
            },
            "agent_capabilities": dict(cls.AGENT_CAPABILITY_DEFAULTS),
            "agent_settings": copy.deepcopy(cls.AGENT_SETTINGS_DEFAULTS),
            "plugin": {
                "tools": {
                    "tool_mode": "function_calling",
                    "max_iterations": 5,
                    "tool_confirmation": "tiered",
                    "auto_test_on_param_change": False,
                    "self_correct": True,
                    "include_viewport": True,
                    "summarize_memory": True,
                    "enabled_tools": ["all"],
                    "session_budget_usd": 10.0,
                    "auto_approve_under_usd": 0.10,
                    "ask_user_over_usd": 5.0,
                    "sandbox_timeout_seconds": 30,
                    "sandbox_memory_mb": 512,
                    "sandbox_allow_network": False,
                    "ultimate_access": False,
                    "permissions": {"*": "ask"},
                    "compaction": {
                        "auto": True,
                        "reserved": 2048,
                    },
                    "mcp_servers": {},
                    "agent_model_overrides": {},
                    "capability_selection": ["use_existing_tools", "create_tools"],
                },
                "memory": {
                    "strategy": "summarized",
                    "window_size": 20,
                    "cross_session": True,
                },
                "router": {
                    "mode": "manual",
                    "active_model": cls.DEFAULT_ACTIVE_MODEL,
                    "presets": cls.model_preset_defaults(),
                },
                "loop": {
                    "active": "react",
                    "control_policy": "forge_chooses",
                    "continuation_mode": "reply_once",
                    "agent_structure": "child",
                    "access_scope": "project",
                    "memory_scope": "project",
                    "work_mode": "build",
                    "complete_timeout_seconds": 300,
                    "show_thinking": True,
                    "show_token_usage": True,
                    "thinking_display": "collapsible",
                    "planning_for_complex": True,
                    "routing_headings": copy.deepcopy(
                        cls.DEFAULT_TASK_ROUTING_HEADINGS
                    ),
                    "model_availability": {
                        "parent": [],
                        "child": [],
                        "parent_specializations": {},
                        "child_specializations": {},
                    },
                },
                "providers": {
                    "active": list(cls.DEFAULT_ACTIVE_PROVIDERS),
                    "nvidia_nim": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "netmind_nim": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "openai": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "anthropic": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "groq": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "mistral": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "openrouter": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "xai": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "together": {
                        "api_key": "",
                        "base_url": "",
                    },
                    "tokenharbor": {
                        "api_key": "",
                        "base_url": "https://tokenharbor.ai/v1",
                    },
                    "cliproxyapi": {
                        "api_key": "sk-dummy",
                        "base_url": "http://127.0.0.1:8317/v1",
                    },
                },
            },
        }

    @classmethod
    def default_legacy(cls) -> Dict[str, Any]:
        return cls._payload_to_legacy(cls.default_payload())

    @classmethod
    def view_settings_snapshot(
        cls, payload: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        source = payload if isinstance(payload, dict) else cls.default_payload()
        thinking_display = (
            str(
                cls.get_payload_value(
                    source, "plugin.loop.thinking_display", "collapsible"
                )
            )
            .strip()
            .lower()
        )
        if thinking_display not in {"collapsible", "expanded", "hidden"}:
            thinking_display = "collapsible"
        return {
            "core": {
                "theme": str(
                    cls.get_payload_value(
                        source, "core.theme", cls.CORE_DEFAULTS["theme"]
                    )
                ).strip()
                or str(cls.CORE_DEFAULTS["theme"]),
            },
            "loop": {
                "show_thinking": bool(
                    cls.get_payload_value(source, "plugin.loop.show_thinking", True)
                ),
                "thinking_display": thinking_display,
            },
            "tools": {
                "include_viewport": bool(
                    cls.get_payload_value(source, "plugin.tools.include_viewport", True)
                ),
            },
        }

    def load(self) -> Dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)

        raw: Dict[str, Any] = {}
        unreadable = False
        if self.path.exists():
            try:
                candidate = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(candidate, dict):
                    raw = candidate
            except Exception:
                raw = {}
                unreadable = True

        payload = self._normalize(self._migrate(raw))
        if not unreadable and (not self.path.exists() or raw != payload):
            self.save(payload)
        return payload

    def save(self, payload: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        normalized = self._normalize(payload)
        self.path.write_text(json.dumps(normalized, indent=2), encoding="utf-8")

    def to_legacy(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        source = payload if payload is not None else self.load()
        normalized = self._normalize(source)
        return self._payload_to_legacy(normalized)

    def merge_legacy(
        self,
        legacy: Dict[str, Any],
        *,
        base: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        target = copy.deepcopy(
            base if isinstance(base, dict) else self.default_payload()
        )
        if not isinstance(legacy, dict):
            return self._normalize(target)

        # Core UI settings
        if "font_family" in legacy:
            self.set_payload_value(
                target, "core.font_family", str(legacy["font_family"])
            )
        if "font_family_content" in legacy:
            self.set_payload_value(
                target, "core.font_family_content", str(legacy["font_family_content"])
            )
        if "font_family_code" in legacy:
            self.set_payload_value(
                target, "core.font_family_code", str(legacy["font_family_code"])
            )
        if "font_size" in legacy:
            self.set_payload_value(
                target,
                "core.font_size",
                self._to_int(legacy["font_size"], fallback=18, minimum=8, maximum=30),
            )
        if "font_size_query" in legacy:
            self.set_payload_value(
                target,
                "core.font_size_query",
                self._to_int(legacy["font_size_query"], fallback=18, minimum=8, maximum=30),
            )
        if "font_size_response" in legacy:
            self.set_payload_value(
                target,
                "core.font_size_response",
                self._to_int(legacy["font_size_response"], fallback=18, minimum=8, maximum=30),
            )
        if "accent_color" in legacy:
            self.set_payload_value(
                target, "core.accent_color", str(legacy["accent_color"])
            )
        if "theme" in legacy:
            self.set_payload_value(target, "core.theme", str(legacy["theme"]))

        # Router + model
        active_model = str(
            legacy.get("agent_active_model", legacy.get("model", ""))
        ).strip()
        if active_model:
            self.set_payload_value(target, "plugin.router.active_model", active_model)

        if "agent_routing_mode" in legacy:
            mode = str(legacy.get("agent_routing_mode", "manual")).strip().lower()
            self.set_payload_value(
                target,
                "plugin.router.mode",
                "automatic" if mode == "automatic" else "manual",
            )

        presets = legacy.get("agent_model_presets")
        if isinstance(presets, dict):
            merged = self.model_preset_defaults()
            current = self.get_payload_value(target, "plugin.router.presets", {})
            if isinstance(current, dict):
                merged.update(
                    {
                        str(k).strip().lower(): str(v).strip()
                        for k, v in current.items()
                        if str(k).strip() and str(v).strip()
                    }
                )
            for key, value in presets.items():
                token = str(key).strip().lower()
                model_id = str(value).strip()
                if token in merged and model_id:
                    merged[token] = model_id
            self.set_payload_value(target, "plugin.router.presets", merged)

        # Provider credentials
        if "nvidia_api_key" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.nvidia_nim.api_key",
                str(legacy.get("nvidia_api_key", "")).strip(),
            )
        if "nvidia_base_url" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.nvidia_nim.base_url",
                str(legacy.get("nvidia_base_url", "")).strip(),
            )
        if "netmind_api_key" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.netmind_nim.api_key",
                str(legacy.get("netmind_api_key", "")).strip(),
            )
        if "netmind_base_url" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.netmind_nim.base_url",
                str(legacy.get("netmind_base_url", "")).strip(),
            )
        if "openai_api_key" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.openai.api_key",
                str(legacy.get("openai_api_key", "")).strip(),
            )
        if "openai_base_url" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.openai.base_url",
                str(legacy.get("openai_base_url", "")).strip(),
            )
        if "anthropic_api_key" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.anthropic.api_key",
                str(legacy.get("anthropic_api_key", "")).strip(),
            )
        if "anthropic_base_url" in legacy:
            self.set_payload_value(
                target,
                "plugin.providers.anthropic.base_url",
                str(legacy.get("anthropic_base_url", "")).strip(),
            )
        for provider_id in self.GENERIC_OPENAI_COMPATIBLE_PROVIDER_SETTINGS:
            api_key_legacy_key = f"{provider_id}_api_key"
            base_url_legacy_key = f"{provider_id}_base_url"
            if api_key_legacy_key in legacy:
                self.set_payload_value(
                    target,
                    f"plugin.providers.{provider_id}.api_key",
                    str(legacy.get(api_key_legacy_key, "")).strip(),
                )
            if base_url_legacy_key in legacy:
                self.set_payload_value(
                    target,
                    f"plugin.providers.{provider_id}.base_url",
                    str(legacy.get(base_url_legacy_key, "")).strip(),
                )

        # Tool/runtime behavior
        tool_map = {
            "agent_tool_mode": ("plugin.tools.tool_mode", str),
            "agent_max_iterations": ("plugin.tools.max_iterations", self._to_int),
            "agent_auto_test": ("plugin.tools.auto_test_on_param_change", bool),
            "agent_self_correct": ("plugin.tools.self_correct", bool),
            "agent_include_viewport": ("plugin.tools.include_viewport", bool),
            "agent_summarize_memory": ("plugin.tools.summarize_memory", bool),
            "agent_budget_limit": ("plugin.tools.session_budget_usd", self._to_float),
            "agent_auto_approve_usd": (
                "plugin.tools.auto_approve_under_usd",
                self._to_float,
            ),
            "agent_ask_user_over_usd": (
                "plugin.tools.ask_user_over_usd",
                self._to_float,
            ),
            "agent_sandbox_timeout_seconds": (
                "plugin.tools.sandbox_timeout_seconds",
                self._to_int,
            ),
            "agent_sandbox_memory_mb": ("plugin.tools.sandbox_memory_mb", self._to_int),
            "agent_sandbox_allow_network": ("plugin.tools.sandbox_allow_network", bool),
        }
        for source_key, (target_key, caster) in tool_map.items():
            if source_key not in legacy:
                continue
            raw = legacy[source_key]
            if caster is self._to_int:
                value = caster(raw, fallback=0)
            elif caster is self._to_float:
                value = caster(raw, fallback=0.0)
            else:
                value = caster(raw)
            self.set_payload_value(target, target_key, value)

        enabled_tools = legacy.get("agent_enabled_tools")
        if isinstance(enabled_tools, list) and enabled_tools:
            normalized_tools = [
                str(item).strip() for item in enabled_tools if str(item).strip()
            ]
            if normalized_tools:
                self.set_payload_value(
                    target, "plugin.tools.enabled_tools", normalized_tools
                )

        permissions = legacy.get("permission")
        if isinstance(permissions, dict):
            self.set_payload_value(
                target,
                "plugin.tools.permissions",
                copy.deepcopy(permissions),
            )

        compaction = legacy.get("compaction")
        if isinstance(compaction, dict):
            self.set_payload_value(
                target,
                "plugin.tools.compaction",
                copy.deepcopy(compaction),
            )

        mcp = legacy.get("mcp")
        if isinstance(mcp, dict):
            self.set_payload_value(
                target,
                "plugin.tools.mcp_servers",
                copy.deepcopy(mcp),
            )

        agent_overrides = legacy.get("agent")
        if isinstance(agent_overrides, dict):
            normalized_overrides: Dict[str, str] = {}
            for agent_name, config in agent_overrides.items():
                if not isinstance(config, dict):
                    continue
                model_id = str(config.get("model", "")).strip()
                agent_id = str(agent_name).strip()
                if agent_id and model_id:
                    normalized_overrides[agent_id] = model_id
            if normalized_overrides:
                self.set_payload_value(
                    target,
                    "plugin.tools.agent_model_overrides",
                    normalized_overrides,
                )

        compaction_auto = bool(
            self.get_payload_value(target, "plugin.tools.compaction.auto", True)
        )
        summarize = bool(
            self.get_payload_value(target, "plugin.tools.summarize_memory", True)
        ) and compaction_auto
        self.set_payload_value(target, "plugin.tools.summarize_memory", summarize)
        self.set_payload_value(
            target,
            "plugin.memory.strategy",
            "summarized" if summarize else "sliding_window",
        )

        # Existing structured settings should merge in without dropping unknown keys.
        plugins_payload = legacy.get("plugins")
        if isinstance(plugins_payload, dict):
            for key in ("enabled", "disabled", "active_preset"):
                if key in plugins_payload:
                    self.set_payload_value(
                        target,
                        f"plugins.{key}",
                        copy.deepcopy(plugins_payload[key]),
                    )

        return self._normalize(target)

    def get(self, key: str, default: Any = None) -> Any:
        payload = self.load()
        return self.get_payload_value(payload, key, default)

    def set(self, key: str, value: Any) -> None:
        payload = self.load()
        self.set_payload_value(payload, key, value)
        self.save(payload)

    def apply_overrides(
        self,
        payload: Dict[str, Any],
        overrides: Dict[str, Any],
    ) -> Dict[str, Any]:
        target = copy.deepcopy(payload)
        if not isinstance(overrides, dict):
            return self._normalize(target)
        for key, value in overrides.items():
            dotted = str(key).strip()
            if not dotted:
                continue
            self.set_payload_value(target, dotted, value)
        return self._normalize(target)

    @classmethod
    def parse_settings_ref(cls, settings_ref: str) -> List[str]:
        token = str(settings_ref or "").strip()
        if not token:
            raise ValueError("settings_ref is required")
        prefix = "settings://"
        if not token.startswith(prefix):
            raise ValueError("settings_ref must start with settings://")
        raw_path = token[len(prefix) :].strip().strip("/")
        segments = [
            segment.strip() for segment in raw_path.split("/") if segment.strip()
        ]
        if not segments:
            raise ValueError("settings_ref must include at least one path segment")
        invalid = [
            segment
            for segment in segments
            if re.fullmatch(r"[A-Za-z0-9_.-]+", segment) is None
        ]
        if invalid:
            raise ValueError(
                "settings_ref contains invalid path segments: "
                + ", ".join(sorted(invalid))
            )
        return segments

    @classmethod
    def settings_ref_key(cls, settings_ref: str) -> str:
        segments = cls.parse_settings_ref(settings_ref)
        return "agent_settings.entries/" + "/".join(segments)

    def get_settings_by_ref(
        self,
        settings_ref: str,
        default: Any = None,
    ) -> Any:
        payload = self.load()
        segments = self.parse_settings_ref(settings_ref)
        node: Any = self.get_payload_value(payload, "agent_settings.entries", {})
        for segment in segments:
            if not isinstance(node, dict) or segment not in node:
                return copy.deepcopy(default)
            node = node[segment]
        return copy.deepcopy(node)

    def put_settings_by_ref(
        self,
        settings_ref: str,
        value: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not isinstance(value, dict):
            raise ValueError("settings payload must be an object")
        payload = self.load()
        segments = self.parse_settings_ref(settings_ref)
        node = self.get_payload_value(payload, "agent_settings.entries", {})
        if not isinstance(node, dict):
            node = {}
            self.set_payload_value(payload, "agent_settings.entries", node)
        cursor = node
        for segment in segments[:-1]:
            child = cursor.get(segment)
            if not isinstance(child, dict):
                child = {}
                cursor[segment] = child
            cursor = child
        cursor[segments[-1]] = copy.deepcopy(value)
        self.save(payload)
        return copy.deepcopy(value)

    def delete_settings_by_ref(self, settings_ref: str) -> bool:
        payload = self.load()
        segments = self.parse_settings_ref(settings_ref)
        node: Any = self.get_payload_value(payload, "agent_settings.entries", {})
        if not isinstance(node, dict):
            return False
        for segment in segments[:-1]:
            if not isinstance(node, dict) or segment not in node:
                return False
            node = node[segment]
        if not isinstance(node, dict):
            return False
        removed = node.pop(segments[-1], None)
        if removed is None:
            return False
        self.save(payload)
        return True

    @staticmethod
    def get_payload_value(
        payload: Dict[str, Any], key: str, default: Any = None
    ) -> Any:
        if not isinstance(payload, dict):
            return default
        node: Any = payload
        for token in str(key).split("."):
            part = token.strip()
            if not part:
                continue
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    @staticmethod
    def set_payload_value(payload: Dict[str, Any], key: str, value: Any) -> None:
        if not isinstance(payload, dict):
            return
        parts = [part.strip() for part in str(key).split(".") if part.strip()]
        if not parts:
            return
        node: Dict[str, Any] = payload
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = value

    @classmethod
    def is_secret_setting_key(cls, key: str) -> bool:
        tokens = [part.strip().lower() for part in str(key).split(".") if part.strip()]
        for token in tokens:
            normalized = token.replace("-", "_")
            if any(hint in normalized for hint in cls.SECRET_FIELD_HINTS):
                return True
        return False

    @classmethod
    def redact_for_logging(cls, value: Any, key: str = "") -> Any:
        if cls.is_secret_setting_key(key):
            return "***REDACTED***"
        if isinstance(value, dict):
            redacted: Dict[str, Any] = {}
            for child_key, child_value in value.items():
                token = str(child_key).strip()
                child_path = f"{key}.{token}" if key else token
                redacted[child_key] = cls.redact_for_logging(child_value, child_path)
            return redacted
        if isinstance(value, list):
            return [cls.redact_for_logging(item, key) for item in value]
        return value

    def _migrate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        migrated = copy.deepcopy(payload) if isinstance(payload, dict) else {}
        if (
            isinstance(migrated.get("core"), dict)
            and isinstance(migrated.get("plugin"), dict)
            and isinstance(migrated.get("plugins"), dict)
        ):
            legacy_attachments = migrated.pop("agent_attachments", None)
            if isinstance(legacy_attachments, dict) and not isinstance(
                migrated.get("agent_settings"),
                dict,
            ):
                legacy_settings = legacy_attachments.get("settings")
                migrated["agent_settings"] = {
                    "entries": copy.deepcopy(legacy_settings)
                    if isinstance(legacy_settings, dict)
                    else {},
                }
            return migrated
        return self.merge_legacy(migrated, base=self.default_payload())

    def _normalize(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        target = copy.deepcopy(self.default_payload())

        if not isinstance(payload, dict):
            return target

        for root_key in ("core", "security", "plugins", "plugin"):
            incoming = payload.get(root_key)
            if isinstance(incoming, dict):
                self._deep_merge(target[root_key], incoming)
        incoming_caps = payload.get("agent_capabilities")
        if isinstance(incoming_caps, dict):
            self._deep_merge(target["agent_capabilities"], incoming_caps)
        incoming_agent_settings = payload.get("agent_settings")
        if isinstance(incoming_agent_settings, dict):
            self._deep_merge(target["agent_settings"], incoming_agent_settings)
        incoming_attachments = payload.get("agent_attachments")
        if isinstance(incoming_attachments, dict):
            legacy_settings = incoming_attachments.get("settings")
            if isinstance(legacy_settings, dict):
                self._deep_merge(target["agent_settings"]["entries"], legacy_settings)

        # Plugins state
        enabled = self._string_list(
            self.get_payload_value(target, "plugins.enabled", [])
        )
        disabled = self._string_list(
            self.get_payload_value(target, "plugins.disabled", [])
        )
        enabled = [item for item in enabled if item not in disabled]
        if not enabled:
            enabled = [item for item in self.BASE_PLUGIN_IDS if item not in disabled]
        self.set_payload_value(target, "plugins.enabled", enabled)
        self.set_payload_value(target, "plugins.disabled", disabled)
        preset = str(
            self.get_payload_value(target, "plugins.active_preset", "")
        ).strip()
        if not preset:
            preset = "preset-default"
        self.set_payload_value(target, "plugins.active_preset", preset)

        # Agent capabilities
        capability_payload = self.get_payload_value(target, "agent_capabilities", {})
        normalized_capabilities = dict(self.AGENT_CAPABILITY_DEFAULTS)
        if isinstance(capability_payload, dict):
            for key in normalized_capabilities:
                if key in capability_payload:
                    normalized_capabilities[key] = bool(capability_payload[key])
        target["agent_capabilities"] = normalized_capabilities

        agent_settings_payload = self.get_payload_value(target, "agent_settings", {})
        normalized_agent_settings = copy.deepcopy(self.AGENT_SETTINGS_DEFAULTS)
        if isinstance(agent_settings_payload, dict):
            entries = agent_settings_payload.get("entries")
            normalized_agent_settings["entries"] = (
                copy.deepcopy(entries) if isinstance(entries, dict) else {}
            )
        target["agent_settings"] = normalized_agent_settings

        # Core defaults
        font_family_default = str(self.CORE_DEFAULTS["font_family"])
        font_family_content_default = str(
            self.CORE_DEFAULTS.get("font_family_content", "Roboto Mono")
        )
        font_family_code_default = str(
            self.CORE_DEFAULTS.get("font_family_code", "Roboto Mono")
        )
        font_size_default = int(self.CORE_DEFAULTS["font_size"])
        font_size_query_default = int(self.CORE_DEFAULTS["font_size_query"])
        font_size_response_default = int(self.CORE_DEFAULTS["font_size_response"])
        accent_color_default = str(self.CORE_DEFAULTS["accent_color"])
        theme_default = str(self.CORE_DEFAULTS["theme"])
        self.set_payload_value(
            target,
            "core.font_family",
            str(
                self.get_payload_value(
                    target,
                    "core.font_family",
                    font_family_default,
                )
            )
            or font_family_default,
        )
        self.set_payload_value(
            target,
            "core.font_family_content",
            str(
                self.get_payload_value(
                    target,
                    "core.font_family_content",
                    font_family_content_default,
                )
            )
            or font_family_content_default,
        )
        self.set_payload_value(
            target,
            "core.font_family_code",
            str(
                self.get_payload_value(
                    target,
                    "core.font_family_code",
                    font_family_code_default,
                )
            )
            or font_family_code_default,
        )
        ui_font_size = self._to_int(
            self.get_payload_value(target, "core.font_size", font_size_default),
            fallback=font_size_default,
            minimum=8,
            maximum=30,
        )
        self.set_payload_value(target, "core.font_size", ui_font_size)
        query_raw = self.get_payload_value(target, "core.font_size_query", None)
        self.set_payload_value(
            target,
            "core.font_size_query",
            self._to_int(
                query_raw,
                fallback=ui_font_size if query_raw is None else font_size_query_default,
                minimum=8,
                maximum=30,
            ),
        )
        response_raw = self.get_payload_value(target, "core.font_size_response", None)
        self.set_payload_value(
            target,
            "core.font_size_response",
            self._to_int(
                response_raw,
                fallback=ui_font_size if response_raw is None else font_size_response_default,
                minimum=8,
                maximum=30,
            ),
        )
        self.set_payload_value(
            target,
            "core.accent_color",
            str(
                self.get_payload_value(
                    target,
                    "core.accent_color",
                    accent_color_default,
                )
            )
            or accent_color_default,
        )
        self.set_payload_value(
            target,
            "core.theme",
            str(self.get_payload_value(target, "core.theme", theme_default)).strip()
            or theme_default,
        )
        self.set_payload_value(
            target,
            "security.email_otp_on_login",
            bool(
                self.get_payload_value(
                    target,
                    "security.email_otp_on_login",
                    False,
                )
            ),
        )
        self.set_payload_value(
            target,
            "security.signup_email_otp_required",
            bool(
                self.get_payload_value(
                    target,
                    "security.signup_email_otp_required",
                    True,
                )
            ),
        )

        # Tool defaults
        self.set_payload_value(
            target,
            "plugin.tools.tool_mode",
            str(
                self.get_payload_value(
                    target, "plugin.tools.tool_mode", "function_calling"
                )
            ).strip()
            or "function_calling",
        )
        self.set_payload_value(
            target,
            "plugin.tools.max_iterations",
            self._to_int(
                self.get_payload_value(target, "plugin.tools.max_iterations", 5),
                fallback=5,
                minimum=1,
                maximum=20,
            ),
        )
        enabled_tools = self._string_list(
            self.get_payload_value(target, "plugin.tools.enabled_tools", ["all"])
        )
        self.set_payload_value(
            target, "plugin.tools.enabled_tools", enabled_tools or ["all"]
        )
        permissions_payload = self.get_payload_value(
            target, "plugin.tools.permissions", {"*": "ask"}
        )
        normalized_permissions: Dict[str, str] = {}
        if isinstance(permissions_payload, dict):
            for key, value in permissions_payload.items():
                tool_id = str(key).strip()
                mode = str(value).strip().lower()
                if not tool_id:
                    continue
                normalized_permissions[tool_id] = (
                    mode if mode in {"allow", "ask", "deny"} else "ask"
                )
        normalized_permissions.setdefault("*", "ask")
        self.set_payload_value(
            target, "plugin.tools.permissions", normalized_permissions
        )
        self.set_payload_value(
            target,
            "plugin.tools.ultimate_access",
            bool(self.get_payload_value(target, "plugin.tools.ultimate_access", False)),
        )

        self.set_payload_value(
            target,
            "plugin.tools.compaction.auto",
            bool(self.get_payload_value(target, "plugin.tools.compaction.auto", True)),
        )
        summarize = bool(
            self.get_payload_value(target, "plugin.tools.summarize_memory", True)
        ) and bool(self.get_payload_value(target, "plugin.tools.compaction.auto", True))
        self.set_payload_value(target, "plugin.tools.summarize_memory", summarize)
        self.set_payload_value(
            target,
            "plugin.memory.strategy",
            "summarized" if summarize else "sliding_window",
        )
        self.set_payload_value(
            target,
            "plugin.tools.compaction.reserved",
            self._to_int(
                self.get_payload_value(
                    target, "plugin.tools.compaction.reserved", 2048
                ),
                fallback=2048,
                minimum=0,
                maximum=200000,
            ),
        )

        mcp_servers = self.get_payload_value(target, "plugin.tools.mcp_servers", {})
        self.set_payload_value(
            target,
            "plugin.tools.mcp_servers",
            copy.deepcopy(mcp_servers) if isinstance(mcp_servers, dict) else {},
        )

        overrides = self.get_payload_value(
            target, "plugin.tools.agent_model_overrides", {}
        )
        normalized_overrides: Dict[str, str] = {}
        if isinstance(overrides, dict):
            for key, value in overrides.items():
                agent_id = str(key).strip()
                model_id = str(value).strip()
                if agent_id and model_id:
                    normalized_overrides[agent_id] = model_id
        self.set_payload_value(
            target,
            "plugin.tools.agent_model_overrides",
            normalized_overrides,
        )

        capability_selection_value = self.get_payload_value(
            target, "plugin.tools.capability_selection", None
        )
        legacy_execution_mode = self.get_payload_value(
            target, "plugin.tools.execution_mode", None
        )
        if (
            legacy_execution_mode is not None
            and capability_selection_value == list(DEFAULT_CAPABILITY_SELECTION)
        ):
            capability_selection_value = None
        capability_selection = normalize_capability_selection(
            capability_selection_value,
            legacy_execution_mode=legacy_execution_mode,
        )
        self.set_payload_value(
            target,
            "plugin.tools.capability_selection",
            capability_selection,
        )
        tools_payload = target.get("plugin", {}).get("tools")
        if isinstance(tools_payload, dict):
            tools_payload.pop("execution_mode", None)

        control_policy_value = self.get_payload_value(
            target, "plugin.loop.control_policy", None
        )
        legacy_query_mode = self.get_payload_value(target, "plugin.loop.query_mode", None)
        if legacy_query_mode is not None and control_policy_value == DEFAULT_CONTROL_POLICY:
            control_policy_value = None
        self.set_payload_value(
            target,
            "plugin.loop.control_policy",
            normalize_control_policy(control_policy_value or legacy_query_mode),
        )
        self.set_payload_value(
            target,
            "plugin.loop.continuation_mode",
            normalize_continuation_mode(
                self.get_payload_value(target, "plugin.loop.continuation_mode", None)
            ),
        )
        loop_payload = target.get("plugin", {}).get("loop")
        if isinstance(loop_payload, dict):
            loop_payload.pop("query_mode", None)
            loop_payload.pop("simple_message_mode", None)
            loop_payload.pop("show_irb", None)
            loop_payload.pop("show_response_interaction_bar", None)

        routing_headings_payload = self.get_payload_value(
            target,
            "plugin.loop.routing_headings",
            copy.deepcopy(self.DEFAULT_TASK_ROUTING_HEADINGS),
        )
        normalized_routing_headings: List[Dict[str, str]] = []
        seen_heading_names: set[str] = set()
        if isinstance(routing_headings_payload, list):
            for item in routing_headings_payload:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "") or "").strip()
                if not name:
                    continue
                key = name.lower()
                if key in seen_heading_names:
                    continue
                seen_heading_names.add(key)
                normalized_heading = {
                    "name": name,
                    "default_model": str(
                        item.get("default_model", "") or ""
                    ).strip(),
                }
                guidance = str(item.get("guidance", "") or "").strip()
                if guidance:
                    normalized_heading["guidance"] = guidance
                normalized_routing_headings.append(normalized_heading)
        if not normalized_routing_headings:
            normalized_routing_headings = copy.deepcopy(
                self.DEFAULT_TASK_ROUTING_HEADINGS
            )
        elif {"frontend", "backend", "architecture"}.issubset(
            seen_heading_names
        ):
            for default_heading in self.DEFAULT_TASK_ROUTING_HEADINGS:
                default_name = str(default_heading.get("name", "")).strip()
                default_key = default_name.lower()
                if not default_name or default_key in seen_heading_names:
                    continue
                seen_heading_names.add(default_key)
                normalized_routing_headings.append(copy.deepcopy(default_heading))
        self.set_payload_value(
            target,
            "plugin.loop.routing_headings",
            normalized_routing_headings,
        )

        raw_model_availability = self.get_payload_value(
            target,
            "plugin.loop.model_availability",
            {
                "parent": [],
                "child": [],
                "parent_specializations": {},
                "child_specializations": {},
            },
        )
        if not isinstance(raw_model_availability, dict):
            raw_model_availability = {}
        normalized_model_availability: Dict[str, Any] = {
            "parent": [],
            "child": [],
            "parent_specializations": {},
            "child_specializations": {},
        }
        for role_key in ("parent", "child"):
            role_raw = raw_model_availability.get(role_key)
            tokens: List[str] = []
            seen_tokens: set[str] = set()
            if isinstance(role_raw, list):
                for item in role_raw:
                    if isinstance(item, dict):
                        token = str(
                            item.get("model_token")
                            or item.get("model")
                            or item.get("token")
                            or ""
                        ).strip()
                    else:
                        token = str(item or "").strip()
                    if not token or token in seen_tokens:
                        continue
                    seen_tokens.add(token)
                    tokens.append(token)
            normalized_model_availability[role_key] = tokens
            specs_key = f"{role_key}_specializations"
            specs_raw = raw_model_availability.get(specs_key)
            specs_out: Dict[str, str] = {}
            if isinstance(specs_raw, dict):
                for model_token, text in specs_raw.items():
                    mt = str(model_token or "").strip()
                    st = str(text or "").strip()
                    if mt and st:
                        specs_out[mt] = st
            # Also accept specialization embedded in list objects
            if isinstance(role_raw, list):
                for item in role_raw:
                    if not isinstance(item, dict):
                        continue
                    mt = str(
                        item.get("model_token")
                        or item.get("model")
                        or item.get("token")
                        or ""
                    ).strip()
                    st = str(
                        item.get("specialization")
                        or item.get("guidance")
                        or item.get("heading")
                        or ""
                    ).strip()
                    if mt and st:
                        specs_out[mt] = st
            normalized_model_availability[specs_key] = specs_out
        self.set_payload_value(
            target,
            "plugin.loop.model_availability",
            normalized_model_availability,
        )

        # Router defaults
        mode = str(
            self.get_payload_value(target, "plugin.router.mode", "manual")
        ).strip()
        mode = "automatic" if mode == "automatic" else "manual"
        self.set_payload_value(target, "plugin.router.mode", mode)

        active_model = str(
            self.get_payload_value(
                target, "plugin.router.active_model", self.DEFAULT_ACTIVE_MODEL
            )
        ).strip()
        if not active_model:
            active_model = self.DEFAULT_ACTIVE_MODEL
        self.set_payload_value(target, "plugin.router.active_model", active_model)

        presets = self.get_payload_value(target, "plugin.router.presets", {})
        merged_presets = self.model_preset_defaults()
        if isinstance(presets, dict):
            for key, value in presets.items():
                token = str(key).strip().lower()
                model_id = str(value).strip()
                if token in merged_presets and model_id:
                    merged_presets[token] = model_id
        self.set_payload_value(target, "plugin.router.presets", merged_presets)

        nvidia_key = str(
            self.get_payload_value(target, "plugin.providers.nvidia_nim.api_key", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.nvidia_nim.api_key", nvidia_key
        )
        nvidia_base_url = str(
            self.get_payload_value(target, "plugin.providers.nvidia_nim.base_url", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.nvidia_nim.base_url", nvidia_base_url
        )
        netmind_key = str(
            self.get_payload_value(target, "plugin.providers.netmind_nim.api_key", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.netmind_nim.api_key", netmind_key
        )
        netmind_base_url = str(
            self.get_payload_value(target, "plugin.providers.netmind_nim.base_url", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.netmind_nim.base_url", netmind_base_url
        )
        openai_key = str(
            self.get_payload_value(target, "plugin.providers.openai.api_key", "")
        ).strip()
        self.set_payload_value(target, "plugin.providers.openai.api_key", openai_key)
        openai_base_url = str(
            self.get_payload_value(target, "plugin.providers.openai.base_url", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.openai.base_url", openai_base_url
        )
        anthropic_key = str(
            self.get_payload_value(target, "plugin.providers.anthropic.api_key", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.anthropic.api_key", anthropic_key
        )
        anthropic_base_url = str(
            self.get_payload_value(target, "plugin.providers.anthropic.base_url", "")
        ).strip()
        self.set_payload_value(
            target, "plugin.providers.anthropic.base_url", anthropic_base_url
        )
        for provider_id in self.GENERIC_OPENAI_COMPATIBLE_PROVIDER_SETTINGS:
            api_key = str(
                self.get_payload_value(
                    target, f"plugin.providers.{provider_id}.api_key", ""
                )
            ).strip()
            self.set_payload_value(
                target, f"plugin.providers.{provider_id}.api_key", api_key
            )
            base_url = str(
                self.get_payload_value(
                    target, f"plugin.providers.{provider_id}.base_url", ""
                )
            ).strip()
            self.set_payload_value(
                target, f"plugin.providers.{provider_id}.base_url", base_url
            )

        providers_payload = self.get_payload_value(target, "plugin.providers", {})
        if isinstance(providers_payload, dict):
            providers_payload.pop("antigravity", None)
            for key in list(providers_payload):
                if key == "active":
                    continue
                if key not in self.SUPPORTED_PROVIDER_SETTINGS:
                    providers_payload.pop(key, None)
        else:
            providers_payload = {}

        active_providers = self._string_list(
            self.get_payload_value(
                target, "plugin.providers.active", self.DEFAULT_ACTIVE_PROVIDERS
            )
        )
        provider_ids = [
            str(key).strip()
            for key, value in providers_payload.items()
            if str(key).strip() and key != "active" and isinstance(value, dict)
        ]
        active_providers = [item for item in active_providers if item in provider_ids]
        if not active_providers:
            active_providers = list(self.DEFAULT_ACTIVE_PROVIDERS)
        self.set_payload_value(target, "plugin.providers.active", active_providers)

        return target

    @classmethod
    def _payload_to_legacy(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        get = cls.get_payload_value
        proxy_api_key = cls._first_env_value("JULIA_PROXY_API_KEY", "PROXY_API_KEY")
        nvidia_api_key = cls._first_env_value(
            "NVIDIA_NIM_API_KEY",
            "NVIDIA_API_KEY",
            "JULIA_NVIDIA_API_KEY",
        ) or str(get(payload, "plugin.providers.nvidia_nim.api_key", ""))
        netmind_api_key = cls._first_env_value(
            "NETMIND_API_KEY",
            "JULIA_NETMIND_API_KEY",
        ) or str(get(payload, "plugin.providers.netmind_nim.api_key", ""))
        overrides_payload = get(payload, "plugin.tools.agent_model_overrides", {})
        overrides_dict = (
            dict(overrides_payload) if isinstance(overrides_payload, dict) else {}
        )
        legacy = {
            "font_family": str(
                get(payload, "core.font_family", cls.CORE_DEFAULTS["font_family"])
            ),
            "font_family_content": str(
                get(
                    payload,
                    "core.font_family_content",
                    cls.CORE_DEFAULTS.get("font_family_content", "Roboto Mono"),
                )
            ),
            "font_family_code": str(
                get(
                    payload,
                    "core.font_family_code",
                    cls.CORE_DEFAULTS.get("font_family_code", "Roboto Mono"),
                )
            ),
            "font_size": int(
                cls._to_int(
                    get(payload, "core.font_size", cls.CORE_DEFAULTS["font_size"]),
                    fallback=int(cls.CORE_DEFAULTS["font_size"]),
                )
            ),
            "font_size_query": int(
                cls._to_int(
                    get(
                        payload,
                        "core.font_size_query",
                        cls.CORE_DEFAULTS["font_size_query"],
                    ),
                    fallback=int(cls.CORE_DEFAULTS["font_size_query"]),
                )
            ),
            "font_size_response": int(
                cls._to_int(
                    get(
                        payload,
                        "core.font_size_response",
                        cls.CORE_DEFAULTS["font_size_response"],
                    ),
                    fallback=int(cls.CORE_DEFAULTS["font_size_response"]),
                )
            ),
            "accent_color": str(
                get(payload, "core.accent_color", cls.CORE_DEFAULTS["accent_color"])
            ),
            "theme": str(get(payload, "core.theme", cls.CORE_DEFAULTS["theme"])),
            "model": str(
                get(payload, "plugin.router.active_model", cls.DEFAULT_ACTIVE_MODEL)
            ),
            "proxy_url": "",
            "proxy_api_key": proxy_api_key,
            "nvidia_api_key": nvidia_api_key,
            "netmind_api_key": netmind_api_key,
            "nvidia_base_url": str(
                get(payload, "plugin.providers.nvidia_nim.base_url", "")
            ),
            "netmind_base_url": str(
                get(payload, "plugin.providers.netmind_nim.base_url", "")
            ),
            "openai_api_key": str(get(payload, "plugin.providers.openai.api_key", "")),
            "openai_base_url": str(
                get(payload, "plugin.providers.openai.base_url", "")
            ),
            "anthropic_api_key": str(
                get(payload, "plugin.providers.anthropic.api_key", "")
            ),
            "anthropic_base_url": str(
                get(payload, "plugin.providers.anthropic.base_url", "")
            ),
            "agent_tool_mode": str(
                get(payload, "plugin.tools.tool_mode", "function_calling")
            ),
            "agent_max_iterations": int(
                cls._to_int(get(payload, "plugin.tools.max_iterations", 5), fallback=5)
            ),
            "agent_auto_test": bool(
                get(payload, "plugin.tools.auto_test_on_param_change", False)
            ),
            "agent_self_correct": bool(get(payload, "plugin.tools.self_correct", True)),
            "agent_include_viewport": bool(
                get(payload, "plugin.tools.include_viewport", True)
            ),
            "agent_summarize_memory": bool(
                get(payload, "plugin.tools.summarize_memory", True)
            )
            and bool(get(payload, "plugin.tools.compaction.auto", True)),
            "max_history_messages": int(
                cls._to_int(get(payload, "plugin.memory.window_size", 20), 20)
            ),
            "agent_budget_limit": float(
                cls._to_float(
                    get(payload, "plugin.tools.session_budget_usd", 10.0), 10.0
                )
            ),
            "agent_auto_approve_usd": float(
                cls._to_float(
                    get(payload, "plugin.tools.auto_approve_under_usd", 0.10), 0.10
                )
            ),
            "agent_ask_user_over_usd": float(
                cls._to_float(get(payload, "plugin.tools.ask_user_over_usd", 5.0), 5.0)
            ),
            "agent_sandbox_timeout_seconds": int(
                cls._to_int(
                    get(payload, "plugin.tools.sandbox_timeout_seconds", 30), 30
                )
            ),
            "agent_sandbox_memory_mb": int(
                cls._to_int(get(payload, "plugin.tools.sandbox_memory_mb", 512), 512)
            ),
            "agent_sandbox_allow_network": bool(
                get(payload, "plugin.tools.sandbox_allow_network", False)
            ),
            "agent_enabled_tools": cls._string_list(
                get(payload, "plugin.tools.enabled_tools", ["all"])
            )
            or ["all"],
            "agent_model_presets": dict(
                get(payload, "plugin.router.presets", cls.model_preset_defaults())
            ),
            "agent_routing_mode": str(get(payload, "plugin.router.mode", "manual")),
            "agent_active_model": str(
                get(payload, "plugin.router.active_model", cls.DEFAULT_ACTIVE_MODEL)
            ),
            "permission": copy.deepcopy(
                get(payload, "plugin.tools.permissions", {"*": "ask"})
            ),
            "compaction": copy.deepcopy(
                get(
                    payload, "plugin.tools.compaction", {"auto": True, "reserved": 2048}
                )
            ),
            "mcp": copy.deepcopy(get(payload, "plugin.tools.mcp_servers", {})),
            "agent": {
                str(agent_id): {
                    "model": str(model_id),
                    "mode": "subagent",
                }
                for agent_id, model_id in overrides_dict.items()
                if str(agent_id).strip() and str(model_id).strip()
            },
        }
        for provider_id in cls.GENERIC_OPENAI_COMPATIBLE_PROVIDER_SETTINGS:
            legacy[f"{provider_id}_api_key"] = str(
                get(payload, f"plugin.providers.{provider_id}.api_key", "")
            )
            legacy[f"{provider_id}_base_url"] = str(
                get(payload, f"plugin.providers.{provider_id}.base_url", "")
            )
        return legacy

    @classmethod
    def _deep_merge(cls, target: Dict[str, Any], incoming: Dict[str, Any]) -> None:
        for key, value in incoming.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                cls._deep_merge(target[key], value)
            else:
                target[key] = copy.deepcopy(value)

    @staticmethod
    def _string_list(value: Any) -> List[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item).strip()]

    @staticmethod
    def _first_env_value(*keys: str) -> str:
        for key in keys:
            value = os.getenv(str(key).strip())
            if value is None:
                continue
            token = str(value).strip()
            if token:
                return token
        return ""

    @staticmethod
    def _to_int(
        value: Any,
        fallback: int = 0,
        minimum: Optional[int] = None,
        maximum: Optional[int] = None,
    ) -> int:
        try:
            result = int(float(value))
        except Exception:
            result = int(fallback)
        if minimum is not None:
            result = max(minimum, result)
        if maximum is not None:
            result = min(maximum, result)
        return result

    @staticmethod
    def _to_float(value: Any, fallback: float = 0.0) -> float:
        try:
            return float(value)
        except Exception:
            return float(fallback)


from .settings_registry_defaults import SettingsRegistryDefaultsMixin as _SettingsRegistryDefaultsMixin  # noqa: E402
from .settings_registry_storage import SettingsRegistryStorageMixin as _SettingsRegistryStorageMixin  # noqa: E402
from .settings_registry_transform import SettingsRegistryTransformMixin as _SettingsRegistryTransformMixin  # noqa: E402

# Preserve the public facade in this module while keeping the extracted
# implementation as the canonical source for source inspection.
SettingsRegistry.model_preset_defaults = _SettingsRegistryDefaultsMixin.__dict__[
    "model_preset_defaults"
]
SettingsRegistry.load = _SettingsRegistryStorageMixin.__dict__["load"]
SettingsRegistry._normalize = _SettingsRegistryTransformMixin.__dict__["_normalize"]
