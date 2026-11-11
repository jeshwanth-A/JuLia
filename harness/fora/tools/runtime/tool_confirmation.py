"""Confirmation, capabilities, and project/package scope policy for ToolManager."""

# ruff: noqa: F401
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from dataclasses import dataclass
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import uuid
from urllib import parse

from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.compute_bridge import ComputeBridge
from system.kernel.format_adapter import FormatAdapter
from system.kernel.http_client import fetch_url_bytes, validate_http_url
from system.kernel.audit import summarize_for_audit
from system.kernel.query_scope import normalize_access_scope
from system.kernel.scope_tokens import normalize_project_scope_token
from system.kernel.script_forge import ScriptForge
from system.kernel.verification import ResultVerifier
from system.kernel.cost_controller import CostConfig, CostController
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.sandbox import SandboxManager, local_execution_profile_status
from system.settings.settings_registry import SettingsRegistry
from system.contracts.inventory_page_v1 import InventoryPage
from system.contracts.observation_record_v1 import Completeness
from system.contracts.runtime_axes_v1 import normalize_capability_selection
from system.storage.context_store import ContextStore
from system.storage.test_store import TestStore
from system.store.store_client import StoreClient
from tools.vision.media_tools import VisionToolbox
from system import (
    CapabilityEnvelope,
    CapabilityMatrixRecord,
    ConfirmationPolicyRecord,
    ConfirmationRule,
    PHASE1_CRUD_MATRIX_V1,
    PHASE1_OWNERSHIP_RULES_V1,
    ProvenanceMetadata,
    RUNTIME_SCHEMA_NAMES_V1,
    resolve_storage_ownership,
)
from tools.contracts import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
    ToolHandler,
)
from .tool_authority import (
    AUTHORITY_FIELD_NAMES,
    GATED_RISKY_TOOLS,
    authority_counts,
    is_model_prompt_visible_tool,
    is_tool_allowed_by_capability_selection,
)
from .inventory_tools_v2 import (
    RESOURCE_SPECS,
    aggregate_from_items,
    get_inventory_spec,
    legacy_payload_from_page,
    page_to_v2_payload,
)
from .tool_persistence import ToolPersistence


SAFE_PACKAGE_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
SAFE_SCOPED_NPM_PACKAGE_PATTERN = re.compile(
    r"^@[a-zA-Z0-9][a-zA-Z0-9._-]*/[a-zA-Z0-9][a-zA-Z0-9._-]*$"
)
SAFE_DYNAMIC_TOOL_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{1,128}$")
logger = logging.getLogger(__name__)

VISION_TOOL_NAMES = {
    "create_vision",
    "generate_model",
    "generate_image",
    "capture_viewport",
    "fetch_reference",
    "export_model",
    "promote_item",
    "promote_to_vision",
    "set_parameter",
    "update_vision",
    "update_vision_metadata",
    "get_model_info",
    "register_tool",
    "register_vision_tool",
}

INTERACTION_TYPE_OVERRIDES = {
    "run_script": "choose",
    "search_store": "choose",
    "run_custom_test": "choose",
    "generate_test_code": "choose",
    "export_model": "choose",
}

_INSPECT_ROUTE_TOOL_HINTS = {
    "list_tools",
    "read_file",
    "read",
    "search_items",
    "list_items",
    "get_item",
}
_RECOVERY_ROUTE_TOOL_HINTS = {
    "search_store",
    "install_store_package",
    "register_tool",
}
_LIVE_CREATION_ROUTE_TOOL_HINTS = {
    "run_script",
    "write_file",
    "install_package",
    "register_tool",
}
_LOCAL_ROUTE_CLASS_HINTS = {
    "meta": "local_inspect",
    "retrieval": "local_inspect",
    "creative": "local_artifact",
    "operational": "local_artifact",
    "destructive": "local_artifact",
    "external": "local_artifact",
}
_READ_ONLY_TOOL_PREFIXES = ("get_", "list_", "read_", "search_", "summarize_")
_ADMINISTRATIVE_TOOL_NAMES = {"spawn_agent"}
# Don't Stop / Ultimate: tools a coding agent needs every few minutes and
# that stay inside the bound project scope. On the letter path no human can
# answer a confirmation mid-run, so the host marks the call
# (`_dont_stop_approved`) and these skip the confirmation gate. A "deny"
# permission still wins. Everything else keeps its normal gate.
DONT_STOP_AUTO_APPROVED_TOOLS = frozenset(
    {
        "run_script",
        "web_search",
        "read_url",
        "delete_run",
    }
)
_PERMISSION_CONFIRMATION_TOOL_NAMES = {
    "delete_agent",
    "delete_file",
    "delete_item",
    "delete_saved_view",
    "delete_tool",
    "delete_vision",
    "disable_agent",
    "disable_plugin",
    "enable_plugin",
    "fetch_reference",
    "install_package",
    "install_store_package",
    "read_url",
    "register_tool",
    "register_vision_tool",
    "run_custom_test",
    "run_script",
    "spawn_agent",
    "toggle_tool",
    "uninstall_plugin",
    "update_setting",
    "update_tool",
    "web_search",
}


