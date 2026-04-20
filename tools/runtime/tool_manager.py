"""Tool registry and execution for the ReAct agent."""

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

from dev.backend.services.persistence_service import PersistenceService
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.compute_bridge import ComputeBridge
from system.kernel.format_adapter import FormatAdapter
from system.kernel.http_client import fetch_url_bytes, validate_http_url
from system.kernel.audit import summarize_for_audit
from system.kernel.query_scope import normalize_access_scope
from system.kernel.script_forge import ScriptForge
from system.kernel.verification import ResultVerifier
from system.kernel.cost_controller import CostConfig, CostController
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.sandbox import SandboxManager
from system.settings.settings_registry import SettingsRegistry
from system.contracts.inventory_page_v1 import InventoryPage
from system.contracts.observation_record_v1 import Completeness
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
    "install_package",
    "install_store_package",
    "read_url",
    "register_tool",
    "register_vision_tool",
    "run_script",
    "spawn_agent",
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
    token = str(project_id or "").strip()
    return token or None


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


class ToolManager:
    """Registers and executes tools exposed to the ReAct loop."""

    default_sandbox_timeout: int
    default_sandbox_memory_mb: int

    def __init__(
        self,
        *,
        project_id: Optional[str] = None,
        context_store: Optional[ContextStore] = None,
        test_store: Optional[TestStore] = None,
        compute_bridge: Optional[ComputeBridge] = None,
        vision_toolbox: Optional[VisionToolbox] = None,
        builder: Optional[UniversalCodeBuilder] = None,
        working_dir: Optional[Path] = None,
        viewport_capturer: Optional[Callable[[], bytes]] = None,
        codegen_callback: Optional[Callable[[str], str]] = None,
        sandbox: Optional[SandboxManager] = None,
        script_forge: Optional[ScriptForge] = None,
        format_adapter: Optional[FormatAdapter] = None,
        cost_controller: Optional[CostController] = None,
        store_client: Optional[StoreClient] = None,
        verifier: Optional[ResultVerifier] = None,
        register_builtin: bool = True,
    ):
        inferred_project_id = _normalize_project_id(
            getattr(context_store, "project_id", None)
        )
        requested_project_id = _normalize_project_id(project_id)
        if (
            inferred_project_id is not None
            and requested_project_id is not None
            and inferred_project_id != requested_project_id
        ):
            raise ValueError(
                "ContextStore project scope does not match ToolManager scope"
            )
        self.project_id = requested_project_id or inferred_project_id
        self.context_store = context_store or ContextStore(project_id=self.project_id)
        self.test_store = test_store or TestStore()
        self.compute_bridge = compute_bridge or ComputeBridge(self.test_store)
        self.vision_toolbox = vision_toolbox or VisionToolbox(self.context_store)
        self.builder = builder or self._build_default_builder()
        ensure_canonical_roots()
        self.working_dir = (
            Path(working_dir) if working_dir is not None else USER_STATE_ROOT
        )
        self.working_dir.mkdir(parents=True, exist_ok=True)
        self.viewport_capturer = viewport_capturer
        self.codegen_callback = codegen_callback

        self.sandbox = sandbox or SandboxManager(
            self.working_dir / "temp_scripts",
            keep_temp=False,
            allow_network_default=False,
        )
        self.default_sandbox_timeout = 30
        self.default_sandbox_memory_mb = 512
        self.script_forge = script_forge or ScriptForge(self.sandbox)
        self.format_adapter = format_adapter or FormatAdapter(
            self.script_forge, self.sandbox
        )
        self.cost_controller = cost_controller or CostController(CostConfig())
        self.store_client = store_client or StoreClient(self.working_dir / "store")
        self.verifier = verifier or ResultVerifier()
        self.settings_registry = SettingsRegistry(self.working_dir / "settings.json")
        self.agent_capabilities = self._load_agent_capabilities()
        self._active_capability_envelope = CapabilityEnvelope()
        self.plugin_manager: Any = None
        self.agent_controller: Any = None
        self.view_manager: Any = None
        self._system_tool_registry: Any = None
        self._routing_through_system_registry = False
        self.tool_persistence = ToolPersistence(
            self.working_dir,
            project_id=self.project_id,
        )
        self.persistence = PersistenceService()
        self._dynamic_handler_sources: Dict[str, str] = {}
        self._tool_schema_metadata: Dict[str, Dict[str, Any]] = {}
        if hasattr(self.cost_controller, "set_tool_manager"):
            self.cost_controller.set_tool_manager(self)

        self._memory_file = self.working_dir / "memory_store.json"
        self._memory_entries: List[Dict[str, Any]] = self._load_memory_entries()
        self._baseline_file = self.working_dir / "baselines.json"
        self._baselines: Dict[str, Dict[str, Any]] = self._load_baselines()

        self._registry: Dict[str, ToolDefinition] = {}
        self._execution_scope = None
        self._bound_access_scope: Optional[str] = None
        self._bound_project_id: Optional[str] = None
        self._bound_project_settings: Dict[str, Any] = {}
        self._bound_budget_policy: Dict[str, Any] = {}
        if register_builtin:
            self.register_builtin_tools()
        self._load_persisted_dynamic_tools()
        self._load_store_installed_capabilities()

    @property
    def registry(self) -> Dict[str, ToolDefinition]:
        return dict(self._registry)

    def set_builder(self, builder: Optional[UniversalCodeBuilder]) -> None:
        self.builder = builder

    def set_viewport_capturer(self, capturer: Optional[Callable[[], bytes]]) -> None:
        self.viewport_capturer = capturer

    def bind_view_manager(self, view_manager: Any = None) -> None:
        self.view_manager = view_manager
        if (
            self.view_manager is not None
            and isinstance(self.settings_registry, SettingsRegistry)
            and hasattr(self.view_manager, "set_settings_registry")
        ):
            self.view_manager.set_settings_registry(self.settings_registry)

    def bind_management_context(
        self,
        *,
        plugin_manager: Any = None,
        settings_registry: Optional[SettingsRegistry] = None,
        agent_controller: Any = None,
    ) -> None:
        if plugin_manager is not None:
            self.plugin_manager = plugin_manager
            tool_registry = getattr(plugin_manager, "tool_registry", None)
            if getattr(tool_registry, "manager", None) is self:
                self._system_tool_registry = tool_registry
            else:
                self._system_tool_registry = None
            if settings_registry is None:
                candidate = getattr(plugin_manager, "settings_registry", None)
                if isinstance(candidate, SettingsRegistry):
                    settings_registry = candidate
        if isinstance(settings_registry, SettingsRegistry):
            self.settings_registry = settings_registry
            if self.view_manager is not None and hasattr(
                self.view_manager, "set_settings_registry"
            ):
                self.view_manager.set_settings_registry(settings_registry)
        if agent_controller is not None:
            self.agent_controller = agent_controller
        self.agent_capabilities = self._load_agent_capabilities()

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

    def _normalize_audit_actor(self, actor: str) -> str:
        token = str(actor or "user").strip().lower()
        if token in {"agent", "system"}:
            return token
        return "user"

    def _resolve_audit_actor_id(
        self,
        actor: str,
        *,
        preferred_agent_id: Optional[str] = None,
    ) -> Optional[str]:
        actor_token = self._normalize_audit_actor(actor)
        if actor_token != "agent":
            return None
        explicit = str(preferred_agent_id or "").strip()
        if explicit:
            return explicit
        controller = self.agent_controller
        getter = getattr(controller, "get_active_agent_id", None)
        if callable(getter):
            resolved = getter()
            token = str(resolved or "").strip()
            return token or None
        return None

    def _audit_identity(
        self,
        actor: str = "user",
        *,
        preferred_agent_id: Optional[str] = None,
    ) -> tuple[str, Optional[str]]:
        actor_token = self._normalize_audit_actor(actor)
        actor_id = self._resolve_audit_actor_id(
            actor_token,
            preferred_agent_id=preferred_agent_id,
        )
        return actor_token, actor_id

    def _audit_tool_crud(
        self,
        *,
        operation: str,
        before: Dict[str, Any] | None = None,
        after: Dict[str, Any] | None = None,
        actor: str = "user",
        actor_id: Optional[str] = None,
    ) -> None:
        resource = dict(after or before or {})
        resource_id = str(resource.get("id") or resource.get("name") or "").strip()
        actor_token = self._normalize_audit_actor(actor)
        audit_actor_id = self._resolve_audit_actor_id(
            actor_token,
            preferred_agent_id=actor_id,
        )
        self.context_store.create_action_log(
            action_type="runtime_crud",
            status="succeeded",
            tool_name=f"tools.{operation}",
            input_summary={
                "resource": "tools",
                "operation": operation,
                "resource_id": resource_id,
                "actor": actor_token,
                "actor_id": audit_actor_id,
            },
            input_payload={
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            output={
                "resource": "tools",
                "operation": operation,
                "resource_id": resource_id,
                "actor": actor_token,
                "actor_id": audit_actor_id,
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            provenance=ProvenanceMetadata(
                created_by="tools.runtime",
                parent_id=audit_actor_id,
                source=actor_token,
            ),
        )

    def get_tool_permission_defaults(self) -> Dict[str, str]:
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
        return fallback if fallback in {"allow", "ask", "deny"} else "allow"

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
        return record.to_dict()

    def get_capability_matrix(
        self,
        *,
        tool_mode: str = "function_calling",
        allow_custom_tests: bool = False,
        include_viewport: bool = False,
        surface: str = "react_runtime",
    ) -> Dict[str, Any]:
        enabled_tools = sorted(
            tool.name for tool in self._filter_tools_for_scope(self.get_enabled_tools())
        )
        listed_tools = self.list_tools(include_disabled=True)
        tool_exposure_rows = [
            {
                "id": str(item.get("id", "")),
                "enabled": bool(item.get("enabled", False)),
                "category": str(item.get("category", "")),
                "tool_type": str(item.get("tool_type", "")),
                "interaction_type": str(item.get("interaction_type", "")),
            }
            for item in listed_tools
        ]
        record = CapabilityMatrixRecord(
            actor="julia",
            surface=surface,
            tool_mode=str(tool_mode or "function_calling"),
            permissions={
                "agent_capabilities": self.get_agent_capabilities(),
                "tool_permission_defaults": self.get_tool_permission_defaults(),
            },
            tool_exposure={
                "enabled_tools": enabled_tools,
                "available_tools": tool_exposure_rows,
                "tool_count": len(tool_exposure_rows),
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
            },
            storage_roots=resolve_storage_ownership(self.project_id),
            contract_metadata={
                "crud_matrix": PHASE1_CRUD_MATRIX_V1,
                "ownership_rules": PHASE1_OWNERSHIP_RULES_V1,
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

    def _normalize_tool_type(self, tool: ToolDefinition) -> str:
        token = str(getattr(tool, "tool_type", "") or "").strip().lower()
        if token:
            return token
        if tool.name in VISION_TOOL_NAMES:
            return "vision"
        if str(getattr(tool, "category", "") or "").strip().lower() == "vision":
            return "vision"
        return "system"

    def _normalize_interaction_type(self, tool: ToolDefinition) -> str:
        token = str(getattr(tool, "interaction_type", "") or "").strip().lower()
        if token in {"choose", "configure"}:
            return token
        if token == "toggle":
            if any(schema.enum for schema in tool.parameters.values()):
                return "choose"
            if tool.parameters:
                return "configure"
            return "toggle"
        override = INTERACTION_TYPE_OVERRIDES.get(tool.name)
        if override:
            return override
        if any(schema.enum for schema in tool.parameters.values()):
            return "choose"
        if tool.parameters:
            return "configure"
        return "toggle"

    def _coerce_parameter_value(self, schema: ParamSchema, value: Any) -> Any:
        schema_type = str(schema.type or "string").strip().lower()
        coerced: Any
        if schema_type == "boolean":
            if isinstance(value, bool):
                coerced = value
            elif isinstance(value, (int, float)):
                coerced = bool(value)
            else:
                token = str(value).strip().lower()
                if token in {"1", "true", "yes", "on"}:
                    coerced = True
                elif token in {"0", "false", "no", "off"}:
                    coerced = False
                else:
                    raise ValueError(f"Invalid boolean value '{value}'")
        elif schema_type == "integer":
            coerced = int(value)
        elif schema_type == "number":
            coerced = float(value)
        elif schema_type == "array":
            if isinstance(value, list):
                coerced = list(value)
            else:
                raise ValueError("Expected array value")
        elif schema_type == "object":
            if isinstance(value, dict):
                coerced = dict(value)
            else:
                raise ValueError("Expected object value")
        else:
            coerced = str(value)

        if schema.enum and coerced not in set(schema.enum):
            raise ValueError(
                f"Invalid value '{coerced}' for enum parameter. "
                f"Allowed: {', '.join(schema.enum)}"
            )
        return coerced

    def _parse_param_schema(self, raw_schema: Dict[str, Any]) -> ParamSchema:
        if not isinstance(raw_schema, dict):
            raise ValueError("Parameter schema must be an object")
        param_type = str(raw_schema.get("type", "string") or "string").strip().lower()
        if param_type not in {
            "string",
            "integer",
            "number",
            "boolean",
            "array",
            "object",
        }:
            raise ValueError(f"Unsupported parameter type '{param_type}'")
        enum_values: Optional[List[str]] = None
        raw_enum = raw_schema.get("enum")
        if isinstance(raw_enum, list) and raw_enum:
            enum_values = [str(item) for item in raw_enum]
        minimum_raw = raw_schema.get("minimum")
        maximum_raw = raw_schema.get("maximum")
        minimum = float(minimum_raw) if isinstance(minimum_raw, (int, float)) else None
        maximum = float(maximum_raw) if isinstance(maximum_raw, (int, float)) else None
        return ParamSchema(
            type=param_type,
            description=str(raw_schema.get("description", "") or "").strip(),
            required=bool(raw_schema.get("required", False)),
            enum=enum_values,
            minimum=minimum,
            maximum=maximum,
            default=raw_schema.get("default"),
        )

    def _parse_output_schema(self, raw_schema: Any) -> Optional[OutputSchema]:
        if raw_schema in (None, ""):
            return None
        if not isinstance(raw_schema, dict):
            raise ValueError("output_schema must be an object")
        schema_type = str(raw_schema.get("type", "object")).strip() or "object"
        properties: Dict[str, ParamSchema] = {}
        raw_properties = raw_schema.get("properties", {})
        if isinstance(raw_properties, dict):
            for key, value in raw_properties.items():
                token = str(key).strip()
                if not token:
                    continue
                if not isinstance(value, dict):
                    raise ValueError(
                        f"Output schema property '{token}' must be an object"
                    )
                properties[token] = self._parse_param_schema(value)
        mime_type = raw_schema.get("mime_type")
        return OutputSchema(
            type=schema_type,
            description=str(raw_schema.get("description", "")).strip(),
            properties=properties,
            mime_type=str(mime_type).strip() if mime_type else None,
        )

    def _parse_compute_requirements(
        self,
        raw_compute: Any,
    ) -> Optional[ComputeRequirements]:
        if raw_compute in (None, ""):
            return None
        if not isinstance(raw_compute, dict):
            raise ValueError("compute must be an object")
        prefer = str(raw_compute.get("prefer", "cpu")).strip().lower() or "cpu"
        if prefer not in {"cpu", "gpu"}:
            prefer = "cpu"
        node = str(raw_compute.get("node", "small")).strip().lower() or "small"
        return ComputeRequirements(
            prefer=prefer,
            node=node,
            memory_mb=max(32, int(raw_compute.get("memory_mb", 512) or 512)),
            timeout_seconds=max(
                1,
                int(
                    raw_compute.get("timeout_seconds", self.default_sandbox_timeout)
                    or self.default_sandbox_timeout
                ),
            ),
            estimated_cost_usd=max(
                0.0, float(raw_compute.get("estimated_cost_usd", 0.0) or 0.0)
            ),
        )

    def _default_output_schema(self, tool: ToolDefinition) -> OutputSchema:
        name = str(tool.name).strip()
        if name in {"generate_image", "capture_viewport"}:
            return OutputSchema(
                type="image",
                mime_type="image/png",
                description=f"Image output from {name}",
            )
        if name in {"generate_model", "export_model"}:
            return OutputSchema(
                type="model_3d",
                description=f"3D model output from {name}",
            )
        return OutputSchema(
            type="object",
            description=f"Structured response payload from {name}",
        )

    def _validate_execute_args(
        self,
        tool: ToolDefinition,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        validated: Dict[str, Any] = {}
        for param_name, schema in tool.parameters.items():
            if param_name in payload:
                candidate = self._coerce_parameter_value(schema, payload[param_name])
                if schema.minimum is not None and isinstance(candidate, (int, float)):
                    if candidate < schema.minimum:
                        raise ValueError(
                            f"Parameter '{param_name}' value {candidate} is below minimum {schema.minimum}"
                        )
                if schema.maximum is not None and isinstance(candidate, (int, float)):
                    if candidate > schema.maximum:
                        raise ValueError(
                            f"Parameter '{param_name}' value {candidate} exceeds maximum {schema.maximum}"
                        )
                validated[param_name] = candidate
            elif schema.required:
                raise ValueError(
                    f"Missing required parameter: '{param_name}' for tool '{tool.name}'"
                )

        for key, value in payload.items():
            if key in validated:
                continue
            if key.startswith("_"):
                validated[key] = value
                continue
            if key not in tool.parameters:
                logger.warning(
                    "Tool '%s' received unknown parameter '%s'; passing through.",
                    tool.name,
                    key,
                )
            validated[key] = value
        return validated

    def _default_parameter_values(self, tool: ToolDefinition) -> Dict[str, Any]:
        defaults: Dict[str, Any] = {}
        for name, schema in tool.parameters.items():
            if schema.default is not None:
                defaults[name] = deepcopy(schema.default)
            elif schema.enum:
                defaults[name] = schema.enum[0]
        return defaults

    def _normalize_parameter_values(
        self,
        tool: ToolDefinition,
        values: Dict[str, Any],
    ) -> Dict[str, Any]:
        updates: Dict[str, Any] = {}
        for raw_key, raw_value in values.items():
            key = str(raw_key).strip()
            if not key:
                continue
            schema = tool.parameters.get(key)
            if schema is None:
                raise ValueError(f"Unknown parameter '{key}' for tool '{tool.name}'")
            updates[key] = self._coerce_parameter_value(schema, raw_value)
        return updates

    def _prepare_tool_definition(self, tool: ToolDefinition) -> ToolDefinition:
        tool.tool_type = self._normalize_tool_type(tool)
        tool.interaction_type = self._normalize_interaction_type(tool)
        if tool.output_schema is None:
            tool.output_schema = self._default_output_schema(tool)
        defaults = self._default_parameter_values(tool)
        current_values: Dict[str, Any] = {}
        if isinstance(getattr(tool, "parameter_values", None), dict):
            current_values = self._normalize_parameter_values(
                tool, tool.parameter_values
            )
        tool.parameter_values = {**defaults, **current_values}
        return tool

    def _build_input_schema(self, tool: ToolDefinition) -> Dict[str, Any]:
        properties: Dict[str, Any] = {}
        required: List[str] = []
        for name, schema in tool.parameters.items():
            properties[name] = schema.to_json_schema()
            if schema.required:
                required.append(name)
        return {
            "type": "object",
            "properties": properties,
            "required": required,
        }

    def _tool_to_payload(self, tool: ToolDefinition) -> Dict[str, Any]:
        package_id = self._tool_package_id(tool)
        payload: Dict[str, Any] = {
            "id": tool.name,
            "name": tool.name,
            "description": tool.description,
            "category": tool.category,
            "tool_type": tool.tool_type,
            "interaction_type": tool.interaction_type,
            "enabled": bool(tool.enabled),
            "requires_model": bool(tool.requires_model),
            "parameters": dict(tool.parameter_values),
            "schema": self._build_input_schema(tool),
            "output_schema": tool.output_schema.to_json_schema()
            if tool.output_schema
            else None,
            "compute": tool.compute.to_dict() if tool.compute else None,
            "is_dynamic": bool(getattr(tool, "is_dynamic", False)),
            "source": str(getattr(tool, "source", "builtin") or "builtin"),
            "project_id": _normalize_project_id(getattr(tool, "project_id", None)),
            "package_id": package_id,
            "scope_class": self._tool_scope_class(tool),
            "provenance": tool.provenance.to_dict(),
        }
        payload.update(self._tool_schema_metadata.get(tool.name, {}))
        if tool.interaction_type == "choose":
            for param_name, schema in tool.parameters.items():
                if schema.enum:
                    payload["choice"] = {
                        "parameter": param_name,
                        "options": list(schema.enum),
                        "value": tool.parameter_values.get(
                            param_name,
                            schema.default
                            if schema.default is not None
                            else schema.enum[0],
                        ),
                    }
                    break
        return payload

    def list_tools(
        self,
        *,
        include_disabled: bool = True,
        project_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        tools = (
            list(self._registry.values())
            if include_disabled
            else self.get_enabled_tools()
        )
        tools = self._filter_tools_for_scope(tools, project_id)
        return [
            self._tool_to_payload(tool)
            for tool in sorted(tools, key=lambda item: item.name.lower())
        ]

    def get_inventory_records(
        self,
        resource_type: str,
        **filters: Any,
    ) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
        token = str(resource_type or "").strip().lower()
        if token == "tools":
            return (
                self.list_tools(
                    include_disabled=bool(filters.get("include_disabled", True)),
                    project_id=_normalize_project_id(filters.get("project_id")),
                ),
                {},
            )

        if token == "agents":
            controller = self.agent_controller
            lister = getattr(controller, "list_agents", None)
            if not callable(lister):
                return [], {}
            payload = lister()
            records = [
                dict(item)
                for item in list(payload.get("agents") or [])
                if isinstance(item, dict)
            ]
            extras: Dict[str, Any] = {}
            active_agent_id = str(payload.get("active_agent_id", "") or "").strip()
            if active_agent_id:
                extras["active_agent_id"] = active_agent_id
            return records, extras

        if token == "projects":
            user_id = str(filters.get("user_id", "") or "").strip()
            if not user_id:
                return [], {}
            try:
                from dev.backend.services.persistence_service import PersistenceService
            except Exception:
                return [], {"user_id": user_id}
            rows = PersistenceService().list_projects(
                user_id,
                include_archived=bool(filters.get("include_archived", False)),
            )
            requested_project_id = _normalize_project_id(filters.get("project_id"))
            records: List[Dict[str, Any]] = []
            for row in rows:
                payload = dict(row)
                payload.setdefault("workspace_type", "workspace")
                if (
                    requested_project_id
                    and str(payload.get("id", "")).strip() != requested_project_id
                ):
                    continue
                records.append(payload)
            extras = {"user_id": user_id}
            if requested_project_id:
                extras["project_id"] = requested_project_id
            return records, extras

        if token == "files":
            role = str(filters.get("role", "all") or "all").strip().lower() or "all"
            rows = self.context_store.list_file_records(
                limit=None,
                role=None if role == "all" else role,
            )
            return [row.to_dict() for row in rows], {}

        if token == "items":
            kind = str(filters.get("kind", "") or "").strip() or None
            session_id = str(filters.get("session_id", "") or "").strip() or None
            rows = self.context_store.list_items(
                limit=None,
                kind=kind,
                session_id=session_id,
            )
            return [row.to_dict() for row in rows], {}

        if token == "visions":
            kind = str(filters.get("kind", "all") or "all").strip().lower() or "all"
            rows = self.context_store.list_vision_records(
                limit=None,
                kind=None if kind == "all" else kind,
            )
            return [row.to_dict() for row in rows], {}

        raise KeyError(f"Unknown inventory resource type: {resource_type}")

    def _set_tool_schema_metadata(self, name: str, **metadata: Any) -> None:
        token = str(name or "").strip()
        if not token:
            return
        payload = dict(self._tool_schema_metadata.get(token, {}))
        payload.update(metadata)
        self._tool_schema_metadata[token] = payload

    def _inventory_filters_for_resource(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(resource_type or "").strip().lower()
        if token == "tools":
            return {"include_disabled": bool(args.get("include_disabled", True))}
        if token == "projects":
            return {
                "user_id": str(args.get("user_id", "") or "").strip(),
                "include_archived": bool(args.get("include_archived", False)),
                "project_id": _normalize_project_id(args.get("project_id")),
            }
        if token == "files":
            return {
                "role": str(args.get("role", "all") or "all").strip().lower() or "all"
            }
        if token == "items":
            return {
                "kind": str(args.get("kind", "") or "").strip(),
                "session_id": str(args.get("session_id", "") or "").strip(),
            }
        if token == "visions":
            return {
                "kind": str(args.get("kind", "all") or "all").strip().lower() or "all"
            }
        return {}

    def _inventory_page_from_records(
        self,
        resource_type: str,
        records: List[Dict[str, Any]],
        *,
        page_size: int,
        cursor: Optional[str] = None,
    ) -> InventoryPage:
        normalized_page_size = max(1, int(page_size or 50))
        start_index = 0
        cursor_token = str(cursor or "").strip()
        if cursor_token:
            try:
                start_index = max(0, int(cursor_token))
            except ValueError:
                start_index = 0
        total_count = len(records)
        end_index = min(total_count, start_index + normalized_page_size)
        page_items = list(records[start_index:end_index])
        has_more = end_index < total_count
        is_paginated = start_index > 0 or has_more
        return InventoryPage(
            resource_type=resource_type,
            page_items=page_items,
            total_count=total_count,
            page_number=(start_index // normalized_page_size) + 1,
            page_size=normalized_page_size,
            has_more=has_more,
            completeness=(
                Completeness.PAGINATED if is_paginated else Completeness.COMPLETE
            ),
        )

    def _legacy_inventory_result(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        spec = get_inventory_spec(resource_type)
        records, extras = self.get_inventory_records(
            resource_type,
            **self._inventory_filters_for_resource(resource_type, args),
        )
        raw_limit = args.get("limit")
        page_size = (
            len(records) or 50 if raw_limit in (None, "") else int(raw_limit or 20)
        )
        page_size = max(1, min(100, page_size))
        cursor = str(args.get("cursor", "") or "").strip() or None
        page = self._inventory_page_from_records(
            resource_type,
            records,
            page_size=page_size,
            cursor=cursor,
        )
        return legacy_payload_from_page(spec, page, cursor=cursor, extras=extras)

    def _v2_inventory_result(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        records, extras = self.get_inventory_records(
            resource_type,
            **self._inventory_filters_for_resource(resource_type, args),
        )
        page_size = max(1, min(100, int(args.get("page_size", 50) or 50)))
        cursor = str(args.get("cursor", "") or "").strip() or None
        page = self._inventory_page_from_records(
            resource_type,
            records,
            page_size=page_size,
            cursor=cursor,
        )
        return page_to_v2_payload(page, cursor=cursor, extras=extras)

    def _summary_inventory_result(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        spec = get_inventory_spec(resource_type)
        records, extras = self.get_inventory_records(
            resource_type,
            **self._inventory_filters_for_resource(resource_type, args),
        )
        group_field = str(
            args.get("group_by", spec.default_group_field) or spec.default_group_field
        ).strip() or str(spec.default_group_field)
        payload = aggregate_from_items(
            resource_type,
            records,
            group_field=group_field,
        ).to_dict()
        payload.update(extras)
        return payload

    def update_tool(
        self,
        name: str,
        *,
        enabled: Optional[bool] = None,
        parameter_values: Optional[Dict[str, Any]] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        tool = self._registry.get(name)
        if tool is None:
            raise KeyError(f"Unknown tool: {name}")
        before_payload = self._tool_to_payload(tool)

        if enabled is not None:
            tool.enabled = bool(enabled)

        if parameter_values is not None:
            if not isinstance(parameter_values, dict):
                raise ValueError("parameter_values must be an object")
            updates = self._normalize_parameter_values(tool, parameter_values)
            merged = dict(tool.parameter_values)
            merged.update(updates)
            tool.parameter_values = merged

        if bool(getattr(tool, "is_dynamic", False)):
            self.tool_persistence.save(
                tool,
                self._dynamic_handler_sources.get(name, ""),
                project_id=(
                    _normalize_project_id(getattr(tool, "project_id", None))
                    or self.project_id
                ),
            )

        payload = self._tool_to_payload(tool)
        self._audit_tool_crud(
            operation="update",
            before=before_payload,
            after=payload,
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return payload

    def create_tool(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        return self._register_dynamic_tool(
            request,
            check_capability=False,
            persist=True,
            legacy_vision_defaults=False,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )

    def delete_dynamic_tool(
        self,
        name: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        token = str(name).strip()
        if not token:
            raise ValueError("tool_name is required")
        tool = self._registry.get(token)
        if tool is None:
            raise KeyError(f"Unknown tool: {token}")
        if not bool(getattr(tool, "is_dynamic", False)):
            raise ValueError(f"Cannot delete builtin tool: {token}")
        before_payload = self._tool_to_payload(tool)
        self.unregister(token)
        self._audit_tool_crud(
            operation="delete",
            before=before_payload,
            after={"id": token, "name": token, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return {"tool_name": token, "deleted": True}

    def register(self, tool: ToolDefinition) -> None:
        prepared = self._prepare_tool_definition(tool)
        system_registry = self._system_tool_registry
        if system_registry is not None and not self._routing_through_system_registry:
            self._routing_through_system_registry = True
            try:
                system_registry.register(prepared)
                return
            finally:
                self._routing_through_system_registry = False
        self._registry[prepared.name] = prepared

    def unregister(self, name: str) -> None:
        token = str(name).strip()
        if not token:
            return
        system_registry = self._system_tool_registry
        if system_registry is not None and not self._routing_through_system_registry:
            self._routing_through_system_registry = True
            try:
                system_registry.unregister(token)
                return
            finally:
                self._routing_through_system_registry = False
        removed = self._registry.pop(token, None)
        self._dynamic_handler_sources.pop(token, None)
        if removed is not None and bool(getattr(removed, "is_dynamic", False)):
            self.tool_persistence.delete(
                token,
                project_id=(
                    _normalize_project_id(getattr(removed, "project_id", None))
                    or self.project_id
                ),
            )

    def set_enabled(self, name: str, enabled: bool) -> None:
        if name in self._registry:
            self.update_tool(name, enabled=enabled)

    def set_enabled_tools(self, enabled_tools: List[str]) -> None:
        names = {str(item).strip() for item in enabled_tools if str(item).strip()}
        if "__none__" in names:
            for tool in self._registry.values():
                tool.enabled = False
            return
        if not names or "all" in names:
            for tool in self._registry.values():
                tool.enabled = True
            return
        for name, tool in self._registry.items():
            tool.enabled = name in names

    def get_enabled_tools(self) -> List[ToolDefinition]:
        effective_project_id = self._active_scope_project_id()
        return [
            tool
            for tool in self._filter_tools_for_scope(
                list(self._registry.values()), effective_project_id
            )
            if tool.enabled
        ]

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        schemas: List[Dict[str, Any]] = []
        for tool in self._filter_tools_for_scope(self.get_enabled_tools()):
            input_schema = self._build_input_schema(tool)
            payload = {
                "name": tool.name,
                "description": tool.description,
                "tool_type": tool.tool_type,
                "interaction_type": tool.interaction_type,
                "enabled": bool(tool.enabled),
                "parameters": dict(tool.parameter_values),
                "input_schema": input_schema,
                "output_schema": tool.output_schema.to_json_schema()
                if tool.output_schema
                else None,
                "compute": tool.compute.to_dict() if tool.compute else None,
                "source": str(getattr(tool, "source", "builtin") or "builtin"),
                "provenance": tool.provenance.to_dict(),
            }
            payload.update(self._tool_schema_metadata.get(tool.name, {}))
            schemas.append(payload)
        return schemas

    def get_route_candidates(
        self,
        *,
        turn_class: str,
        query: str = "",
        selected_tool_ids: Optional[List[str]] = None,
        execution_mode: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        del query
        mode = str(execution_mode or "").strip().lower() or "dynamic_both"
        if mode not in {"local_files", "ai_tool_live_creation", "dynamic_both"}:
            mode = "dynamic_both"
        enabled_tools = self._filter_tools_for_scope(self.get_enabled_tools())
        enabled_tool_names = [tool.name for tool in enabled_tools]
        enabled_tool_set = set(enabled_tool_names)
        selected_names = [
            str(item).strip()
            for item in list(selected_tool_ids or [])
            if str(item).strip()
        ]
        selected_tool_set = {
            name for name in selected_names if name in enabled_tool_set
        }

        def _dedupe(values: List[str]) -> List[str]:
            seen: set[str] = set()
            rows: List[str] = []
            for value in values:
                token = str(value or "").strip()
                if not token or token in seen:
                    continue
                seen.add(token)
                rows.append(token)
            return rows

        def _tool_names_for(
            route_id: str,
            *,
            preferred: Optional[set[str]] = None,
        ) -> List[str]:
            if route_id != "recovery" and selected_tool_set:
                return list(selected_names)
            if preferred:
                preferred_names = [
                    name for name in enabled_tool_names if name in preferred
                ]
                if preferred_names:
                    return _dedupe(preferred_names)
            return _dedupe(enabled_tool_names[:6])

        def _candidate(
            route_id: str,
            *,
            label: str,
            locality: str,
            is_external: bool,
            cost_hint: str,
            privacy_hint: str,
            tool_names: List[str],
        ) -> Dict[str, Any]:
            return {
                "route_id": route_id,
                "label": label,
                "allowed": True,
                "configured": True,
                "locality": locality,
                "is_external": is_external,
                "cost_hint": cost_hint,
                "privacy_hint": privacy_hint,
                "tool_names": _dedupe(tool_names),
                "metadata": {
                    "turn_class": str(turn_class or "").strip(),
                    "mode_selector_only": True,
                    "execution_mode": mode,
                },
            }

        local_route_id = _LOCAL_ROUTE_CLASS_HINTS.get(
            str(turn_class or "").strip().lower(),
            "local_artifact",
        )
        candidates: List[Dict[str, Any]] = []
        if local_route_id == "local_inspect":
            candidates.append(
                _candidate(
                    "local_inspect",
                    label="Use local inspection and inventory tools",
                    locality="local",
                    is_external=False,
                    cost_hint="low",
                    privacy_hint="workspace",
                    tool_names=_tool_names_for(
                        "local_inspect",
                        preferred=_INSPECT_ROUTE_TOOL_HINTS,
                    ),
                )
            )
        else:
            candidates.append(
                _candidate(
                    "local_artifact",
                    label="Use local artifact tools",
                    locality="local",
                    is_external=False,
                    cost_hint="low",
                    privacy_hint="workspace",
                    tool_names=_tool_names_for("local_artifact"),
                )
            )

        live_creation_tool_names = _tool_names_for(
            "live_creation",
            preferred=_LIVE_CREATION_ROUTE_TOOL_HINTS,
        )
        if (
            mode in {"ai_tool_live_creation", "dynamic_both"}
            and live_creation_tool_names
        ):
            candidates.append(
                _candidate(
                    "live_creation",
                    label="Create or adapt a local helper live",
                    locality="local",
                    is_external=False,
                    cost_hint="medium",
                    privacy_hint="workspace",
                    tool_names=live_creation_tool_names,
                )
            )
        if mode == "local_files":
            candidates = [
                candidate
                for candidate in candidates
                if candidate.get("route_id") in {"local_inspect", "local_artifact"}
            ]
        elif mode == "ai_tool_live_creation":
            candidates = [
                candidate
                for candidate in candidates
                if candidate.get("route_id") == "live_creation"
            ]
        budget_snapshot = self.get_budget_snapshot()
        warning_reached = bool(budget_snapshot.get("warning_reached"))
        hard_cap_reached = bool(budget_snapshot.get("hard_cap_reached"))
        for candidate in candidates:
            metadata = dict(candidate.get("metadata") or {})
            metadata["budget"] = {
                "project_id": budget_snapshot.get("project_id"),
                "warning_reached": warning_reached,
                "hard_cap_reached": hard_cap_reached,
            }
            if warning_reached:
                metadata["budget_warning"] = "Project warning threshold reached."
            if hard_cap_reached:
                candidate["allowed"] = False
                candidate["blocked_reason"] = "Project hard cap reached."
            candidate["metadata"] = metadata
        return candidates

    def get_execution_scope(self):
        return self._execution_scope

    def get_tool_definition(self, tool_name: str) -> Optional[ToolDefinition]:
        token = str(tool_name or "").strip()
        if not token:
            return None
        return self._registry.get(token)

    def is_tool_read_only(self, tool_name: str) -> bool:
        token = str(tool_name or "").strip().lower()
        if not token:
            return False
        if token.startswith(_READ_ONLY_TOOL_PREFIXES):
            return True
        tool = self.get_tool_definition(token)
        if tool is None:
            return False
        if str(getattr(tool, "interaction_type", "") or "").strip().lower() == "toggle":
            return True
        output_schema = getattr(tool, "output_schema", None)
        if output_schema is not None and str(
            getattr(output_schema, "type", "")
        ).strip().lower() in {
            "inventory_page_v1",
            "inventory_aggregate_v1",
        }:
            return True
        return False

    def is_administrative_tool(self, tool_name: str) -> bool:
        token = str(tool_name or "").strip().lower()
        return token in _ADMINISTRATIVE_TOOL_NAMES

    def describe_tool_for_governance(
        self,
        tool_name: str,
        *,
        arguments: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        token = str(tool_name or "").strip()
        tool = self.get_tool_definition(token)
        read_only = self.is_tool_read_only(token)
        metadata: Dict[str, Any] = {
            "tool_name": token,
            "read_only": read_only,
            "administrative": self.is_administrative_tool(token),
            "category": str(getattr(tool, "category", "") or "") if tool else "",
            "tool_type": str(getattr(tool, "tool_type", "") or "") if tool else "",
            "interaction_type": (
                str(getattr(tool, "interaction_type", "") or "") if tool else ""
            ),
            "resource_locks": [],
        }
        metadata.update(self._tool_schema_metadata.get(token, {}))
        if tool is not None:
            metadata["project_id"] = _normalize_project_id(
                getattr(tool, "project_id", None)
            )
            metadata["package_id"] = self._tool_package_id(tool)
            metadata["scope_class"] = self._tool_scope_class(tool)
        if read_only:
            return metadata
        payload = dict(arguments or {})
        locks: List[str] = []
        for key in (
            "path",
            "target_path",
            "work_item_id",
            "item_id",
            "file_id",
            "vision_id",
        ):
            value = str(payload.get(key, "")).strip()
            if value:
                locks.append(f"{key}:{value}")
        if not locks:
            locks.append(f"tool:{token.lower()}")
        metadata["resource_locks"] = sorted(set(locks))
        return metadata

    @contextmanager
    def execution_scope_binding(self, scope):
        previous = self._execution_scope
        self._execution_scope = scope
        try:
            yield self
        finally:
            self._execution_scope = previous

    def _active_scope_project_id(self) -> Optional[str]:
        return _normalize_project_id(self._bound_project_id) or self.project_id

    def _effective_access_scope(self) -> str:
        scope = normalize_access_scope(self._bound_access_scope)
        if scope == "project" and self._active_scope_project_id() is None:
            return "workspace"
        return scope

    def _access_scope_root(self) -> Path:
        if self._effective_access_scope() == "project":
            project_id = self._active_scope_project_id()
            if project_id:
                base_root = Path(getattr(self.context_store, "root", self.working_dir))
                return (base_root / "projects" / project_id).resolve()
        return self.working_dir.resolve()

    @contextmanager
    def access_scope_binding(
        self,
        *,
        access_scope: Optional[str] = None,
        project_id: Optional[str] = None,
    ):
        previous_scope = self._bound_access_scope
        previous_project_id = self._bound_project_id
        previous_project_settings = dict(self._bound_project_settings or {})
        previous_budget_policy = dict(self._bound_budget_policy or {})
        previous_runtime_settings = {
            "budget_limit": float(self.cost_controller.config.session_budget_usd),
            "auto_approve_under": float(
                self.cost_controller.config.auto_approve_under_usd
            ),
            "ask_user_over": float(self.cost_controller.config.ask_user_over_usd),
        }
        self._bound_access_scope = normalize_access_scope(access_scope)
        self._bound_project_id = _normalize_project_id(project_id)
        self._bound_project_settings = {}
        self._bound_budget_policy = {}
        if self._bound_project_id:
            owner_id = self.persistence.find_project_owner(self._bound_project_id)
            if owner_id:
                try:
                    self._bound_project_settings = (
                        self.persistence.get_marketplace_project_settings(
                            owner_id,
                            self._bound_project_id,
                        )
                    )
                except Exception:
                    self._bound_project_settings = {}
                try:
                    self._bound_budget_policy = self.persistence.get_project_budget_policy(
                        owner_id,
                        self._bound_project_id,
                    )
                except Exception:
                    self._bound_budget_policy = {}
        hard_cap_usd = max(
            0.0,
            float(self._bound_budget_policy.get("hard_cap_cents", 0) or 0) / 100.0,
        )
        warning_usd = max(
            0.0,
            float(self._bound_budget_policy.get("spend_warning_cents", 0) or 0)
            / 100.0,
        )
        runtime_updates: Dict[str, float] = {}
        if hard_cap_usd > 0.0:
            runtime_updates["budget_limit"] = hard_cap_usd
        if warning_usd > 0.0:
            runtime_updates["ask_user_over"] = min(
                previous_runtime_settings["ask_user_over"],
                warning_usd,
            )
        if runtime_updates:
            self.apply_runtime_settings(**runtime_updates)
        try:
            yield self
        finally:
            self.apply_runtime_settings(**previous_runtime_settings)
            self._bound_access_scope = previous_scope
            self._bound_project_id = previous_project_id
            self._bound_project_settings = previous_project_settings
            self._bound_budget_policy = previous_budget_policy

    def _execute_unguarded(self, name: str, args: Dict[str, Any]) -> Any:
        tool = self._registry.get(name)
        if tool is None:
            raise KeyError(f"Unknown tool: {name}")
        if not tool.enabled:
            raise RuntimeError(f"Tool is disabled: {name}")
        if tool.requires_model and self.builder is None:
            raise RuntimeError(f"Tool requires an active model: {name}")

        normalized_args = self._normalize_compat_execute_args(name, args)
        payload = dict(tool.parameter_values)
        payload.update(normalized_args)
        payload = self._validate_execute_args(tool, payload)
        estimate = self.cost_controller.estimate(name, payload)
        approved_override = bool(
            payload.pop("_permission_approved", False)
            or payload.pop("_cost_approved", False)
            or payload.pop("__approved__", False)
        )
        self._enforce_tool_permission(
            tool=tool,
            payload=payload,
            estimate=estimate,
            approved_override=approved_override,
        )
        decision = self.cost_controller.approve(
            estimate,
            user_approved=approved_override,
        )
        if not decision.approved:
            self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=decision.reason,
                status="blocked",
                result=None,
                error=decision.reason,
                approval_required=True,
            )
            raise RuntimeError(f"{decision.reason}. estimate={estimate.to_dict()}")

        success = False
        result: Any = None
        try:
            result = tool.handler(payload)
            success = True
            result = self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=decision.reason,
                status="succeeded",
                result=result,
                error="",
            )
            return self._attach_cost_metadata(result, estimate, decision.reason)
        except Exception as exc:
            self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=decision.reason,
                status="failed",
                result=None,
                error=str(exc),
            )
            raise
        finally:
            self.cost_controller.record_execution(estimate, success=success)

    def execute(self, name: str, args: Dict[str, Any]) -> Any:
        scope = self.get_execution_scope()
        tool_name = str(name or "").strip()
        if (
            scope is not None
            and getattr(scope, "enforced", True)
            and not scope.is_tool_allowed(tool_name)
        ):
            raise RuntimeError(
                f"Tool '{tool_name}' is outside the approved execution scope."
            )
        tool = self.get_tool_definition(tool_name)
        if tool is not None and not self._filter_tools_for_scope(
            [tool], self._active_scope_project_id()
        ):
            raise RuntimeError(
                f"Tool '{tool_name}' is not active for the current project."
            )
        return self._execute_unguarded(tool_name, args)

    def _normalize_compat_execute_args(
        self,
        name: str,
        args: Dict[str, Any] | None,
    ) -> Dict[str, Any]:
        payload = dict(args or {})
        if str(name).strip().lower() != "web_search":
            return payload

        action = payload.get("action")
        if not isinstance(action, dict):
            return payload

        action_type = str(action.get("type", "")).strip().lower()
        if action_type != "search":
            return payload

        query = action.get("query")
        if "query" not in payload and query not in (None, ""):
            payload["query"] = query

        if "max_results" not in payload:
            for candidate_key in ("max_results", "numResults"):
                if candidate_key in action and action.get(candidate_key) not in (
                    None,
                    "",
                ):
                    payload["max_results"] = action.get(candidate_key)
                    break

        return payload

    def register_builtin_tools(self) -> None:
        self.register(
            ToolDefinition(
                name="read_file",
                description="Read a file from workspace. Handles text files and PDFs (auto-extracts text from PDF pages).",
                parameters={
                    "path": ParamSchema(
                        type="string",
                        description="Absolute or workspace-relative file path",
                        required=True,
                    ),
                    "max_chars": ParamSchema(
                        type="integer",
                        description="Maximum characters to return",
                        default=12000,
                    ),
                },
                handler=self._handle_read_file,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="write_file",
                description="Write UTF-8 text content to a file",
                parameters={
                    "path": ParamSchema(
                        type="string",
                        description="Absolute or workspace-relative file path",
                        required=True,
                    ),
                    "content": ParamSchema(
                        type="string",
                        description="Text content to write",
                        required=True,
                    ),
                },
                handler=self._handle_write_file,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="run_script",
                description="Execute sandboxed script code",
                parameters={
                    "code": ParamSchema(
                        type="string",
                        description="Script code to execute",
                        required=True,
                    ),
                    "language": ParamSchema(
                        type="string",
                        enum=["python", "shell", "node"],
                        default="python",
                        description="Script language",
                    ),
                    "timeout_seconds": ParamSchema(
                        type="integer",
                        description="Execution timeout",
                        default=30,
                    ),
                    "max_memory_mb": ParamSchema(
                        type="integer",
                        description="Memory limit in MB",
                        default=512,
                    ),
                    "allow_network": ParamSchema(
                        type="boolean",
                        description="Enable outbound network access",
                        default=False,
                    ),
                },
                handler=self._handle_run_script,
                category="execution",
            )
        )

        self.register(
            ToolDefinition(
                name="install_package",
                description="Install Python/npm package in workspace sandbox",
                parameters={
                    "name": ParamSchema(
                        type="string",
                        description="Package identifier",
                        required=True,
                    ),
                    "manager": ParamSchema(
                        type="string",
                        enum=["auto", "pip", "npm"],
                        default="auto",
                        description="Package manager",
                    ),
                },
                handler=self._handle_install_package,
                category="execution",
            )
        )

        self.register(
            ToolDefinition(
                name="web_search",
                description="Search the web and return top links",
                parameters={
                    "query": ParamSchema(
                        type="string",
                        description="Search query",
                        required=True,
                    ),
                    "max_results": ParamSchema(
                        type="integer",
                        description="Maximum results",
                        default=5,
                    ),
                },
                handler=self._handle_web_search,
                category="research",
            )
        )

        self.register(
            ToolDefinition(
                name="read_url",
                description="Fetch and extract text from URL",
                parameters={
                    "url": ParamSchema(
                        type="string",
                        description="HTTP/HTTPS URL",
                        required=True,
                    ),
                    "max_chars": ParamSchema(
                        type="integer",
                        description="Maximum characters in response",
                        default=15000,
                    ),
                },
                handler=self._handle_read_url,
                category="research",
            )
        )

        self.register(
            ToolDefinition(
                name="memory_store",
                description="Store durable note in session memory",
                parameters={
                    "text": ParamSchema(
                        type="string",
                        description="Memory note text",
                        required=True,
                    ),
                    "tags": ParamSchema(
                        type="array",
                        description="Optional tags",
                    ),
                    "key": ParamSchema(
                        type="string",
                        description="Optional external key",
                    ),
                },
                handler=self._handle_memory_store,
                category="memory",
            )
        )

        self.register(
            ToolDefinition(
                name="format_adapter",
                description="Convert data or files between supported formats",
                parameters={
                    "source_path": ParamSchema(
                        type="string",
                        description="Source file path",
                        required=True,
                    ),
                    "target_format": ParamSchema(
                        type="string",
                        description="Target format token",
                        required=True,
                    ),
                    "target_path": ParamSchema(
                        type="string",
                        description="Optional output path",
                    ),
                },
                handler=self._handle_format_adapter,
                category="utility",
            )
        )

        self.register(
            ToolDefinition(
                name="search_store",
                description="Search store tools/tests/plugins",
                parameters={
                    "query": ParamSchema(
                        type="string",
                        description="Search query",
                        required=True,
                    ),
                    "category": ParamSchema(
                        type="string",
                        description="all/tools/tests/plugins",
                        default="all",
                    ),
                },
                handler=self._handle_search_store,
                category="store",
            )
        )

        self.register(
            ToolDefinition(
                name="install_store_package",
                description="Install package from local store mirror",
                parameters={
                    "package_id": ParamSchema(
                        type="string",
                        description="Package identifier",
                        required=True,
                    ),
                },
                handler=self._handle_install_store_package,
                category="store",
            )
        )

        self.register(
            ToolDefinition(
                name="set_parameter",
                description="Set a parametric model value",
                parameters={
                    "name": ParamSchema(
                        type="string",
                        description="Parameter name",
                        required=True,
                    ),
                    "value": ParamSchema(
                        type="number",
                        description="New numeric value",
                        required=True,
                    ),
                },
                handler=self._handle_set_parameter,
                category="model",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="get_model_info",
                description="Return model parameters, material, and bounding box",
                parameters={},
                handler=self._handle_get_model_info,
                category="model",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="run_test",
                description="Run a stored simulation test",
                parameters={
                    "test_id": ParamSchema(
                        type="string",
                        description="Test manifest id",
                        required=True,
                    ),
                    "parameters": ParamSchema(
                        type="object",
                        description="Optional parameter overrides",
                    ),
                    "compute": ParamSchema(
                        type="string",
                        description="Optional compute override cpu/small",
                    ),
                },
                handler=self._handle_run_test,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="run_custom_test",
                description="Run ad-hoc Python test code",
                parameters={
                    "name": ParamSchema(type="string", description="Display name"),
                    "code": ParamSchema(
                        type="string",
                        description="Python code containing run_test(context)",
                        required=True,
                    ),
                    "parameters": ParamSchema(
                        type="object",
                        description="Runtime parameter values",
                    ),
                    "model_data": ParamSchema(
                        type="string",
                        description="bbox or mesh",
                        enum=["bbox", "mesh"],
                    ),
                    "compute": ParamSchema(
                        type="string",
                        description="Optional compute override cpu/small",
                    ),
                },
                handler=self._handle_run_custom_test,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="search_tests",
                description="Search local test manifests",
                parameters={
                    "query": ParamSchema(
                        type="string",
                        description="Search text",
                        required=True,
                    )
                },
                handler=self._handle_search_tests,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="generate_test_code",
                description="Generate and register a new Python test package",
                parameters={
                    "description": ParamSchema(
                        type="string",
                        description="Natural language test requirement",
                        required=True,
                    ),
                    "model_data": ParamSchema(
                        type="string",
                        enum=["bbox", "mesh"],
                        description="Model payload type",
                        default="bbox",
                    ),
                    "target_metrics": ParamSchema(
                        type="array",
                        description="Metrics to include",
                    ),
                },
                handler=self._handle_generate_test,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="fetch_reference",
                description="Download web media into the vision store",
                parameters={
                    "url": ParamSchema(
                        type="string",
                        description="HTTP/HTTPS URL",
                        required=True,
                    )
                },
                handler=self._handle_fetch_reference,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="generate_model",
                description="Generate a template-based 3D concept model",
                parameters={
                    "prompt": ParamSchema(
                        type="string",
                        description="Concept prompt",
                        required=True,
                    ),
                    "title": ParamSchema(type="string", description="Optional title"),
                },
                handler=self._handle_generate_model,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="generate_image",
                description="Generate a concept image card",
                parameters={
                    "prompt": ParamSchema(
                        type="string",
                        description="Image prompt",
                        required=True,
                    ),
                    "title": ParamSchema(type="string", description="Optional title"),
                },
                handler=self._handle_generate_image,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="export_model",
                description="Export current model to stl/step/obj",
                parameters={
                    "format": ParamSchema(
                        type="string",
                        required=True,
                        enum=["stl", "step", "obj"],
                        description="Export file format",
                    ),
                    "path": ParamSchema(
                        type="string",
                        description="Optional output path",
                    ),
                },
                handler=self._handle_export_model,
                category="model",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="capture_viewport",
                description="Capture active viewport as base64 PNG",
                parameters={},
                handler=self._handle_capture_viewport,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="suggest_parameter_fix",
                description="Suggest parameter changes for a failed test",
                parameters={
                    "test_id": ParamSchema(
                        type="string", description="Optional test id"
                    ),
                    "test_result": ParamSchema(
                        type="object",
                        description="Failed test payload",
                        required=True,
                    ),
                },
                handler=self._handle_suggest_fix,
                category="design",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="suggest_param_fix",
                description="Alias of suggest_parameter_fix",
                parameters={
                    "test_id": ParamSchema(
                        type="string", description="Optional test id"
                    ),
                    "test_result": ParamSchema(
                        type="object",
                        description="Failed test payload",
                        required=True,
                    ),
                },
                handler=self._handle_suggest_fix,
                category="design",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="register_tool",
                description=(
                    "Register a new dynamic tool definition with executable handler code"
                ),
                parameters={
                    "name": ParamSchema(
                        type="string",
                        description="Unique tool id to register",
                        required=True,
                    ),
                    "description": ParamSchema(
                        type="string",
                        description="Tool description shown to users",
                        required=True,
                    ),
                    "interaction_type": ParamSchema(
                        type="string",
                        enum=["choose", "toggle", "configure"],
                        default="toggle",
                        description="UI interaction style for the tool",
                    ),
                    "category": ParamSchema(
                        type="string",
                        description="Tool category",
                        default="general",
                    ),
                    "tool_type": ParamSchema(
                        type="string",
                        description="Tool type token",
                        default="system",
                    ),
                    "parameters": ParamSchema(
                        type="object",
                        description="JSON-schema-like parameter definitions",
                        default={},
                    ),
                    "defaults": ParamSchema(
                        type="object",
                        description="Default parameter values",
                        default={},
                    ),
                    "output_message": ParamSchema(
                        type="string",
                        description="Optional fixed response message",
                    ),
                    "handler_code": ParamSchema(
                        type="string",
                        description="Optional Python handler code run in sandbox",
                    ),
                    "output_schema": ParamSchema(
                        type="object",
                        description="Optional output schema declaration",
                    ),
                    "compute": ParamSchema(
                        type="object",
                        description="Optional compute requirements",
                    ),
                },
                handler=self._handle_register_tool,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="register_vision_tool",
                description="Deprecated alias of register_tool (defaults category/tool_type to vision)",
                parameters={
                    "name": ParamSchema(type="string", required=True),
                    "description": ParamSchema(type="string", required=True),
                    "interaction_type": ParamSchema(
                        type="string",
                        enum=["choose", "toggle", "configure"],
                        default="toggle",
                    ),
                    "parameters": ParamSchema(type="object", default={}),
                    "defaults": ParamSchema(type="object", default={}),
                    "output_message": ParamSchema(type="string"),
                    "handler_code": ParamSchema(type="string"),
                    "output_schema": ParamSchema(type="object"),
                    "compute": ParamSchema(type="object"),
                },
                handler=self._handle_register_vision_tool,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="spawn_agent",
                description="Register a child agent with an inherited capability envelope",
                parameters={
                    "agent_id": ParamSchema(type="string", required=True),
                    "adapter": ParamSchema(type="string", required=True),
                    "name": ParamSchema(type="string"),
                    "description": ParamSchema(type="string"),
                    "capabilities": ParamSchema(type="object", default={}),
                    "enabled": ParamSchema(type="boolean", default=True),
                    "metadata": ParamSchema(type="object", default={}),
                    "adapter_ref": ParamSchema(type="string"),
                    "profile": ParamSchema(type="string"),
                    "settings_ref": ParamSchema(type="string"),
                    "adapter_reference": ParamSchema(type="object", default={}),
                    "creator_agent_id": ParamSchema(type="string"),
                },
                handler=self._handle_spawn_agent,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_agents",
                description="List the registered agent definitions and active agent",
                parameters={},
                handler=self._handle_list_agents,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="list_tools",
                description="List available tool definitions",
                parameters={
                    "include_disabled": ParamSchema(type="boolean", default=True),
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_tools,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="disable_agent",
                description="Disable a registered agent by ID",
                parameters={"agent_id": ParamSchema(type="string", required=True)},
                handler=self._handle_disable_agent,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_agent",
                description="Delete a registered agent by ID",
                parameters={"agent_id": ParamSchema(type="string", required=True)},
                handler=self._handle_delete_agent,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="toggle_tool",
                description="Enable or disable a tool by name",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                    "enabled": ParamSchema(type="boolean", required=True),
                },
                handler=self._handle_toggle_tool,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_tool",
                description="Delete a dynamic tool by name",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                },
                handler=self._handle_delete_tool,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_tool",
                description="Update a dynamic tool configuration by name",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                    "enabled": ParamSchema(type="boolean"),
                    "parameters": ParamSchema(type="object"),
                },
                handler=self._handle_update_tool,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="update_setting",
                description="Read or update a workspace setting value",
                parameters={
                    "key": ParamSchema(type="string", required=True),
                    "value": ParamSchema(type="string"),
                    "action": ParamSchema(
                        type="string",
                        enum=["read", "write"],
                        default="read",
                    ),
                },
                handler=self._handle_update_setting,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="enable_plugin",
                description="Enable and load a plugin by ID",
                parameters={"plugin_id": ParamSchema(type="string", required=True)},
                handler=self._handle_enable_plugin,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="disable_plugin",
                description="Disable and unload a plugin by ID",
                parameters={"plugin_id": ParamSchema(type="string", required=True)},
                handler=self._handle_disable_plugin,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="uninstall_plugin",
                description="Fully uninstall a plugin (backup + delete)",
                parameters={"plugin_id": ParamSchema(type="string", required=True)},
                handler=self._handle_uninstall_plugin,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="list_files",
                description="List durable file records in the context store",
                parameters={
                    "role": ParamSchema(type="string", default="all"),
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_files,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="register_file",
                description="Register an existing file path as a durable file record",
                parameters={
                    "path": ParamSchema(
                        type="string",
                        required=True,
                        description="Absolute or workspace-relative path to an existing file",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional file metadata such as title, description, notes, tags, role, or favorite state",
                    ),
                },
                handler=self._handle_register_file,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="update_file",
                description="Update a registered file reference and its metadata",
                parameters={
                    "file_id": ParamSchema(type="string", required=True),
                    "path": ParamSchema(
                        type="string",
                        description="Optional new absolute or workspace-relative path for the file reference",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional file metadata such as title, description, notes, tags, role, or favorite state",
                    ),
                },
                handler=self._handle_update_file,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_file",
                description="Delete a registered file record and optionally its managed file contents",
                parameters={
                    "file_id": ParamSchema(type="string", required=True),
                    "delete_file": ParamSchema(
                        type="boolean",
                        default=False,
                        description="When true, also delete the underlying managed file when possible",
                    ),
                },
                handler=self._handle_delete_file,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="create_item",
                description="Create a durable runtime item in the context store",
                parameters={
                    "title": ParamSchema(
                        type="string",
                        description="Human-readable title for the item",
                    ),
                    "content": ParamSchema(
                        type="string",
                        required=True,
                        description="Primary item content to persist",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional item metadata such as kind, tags, media_type, data_ref, or related IDs",
                    ),
                },
                handler=self._handle_create_item,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_items",
                description="List durable runtime items in the context store",
                parameters={
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                    "session_id": ParamSchema(type="string"),
                    "kind": ParamSchema(type="string"),
                },
                handler=self._handle_list_items,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_item",
                description="Update an existing runtime item by ID",
                parameters={
                    "item_id": ParamSchema(type="string", required=True),
                    "title": ParamSchema(
                        type="string",
                        description="Optional updated title for the item",
                    ),
                    "content": ParamSchema(
                        type="string",
                        description="Optional updated item content",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional item metadata such as kind, tags, media_type, data_ref, or related IDs",
                    ),
                },
                handler=self._handle_update_item,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_item",
                description="Delete an existing runtime item by ID",
                parameters={
                    "item_id": ParamSchema(type="string", required=True),
                },
                handler=self._handle_delete_item,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_visions",
                description="List all vision assets in the context store",
                parameters={
                    "kind": ParamSchema(
                        type="string",
                        enum=["image", "model", "text", "media", "all"],
                        default="all",
                    ),
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_visions,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="get_vision",
                description="Get metadata for a vision asset by ID",
                parameters={"vision_id": ParamSchema(type="string", required=True)},
                handler=self._handle_get_vision,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="get_view_state",
                description="Get the canonical live workspace view state",
                parameters={
                    "include_transient": ParamSchema(
                        type="boolean",
                        default=True,
                    ),
                },
                handler=self._handle_get_view_state,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_view_state",
                description="Update the live workspace view state",
                parameters={
                    "state": ParamSchema(type="object", required=True),
                    "activate": ParamSchema(type="boolean", default=True),
                    "commit_template": ParamSchema(type="boolean", default=False),
                },
                handler=self._handle_update_view_state,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_saved_views",
                description="List saved workspace views",
                parameters={
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_saved_views,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="save_view",
                description="Persist the current or provided workspace view state",
                parameters={
                    "name": ParamSchema(type="string"),
                    "description": ParamSchema(type="string"),
                    "view_id": ParamSchema(type="string"),
                    "state": ParamSchema(type="object"),
                },
                handler=self._handle_save_view,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="apply_saved_view",
                description="Apply a saved workspace view by ID",
                parameters={
                    "view_id": ParamSchema(type="string", required=True),
                },
                handler=self._handle_apply_saved_view,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_saved_view",
                description="Delete a saved workspace view by ID",
                parameters={
                    "view_id": ParamSchema(type="string", required=True),
                },
                handler=self._handle_delete_saved_view,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="create_vision",
                description="Create or import a vision record from a file or location",
                parameters={
                    "location": ParamSchema(type="string"),
                    "source_file_id": ParamSchema(type="string"),
                    "kind": ParamSchema(type="string"),
                    "title": ParamSchema(type="string"),
                    "source": ParamSchema(type="string", default="local"),
                    "query_id": ParamSchema(type="string"),
                    "parent_vision_id": ParamSchema(type="string"),
                    "metadata": ParamSchema(type="object", default={}),
                },
                handler=self._handle_create_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_vision",
                description="Delete a vision asset by ID",
                parameters={"vision_id": ParamSchema(type="string", required=True)},
                handler=self._handle_delete_vision,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="favorite_vision",
                description="Mark or unmark a vision asset as favorite",
                parameters={
                    "vision_id": ParamSchema(type="string", required=True),
                    "favorite": ParamSchema(type="boolean", required=True),
                },
                handler=self._handle_favorite_vision,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_vision",
                description="Update metadata for an existing vision record",
                parameters={
                    "vision_id": ParamSchema(type="string", required=True),
                    "metadata": ParamSchema(type="object", required=True),
                },
                handler=self._handle_update_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="update_vision_metadata",
                description="Update metadata for an existing vision record",
                parameters={
                    "vision_id": ParamSchema(type="string", required=True),
                    "metadata": ParamSchema(type="object", required=True),
                },
                handler=self._handle_update_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="promote_item",
                description="Promote an item record into a vision",
                parameters={
                    "item_id": ParamSchema(type="string", required=True),
                    "kind": ParamSchema(type="string"),
                    "title": ParamSchema(type="string"),
                    "source": ParamSchema(type="string", default="item"),
                    "metadata": ParamSchema(type="object", default={}),
                },
                handler=self._handle_promote_item,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="promote_to_vision",
                description="Promote a durable file record into a vision",
                parameters={
                    "file_id": ParamSchema(type="string", required=True),
                    "kind": ParamSchema(type="string"),
                    "title": ParamSchema(type="string"),
                    "source": ParamSchema(type="string"),
                    "query_id": ParamSchema(type="string"),
                    "parent_vision_id": ParamSchema(type="string"),
                    "metadata": ParamSchema(type="object", default={}),
                },
                handler=self._handle_promote_to_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="set_routing",
                description="Change the AI model routing configuration",
                parameters={
                    "mode": ParamSchema(
                        type="string",
                        enum=["manual", "automatic"],
                    ),
                    "model": ParamSchema(type="string"),
                    "task_preset": ParamSchema(type="string"),
                },
                handler=self._handle_set_routing,
                category="agent",
                tool_type="system",
            )
        )

        self._register_inventory_tools_v2()

    def _inventory_v2_parameters(self, resource_type: str) -> Dict[str, ParamSchema]:
        params: Dict[str, ParamSchema] = {
            "page_size": ParamSchema(type="integer", default=50, maximum=100),
            "cursor": ParamSchema(type="string"),
        }
        if resource_type == "tools":
            params["include_disabled"] = ParamSchema(type="boolean", default=True)
        elif resource_type == "projects":
            params["user_id"] = ParamSchema(type="string")
            params["include_archived"] = ParamSchema(type="boolean", default=False)
            params["project_id"] = ParamSchema(type="string")
        elif resource_type == "files":
            params["role"] = ParamSchema(type="string", default="all")
        elif resource_type == "items":
            params["kind"] = ParamSchema(type="string")
            params["session_id"] = ParamSchema(type="string")
        elif resource_type == "visions":
            params["kind"] = ParamSchema(type="string", default="all")
        return params

    def _inventory_summary_parameters(
        self,
        resource_type: str,
        default_group_field: str,
    ) -> Dict[str, ParamSchema]:
        params: Dict[str, ParamSchema] = {
            "group_by": ParamSchema(type="string", default=default_group_field),
        }
        if resource_type == "tools":
            params["include_disabled"] = ParamSchema(type="boolean", default=True)
        elif resource_type == "projects":
            params["user_id"] = ParamSchema(type="string")
            params["include_archived"] = ParamSchema(type="boolean", default=False)
            params["project_id"] = ParamSchema(type="string")
        elif resource_type == "files":
            params["role"] = ParamSchema(type="string", default="all")
        elif resource_type == "items":
            params["kind"] = ParamSchema(type="string")
            params["session_id"] = ParamSchema(type="string")
        elif resource_type == "visions":
            params["kind"] = ParamSchema(type="string", default="all")
        return params

    def _register_inventory_tools_v2(self) -> None:
        for spec in RESOURCE_SPECS.values():
            if spec.legacy_tool_name in self._registry:
                self._set_tool_schema_metadata(
                    spec.legacy_tool_name,
                    deprecated=True,
                    compatibility_only=True,
                    replacement_tools=[spec.v2_tool_name, spec.summary_tool_name],
                )
            elif spec.resource_type == "projects":
                self.register(
                    ToolDefinition(
                        name=spec.legacy_tool_name,
                        description="List workspace projects (compatibility inventory view)",
                        parameters={
                            "user_id": ParamSchema(type="string"),
                            "include_archived": ParamSchema(
                                type="boolean", default=False
                            ),
                            "project_id": ParamSchema(type="string"),
                            "limit": ParamSchema(
                                type="integer", default=20, maximum=100
                            ),
                        },
                        handler=lambda args,
                        rt=spec.resource_type: self._handle_inventory_legacy(rt, args),
                        category="agent",
                        tool_type="system",
                    )
                )
                self._set_tool_schema_metadata(
                    spec.legacy_tool_name,
                    deprecated=True,
                    compatibility_only=True,
                    replacement_tools=[spec.v2_tool_name, spec.summary_tool_name],
                )

            if spec.v2_tool_name not in self._registry:
                self.register(
                    ToolDefinition(
                        name=spec.v2_tool_name,
                        description=f"List {spec.label} using explicit inventory_page_v1 semantics",
                        parameters=self._inventory_v2_parameters(spec.resource_type),
                        handler=lambda args,
                        rt=spec.resource_type: self._handle_inventory_v2(rt, args),
                        category="agent",
                        tool_type="system",
                    )
                )

            if spec.summary_tool_name not in self._registry:
                self.register(
                    ToolDefinition(
                        name=spec.summary_tool_name,
                        description=f"Summarize {spec.label} using inventory_aggregate_v1 semantics",
                        parameters=self._inventory_summary_parameters(
                            spec.resource_type,
                            spec.default_group_field,
                        ),
                        handler=lambda args,
                        rt=spec.resource_type: self._handle_inventory_summary(rt, args),
                        category="agent",
                        tool_type="system",
                    )
                )

    def _handle_inventory_legacy(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._legacy_inventory_result(resource_type, args)

    def _handle_inventory_v2(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._v2_inventory_result(resource_type, args)

    def _handle_inventory_summary(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._summary_inventory_result(resource_type, args)

    # ------------------------------------------------------------------
    # Built-in handlers
    # ------------------------------------------------------------------
    def _handle_read_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = str(args.get("path", "")).strip()
        if not raw_path:
            raise ValueError("Missing required parameter: path")
        max_chars = int(args.get("max_chars", 12000) or 12000)
        max_chars = max(256, min(200000, max_chars))

        target = self._resolve_workspace_path(raw_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {target}")

        # Handle PDF files
        if target.suffix.lower() == ".pdf":
            return self._read_pdf_file(target, max_chars)

        # Handle binary files
        try:
            content = target.read_text(encoding="utf-8", errors="strict")
        except (UnicodeDecodeError, ValueError):
            size = target.stat().st_size
            return {
                "path": str(target),
                "content": f"[Binary file, {size} bytes. Cannot read as text.]",
                "truncated": False,
                "size_bytes": size,
                "binary": True,
            }

        truncated = len(content) > max_chars
        if truncated:
            content = content[:max_chars] + "\n..."
        return {
            "path": str(target),
            "content": content,
            "truncated": truncated,
            "size_bytes": target.stat().st_size,
        }

    def _read_pdf_file(self, target: Path, max_chars: int) -> Dict[str, Any]:
        """Extract text from a PDF file."""
        pages_text: List[str] = []
        num_pages = 0

        # Try pypdf (modern) then PyPDF2 (legacy)
        reader = None
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(target))
        except ImportError:
            try:
                from PyPDF2 import PdfReader as LegacyPdfReader  # type: ignore[import-untyped]

                reader = LegacyPdfReader(str(target))
            except ImportError:
                pass

        if reader is not None:
            num_pages = len(reader.pages)
            total_chars = 0
            for i, page in enumerate(reader.pages):
                try:
                    text = page.extract_text() or ""
                except Exception:
                    text = f"[Page {i + 1}: text extraction failed]"
                if total_chars + len(text) > max_chars:
                    remaining = max_chars - total_chars
                    if remaining > 0:
                        pages_text.append(
                            f"--- Page {i + 1} ---\n{text[:remaining]}\n..."
                        )
                    break
                pages_text.append(f"--- Page {i + 1} ---\n{text}")
                total_chars += len(text)
        else:
            # Fallback: try to read raw bytes and extract printable text
            raw = target.read_bytes()
            # Extract ASCII-printable sequences
            import re as _re

            printable = _re.findall(rb"[\x20-\x7e]{4,}", raw)
            fallback_text = "\n".join(
                chunk.decode("ascii", errors="ignore") for chunk in printable[:500]
            )
            if len(fallback_text) > max_chars:
                fallback_text = fallback_text[:max_chars] + "\n..."
            pages_text = [
                fallback_text
                or "[Could not extract text. Install pypdf: pip install pypdf]"
            ]

        content = "\n\n".join(pages_text)
        return {
            "path": str(target),
            "content": content,
            "truncated": len(content) >= max_chars,
            "size_bytes": target.stat().st_size,
            "format": "pdf",
            "num_pages": num_pages,
        }

    def _handle_write_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = str(args.get("path", "")).strip()
        if not raw_path:
            raise ValueError("Missing required parameter: path")
        content = str(args.get("content", ""))

        target = self._resolve_workspace_path(raw_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        record = self.context_store.register_file(
            target,
            title=target.name,
            source="write_file",
            source_tool_name="write_file",
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )

        return {
            "path": str(target),
            "file_id": record.file_id,
            "location": record.location,
            "storage_ref": record.storage_ref,
            "size_bytes": len(content.encode("utf-8")),
            "written": True,
        }

    def _handle_run_script(self, args: Dict[str, Any]) -> Dict[str, Any]:
        code = str(args.get("code", ""))
        if not code.strip():
            raise ValueError("Missing required parameter: code")

        language = str(args.get("language", "python")).strip().lower() or "python"
        timeout = int(
            args.get("timeout_seconds", self.default_sandbox_timeout)
            or self.default_sandbox_timeout
        )
        memory_mb = int(
            args.get("max_memory_mb", self.default_sandbox_memory_mb)
            or self.default_sandbox_memory_mb
        )
        allow_network = bool(
            args.get("allow_network", self.sandbox.allow_network_default)
        )

        raw_allowed = args.get("allowed_paths")
        allowed_paths: List[Path] = [self._access_scope_root()]
        if isinstance(raw_allowed, list):
            for item in raw_allowed:
                token = str(item).strip()
                if not token:
                    continue
                resolved = self._resolve_workspace_path(token)
                if resolved not in allowed_paths:
                    allowed_paths.append(resolved)

        result = self.sandbox.execute(
            code=code,
            language=language,
            timeout_seconds=max(1, timeout),
            max_memory_mb=max(32, memory_mb),
            allowed_paths=allowed_paths,
            env=args.get("env") if isinstance(args.get("env"), dict) else {},
            network_enabled=allow_network,
        )
        return result.to_dict()

    def _handle_install_package(self, args: Dict[str, Any]) -> Dict[str, Any]:
        package_name = str(args.get("name", "")).strip()
        if not package_name:
            raise ValueError("Missing required parameter: name")
        if not _is_safe_package_name(package_name):
            raise ValueError(
                "Invalid package name. Allowed formats: package_name or @scope/package."
            )

        manager = str(args.get("manager", "auto")).strip().lower() or "auto"
        if manager not in {"auto", "pip", "npm"}:
            manager = "auto"
        if manager == "auto":
            manager = "npm" if package_name.startswith("@") else "pip"
        if manager == "pip" and package_name.startswith("@"):
            raise ValueError("Scoped packages require manager='npm'.")
        if manager == "pip" and "/" in package_name:
            raise ValueError("Invalid package name for pip manager.")

        allowlist = _csv_env("JULIA_PACKAGE_ALLOWLIST")
        if allowlist and package_name not in allowlist:
            raise PermissionError(
                f"Package '{package_name}' is not in JULIA_PACKAGE_ALLOWLIST."
            )
        if _truthy_env("JULIA_PACKAGE_INSTALL_STRICT") and not allowlist:
            raise PermissionError(
                "Package install denied: configure JULIA_PACKAGE_ALLOWLIST when JULIA_PACKAGE_INSTALL_STRICT=1."
            )

        timeout_seconds = int(args.get("timeout_seconds", 180) or 180)
        timeout_seconds = max(10, min(1800, timeout_seconds))

        if manager == "pip":
            target = self.working_dir / ".packages"
            target.mkdir(parents=True, exist_ok=True)
            command = [
                sys.executable,
                "-m",
                "pip",
                "install",
                package_name,
                "--target",
                str(target),
            ]
        else:
            target = self.working_dir / ".node_packages"
            target.mkdir(parents=True, exist_ok=True)
            command = [
                "npm",
                "install",
                package_name,
                "--prefix",
                str(target),
                "--no-audit",
                "--no-fund",
            ]

        try:
            completed = subprocess.run(
                command,
                cwd=str(self.working_dir),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                encoding="utf-8",
                errors="replace",
            )
            return {
                "success": completed.returncode == 0,
                "manager": manager,
                "package": package_name,
                "target": str(target),
                "exit_code": int(completed.returncode),
                "stdout": completed.stdout[-8000:],
                "stderr": completed.stderr[-8000:],
            }
        except FileNotFoundError as exc:
            return {
                "success": False,
                "manager": manager,
                "package": package_name,
                "target": str(target),
                "exit_code": 127,
                "stdout": "",
                "stderr": str(exc),
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "success": False,
                "manager": manager,
                "package": package_name,
                "target": str(target),
                "exit_code": 124,
                "stdout": str(exc.stdout or "")[-8000:],
                "stderr": str(exc.stderr or "")[-8000:],
                "message": f"Install timed out after {timeout_seconds}s",
            }

    def _handle_web_search(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = " ".join(str(args.get("query", "")).split())
        if not query:
            raise ValueError("Missing required parameter: query")
        max_results = int(args.get("max_results", 5) or 5)
        max_results = max(1, min(10, max_results))

        url = "https://duckduckgo.com/html/?q=" + parse.quote_plus(query)
        response = fetch_url_bytes(
            url,
            headers={"User-Agent": "JuLia-ToolManager/0.1"},
            timeout=15,
        )
        html = response.body.decode("utf-8", errors="ignore")

        rows: List[Dict[str, Any]] = []
        anchor_pattern = re.compile(
            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            re.IGNORECASE,
        )
        snippet_pattern = re.compile(
            r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>|<div[^>]+class="result__snippet"[^>]*>(.*?)</div>',
            re.IGNORECASE,
        )

        snippets = snippet_pattern.findall(html)
        snippet_texts: List[str] = []
        for left, right in snippets:
            snippet_texts.append(self._strip_html(left or right))

        for idx, match in enumerate(anchor_pattern.finditer(html)):
            href = match.group(1)
            title = self._strip_html(match.group(2))
            if href.startswith("//"):
                href = "https:" + href
            rows.append(
                {
                    "title": title,
                    "url": href,
                    "snippet": snippet_texts[idx] if idx < len(snippet_texts) else "",
                }
            )
            if len(rows) >= max_results:
                break

        return {
            "query": query,
            "count": len(rows),
            "results": rows,
        }

    def _handle_read_url(self, args: Dict[str, Any]) -> Dict[str, Any]:
        url = str(args.get("url", "")).strip()
        if not url:
            raise ValueError("Missing required parameter: url")
        max_chars = int(args.get("max_chars", 15000) or 15000)
        max_chars = max(512, min(200000, max_chars))

        validated_url = validate_http_url(url).geturl()
        response = fetch_url_bytes(
            validated_url,
            headers={"User-Agent": "JuLia-ToolManager/0.1"},
            timeout=20,
        )
        body = response.body.decode("utf-8", errors="ignore")
        content_type = str(response.headers.get("Content-Type", "text/plain"))

        is_html = "html" in content_type.lower() or "<html" in body.lower()
        text = self._strip_html(body) if is_html else body
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars] + "\n..."

        return {
            "url": validated_url,
            "content_type": content_type,
            "content": text,
            "truncated": truncated,
            "size_chars": len(text),
        }

    def _handle_memory_store(self, args: Dict[str, Any]) -> Dict[str, Any]:
        text = " ".join(str(args.get("text", "")).split())
        if not text:
            raise ValueError("Missing required parameter: text")

        raw_tags = args.get("tags")
        tags: List[str] = []
        if isinstance(raw_tags, list):
            tags = [str(item).strip() for item in raw_tags if str(item).strip()]

        entry = {
            "id": str(args.get("key") or f"mem_{uuid.uuid4().hex[:10]}"),
            "text": text,
            "tags": tags,
        }
        self._memory_entries.append(entry)
        self._memory_entries = self._memory_entries[-400:]
        self._save_memory_entries()
        return {
            "stored": True,
            "entry": dict(entry),
            "count": len(self._memory_entries),
        }

    def _handle_format_adapter(self, args: Dict[str, Any]) -> Dict[str, Any]:
        source_path = str(args.get("source_path", "")).strip()
        if not source_path:
            raise ValueError("Missing required parameter: source_path")
        target_format = str(args.get("target_format", "")).strip()
        if not target_format:
            raise ValueError("Missing required parameter: target_format")

        source = self._resolve_workspace_path(source_path)
        target_path_raw = str(args.get("target_path", "")).strip()
        target_path = (
            self._resolve_workspace_path(target_path_raw) if target_path_raw else None
        )

        output = self.format_adapter.adapt_file(
            source,
            target_format,
            target_path=target_path,
        )
        return {
            "success": True,
            "source_path": str(source),
            "target_format": target_format,
            "converted_path": str(output),
        }

    def _handle_search_store(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query", "")).strip()
        if not query:
            raise ValueError("Missing required parameter: query")
        category = str(args.get("category", "all")).strip() or "all"
        packages = self.store_client.search(query=query, category=category)
        return {
            "query": query,
            "category": category,
            "count": len(packages),
            "results": [item.to_dict() for item in packages[:24]],
        }

    def _handle_install_store_package(self, args: Dict[str, Any]) -> Dict[str, Any]:
        package_id = str(args.get("package_id", "")).strip()
        if not package_id:
            raise ValueError("Missing required parameter: package_id")
        result = self.store_client.install(package_id)
        payload = result.to_dict()
        if not result.success:
            return payload

        package_path = Path(result.path)
        capabilities = [
            dict(item)
            for item in (
                result.capabilities
                or self.store_client.discover_capabilities(package_id)
            )
        ]
        registered_tools: List[Dict[str, Any]] = []
        errors: List[str] = []
        for capability in capabilities:
            try:
                registered_tools.append(
                    self._register_store_package_capability(
                        package_id=package_id,
                        package_path=package_path,
                        capability=capability,
                        persist=True,
                    )
                )
            except Exception as exc:
                name = (
                    str(capability.get("name", "") or package_id).strip() or package_id
                )
                errors.append(f"{name}: {exc}")
        payload["capabilities"] = capabilities
        payload["registered_tools"] = registered_tools
        if errors:
            payload["capability_errors"] = errors
            raise RuntimeError("; ".join(errors))
        return payload

    def _build_store_capability_parameters(
        self,
        capability: Dict[str, Any],
    ) -> Dict[str, Dict[str, Any]]:
        schema = dict(capability.get("schema", {}) or {})
        properties = dict(schema.get("properties", {}) or {})
        required = {
            str(item)
            for item in list(schema.get("required", []) or [])
            if str(item).strip()
        }
        parameters: Dict[str, Dict[str, Any]] = {}
        for raw_name, raw_schema in properties.items():
            name = str(raw_name).strip()
            if not name or not isinstance(raw_schema, dict):
                continue
            parameters[name] = {
                "type": str(raw_schema.get("type", "string") or "string"),
                "description": str(raw_schema.get("description", "") or ""),
                "required": name in required,
            }
            if raw_schema.get("enum") is not None:
                parameters[name]["enum"] = list(raw_schema.get("enum") or [])
            if raw_schema.get("minimum") is not None:
                parameters[name]["minimum"] = raw_schema.get("minimum")
            if raw_schema.get("maximum") is not None:
                parameters[name]["maximum"] = raw_schema.get("maximum")
            if raw_schema.get("default") is not None:
                parameters[name]["default"] = raw_schema.get("default")
        return parameters

    def _build_store_capability_handler_code(
        self,
        package_path: Path,
        capability: Dict[str, Any],
    ) -> str:
        handler_name = (
            str(capability.get("handler") or capability.get("method") or "run").strip()
            or "run"
        )
        entrypoint = str(capability.get("entrypoint", "") or "").strip()
        module_name = str(capability.get("module", "") or "").strip()
        if entrypoint:
            module_path = str((package_path / entrypoint).resolve())
            return (
                "import importlib.util\n"
                "import json\n"
                "from pathlib import Path\n"
                f"module_path = Path({json.dumps(module_path)})\n"
                "spec = importlib.util.spec_from_file_location('store_capability_module', module_path)\n"
                "if spec is None or spec.loader is None:\n"
                "    raise RuntimeError(f'Unable to load capability module: {module_path}')\n"
                "module = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(module)\n"
                f"handler = getattr(module, {json.dumps(handler_name)}, None)\n"
                "if handler is None:\n"
                f"    raise RuntimeError({json.dumps(f'Capability handler not found: {handler_name}')})\n"
                "result = handler(args)\n"
                "if result is None:\n"
                "    result = {'status': 'ok'}\n"
                "if not isinstance(result, dict):\n"
                "    result = {'result': result}\n"
                "print(json.dumps(result))\n"
            )
        if module_name:
            package_root = str(package_path.resolve())
            return (
                "import importlib\n"
                "import json\n"
                "import sys\n"
                f"package_root = {json.dumps(package_root)}\n"
                "if package_root not in sys.path:\n"
                "    sys.path.insert(0, package_root)\n"
                f"module = importlib.import_module({json.dumps(module_name)})\n"
                f"handler = getattr(module, {json.dumps(handler_name)}, None)\n"
                "if handler is None:\n"
                f"    raise RuntimeError({json.dumps(f'Capability handler not found: {handler_name}')})\n"
                "result = handler(args)\n"
                "if result is None:\n"
                "    result = {'status': 'ok'}\n"
                "if not isinstance(result, dict):\n"
                "    result = {'result': result}\n"
                "print(json.dumps(result))\n"
            )
        raise ValueError("Store capability must declare either entrypoint or module")

    def _register_store_package_capability(
        self,
        *,
        package_id: str,
        package_path: Path,
        capability: Dict[str, Any],
        persist: bool,
    ) -> Dict[str, Any]:
        name = str(capability.get("name", "") or "").strip()
        description = str(capability.get("description", "") or "").strip()
        if not name or not description:
            raise ValueError("Store capability requires name and description")
        handler_code = self._build_store_capability_handler_code(
            package_path, capability
        )
        registration = self._register_dynamic_tool(
            {
                "name": name,
                "description": description,
                "category": str(capability.get("category", "store") or "store"),
                "tool_type": str(capability.get("tool_type", "analysis") or "analysis"),
                "interaction_type": str(
                    capability.get("interaction_type", "configure") or "configure"
                ),
                "parameters": self._build_store_capability_parameters(capability),
                "output_schema": capability.get("output_schema")
                or dict(capability.get("schema", {}) or {}).get("output"),
                "compute": capability.get("compute"),
                "handler_code": handler_code,
                "source": "store_package",
                "provenance": {
                    "created_by": "store.install",
                    "source": "store_package",
                    "parent_id": package_id,
                },
            },
            check_capability=False,
            persist=False,
            legacy_vision_defaults=False,
        )
        self._set_tool_schema_metadata(
            name,
            package_id=package_id,
            scope_class="package",
        )
        if persist:
            capability_payload = dict(capability)
            capability_payload.setdefault("package_id", package_id)
            self.tool_persistence.save_package_capability(
                package_id=package_id,
                capability=capability_payload,
                handler_code=handler_code,
                project_id=self.project_id,
            )
        tool_payload = dict(registration.get("tool", {}) or {})
        tool_payload["package_id"] = package_id
        return tool_payload

    def _handle_set_parameter(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        name = str(args.get("name") or args.get("parameter") or "").strip()
        if not name:
            raise ValueError("Missing required parameter: name")

        raw_value = args.get("value")
        if raw_value is None:
            raise ValueError("Missing required parameter: value")

        try:
            requested = float(raw_value)
        except Exception as exc:
            raise ValueError(f"Invalid numeric value for '{name}'") from exc

        before = None
        param = self.builder.get_params().get(name)
        if param is not None:
            before = float(param.value)

        self.builder.set_param(name, requested)

        after_param = self.builder.get_params().get(name)
        resolved = float(after_param.value) if after_param is not None else requested
        changed = before is None or abs(before - resolved) > 1e-9
        return {
            "parameter": name,
            "requested": requested,
            "value": resolved,
            "changed": changed,
        }

    def _handle_get_model_info(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        params_payload: Dict[str, Any] = {}
        for name, param in self.builder.get_params().items():
            params_payload[name] = {
                "value": float(param.value),
                "min": float(param.min)
                if isinstance(param.min, (int, float))
                else None,
                "max": float(param.max)
                if isinstance(param.max, (int, float))
                else None,
                "unit": str(param.unit),
                "description": str(param.description),
            }

        (xmin, ymin, zmin), (xmax, ymax, zmax) = self.builder.get_bounding_box()
        sx, sy, sz = self.builder.get_size()
        model = getattr(self.builder, "model", None)
        material_name = "Unknown"
        material = getattr(model, "material", None)
        if material is not None and hasattr(material, "name"):
            material_name = str(material.name)

        return {
            "model": type(model).__name__ if model is not None else "Unknown",
            "material": material_name,
            "parameters": params_payload,
            "bounding_box": {
                "min": [float(xmin), float(ymin), float(zmin)],
                "max": [float(xmax), float(ymax), float(zmax)],
                "size": [float(sx), float(sy), float(sz)],
            },
        }

    def _handle_run_test(self, args: Dict[str, Any]) -> Dict[str, Any]:
        test_id = str(args.get("test_id", "")).strip()
        if not test_id:
            raise ValueError("Missing required parameter: test_id")

        parameters = args.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {}

        compute = str(args.get("compute", "")).strip() or None
        model_source = args.get("model_source")
        if model_source is None and self.builder is not None:
            model_source = self.builder.model

        result = self.compute_bridge.run_store_test(
            test_id=test_id,
            parameter_values=parameters,
            model_source=model_source or "chair",
            compute_override=compute,
        )
        if isinstance(result, dict):
            result.setdefault("test_id", test_id)
            result.setdefault("test_name", str(args.get("name") or test_id))
            result = self._enrich_test_verification(result, baseline_key=test_id)
        return result

    def _handle_run_custom_test(self, args: Dict[str, Any]) -> Dict[str, Any]:
        code = str(args.get("code", "")).strip()
        if not code:
            raise ValueError("Missing required parameter: code")

        name = str(args.get("name", "Custom Test")).strip() or "Custom Test"
        parameters = args.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {}

        model_data = str(args.get("model_data", "bbox")).strip().lower()
        if model_data not in {"bbox", "mesh"}:
            model_data = "bbox"

        pass_criteria = args.get("pass_criteria")
        if not isinstance(pass_criteria, list):
            pass_criteria = []

        compute = str(args.get("compute", "")).strip() or None
        model_source = args.get("model_source")
        if model_source is None and self.builder is not None:
            model_source = self.builder.model

        result = self.compute_bridge.run_custom_test(
            name=name,
            code=code,
            parameter_values=parameters,
            model_source=model_source or "chair",
            model_data=model_data,
            pass_criteria=pass_criteria,
            compute_override=compute,
        )
        if isinstance(result, dict):
            result.setdefault("test_name", name)
            result = self._enrich_test_verification(result, baseline_key="custom_test")
        return result

    def _handle_search_tests(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query", "")).strip()
        matches = self.test_store.search(query)
        return {
            "count": len(matches),
            "results": [manifest.to_dict() for manifest in matches[:12]],
        }

    def _handle_generate_test(self, args: Dict[str, Any]) -> Dict[str, Any]:
        description = str(args.get("description", "")).strip()
        if not description:
            raise ValueError("Missing required parameter: description")

        model_data = str(args.get("model_data", "bbox")).strip().lower()
        if model_data not in {"bbox", "mesh"}:
            model_data = "bbox"

        target_metrics = args.get("target_metrics")
        if isinstance(target_metrics, list):
            metrics = [
                str(item).strip() for item in target_metrics if str(item).strip()
            ]
        else:
            metrics = []

        code = self._build_generated_test_code(description, metrics)
        if "def run_test(" not in code:
            raise RuntimeError("Generated test code is missing run_test(context)")

        base_name = _slugify(description)[:36]
        test_id = f"generated_{base_name}" if base_name else "generated_test"
        name = "Generated Test"
        if description:
            name = description[:72]

        manifest = {
            "id": test_id,
            "name": name,
            "version": "1.0.0",
            "description": f"Auto-generated test: {description}",
            "category": "generated",
            "tags": ["generated", "agent"],
            "model_data": model_data,
            "parameters": {
                "scale": {
                    "type": "float",
                    "default": 1.0,
                    "min": 0.1,
                    "max": 5.0,
                    "step": 0.1,
                }
            },
            "compute": {"prefer": "cpu", "node": "small", "estimated_seconds": 10},
            "outputs": [{"name": "score", "type": "float"}],
            "pass_criteria": [{"metric": "score", "operator": ">=", "threshold": 0.5}],
        }

        package = None
        attempt = 0
        while attempt < 5:
            try:
                package = self.test_store.add_test(manifest, code, overwrite=False)
                break
            except FileExistsError:
                attempt += 1
                manifest["id"] = f"{test_id}_{attempt}"

        if package is None:
            raise RuntimeError("Could not allocate a unique id for generated test")

        preview_lines = code.splitlines()[:14]
        preview = "\n".join(preview_lines)
        if len(code.splitlines()) > 14:
            preview += "\n..."

        return {
            "test_id": package.manifest.id,
            "name": package.manifest.name,
            "code_preview": preview,
            "manifest": package.manifest.to_dict(),
        }

    def _handle_fetch_reference(self, args: Dict[str, Any]) -> Dict[str, Any]:
        url = str(args.get("url", "")).strip()
        if not url:
            raise ValueError("Missing required parameter: url")
        asset = self.vision_toolbox.fetch_from_web(url)
        return {
            "vision_id": asset.id,
            "file_id": getattr(asset, "source_file_id", None),
            "title": asset.title,
            "location": asset.location,
            "preview": asset.preview,
        }

    def _handle_generate_model(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prompt = str(args.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("Missing required parameter: prompt")
        title = str(args.get("title", "")).strip() or None
        asset = self.vision_toolbox.generate_model(prompt, title=title)
        return {
            "vision_id": asset.id,
            "file_id": getattr(asset, "source_file_id", None),
            "title": asset.title,
            "location": asset.location,
            "preview": asset.preview,
        }

    def _handle_generate_image(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prompt = str(args.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("Missing required parameter: prompt")
        title = str(args.get("title", "")).strip() or None
        asset = self.vision_toolbox.generate_image(prompt, title=title)
        return {
            "vision_id": asset.id,
            "file_id": getattr(asset, "source_file_id", None),
            "title": asset.title,
            "location": asset.location,
            "preview": asset.preview,
        }

    def _handle_export_model(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        fmt = str(args.get("format", "")).strip().lower()
        if fmt not in {"stl", "step", "obj"}:
            raise ValueError("format must be one of: stl, step, obj")

        raw_path = str(args.get("path", "")).strip()
        if raw_path:
            output_path = self._resolve_workspace_path(raw_path)
        else:
            export_dir = self._access_scope_root() / "exports"
            export_dir.mkdir(parents=True, exist_ok=True)
            output_path = export_dir / f"model_{uuid.uuid4().hex[:10]}.{fmt}"

        output_path.parent.mkdir(parents=True, exist_ok=True)

        if fmt == "stl":
            self.builder.export_stl(str(output_path))
        elif fmt == "step":
            self.builder.export_step(str(output_path))
        else:
            self.builder.export_obj(str(output_path))
        record = self.context_store.register_file(
            output_path,
            title=output_path.name,
            source="export",
            role="export",
            tags=["export", fmt],
            source_tool_name="export_model",
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )

        return {
            "format": fmt,
            "file_id": record.file_id,
            "location": record.location,
            "path": str(output_path),
            "storage_ref": record.storage_ref,
        }

    def _handle_capture_viewport(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        if self.viewport_capturer is None:
            return {
                "success": False,
                "message": "No viewport capturer is configured",
            }
        try:
            payload = self.viewport_capturer() or b""
        except Exception as exc:
            return {
                "success": False,
                "message": str(exc),
            }
        if not payload:
            return {"success": False, "message": "Viewport capture returned no bytes"}

        import base64

        encoded = base64.b64encode(payload).decode("ascii")
        return {
            "success": True,
            "image_base64": encoded,
            "size_bytes": len(payload),
        }

    def _handle_suggest_fix(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        test_result = args.get("test_result")
        if not isinstance(test_result, dict):
            raise ValueError("Missing required parameter: test_result")

        params = self.builder.get_params()
        suggestions: List[Dict[str, Any]] = []

        def suggest(param_name: str, factor: float, reason: str) -> None:
            param = params.get(param_name)
            if param is None:
                return
            current = float(param.value)
            target = current * factor
            if isinstance(param.min, (int, float)):
                target = max(float(param.min), target)
            if isinstance(param.max, (int, float)):
                target = min(float(param.max), target)
            if abs(target - current) < 1e-9:
                return
            suggestions.append(
                {
                    "param": param_name,
                    "current": current,
                    "suggested": round(target, 4),
                    "reason": reason,
                }
            )

        criteria = test_result.get("criteria_results")
        if not isinstance(criteria, list):
            criteria = []

        for item in criteria:
            if not isinstance(item, dict):
                continue
            if bool(item.get("passed", False)):
                continue
            metric = str(item.get("metric", "")).lower()
            if "stress" in metric or "impact" in metric:
                suggest(
                    "seat_thickness", 1.1, "Increase section thickness to reduce stress"
                )
                suggest("leg_thickness", 1.08, "Thicker legs improve load handling")
            elif "deflection" in metric:
                suggest("seat_thickness", 1.15, "Higher stiffness lowers deflection")
            elif "tip" in metric or "stability" in metric:
                suggest("seat_width", 1.1, "Wider footprint improves stability")
                suggest("seat_depth", 1.08, "More depth increases support base")
            elif "utilization" in metric or "fit" in metric:
                suggest("seat_width", 0.92, "Slightly reduce width for enclosure fit")
                suggest("seat_depth", 0.92, "Slightly reduce depth for enclosure fit")

        if not suggestions:
            for fallback_name in ("seat_width", "seat_depth", "seat_height"):
                if fallback_name in params:
                    suggest(fallback_name, 0.97, "Conservative adjustment for retest")
                    break

        return {"suggestions": suggestions}

    def _register_dynamic_tool(
        self,
        args: Dict[str, Any],
        *,
        check_capability: bool = True,
        persist: bool = True,
        legacy_vision_defaults: bool = False,
        audit: bool = True,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if check_capability:
            self._check_capability("can_register_tools")

        name = str(args.get("name", "")).strip()
        if not name:
            raise ValueError("Missing required parameter: name")
        if not SAFE_DYNAMIC_TOOL_NAME_PATTERN.fullmatch(name):
            raise ValueError(
                "Invalid tool name. Use 1-128 chars: letters, numbers, _, ., -."
            )

        if name in self._registry:
            existing = self._registry[name]
            if not getattr(existing, "is_dynamic", False):
                raise ValueError(f"Cannot overwrite builtin tool: {name}")
            existing_payload = self._tool_to_payload(existing)
            self.unregister(name)
        else:
            existing_payload = None

        description = str(args.get("description", "")).strip()
        if not description:
            raise ValueError("Missing required parameter: description")

        interaction_type = str(args.get("interaction_type", "toggle")).strip().lower()
        if interaction_type not in {"choose", "toggle", "configure"}:
            raise ValueError(
                "interaction_type must be one of: choose, toggle, configure"
            )

        category_default = "vision" if legacy_vision_defaults else "general"
        type_default = "vision" if legacy_vision_defaults else "system"
        category = (
            str(args.get("category", category_default)).strip() or category_default
        )
        tool_type = str(args.get("tool_type", type_default)).strip() or type_default

        raw_params = args.get("parameters", {})
        if raw_params is None:
            raw_params = {}
        if not isinstance(raw_params, dict):
            raise ValueError("parameters must be an object")
        parameters: Dict[str, ParamSchema] = {}
        for raw_key, raw_schema in raw_params.items():
            key = str(raw_key).strip()
            if not key:
                continue
            parameters[key] = self._parse_param_schema(raw_schema)

        defaults = args.get("defaults", args.get("parameter_values"))
        parameter_values: Dict[str, Any] = {}
        if defaults is not None:
            if not isinstance(defaults, dict):
                raise ValueError("defaults must be an object")
            for raw_key, raw_value in defaults.items():
                key = str(raw_key).strip()
                if not key:
                    continue
                if key not in parameters:
                    raise ValueError(
                        f"Unknown default parameter '{key}' for tool '{name}'"
                    )
                parameter_values[key] = raw_value

        output_schema = self._parse_output_schema(args.get("output_schema"))
        compute = self._parse_compute_requirements(args.get("compute"))
        source = str(args.get("source", "dynamic") or "dynamic").strip() or "dynamic"
        enabled = bool(args.get("enabled", True))
        requested_project_id = _normalize_project_id(args.get("project_id"))
        if (
            requested_project_id is not None
            and self.project_id is not None
            and requested_project_id != self.project_id
        ):
            raise ValueError("Dynamic tool project scope does not match manager scope")
        effective_project_id = requested_project_id or self.project_id
        raw_provenance = args.get("provenance")
        if isinstance(raw_provenance, ProvenanceMetadata):
            provenance = raw_provenance
        elif isinstance(raw_provenance, dict):
            provenance = ProvenanceMetadata(
                created_by=str(
                    raw_provenance.get("created_by", "tool.register") or "tool.register"
                ),
                parent_id=(
                    str(raw_provenance.get("parent_id")).strip()
                    if raw_provenance.get("parent_id") is not None
                    and str(raw_provenance.get("parent_id")).strip()
                    else None
                ),
                source=str(raw_provenance.get("source", source) or source),
                version=str(raw_provenance.get("version", "1.0.0") or "1.0.0"),
            )
        else:
            provenance = ProvenanceMetadata(
                created_by="tool.register",
                source=source,
            )

        output_message = str(args.get("output_message", "")).strip()
        handler_code = str(args.get("handler_code", "")).strip()
        if handler_code and len(handler_code) > 50_000:
            raise ValueError("Handler code exceeds 50KB limit")

        dynamic_handler: ToolHandler
        if handler_code:
            frozen_code = str(handler_code)

            def _dynamic_handler_with_code(payload: Dict[str, Any]) -> Dict[str, Any]:
                import json as _json

                wrapped = (
                    "import json\n"
                    f"args = json.loads({_json.dumps(_json.dumps(payload))})\n"
                    f"{frozen_code}\n"
                )
                result = self.sandbox.execute(
                    code=wrapped,
                    language="python",
                    timeout_seconds=compute.timeout_seconds
                    if compute
                    else self.default_sandbox_timeout,
                    max_memory_mb=compute.memory_mb
                    if compute
                    else self.default_sandbox_memory_mb,
                    allowed_paths=[self._access_scope_root()],
                    network_enabled=False,
                )
                if result.exit_code != 0:
                    raise RuntimeError(f"Tool execution failed: {result.stderr}")
                stdout = (result.stdout or "").strip()
                if not stdout:
                    return {"status": "ok", "tool": name}
                try:
                    return _json.loads(stdout)
                except _json.JSONDecodeError:
                    tail = stdout.splitlines()[-1] if stdout.splitlines() else stdout
                    try:
                        return _json.loads(tail)
                    except _json.JSONDecodeError:
                        return {"status": "ok", "output": stdout}

            dynamic_handler = _dynamic_handler_with_code

        else:

            def _dynamic_handler_message(_payload: Dict[str, Any]) -> Dict[str, Any]:
                message = output_message or f"Tool '{name}' executed."
                return {"status": "ok", "tool": name, "message": message}

            dynamic_handler = _dynamic_handler_message

        self.register(
            ToolDefinition(
                name=name,
                description=description,
                parameters=parameters,
                handler=dynamic_handler,
                enabled=enabled,
                category=category,
                tool_type=tool_type,
                interaction_type=interaction_type,
                parameter_values=parameter_values,
                is_dynamic=True,
                source=source,
                output_schema=output_schema,
                compute=compute,
                provenance=provenance,
                project_id=effective_project_id,
            )
        )
        self._dynamic_handler_sources[name] = handler_code
        if persist:
            self.tool_persistence.save(
                self._registry[name],
                handler_code,
                project_id=effective_project_id,
            )
        tool_payload = self._tool_to_payload(self._registry[name])
        if audit:
            self._audit_tool_crud(
                operation="update" if existing_payload is not None else "create",
                before=existing_payload,
                after=tool_payload,
                actor=audit_actor,
                actor_id=audit_actor_id,
            )
        return {"registered": True, "tool": tool_payload}

    def _handle_register_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        actor_id = self._resolve_audit_actor_id("agent")
        return self._register_dynamic_tool(
            args,
            check_capability=True,
            persist=True,
            legacy_vision_defaults=False,
            audit_actor="agent",
            audit_actor_id=actor_id,
        )

    def _handle_register_vision_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        actor_id = self._resolve_audit_actor_id("agent")
        legacy_args = dict(args or {})
        legacy_args.setdefault("category", "vision")
        legacy_args.setdefault("tool_type", "vision")
        return self._register_dynamic_tool(
            legacy_args,
            check_capability=True,
            persist=True,
            legacy_vision_defaults=True,
            audit_actor="agent",
            audit_actor_id=actor_id,
        )

    def _handle_toggle_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_toggle_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        enabled = bool(args.get("enabled", True))
        result = self.update_tool(
            tool_name,
            enabled=enabled,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return {"tool_name": tool_name, "enabled": bool(result.get("enabled", enabled))}

    def _handle_spawn_agent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_agents")
        controller = self._require_agent_manager(
            "register_agent",
            "get_active_agent_id",
            "get_definition",
        )
        definition, creator_id = self._build_agent_definition(args, controller)
        adapter = self._resolve_agent_adapter(controller, definition.adapter)
        registered = controller.register_agent(
            definition,
            adapter=adapter,
            creator_agent_id=creator_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id(
                "agent",
                preferred_agent_id=creator_id,
            ),
        )
        return {
            "agent": registered.to_dict(),
            "active_agent_id": controller.get_active_agent_id(),
        }

    def _handle_list_agents(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("agents", _args)

    def _handle_list_tools(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("tools", args)

    def _handle_disable_agent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_agents")
        controller = self._require_agent_manager("disable_agent", "get_active_agent_id")
        agent_id = str(args.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("Missing required parameter: agent_id")
        definition = controller.disable_agent(
            agent_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return {
            "agent": definition.to_dict(),
            "active_agent_id": controller.get_active_agent_id(),
        }

    def _handle_delete_agent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_agents")
        controller = self._require_agent_manager("delete_agent", "get_active_agent_id")
        agent_id = str(args.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("Missing required parameter: agent_id")
        removed = controller.delete_agent(
            agent_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return {
            "agent": removed.to_dict(),
            "active_agent_id": controller.get_active_agent_id(),
            "deleted": True,
        }

    def _handle_delete_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_register_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        return self.delete_dynamic_tool(
            tool_name,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )

    def _handle_update_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_register_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        tool = self._registry.get(tool_name)
        if tool is None:
            raise KeyError(f"Unknown tool: {tool_name}")
        if not bool(getattr(tool, "is_dynamic", False)):
            raise ValueError(f"Cannot update builtin tool: {tool_name}")

        enabled = bool(args.get("enabled")) if "enabled" in args else None
        parameter_values = args.get("parameters")
        if parameter_values is None and "parameter_values" in args:
            parameter_values = args.get("parameter_values")
        if parameter_values is not None and not isinstance(parameter_values, dict):
            raise ValueError("parameters must be an object")
        if enabled is None and parameter_values is None:
            raise ValueError("Missing required parameter: enabled or parameters")
        return self.update_tool(
            tool_name,
            enabled=enabled,
            parameter_values=parameter_values,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )

    def _handle_update_setting(self, args: Dict[str, Any]) -> Dict[str, Any]:
        key = str(args.get("key", "")).strip()
        if not key:
            raise ValueError("Missing required parameter: key")
        action = str(args.get("action", "read")).strip().lower() or "read"
        if action not in {"read", "write"}:
            raise ValueError("action must be one of: read, write")
        if action == "read":
            return {
                "action": "read",
                "key": key,
                "value": self.settings_registry.get(key),
            }

        self._check_capability("can_change_settings")
        if "value" not in args:
            raise ValueError("Missing required parameter: value")
        raw_value = args.get("value")
        value: Any = raw_value
        if isinstance(raw_value, str):
            token = raw_value.strip()
            if token:
                try:
                    value = json.loads(token)
                except Exception:
                    value = raw_value
        self.settings_registry.set(key, value)
        if self.agent_controller is not None and hasattr(
            self.agent_controller, "update_config"
        ):
            try:
                payload = self.settings_registry.to_legacy(
                    self.settings_registry.load()
                )
                self.agent_controller.update_config(**payload)
            except Exception:
                pass
        return {"action": "write", "key": key, "value": value}

    def _handle_enable_plugin(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_plugins")
        plugin_id = str(args.get("plugin_id", "")).strip()
        if not plugin_id:
            raise ValueError("Missing required parameter: plugin_id")
        if self.plugin_manager is None:
            raise RuntimeError("Plugin manager is unavailable")
        self.plugin_manager.enable(plugin_id)
        loaded = self.plugin_manager.load(plugin_id)
        return {"plugin_id": plugin_id, "enabled": True, "loaded": bool(loaded)}

    def _handle_disable_plugin(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_plugins")
        plugin_id = str(args.get("plugin_id", "")).strip()
        if not plugin_id:
            raise ValueError("Missing required parameter: plugin_id")
        if self.plugin_manager is None:
            raise RuntimeError("Plugin manager is unavailable")
        self.plugin_manager.disable(plugin_id)
        unloaded = self.plugin_manager.unload(plugin_id)
        return {"plugin_id": plugin_id, "enabled": False, "unloaded": bool(unloaded)}

    def _handle_uninstall_plugin(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_plugins")
        plugin_id = str(args.get("plugin_id", "")).strip()
        if not plugin_id:
            raise ValueError("Missing required parameter: plugin_id")
        if self.plugin_manager is None:
            raise RuntimeError("Plugin manager is unavailable")
        uninstalled = self.plugin_manager.uninstall(plugin_id)
        return {"plugin_id": plugin_id, "uninstalled": bool(uninstalled)}

    def _coerce_string_list(self, value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            candidates = value.split(",")
        elif isinstance(value, (list, tuple, set)):
            candidates = list(value)
        else:
            candidates = [value]
        return sorted({str(item).strip() for item in candidates if str(item).strip()})

    def _coerce_metadata_payload(self, args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args.get("metadata")
        metadata: Dict[str, Any] = dict(payload) if isinstance(payload, dict) else {}
        for key in (
            "title",
            "description",
            "notes",
            "role",
            "preview",
            "thumbnail_ref",
            "favorite",
            "archived",
        ):
            if key in args:
                metadata[key] = args.get(key)
        if "tags" in args:
            metadata["tags"] = args.get("tags")
        return metadata

    def _coerce_file_management_payload(self, args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args.get("metadata")
        metadata: Dict[str, Any] = dict(payload) if isinstance(payload, dict) else {}
        for key in (
            "title",
            "description",
            "notes",
            "role",
            "source",
            "favorite",
            "archived",
            "query_id",
        ):
            if key in args:
                metadata[key] = args.get(key)
        for key in ("tags", "related_vision_ids"):
            if key in args:
                metadata[key] = args.get(key)
        return metadata

    def _coerce_item_payload(self, args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args.get("metadata")
        metadata: Dict[str, Any] = dict(payload) if isinstance(payload, dict) else {}
        for key in (
            "title",
            "content",
            "kind",
            "media_type",
            "data_ref",
            "session_id",
        ):
            if key in args:
                metadata[key] = args.get(key)
        for key in ("tags", "related_vision_ids", "related_tool_ids"):
            if key in args:
                metadata[key] = args.get(key)
        return metadata

    def _require_agent_manager(self, *required_methods: str) -> Any:
        controller = self.agent_controller
        if controller is None:
            raise RuntimeError("Agent manager is unavailable")
        for method_name in required_methods:
            candidate = getattr(controller, method_name, None)
            if not callable(candidate):
                raise RuntimeError("Agent manager is unavailable")
        return controller

    def _resolve_creator_agent_id(
        self,
        args: Dict[str, Any],
        controller: Any,
    ) -> Optional[str]:
        explicit = str(args.get("creator_agent_id", "")).strip()
        if explicit:
            return explicit
        getter = getattr(controller, "get_active_agent_id", None)
        if callable(getter):
            active_id = getter()
            token = str(active_id or "").strip()
            if token:
                return token
        return None

    def _build_agent_definition(
        self,
        args: Dict[str, Any],
        controller: Any,
    ) -> tuple[Any, Optional[str]]:
        try:
            from agents.contracts import AgentDefinition
        except ModuleNotFoundError:  # pragma: no cover - package import fallback
            from JuLia.agents.contracts import AgentDefinition

        agent_id = str(args.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("Missing required parameter: agent_id")
        adapter = str(args.get("adapter", "")).strip().lower()
        if not adapter:
            raise ValueError("Missing required parameter: adapter")
        metadata = args.get("metadata")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object")

        creator_id = self._resolve_creator_agent_id(args, controller)
        creator_definition = None
        if creator_id is not None:
            creator_definition = controller.get_definition(creator_id)
            if creator_definition is None:
                raise KeyError(f"Unknown creator agent '{creator_id}'")

        capabilities_payload = args.get("capabilities")
        if capabilities_payload is None:
            capabilities = (
                creator_definition.capabilities
                if creator_definition is not None
                else CapabilityEnvelope()
            )
        elif not isinstance(capabilities_payload, dict):
            raise ValueError("capabilities must be an object")
        elif creator_definition is not None:
            capabilities = creator_definition.capabilities.derive_child(
                capabilities_payload
            )
        else:
            capabilities = CapabilityEnvelope.from_mapping(capabilities_payload)

        definition = AgentDefinition(
            agent_id=agent_id,
            name=str(args.get("name", "")).strip() or agent_id,
            adapter=adapter,
            description=str(args.get("description", "")).strip(),
            capabilities=capabilities,
            enabled=bool(args.get("enabled", True)),
            metadata=dict(metadata),
            adapter_reference=args.get("adapter_reference"),
            adapter_ref=args.get("adapter_ref"),
            profile=args.get("profile"),
            settings_ref=args.get("settings_ref"),
        )
        return definition, creator_id

    def _resolve_agent_adapter(self, controller: Any, adapter_name: str) -> Any:
        token = str(adapter_name).strip().lower()
        if not token:
            raise ValueError("Missing required parameter: adapter")
        finder = getattr(controller, "find_adapter", None)
        if callable(finder):
            adapter = finder(token)
            if adapter is not None:
                return adapter
        getter = getattr(controller, "get_active_agent", None)
        if callable(getter):
            active_agent = getter()
            if str(getattr(active_agent, "adapter", "")).strip().lower() == token:
                return active_agent
            fallback_agent = getattr(active_agent, "fallback_agent", None)
            if (
                fallback_agent is not None
                and str(getattr(fallback_agent, "adapter", "")).strip().lower() == token
            ):
                return fallback_agent
        raise ValueError(f"Unsupported agent adapter '{adapter_name}'")

    def _require_view_manager(self) -> Any:
        if self.view_manager is None:
            raise RuntimeError("View manager is unavailable")
        return self.view_manager

    def _handle_get_view_state(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        manager = self._require_view_manager()
        include_transient = bool(args.get("include_transient", True))
        payload = manager.capture_active_view_state(include_transient=include_transient)
        payload["available_views"] = manager.get_view_names()
        return payload

    def _handle_update_view_state(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        manager = self._require_view_manager()
        raw_state = args.get("state")
        if not isinstance(raw_state, dict):
            raise ValueError("Missing required parameter: state")
        manager.apply_view_state(
            raw_state,
            actor="agent",
            activate=bool(args.get("activate", True)),
            commit_template=bool(args.get("commit_template", False)),
        )
        payload = manager.capture_active_view_state(include_transient=True)
        payload["available_views"] = manager.get_view_names()
        return payload

    def _handle_list_saved_views(self, args: Dict[str, Any]) -> Dict[str, Any]:
        limit = max(1, min(100, int(args.get("limit", 20) or 20)))
        rows = self.context_store.list_saved_views(limit=None)
        items = [row.to_dict() for row in rows]
        return {"count": len(items), "views": items[:limit]}

    def _handle_save_view(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        actor_id = self._resolve_audit_actor_id("agent")
        manager = self._require_view_manager()
        raw_state = args.get("state")
        active_view = manager.get_active_view()
        if raw_state is not None and not isinstance(raw_state, dict):
            raise ValueError("state must be an object when provided")
        if raw_state is None and active_view is None:
            raise RuntimeError("No active view is available")
        persistent_state = (
            manager.normalize_persistent_state(raw_state)
            if isinstance(raw_state, dict)
            else active_view.to_persistent_dict()
        )
        if active_view is not None:
            fallback_name = active_view.name
            persistence_scope = active_view.persistence_scope()
            view_type = active_view.view_type.name
        else:
            fallback_name = str(
                persistent_state.get("name", "Workspace View") or "Workspace View"
            )
            persistence_scope = manager.get_persistence_scope()
            view_type = str(
                persistent_state.get("view_type", "PERSPECTIVE") or "PERSPECTIVE"
            )
        record = self.context_store.save_view(
            name=str(
                args.get("name", persistent_state.get("name", fallback_name))
                or fallback_name
            ).strip()
            or fallback_name,
            description=str(args.get("description", "") or ""),
            view_id=str(args.get("view_id", "")).strip() or None,
            view_type=str(persistent_state.get("view_type", view_type) or view_type),
            state=persistent_state,
            settings_snapshot=manager.get_settings_snapshot(),
            persistence_scope=persistence_scope,
            is_placeholder=False,
            provenance=ProvenanceMetadata(created_by="views.runtime", source="local"),
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        return record.to_dict()

    def _handle_apply_saved_view(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        manager = self._require_view_manager()
        view_id = str(args.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("Missing required parameter: view_id")
        record = self.context_store.get_saved_view(view_id)
        if record is None:
            raise KeyError(f"Unknown saved view: {view_id}")
        payload = dict(record.state or {})
        payload.setdefault("name", record.name)
        payload.setdefault("view_type", record.view_type or "PERSPECTIVE")
        manager.apply_view_state(
            payload,
            actor="agent",
            activate=True,
            commit_template=False,
        )
        return {
            "applied": True,
            "saved_view": record.to_dict(),
            "view_state": self._handle_get_view_state({"include_transient": True}),
        }

    def _handle_delete_saved_view(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        view_id = str(args.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("Missing required parameter: view_id")
        deleted = self.context_store.delete_saved_view(
            view_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown saved view: {view_id}")
        return {"view_id": view_id, "deleted": True}

    def _handle_register_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_files")
        path_token = str(args.get("path", "")).strip()
        if not path_token:
            raise ValueError("Missing required parameter: path")
        actor_id = self._resolve_audit_actor_id("agent")
        metadata = self._coerce_file_management_payload(args)
        source_path, copy_into_files_root = self._resolve_register_file_source(
            path_token
        )
        record = self.context_store.register_file(
            source_path,
            title=str(metadata.get("title", "") or "").strip(),
            source=str(metadata.get("source", "local") or "local"),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            query_id=str(metadata.get("query_id", "")).strip() or None,
            related_vision_ids=(
                self._coerce_string_list(metadata.get("related_vision_ids"))
                if metadata.get("related_vision_ids") is not None
                else None
            ),
            source_tool_name="register_file",
            copy_into_files_root=copy_into_files_root,
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        return record.to_dict()

    def _handle_update_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_files")
        file_id = str(args.get("file_id", "")).strip()
        if not file_id:
            raise ValueError("Missing required parameter: file_id")
        path_token = str(args.get("path", "")).strip() if "path" in args else ""
        metadata = self._coerce_file_management_payload(args)
        if "path" not in args and not metadata:
            raise ValueError("Missing required parameter: path or metadata")
        updated = self.context_store.update_file(
            file_id,
            path=self._resolve_workspace_path(path_token) if "path" in args else None,
            title=(
                str(metadata.get("title")).strip()
                if metadata.get("title") is not None
                else None
            ),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if updated is None:
            raise KeyError(f"Unknown file: {file_id}")
        return updated.to_dict()

    def _handle_delete_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_files")
        file_id = str(args.get("file_id", "")).strip()
        if not file_id:
            raise ValueError("Missing required parameter: file_id")
        delete_file = bool(args.get("delete_file", False))
        deleted = self.context_store.delete_file(
            file_id,
            delete_file=delete_file,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown file: {file_id}")
        return {"file_id": file_id, "deleted": True, "delete_file": delete_file}

    def _handle_list_files(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("files", args)

    def _handle_list_items(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("items", args)

    def _handle_create_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        payload = self._coerce_item_payload(args)
        if "content" not in payload:
            raise ValueError("Missing required parameter: content")
        record = self.context_store.create_item(
            kind=str(payload.get("kind", "response") or "response").strip()
            or "response",
            content=str(payload.get("content", "")),
            title=str(payload.get("title", "") or "").strip(),
            media_type=str(payload.get("media_type", "") or "").strip(),
            data_ref=str(payload.get("data_ref", "") or "").strip(),
            tags=self._coerce_string_list(payload.get("tags")),
            related_vision_ids=self._coerce_string_list(
                payload.get("related_vision_ids")
            ),
            related_tool_ids=self._coerce_string_list(payload.get("related_tool_ids")),
            session_id=str(payload.get("session_id", "") or "").strip(),
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return record.to_dict()

    def _handle_update_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        payload = self._coerce_item_payload(args)
        if not payload:
            raise ValueError("Missing required parameter: title, content, or metadata")
        updates: Dict[str, Any] = {}
        for key in ("title", "content", "kind", "media_type", "data_ref", "session_id"):
            if key in payload:
                value = payload.get(key)
                if key == "kind":
                    updates[key] = str(value or "").strip()
                elif key in {"title", "media_type", "data_ref", "session_id"}:
                    updates[key] = str(value or "").strip()
                else:
                    updates[key] = str(value or "")
        if "tags" in payload:
            updates["tags"] = self._coerce_string_list(payload.get("tags"))
        if "related_vision_ids" in payload:
            updates["related_vision_ids"] = self._coerce_string_list(
                payload.get("related_vision_ids")
            )
        if "related_tool_ids" in payload:
            updates["related_tool_ids"] = self._coerce_string_list(
                payload.get("related_tool_ids")
            )
        updated = self.context_store.update_item(
            item_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
            **updates,
        )
        if updated is None:
            raise KeyError(f"Unknown item: {item_id}")
        return updated.to_dict()

    def _handle_delete_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        deleted = self.context_store.delete_item(
            item_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown item: {item_id}")
        return {"item_id": item_id, "deleted": True}

    def _handle_list_visions(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("visions", args)

    def _handle_get_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        record = self.context_store.get_vision_record(vision_id)
        if record is None:
            raise KeyError(f"Unknown vision: {vision_id}")
        payload = record.to_dict()
        if record.source_file_id:
            payload["file_id"] = record.source_file_id
        return payload

    def _handle_create_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        metadata = self._coerce_metadata_payload(args)
        location = str(args.get("location", "")).strip()
        source_file_id = str(args.get("source_file_id", "")).strip()
        kind = str(args.get("kind", "")).strip() or None
        title = str(args.get("title", "")).strip()
        source = str(args.get("source", "local")).strip() or "local"
        query_id = str(args.get("query_id", "")).strip() or None
        parent_vision_id = str(args.get("parent_vision_id", "")).strip() or None
        tags = self._coerce_string_list(metadata.get("tags"))

        if source_file_id:
            asset = self.context_store.promote_file_to_vision(
                source_file_id,
                kind=kind,
                title=title,
                source=source,
                description=(
                    str(metadata.get("description"))
                    if metadata.get("description") is not None
                    else None
                ),
                notes=(
                    str(metadata.get("notes"))
                    if metadata.get("notes") is not None
                    else None
                ),
                tags=tags,
                role=(
                    str(metadata.get("role", "")).strip() or None
                    if metadata.get("role") is not None
                    else None
                ),
                query_id=query_id,
                parent_vision_id=parent_vision_id,
                thumbnail_ref=str(metadata.get("thumbnail_ref", "") or ""),
                favorite=(
                    bool(metadata.get("favorite"))
                    if metadata.get("favorite") is not None
                    else None
                ),
                archived=(
                    bool(metadata.get("archived"))
                    if metadata.get("archived") is not None
                    else None
                ),
                source_tool_name="create_vision",
                audit_actor="agent",
                audit_actor_id=actor_id,
            )
        else:
            if not location:
                raise ValueError(
                    "Missing required parameter: location or source_file_id"
                )
            record = None
            stored_location = location
            if not location.startswith(("http://", "https://")):
                resolved_location, copy_into_files_root = (
                    self._resolve_register_file_source(location)
                )
                stored_location = self.context_store._to_stored_location(
                    resolved_location
                )
                if resolved_location.exists():
                    if not resolved_location.is_file():
                        raise FileNotFoundError(f"File not found: {resolved_location}")
                    record = self.context_store.register_file(
                        resolved_location,
                        title=title,
                        source=source,
                        description=(
                            str(metadata.get("description"))
                            if metadata.get("description") is not None
                            else None
                        ),
                        notes=(
                            str(metadata.get("notes"))
                            if metadata.get("notes") is not None
                            else None
                        ),
                        tags=tags,
                        role=(
                            str(metadata.get("role", "")).strip() or None
                            if metadata.get("role") is not None
                            else None
                        ),
                        favorite=(
                            bool(metadata.get("favorite"))
                            if metadata.get("favorite") is not None
                            else None
                        ),
                        archived=(
                            bool(metadata.get("archived"))
                            if metadata.get("archived") is not None
                            else None
                        ),
                        query_id=query_id,
                        source_tool_name="create_vision",
                        copy_into_files_root=copy_into_files_root,
                        audit_actor="agent",
                        audit_actor_id=actor_id,
                    )
                    stored_location = record.location
                elif copy_into_files_root:
                    raise FileNotFoundError(f"File not found: {resolved_location}")

            asset = self.context_store.create_vision(
                kind=kind or "",
                title=title
                or (
                    record.title
                    if record is not None
                    else Path(stored_location).name
                ),
                source=source,
                location=stored_location,
                preview=(
                    str(metadata.get("preview"))
                    if metadata.get("preview") is not None
                    else (record.preview if record is not None else "")
                ),
                tags=tags,
                query_id=query_id,
                parent_vision_id=parent_vision_id,
                description=str(metadata.get("description", "") or ""),
                notes=str(metadata.get("notes", "") or ""),
                role=str(metadata.get("role", "reference") or "reference"),
                thumbnail_ref=str(metadata.get("thumbnail_ref", "") or ""),
                favorite=bool(metadata.get("favorite", False)),
                archived=bool(metadata.get("archived", False)),
                source_file_id=record.file_id if record is not None else None,
                source_tool_name="create_vision",
                audit_actor="agent",
                audit_actor_id=actor_id,
            )

        record = self.context_store.get_vision_record(asset.id)
        if record is None:
            raise RuntimeError(f"Failed to persist vision: {asset.id}")
        payload = record.to_dict()
        if record.source_file_id:
            payload["file_id"] = record.source_file_id
        return payload

    def _handle_delete_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        deleted = self.context_store.delete_asset(
            vision_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown vision: {vision_id}")
        return {"vision_id": vision_id, "deleted": True}

    def _handle_favorite_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        favorite = bool(args.get("favorite", True))
        updated = self.context_store.favorite_asset(
            vision_id,
            favorite=favorite,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not updated and self.context_store.get_vision(vision_id) is None:
            raise KeyError(f"Unknown vision: {vision_id}")
        return {"vision_id": vision_id, "favorite": favorite, "updated": updated}

    def _handle_update_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        metadata = self._coerce_metadata_payload(args)
        if not metadata:
            raise ValueError("Missing required parameter: metadata")
        updated = self.context_store.update_vision_metadata(
            vision_id,
            title=(
                str(metadata.get("title")).strip()
                if metadata.get("title") is not None
                else None
            ),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            preview=(
                str(metadata.get("preview"))
                if metadata.get("preview") is not None
                else None
            ),
            thumbnail_ref=(
                str(metadata.get("thumbnail_ref"))
                if metadata.get("thumbnail_ref") is not None
                else None
            ),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        if updated is None:
            raise KeyError(f"Unknown vision: {vision_id}")
        return updated.to_dict()

    def _handle_update_vision_metadata(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_update_vision(args)

    def _handle_promote_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        metadata = self._coerce_metadata_payload(args)
        record = self.context_store.promote_item_to_vision(
            item_id,
            kind=str(args.get("kind", "")).strip() or None,
            title=str(args.get("title", "")).strip(),
            source=str(args.get("source", "item")).strip() or "item",
            description=str(metadata.get("description", "") or ""),
            notes=str(metadata.get("notes", "") or ""),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        payload = record.to_dict()
        payload["item_id"] = item_id
        return payload

    def _handle_promote_to_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        file_id = str(args.get("file_id", "")).strip()
        if not file_id:
            raise ValueError("Missing required parameter: file_id")
        metadata = self._coerce_metadata_payload(args)
        asset = self.context_store.promote_file_to_vision(
            file_id,
            kind=str(args.get("kind", "")).strip() or None,
            title=str(args.get("title", "")).strip(),
            source=str(args.get("source", "")).strip(),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            query_id=str(args.get("query_id", "")).strip() or None,
            parent_vision_id=str(args.get("parent_vision_id", "")).strip() or None,
            thumbnail_ref=str(metadata.get("thumbnail_ref", "") or ""),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            source_tool_name="promote_to_vision",
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        record = self.context_store.get_vision_record(asset.id)
        if record is None:
            raise RuntimeError(f"Failed to persist promoted vision: {asset.id}")
        payload = record.to_dict()
        payload["file_id"] = file_id
        return payload

    def _handle_set_routing(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_self_configure")
        mode = str(args.get("mode", "")).strip().lower()
        if mode and mode not in {"manual", "automatic"}:
            raise ValueError("mode must be one of: manual, automatic")
        model = str(args.get("model", "")).strip()
        task_preset = str(args.get("task_preset", "")).strip().lower()

        payload = self.settings_registry.load()
        if mode:
            SettingsRegistry.set_payload_value(payload, "plugin.router.mode", mode)

        presets = SettingsRegistry.get_payload_value(
            payload, "plugin.router.presets", {}
        )
        if task_preset:
            if not isinstance(presets, dict):
                raise ValueError("Routing presets are unavailable")
            preset_model = str(presets.get(task_preset, "")).strip()
            if not preset_model:
                raise ValueError(f"Unknown routing preset: {task_preset}")
            model = preset_model
        if model:
            SettingsRegistry.set_payload_value(
                payload, "plugin.router.active_model", model
            )

        self.settings_registry.save(payload)
        if self.agent_controller is not None and hasattr(
            self.agent_controller, "update_config"
        ):
            try:
                self.agent_controller.update_config(
                    **self.settings_registry.to_legacy(payload)
                )
            except Exception:
                pass

        current_mode = str(
            SettingsRegistry.get_payload_value(payload, "plugin.router.mode", "manual")
        )
        current_model = str(
            SettingsRegistry.get_payload_value(
                payload, "plugin.router.active_model", ""
            )
        )
        return {
            "mode": current_mode,
            "model": current_model,
            "task_preset": task_preset or None,
        }

    def _load_persisted_dynamic_tools(self) -> int:
        loaded = 0
        for meta in self.tool_persistence.load_all(project_id=self.project_id):
            name = str(meta.get("name", "")).strip()
            if not name or name in self._registry:
                continue
            try:
                self._register_dynamic_tool(
                    meta,
                    check_capability=False,
                    persist=False,
                    legacy_vision_defaults=False,
                    audit=False,
                )
                loaded += 1
            except Exception:
                continue
        return loaded

    def _load_store_installed_capabilities(self) -> int:
        loaded = 0
        for package in self.store_client.list_installed_capabilities():
            package_id = str(package.get("package_id", "") or "").strip()
            package_path = Path(str(package.get("path", "") or "")).resolve()
            if not package_id or not package_path.exists():
                continue
            for capability in list(package.get("capabilities", []) or []):
                if not isinstance(capability, dict):
                    continue
                name = str(capability.get("name", "") or "").strip()
                if not name or name in self._registry:
                    continue
                try:
                    self._register_store_package_capability(
                        package_id=package_id,
                        package_path=package_path,
                        capability=capability,
                        persist=True,
                    )
                    loaded += 1
                except Exception:
                    continue
        return loaded

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _build_default_builder(self) -> Any:
        try:
            from models import Chair

            return UniversalCodeBuilder(Chair())
        except (
            ImportError,
            AttributeError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as exc:
            logger.debug("Falling back to default builder: %s", exc)
            return _FallbackBuilder()  # type: ignore[return-value]

    def _build_generated_test_code(
        self,
        description: str,
        target_metrics: List[str],
    ) -> str:
        if self.codegen_callback is not None:
            try:
                payload = self.codegen_callback(description)
                if isinstance(payload, str) and payload.strip():
                    return payload
            except (TypeError, ValueError, RuntimeError) as exc:
                logger.debug(
                    "Codegen callback failed; using fallback generated test: %s", exc
                )

        metrics = target_metrics or ["score"]
        metrics_code = "\n".join(
            [f'            "{name}": round(score, 4),' for name in metrics]
        )
        metrics_code = metrics_code or '            "score": round(score, 4),'
        return (
            "def run_test(context):\n"
            "    params = context.get('parameters', {})\n"
            "    model = context.get('model', {})\n"
            "    bbox = model.get('bbox', {})\n"
            "    width = float(bbox.get('width_mm', 100.0))\n"
            "    depth = float(bbox.get('depth_mm', 100.0))\n"
            "    height = float(bbox.get('height_mm', 100.0))\n"
            "    scale = float(params.get('scale', 1.0))\n"
            "    volume = max(1.0, width * depth * height)\n"
            "    score = min(1.0, max(0.0, (scale * 1000000.0) / volume))\n"
            "    recommendations = []\n"
            "    if score < 0.5:\n"
            "        recommendations.append('Adjust dimensions or increase scale')\n"
            "    return {\n"
            "        'metrics': {\n"
            f"{metrics_code}\n"
            "        },\n"
            "        'message': 'Generated test execution complete',\n"
            "        'recommendations': recommendations,\n"
            "    }\n"
        )

    def _summarize_for_log(self, value: Any, *, key: str = "", depth: int = 0) -> Any:
        return summarize_for_audit(value, key=key, depth=depth)

    def _build_output_truth(self, tool: ToolDefinition, result: Any) -> Dict[str, Any]:
        output_type = (
            str(tool.output_schema.type).strip()
            if tool.output_schema is not None and str(tool.output_schema.type).strip()
            else "object"
        )
        truth: Dict[str, Any] = {
            "output_type": output_type,
            "durable_write": False,
            "storage_ref": "",
            "record_refs": [],
        }

        if tool.name == "write_file":
            truth["output_type"] = "file"
        elif tool.name == "run_script":
            truth["output_type"] = "execution_result"
        elif tool.name in {"fetch_reference", "generate_image"}:
            truth["output_type"] = "vision"
        elif tool.name in {"generate_model", "export_model"}:
            truth["output_type"] = "model_3d"

        if not isinstance(result, dict):
            return truth

        path_token = str(result.get("path", "")).strip()
        if path_token:
            truth["storage_ref"] = path_token
            truth["durable_write"] = Path(path_token).exists()
        location_token = str(result.get("location", "")).strip()
        if location_token and not truth["storage_ref"]:
            truth["storage_ref"] = location_token

        file_id = str(result.get("file_id", "")).strip()
        if file_id:
            truth["file_id"] = file_id
            file_record = self.context_store.get_file_record(file_id)
            if file_record is not None:
                truth["record_refs"].append(file_record.storage_ref)
                if not truth["storage_ref"]:
                    truth["storage_ref"] = file_record.location
                resolved_file = self.context_store.resolve_file_location(file_record)
                truth["durable_write"] = (
                    resolved_file.exists() if resolved_file is not None else True
                )
                if truth["output_type"] == "object":
                    truth["output_type"] = "file"

        vision_id = str(result.get("vision_id", "")).strip()
        if vision_id:
            truth["vision_id"] = vision_id
            asset = self.context_store.get_vision(vision_id)
            vision_record = self.context_store.get_vision_record(vision_id)
            if vision_record is not None:
                truth["record_refs"].append(vision_record.storage_ref)
                if not truth["storage_ref"]:
                    truth["storage_ref"] = vision_record.location
                truth["output_type"] = (
                    str(vision_record.kind).strip() or truth["output_type"]
                )
            if asset is not None:
                resolved_path = self.context_store.resolve_location(asset)
                truth["durable_write"] = (
                    resolved_path.exists() if resolved_path is not None else True
                )

        return truth

    def _record_tool_execution(
        self,
        *,
        tool: ToolDefinition,
        payload: Dict[str, Any],
        estimate: Any,
        approval_reason: str,
        status: str,
        result: Any,
        error: str,
        approval_required: bool | None = None,
    ) -> Any:
        truth = self._build_output_truth(tool, result)
        truth["machine_recorded"] = True
        cost_payload = estimate.to_dict() if hasattr(estimate, "to_dict") else {}
        budget_snapshot = self.cost_controller.snapshot()
        cost_payload["approval_reason"] = approval_reason
        cost_payload["budget_snapshot"] = budget_snapshot
        needs_approval = (
            approval_required
            if approval_required is not None
            else status == "blocked" and "confirmation" in approval_reason.lower()
        )
        status_token = (
            "pending_confirmation" if status == "blocked" and needs_approval else status
        )
        confirmation_policy = self.get_confirmation_policy()
        actor_token, actor_id = self._audit_identity("agent")
        input_summary = self._summarize_for_log(payload)
        if isinstance(input_summary, dict):
            input_summary.setdefault("actor", actor_token)
            input_summary.setdefault("actor_id", actor_id)
        action_log = self.context_store.create_action_log(
            action_type="tool_execution",
            status=status_token,
            tool_name=tool.name,
            input_summary=input_summary,
            input_payload=deepcopy(payload),
            output={
                **truth,
                "actor": actor_token,
                "actor_id": actor_id,
                "result_preview": self._summarize_for_log(result),
            },
            error=error,
            cost=cost_payload,
            confirmation={
                "schema": confirmation_policy["schema"],
                "policy_id": confirmation_policy["policy_id"],
                "mode": confirmation_policy["mode"],
                "approval_reason": approval_reason,
            },
            budget_snapshot=budget_snapshot,
            risk={
                "estimated_usd": cost_payload.get("estimated_usd"),
                "needs_user_confirmation": needs_approval,
            },
            approval_request={
                "required": needs_approval,
                "approval_state": "pending" if needs_approval else "not_required",
                "reason": approval_reason,
                "tool_name": tool.name,
            },
            provenance=ProvenanceMetadata(
                created_by="tools.runtime",
                parent_id=actor_id,
                source=str(getattr(tool, "source", "builtin") or "builtin"),
            ),
        )
        if status != "succeeded" or not isinstance(result, dict):
            return result

        truth["action_log_id"] = action_log.action_id
        truth["action_log_ref"] = action_log.storage_ref
        payload_result = dict(result)
        payload_result["_action_log"] = {
            "action_id": action_log.action_id,
            "storage_ref": action_log.storage_ref,
            "status": action_log.status,
        }
        payload_result["_truth"] = truth
        return payload_result

    def _attach_cost_metadata(
        self,
        result: Any,
        estimate: Any,
        approval_reason: str,
    ) -> Any:
        if not isinstance(result, dict):
            return result
        payload = estimate.to_dict() if hasattr(estimate, "to_dict") else {}
        payload["approval_reason"] = approval_reason
        payload["budget_snapshot"] = self.cost_controller.snapshot()
        result["_cost"] = payload
        return result

    def _resolve_workspace_path(self, raw_path: str) -> Path:
        token = str(raw_path or "").strip()
        if not token:
            raise ValueError("path must not be blank")
        scope_root = self._access_scope_root()
        scope_label = self._effective_access_scope()
        path = Path(token).expanduser()
        resolved = (
            path.resolve() if path.is_absolute() else (scope_root / path).resolve()
        )
        if not _is_relative_to(resolved, scope_root):
            raise PermissionError(
                f"Path '{resolved}' is outside the active {scope_label} scope boundary '{scope_root}'."
            )
        return resolved

    def _resolve_register_file_source(self, raw_path: str) -> tuple[Path, bool]:
        token = str(raw_path or "").strip()
        if not token:
            raise ValueError("path must not be blank")

        candidate = Path(token).expanduser()
        try:
            return self._resolve_workspace_path(token), False
        except PermissionError as exc:
            if not candidate.is_absolute() or self._effective_access_scope() != "project":
                raise

            resolved = candidate.resolve()
            workspace_root = self.working_dir.resolve()
            if not _is_relative_to(resolved, workspace_root):
                raise exc
            return resolved, True

    def _strip_html(self, text: str) -> str:
        value = str(text or "")
        value = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", value)
        value = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", value)
        value = re.sub(r"(?is)<[^>]+>", " ", value)
        value = value.replace("&nbsp;", " ")
        value = value.replace("&amp;", "&")
        value = value.replace("&lt;", "<")
        value = value.replace("&gt;", ">")
        value = value.replace("&quot;", '"')
        value = re.sub(r"\s+", " ", value)
        return value.strip()

    def _load_memory_entries(self) -> List[Dict[str, Any]]:
        if not self._memory_file.exists():
            return []
        try:
            payload = json.loads(self._memory_file.read_text(encoding="utf-8"))
        except Exception:
            return []
        if not isinstance(payload, list):
            return []
        entries: List[Dict[str, Any]] = []
        for item in payload:
            if isinstance(item, dict):
                entries.append(dict(item))
        return entries

    def _save_memory_entries(self) -> None:
        self._memory_file.parent.mkdir(parents=True, exist_ok=True)
        self._memory_file.write_text(
            json.dumps(self._memory_entries[-400:], indent=2),
            encoding="utf-8",
        )

    def _load_baselines(self) -> Dict[str, Dict[str, Any]]:
        if not self._baseline_file.exists():
            return {}
        try:
            payload = json.loads(self._baseline_file.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(payload, dict):
            return {}
        baselines: Dict[str, Dict[str, Any]] = {}
        for key, value in payload.items():
            if isinstance(value, dict):
                baselines[str(key)] = dict(value)
        return baselines

    def _save_baselines(self) -> None:
        self._baseline_file.parent.mkdir(parents=True, exist_ok=True)
        self._baseline_file.write_text(
            json.dumps(self._baselines, indent=2),
            encoding="utf-8",
        )

    def _enrich_test_verification(
        self,
        result: Dict[str, Any],
        *,
        baseline_key: str,
    ) -> Dict[str, Any]:
        metrics = result.get("metrics")
        if not isinstance(metrics, dict):
            return result

        key = str(baseline_key or "test")
        baseline_metrics = self._baselines.get(key)

        if isinstance(baseline_metrics, dict):
            baseline_payload = {"metrics": baseline_metrics}
            comparison = self.verifier.baseline.compare(result, baseline_payload)
            result["baseline_comparison"] = comparison

        status_token = str(result.get("status", "")).strip().lower()
        if baseline_metrics is None and status_token in {"passed", "pass", "success"}:
            self._baselines[key] = dict(metrics)
            self._save_baselines()

        confidence = self.verifier.confidence.score(
            result,
            {"has_baseline": isinstance(baseline_metrics, dict)},
        )
        result["confidence"] = round(float(confidence), 4)
        return result
