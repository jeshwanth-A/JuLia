"""Default payload and view helpers for SettingsRegistry."""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, Optional


class SettingsRegistryDefaultsMixin:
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
            "plugins": {
                "enabled": list(cls.BASE_PLUGIN_IDS),
                "disabled": [],
                "active_preset": "preset-default",
            },
            "agent_capabilities": dict(cls.AGENT_CAPABILITY_DEFAULTS),
            "agent_settings": copy.deepcopy(cls.AGENT_SETTINGS_DEFAULTS),
            "plugin": {
                "github": {
                    "token": "",
                    "base_url": "https://api.github.com",
                    "timeout_seconds": 20,
                    "default_owner": "",
                    "default_repo": "",
                },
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
                    # child | parent | god — product agent structure (was UI-only before).
                    "agent_structure": "child",
                    "access_scope": "project",
                    "memory_scope": "project",
                    "work_mode": "build",
                    "complete_timeout_seconds": 300,
                    "auto_compact_percent": 80,
                    "show_thinking": True,
                    "show_token_usage": True,
                    "thinking_display": "collapsible",
                    "planning_for_complex": True,
                    "routing_headings": copy.deepcopy(
                        getattr(
                            cls,
                            "DEFAULT_TASK_ROUTING_HEADINGS",
                            [
                                {
                                    "name": "Frontend",
                                    "default_model": cls.DEFAULT_ROUTING_MODEL_TOKEN,
                                },
                                {
                                    "name": "Backend",
                                    "default_model": cls.DEFAULT_ROUTING_MODEL_TOKEN,
                                },
                                {
                                    "name": "Architecture",
                                    "default_model": cls.DEFAULT_ROUTING_MODEL_TOKEN,
                                },
                                {
                                    "name": "Threads",
                                    "default_model": cls.DEFAULT_ROUTING_MODEL_TOKEN,
                                },
                                {
                                    "name": "Artifacts",
                                    "default_model": cls.DEFAULT_ROUTING_MODEL_TOKEN,
                                },
                            ],
                        )
                    ),
                    # Empty / __self__ = query-bar model + thinking on a new parent/child node.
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
                "micbutton": {
                    "target_mode": "fixed_session",
                    "fixed_session_title": "Voice Assistant",
                    "voice_model": "cp/gemini-3.7-flash-high",
                    "voice_thinking": "high",
                    "auto_send": True,
                    "voice_reply": True,
                    "capture_mode": "direct_audio",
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