def _slugify(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9._-]+", "_", value.strip())
    text = text.strip("._-")
    return text.lower() or "test"


def _truthy_env(name: str) -> bool:
    token = str(os.getenv(name, "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


def _csv_env(name: str) -> set[str]:
    raw = str(os.getenv(name, "")).strip()
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


def _normalize_project_id(project_id: Any) -> Optional[str]:
    return normalize_project_scope_token(project_id)


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _is_safe_package_name(token: str) -> bool:
    if SAFE_PACKAGE_NAME_PATTERN.fullmatch(token):
        return True
    return bool(SAFE_SCOPED_NPM_PACKAGE_PATTERN.fullmatch(token))


@dataclass
class _SimpleParam:
    value: float
    min: Optional[float] = None
    max: Optional[float] = None
    unit: str = "mm"
    description: str = ""


class _FallbackModel:
    def __init__(self):
        self.material = type("_Material", (), {"name": ""})()


class _FallbackBuilder:
    """Lightweight builder used when 3D geometry dependencies are unavailable."""

    def __init__(self):
        self.model = _FallbackModel()
        self._params: Dict[str, _SimpleParam] = {}

    def get_params(self) -> Dict[str, _SimpleParam]:
        return self._params

    def set_param(self, name: str, value: float) -> None:
        if name not in self._params:
            self._params[name] = _SimpleParam(
                value, None, None, "", "Dynamic parameter"
            )
            return
        param = self._params[name]
        candidate = value
        if isinstance(param.min, (int, float)):
            candidate = max(float(param.min), candidate)
        if isinstance(param.max, (int, float)):
            candidate = min(float(param.max), candidate)
        param.value = candidate

    def get_bounding_box(self):
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)

    def get_size(self):
        _minimum, maximum = self.get_bounding_box()
        return maximum

    def export_stl(self, filename: str):
        Path(filename).write_text("Fallback STL export\n", encoding="utf-8")

    def export_step(self, filename: str):
        Path(filename).write_text("Fallback STEP export\n", encoding="utf-8")

    def export_obj(self, filename: str):
        Path(filename).write_text("# Fallback OBJ export\n", encoding="utf-8")




class ToolConfirmationMixin:
    def set_capability_envelope(
        self,
        capability_envelope: CapabilityEnvelope | Dict[str, Any] | None,
    ) -> None:
        if isinstance(capability_envelope, CapabilityEnvelope):
            self._active_capability_envelope = CapabilityEnvelope.from_mapping(
                capability_envelope.to_dict(include_custom=True)
            )
            return
        if isinstance(capability_envelope, dict):
            self._active_capability_envelope = CapabilityEnvelope.from_mapping(
                capability_envelope
            )
            return
        self._active_capability_envelope = CapabilityEnvelope()
    def get_capability_envelope(self) -> CapabilityEnvelope:
        return CapabilityEnvelope.from_mapping(
            self._active_capability_envelope.to_dict(include_custom=True)
        )
    def _capability_defaults(self) -> Dict[str, bool]:
        return CapabilityEnvelope().to_dict(include_custom=False)
    def _load_agent_capabilities(self) -> Dict[str, bool]:
        defaults = self._capability_defaults()
        try:
            payload = self.settings_registry.load()
            raw = payload.get("agent_capabilities", {})
            if not isinstance(raw, dict):
                return defaults
            for key in defaults:
                if key in raw:
                    defaults[key] = bool(raw[key])
            return defaults
        except Exception:
            return defaults
    def _effective_agent_capabilities(self) -> Dict[str, bool]:
        settings_caps = self._load_agent_capabilities()
        envelope_caps = self._active_capability_envelope.to_dict(include_custom=True)
        combined: Dict[str, bool] = {}
        for key in sorted({*settings_caps.keys(), *envelope_caps.keys()}):
            combined[key] = bool(settings_caps.get(key, True)) and bool(
                envelope_caps.get(key, True)
            )
        return combined
    def _check_capability(self, capability: str) -> None:
        self.agent_capabilities = self._effective_agent_capabilities()
        if not self.agent_capabilities.get(capability, True):
            raise RuntimeError(
                f"Agent capability '{capability}' is disabled for the current runtime."
            )
    def apply_runtime_settings(
        self,
        *,
        budget_limit: Optional[float] = None,
        auto_approve_under: Optional[float] = None,
        ask_user_over: Optional[float] = None,
        sandbox_timeout_seconds: Optional[int] = None,
        sandbox_memory_mb: Optional[int] = None,
        sandbox_allow_network: Optional[bool] = None,
        store_root: Optional[str] = None,
    ) -> None:
        """Apply runtime settings from UI/agent configuration."""
        config = self.cost_controller.config

        if budget_limit is not None:
            previous_total = float(config.session_budget_usd)
            previous_remaining = float(self.cost_controller.budget_remaining)
            spent = max(0.0, previous_total - previous_remaining)
            config.session_budget_usd = max(0.0, float(budget_limit))
            spent = max(
                0.0,
                min(spent, float(config.session_budget_usd)),
            )
            self.cost_controller.budget_remaining = max(
                0.0,
                float(config.session_budget_usd) - spent,
            )
        if auto_approve_under is not None:
            config.auto_approve_under_usd = max(0.0, float(auto_approve_under))
        if ask_user_over is not None:
            config.ask_user_over_usd = max(0.0, float(ask_user_over))

        if sandbox_allow_network is not None:
            self.sandbox.allow_network_default = bool(sandbox_allow_network)
        if self.is_ultimate_access_active():
            self.sandbox.allow_network_default = True
            if self.cost_controller is not None:
                config = self.cost_controller.config
                config.auto_approve_under_usd = max(
                    float(config.auto_approve_under_usd),
                    1_000_000.0,
                )
                config.ask_user_over_usd = max(
                    float(config.ask_user_over_usd),
                    1_000_000.0,
                )
                config.session_budget_usd = max(
                    float(config.session_budget_usd),
                    1_000_000.0,
                )
                # Keep remaining budget aligned with an expanded session ceiling.
                self.cost_controller.budget_remaining = max(
                    float(self.cost_controller.budget_remaining),
                    float(config.session_budget_usd),
                )
        if sandbox_timeout_seconds is not None:
            self.default_sandbox_timeout = max(1, int(sandbox_timeout_seconds))
        if sandbox_memory_mb is not None:
            self.default_sandbox_memory_mb = max(32, int(sandbox_memory_mb))
        if store_root is not None and str(store_root).strip():
            new_root = Path(str(store_root)).expanduser().resolve()
            self.store_client = StoreClient(new_root)
    def get_budget_snapshot(self) -> Dict[str, Any]:
        snapshot = self.cost_controller.snapshot()
        policy = dict(self._bound_budget_policy or {})
        warning_usd = max(
            0.0, float(policy.get("spend_warning_cents", 0) or 0) / 100.0
        )
        hard_cap_usd = max(0.0, float(policy.get("hard_cap_cents", 0) or 0) / 100.0)
        spent_usd = float(snapshot.get("budget_spent_usd", 0.0) or 0.0)
        snapshot["project_id"] = self._active_scope_project_id()
        snapshot["policy"] = policy
        snapshot["warning_reached"] = warning_usd > 0.0 and spent_usd >= warning_usd
        snapshot["hard_cap_reached"] = hard_cap_usd > 0.0 and spent_usd >= hard_cap_usd
        return snapshot
    def get_agent_capabilities(self) -> Dict[str, bool]:
        self.agent_capabilities = self._effective_agent_capabilities()
        return dict(self.agent_capabilities)
    def _settings_payload_for_policy(self) -> Dict[str, Any]:
        """Best-effort full settings payload for Ultimate / permission policy."""
        if isinstance(self.settings_registry, SettingsRegistry):
            try:
                payload = self.settings_registry.load()
                if isinstance(payload, dict):
                    return payload
            except Exception:
                pass
        if self.plugin_manager is not None and hasattr(
            self.plugin_manager, "get_setting"
        ):
            try:
                # Reconstruct a minimal tools slice when only plugin manager is available.
                tools: Dict[str, Any] = {}
                for key in (
                    "ultimate_access",
                    "permissions",
                    "sandbox_allow_network",
                    "tool_confirmation",
                ):
                    path = f"plugin.tools.{key}"
                    value = self.plugin_manager.get_setting(path, None)
                    if value is not None:
                        tools[key] = value
                if tools:
                    return {"plugin": {"tools": tools}}
            except Exception:
                pass
        return {}

    def is_ultimate_access_active(self) -> bool:
        from system.settings.ultimate_access import is_ultimate_access_active

        return is_ultimate_access_active(self._settings_payload_for_policy())

    def get_tool_permission_defaults(self) -> Dict[str, str]:
        if self.is_ultimate_access_active():
            return {"*": "allow"}
        raw_permissions: Any = {}
        if self.plugin_manager is not None and hasattr(
            self.plugin_manager, "get_setting"
        ):
            raw_permissions = self.plugin_manager.get_setting(
                "plugin.tools.permissions",
                {},
            )
        elif isinstance(self.settings_registry, SettingsRegistry):
            raw_permissions = self.settings_registry.get(
                "plugin.tools.permissions",
                {},
            )
        if not isinstance(raw_permissions, dict):
            return {}
        return {
            str(key).strip(): str(value).strip().lower()
            for key, value in raw_permissions.items()
            if str(key).strip()
        }
    def get_tool_confirmation_mode(self) -> str:
        token = ""
        if self.plugin_manager is not None and hasattr(
            self.plugin_manager, "get_setting"
        ):
            token = str(
                self.plugin_manager.get_setting(
                    "plugin.tools.tool_confirmation",
                    "tiered",
                )
            ).strip()
        elif isinstance(self.settings_registry, SettingsRegistry):
            token = str(
                self.settings_registry.get(
                    "plugin.tools.tool_confirmation",
                    "tiered",
                )
            ).strip()
        return token or "tiered"
    def _resolve_tool_permission_mode(
        self,
        tool_name: str,
        *,
        tool: ToolDefinition | None = None,
    ) -> str:
        if self.is_ultimate_access_active():
            return "allow"
        permissions = self.get_tool_permission_defaults()
        token = str(tool_name or "").strip()
        if not token:
            return "ask"
        exact = str(permissions.get(token, "")).strip().lower()
        if exact in {"allow", "ask", "deny"}:
            return exact

        resolved_tool = tool or self.get_tool_definition(token)
        package_id = (
            self._tool_package_id(resolved_tool) if resolved_tool is not None else None
        )
        if package_id:
            for package_key in (
                f"package:{package_id}",
                f"package/{package_id}",
                f"package.{package_id}",
            ):
                package_mode = str(permissions.get(package_key, "")).strip().lower()
                if package_mode in {"allow", "ask", "deny"}:
                    return package_mode

        fallback = str(permissions.get("*", "")).strip().lower()
        return fallback if fallback in {"allow", "ask", "deny"} else "ask"
    def _tool_permission_requires_confirmation(
        self,
        tool: ToolDefinition,
        payload: Dict[str, Any],
    ) -> bool:
        del payload
        token = str(tool.name or "").strip().lower()
        if not token:
            return False
        if self._tool_scope_class(tool) == "package":
            return True
        if bool(getattr(tool, "is_dynamic", False)):
            return True
        if self.is_administrative_tool(token):
            return True
        if token in GATED_RISKY_TOOLS:
            return True
        if token.startswith("delete_"):
            return True
        return token in _PERMISSION_CONFIRMATION_TOOL_NAMES
    def _enforce_tool_permission(
        self,
        *,
        tool: ToolDefinition,
        payload: Dict[str, Any],
        estimate: Any,
        approved_override: bool,
    ) -> None:
        permission_mode = self._resolve_tool_permission_mode(tool.name, tool=tool)
        if permission_mode == "allow":
            return
        if permission_mode == "deny":
            reason = f"Tool '{tool.name}' is denied by runtime permissions."
            self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=reason,
                status="unauthorized",
                result=None,
                error=reason,
                approval_required=False,
            )
            raise PermissionError(reason)
        if approved_override:
            return
        if not self._tool_permission_requires_confirmation(tool, payload):
            return
        reason = f"Permission confirmation required for tool '{tool.name}'."
        self._record_tool_execution(
            tool=tool,
            payload=payload,
            estimate=estimate,
            approval_reason=reason,
            status="blocked",
            result=None,
            error=reason,
            approval_required=True,
        )
        raise RuntimeError(reason)
    def get_confirmation_policy(self) -> Dict[str, Any]:
        config = self.cost_controller.config
        ultimate = self.is_ultimate_access_active()
        if ultimate:
            # Access plane fully open: report policy truth matching runtime.
            record = ConfirmationPolicyRecord(
                mode="ultimate",
                auto_approve_under_usd=float(config.auto_approve_under_usd),
                ask_user_over_usd=float(config.ask_user_over_usd),
                rules=[
                    ConfirmationRule(
                        surface="local_tools",
                        scope="ultimate_access",
                        confirmation_rule="auto_approve",
                        risk_level="routine",
                    ),
                    ConfirmationRule(
                        surface="destructive_or_external",
                        scope="project_workspace_and_enabled_tools",
                        confirmation_rule="auto_approve",
                        risk_level="review",
                    ),
                ],
                destructive_boundary_requires_confirmation=False,
                network_default=True,
                provenance=ProvenanceMetadata(
                    created_by="tools.runtime",
                    source="ultimate_access",
                ),
            )
            payload = record.to_dict()
            payload["ultimate_access"] = True
            return payload
        record = ConfirmationPolicyRecord(
            mode=self.get_tool_confirmation_mode(),
            auto_approve_under_usd=float(config.auto_approve_under_usd),
            ask_user_over_usd=float(config.ask_user_over_usd),
            rules=[
                ConfirmationRule(
                    surface="local_tools",
                    scope=f"estimated_cost_usd <= {config.auto_approve_under_usd:.2f}",
                    confirmation_rule="auto_approve",
                    risk_level="routine",
                ),
                ConfirmationRule(
                    surface="local_tools",
                    scope=(
                        f"{config.auto_approve_under_usd:.2f} < estimated_cost_usd <= "
                        f"{config.ask_user_over_usd:.2f}"
                    ),
                    confirmation_rule="allow_and_log",
                    risk_level="review",
                ),
                ConfirmationRule(
                    surface="local_tools",
                    scope=f"estimated_cost_usd > {config.ask_user_over_usd:.2f}",
                    confirmation_rule="ask_user",
                    risk_level="high",
                    blocked_reason="User confirmation is required before execution.",
                ),
                ConfirmationRule(
                    surface="destructive_or_external",
                    scope="filesystem, network, plugin, or policy boundary",
                    confirmation_rule="ask_user",
                    risk_level="high",
                    blocked_reason=(
                        "Stop and ask before destructive, external, or policy-gated actions."
                    ),
                ),
            ],
            destructive_boundary_requires_confirmation=True,
            network_default=bool(self.sandbox.allow_network_default),
            provenance=ProvenanceMetadata(created_by="tools.runtime", source="local"),
        )
        payload = record.to_dict()
        payload["ultimate_access"] = False
        return payload
    def get_capability_matrix(
        self,
        *,
        tool_mode: str = "function_calling",
        allow_custom_tests: bool = False,
        include_viewport: bool = False,
        surface: str = "react_runtime",
        execution_mode: Optional[str] = None,
        capability_selection: Any = None,
        explicit_dynamic_tool_intent: bool = False,
    ) -> Dict[str, Any]:
        model_facing_surface = surface in {
            "agent_prompt",
            "external_adapter",
            "react_runtime",
            "turn_orchestrator",
        }
        listed_tools = self.list_tools(include_disabled=True)
        tool_exposure_rows = [
            {
                "id": str(item.get("id", "")),
                "enabled": bool(item.get("enabled", False)),
                "category": str(item.get("category", "")),
                "tool_type": str(item.get("tool_type", "")),
                "interaction_type": str(item.get("interaction_type", "")),
                "source": str(item.get("source", "")),
                "scope_class": str(item.get("scope_class", "")),
                "package_id": item.get("package_id"),
                "is_dynamic": bool(item.get("is_dynamic", False)),
                **{
                    field: item.get(field)
                    for field in AUTHORITY_FIELD_NAMES
                    if field in item
                },
            }
            for item in listed_tools
        ]
        if model_facing_surface:
            tool_exposure_rows = [
                item
                for item in tool_exposure_rows
                if is_model_prompt_visible_tool(item)
            ]
            mode = str(execution_mode or "").strip().lower() or "dynamic_both"
            if mode == "ai_tool_live_creation":
                mode = "dynamic_both"
            if (
                capability_selection is None
                and mode == "local_files"
                and not explicit_dynamic_tool_intent
            ):
                builder_tool_names = {
                    "register_tool",
                    "update_tool",
                    "delete_tool",
                    "test_tool",
                }
                tool_exposure_rows = [
                    item
                    for item in tool_exposure_rows
                    if str(item.get("id", "")).strip() not in builder_tool_names
                ]
            tool_exposure_rows = [
                item
                for item in tool_exposure_rows
                if is_tool_allowed_by_capability_selection(
                    item,
                    capability_selection,
                    execution_mode=mode,
                    explicit_dynamic_tool_intent=(
                        explicit_dynamic_tool_intent
                        and capability_selection is None
                    ),
                )
            ]
        enabled_tools = sorted(
            str(item.get("id", ""))
            for item in tool_exposure_rows
            if bool(item.get("enabled", False)) and str(item.get("id", "")).strip()
        )
        execution_profile = local_execution_profile_status(
            network_enabled=bool(self.sandbox.allow_network_default)
        )
        record = CapabilityMatrixRecord(
            actor="julia",
            surface=surface,
            tool_mode=str(tool_mode or "function_calling"),
            permissions={
                "agent_capabilities": self.get_agent_capabilities(),
                "tool_permission_defaults": self.get_tool_permission_defaults(),
                "capability_selection": list(
                    normalize_capability_selection(
                        capability_selection,
                        legacy_execution_mode=execution_mode,
                    )
                ),
            },
            tool_exposure={
                "enabled_tools": enabled_tools,
                "available_tools": tool_exposure_rows,
                "tool_count": len(tool_exposure_rows),
                "authority_class_counts": authority_counts(tool_exposure_rows),
            },
            backend_api_exposure={
                "capability_matrix": "/api/runtime/capability-matrix",
                "confirmation_policy": "/api/runtime/confirmation-policy",
                "action_logs": "/api/runtime/action-logs",
                "job_checkpoints": "/api/runtime/job-checkpoints/{job_id}",
                "files": "/api/runtime/files",
                "items": "/api/items",
                "work_items": "/api/runtime/work-items",
                "view_state": "/api/runtime/view-state",
                "visions": "/api/runtime/visions",
                "views": "/api/runtime/views",
            },
            ui_exposure={
                "right_resource_groups": ["visions", "tools"],
                "settings_surface": "auxiliary",
                "store_surface": "auxiliary",
                "left_sidebar_managed_by_view_system": True,
                "attachment_contract": {
                    "files": {
                        "at_reference": True,
                        "drag_drop": True,
                        "query_bar_attach": True,
                    },
                    "visions": {
                        "at_reference": True,
                        "drag_drop": True,
                        "query_bar_attach": True,
                    },
                    "tools": {
                        "at_reference": True,
                        "drag_drop": False,
                        "query_bar_attach": True,
                        "reference_only": True,
                    },
                },
            },
            current_availability={
                "tools": {
                    "available": bool(enabled_tools),
                    "blocked_reason": ""
                    if enabled_tools
                    else "No enabled tools are available for this turn.",
                },
                "custom_tests": {
                    "available": bool(allow_custom_tests),
                    "blocked_reason": ""
                    if allow_custom_tests
                    else "Custom tests are disabled for this turn.",
                },
                "viewport_capture": {
                    "available": bool(include_viewport),
                    "blocked_reason": ""
                    if include_viewport
                    else "Viewport capture is disabled in agent config.",
                },
                "network_access": {
                    "available": bool(self.sandbox.allow_network_default),
                    "blocked_reason": ""
                    if self.sandbox.allow_network_default
                    else (
                        "Network access is blocked by sandbox policy unless a tool "
                        "explicitly allows it."
                    ),
                },
                "execution_profile": execution_profile,
                "local_script_execution": dict(
                    execution_profile["local_script_execution"]
                ),
                "dynamic_handler_execution": dict(
                    execution_profile["dynamic_handler_execution"]
                ),
            },
            storage_roots=resolve_storage_ownership(self.project_id),
            contract_metadata={
                "crud_matrix": PHASE1_CRUD_MATRIX_V1,
                "ownership_rules": PHASE1_OWNERSHIP_RULES_V1,
                "execution_profile_schema": "forge_execution_profile_v1",
            },
            confirmation_policy_schema=RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"],
            provenance=ProvenanceMetadata(created_by="tools.runtime", source="local"),
        )
        return record.to_dict()
    def _tool_matches_scope(
        self,
        tool: ToolDefinition,
        project_id: Optional[str],
    ) -> bool:
        if not bool(getattr(tool, "is_dynamic", False)):
            return True
        if project_id is None:
            return True
        actual = _normalize_project_id(getattr(tool, "project_id", None))
        if actual is None:
            return self.project_id == project_id
        return actual == project_id
    def _tool_package_id(self, tool: ToolDefinition) -> Optional[str]:
        metadata = dict(self._tool_schema_metadata.get(tool.name, {}))
        explicit = str(metadata.get("package_id") or "").strip()
        if explicit:
            return explicit
        provenance = getattr(tool, "provenance", None)
        if provenance is not None and str(
            getattr(provenance, "source", "") or ""
        ).strip().lower() == "store_package":
            token = str(getattr(provenance, "parent_id", "") or "").strip()
            return token or None
        return None
    def _tool_scope_class(self, tool: ToolDefinition) -> str:
        if self._tool_package_id(tool):
            return "package"
        if bool(getattr(tool, "is_dynamic", False)):
            return "project"
        return "system"
    def _package_activation_for_project(self, project_id: Optional[str]) -> set[str]:
        token = _normalize_project_id(project_id)
        if token is None:
            return set()
        active_project_id = self._active_scope_project_id()
        if token == active_project_id and self._bound_project_settings:
            return {
                str(item).strip()
                for item in list(
                    self._bound_project_settings.get("package_activation") or []
                )
                if str(item).strip()
            }
        owner = self.persistence.find_project_owner(token)
        if not owner:
            return set()
        try:
            settings = self.persistence.get_marketplace_project_settings(owner, token)
        except Exception:
            return set()
        return {
            str(item).strip()
            for item in list(settings.get("package_activation") or [])
            if str(item).strip()
        }
    def _filter_tools_for_scope(
        self,
        tools: List[ToolDefinition],
        project_id: Optional[str] = None,
    ) -> List[ToolDefinition]:
        effective_project_id = (
            self.project_id if project_id is None else _normalize_project_id(project_id)
        )
        filtered = list(tools)
        if effective_project_id is not None:
            filtered = [
                tool
                for tool in filtered
                if self._tool_matches_scope(tool, effective_project_id)
            ]
            active_packages = self._package_activation_for_project(
                effective_project_id
            )
            filtered = [
                tool
                for tool in filtered
                if self._tool_scope_class(tool) != "package"
                or self._tool_package_id(tool) in active_packages
            ]
        return filtered
