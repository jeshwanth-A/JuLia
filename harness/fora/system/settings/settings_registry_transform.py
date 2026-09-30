"""Migration, normalization, and legacy conversion helpers for SettingsRegistry."""

from __future__ import annotations

import copy
import os
from typing import Any, Dict, List, Optional

from system.contracts.runtime_axes_v1 import (
    DEFAULT_CAPABILITY_SELECTION,
    DEFAULT_CONTROL_POLICY,
    normalize_agent_structure_mode,
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)


class SettingsRegistryTransformMixin:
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

        plugin_payload = legacy.get("plugin")
        if isinstance(plugin_payload, dict):
            self._deep_merge(target["plugin"], plugin_payload)

        return self._normalize(target)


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
        # Prefer explicit agent_structure; fall back to legacy taskation_mode keys.
        raw_agent_structure = self.get_payload_value(
            target, "plugin.loop.agent_structure", None
        )
        if raw_agent_structure is None:
            raw_agent_structure = self.get_payload_value(
                target, "plugin.loop.taskation_mode", None
            )
        self.set_payload_value(
            target,
            "plugin.loop.agent_structure",
            normalize_agent_structure_mode(raw_agent_structure),
        )
        raw_access_scope = str(
            self.get_payload_value(target, "plugin.loop.access_scope", "project") or "project"
        ).strip().lower()
        if raw_access_scope not in {"project", "workspace"}:
            raw_access_scope = "project"
        self.set_payload_value(target, "plugin.loop.access_scope", raw_access_scope)
        raw_memory_scope = str(
            self.get_payload_value(target, "plugin.loop.memory_scope", "project") or "project"
        ).strip().lower()
        if raw_memory_scope not in {"conversation", "focus", "project", "workspace"}:
            raw_memory_scope = "project"
        self.set_payload_value(target, "plugin.loop.memory_scope", raw_memory_scope)
        raw_work_mode = str(
            self.get_payload_value(target, "plugin.loop.work_mode", "build") or "build"
        ).strip().lower()
        if raw_work_mode not in {"build", "plan"}:
            raw_work_mode = "build"
        self.set_payload_value(target, "plugin.loop.work_mode", raw_work_mode)
        try:
            raw_complete_timeout = int(
                self.get_payload_value(
                    target, "plugin.loop.complete_timeout_seconds", 300
                )
                or 300
            )
        except (TypeError, ValueError):
            raw_complete_timeout = 300
        raw_complete_timeout = max(60, min(600, raw_complete_timeout))
        self.set_payload_value(
            target, "plugin.loop.complete_timeout_seconds", raw_complete_timeout
        )
        try:
            raw_compact_percent = int(
                self.get_payload_value(
                    target, "plugin.loop.auto_compact_percent", 80
                )
                or 80
            )
        except (TypeError, ValueError):
            raw_compact_percent = 80
        raw_compact_percent = max(50, min(95, raw_compact_percent))
        self.set_payload_value(
            target, "plugin.loop.auto_compact_percent", raw_compact_percent
        )
        loop_payload = target.get("plugin", {}).get("loop")
        if isinstance(loop_payload, dict):
            loop_payload.pop("query_mode", None)
            loop_payload.pop("simple_message_mode", None)
            loop_payload.pop("show_irb", None)
            loop_payload.pop("show_response_interaction_bar", None)
            loop_payload.pop("taskation_mode", None)

        # Dev Ultimate master last so full-power materialization wins over defaults.
        # Publish/production: force the flag off so UI/API never present Ultimate as active.
        from system.settings.ultimate_access import (
            apply_ultimate_access_profile,
            clamp_ultimate_for_publish,
        )

        clamp_ultimate_for_publish(target)
        apply_ultimate_access_profile(target)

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
                default_model = str(item.get("default_model", "") or "").strip()
                if "/" not in default_model:
                    normalized_model = self.LEGACY_MODEL_ALIASES.get(
                        default_model, default_model
                    )
                    default_model = (
                        f"openai/{normalized_model}"
                        if normalized_model
                        else self.DEFAULT_ROUTING_MODEL_TOKEN
                    )
                else:
                    provider_id, model_id = default_model.split("/", 1)
                    provider_token = str(provider_id).strip().lower()
                    normalized_model = self.LEGACY_MODEL_ALIASES.get(
                        str(model_id).strip(), str(model_id).strip()
                    )
                    if provider_token not in {"openai", "nvidia"}:
                        default_model = (
                            f"openai/{normalized_model}"
                            if normalized_model
                            else self.DEFAULT_ROUTING_MODEL_TOKEN
                        )
                    elif provider_token == "openai":
                        default_model = (
                            f"openai/{normalized_model}"
                            if normalized_model
                            else self.DEFAULT_ROUTING_MODEL_TOKEN
                        )
                normalized_heading = {
                    "name": name,
                    "default_model": default_model,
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

        # Model availability allowlists + specializations for parent/child nodes.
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
        if "/" in active_model:
            active_model = active_model.split("/", 1)[1].strip()
        active_model = self.LEGACY_MODEL_ALIASES.get(active_model, active_model)
        if not active_model:
            active_model = self.DEFAULT_ACTIVE_MODEL
        self.set_payload_value(target, "plugin.router.active_model", active_model)

        presets = self.get_payload_value(target, "plugin.router.presets", {})
        merged_presets = self.model_preset_defaults()
        if isinstance(presets, dict):
            for key, value in presets.items():
                token = str(key).strip().lower()
                model_id = str(value).strip()
                if "/" in model_id:
                    model_id = model_id.split("/", 1)[1].strip()
                model_id = self.LEGACY_MODEL_ALIASES.get(model_id, model_id)
                if token in merged_presets and model_id:
                    merged_presets[token] = model_id
        self.set_payload_value(target, "plugin.router.presets", merged_presets)

        # Provider defaults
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

        # GitHub plugin settings
        github_token = str(
            self.get_payload_value(target, "plugin.github.token", "")
        ).strip()
        github_base_url = (
            str(
                self.get_payload_value(
                    target, "plugin.github.base_url", "https://api.github.com"
                )
            ).strip()
            or "https://api.github.com"
        )
        github_timeout = self._to_int(
            self.get_payload_value(target, "plugin.github.timeout_seconds", 20),
            fallback=20,
            minimum=5,
            maximum=120,
        )
        github_default_owner = str(
            self.get_payload_value(target, "plugin.github.default_owner", "")
        ).strip()
        github_default_repo = str(
            self.get_payload_value(target, "plugin.github.default_repo", "")
        ).strip()
        self.set_payload_value(target, "plugin.github.token", github_token)
        self.set_payload_value(target, "plugin.github.base_url", github_base_url)
        self.set_payload_value(target, "plugin.github.timeout_seconds", github_timeout)
        self.set_payload_value(target, "plugin.github.default_owner", github_default_owner)
        self.set_payload_value(target, "plugin.github.default_repo", github_default_repo)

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
