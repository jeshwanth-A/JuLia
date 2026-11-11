"""Small ToolManager facade over the split tool runtime modules."""

from __future__ import annotations

import subprocess  # re-exported for compatibility with existing monkeypatch paths
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.compute_bridge import ComputeBridge
from system.kernel.cost_controller import CostConfig, CostController
from system.kernel.format_adapter import FormatAdapter
from system.kernel.http_client import fetch_url_bytes, validate_http_url
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.sandbox import SandboxManager
from system.kernel.script_forge import ScriptForge
from system.kernel.verification import ResultVerifier
from system.settings.settings_registry import SettingsRegistry
from system.storage.context_store import ContextStore
from system.storage.test_store import TestStore
from system.store.store_client import StoreClient
from system import CapabilityEnvelope
from tools.contracts import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
    ToolHandler,
)
from tools.vision.media_tools import VisionToolbox

from .tool_audit import ToolAuditMixin
from .tool_confirmation import ToolConfirmationMixin
from .tool_executor import ToolExecutionMixin
from .tool_persistence import ToolPersistence
from .tool_registry import ToolRegistryMixin
from .tool_sandbox import (
    INTERACTION_TYPE_OVERRIDES,
    SAFE_DYNAMIC_TOOL_NAME_PATTERN,
    SAFE_PACKAGE_NAME_PATTERN,
    SAFE_SCOPED_NPM_PACKAGE_PATTERN,
    VISION_TOOL_NAMES,
    ToolSandboxMixin,
    _FallbackBuilder,
    _FallbackModel,
    _SimpleParam,
    _csv_env,
    _is_relative_to,
    _is_safe_package_name,
    _normalize_project_id,
    _slugify,
    _truthy_env,
)

__all__ = [
    "ToolManager",
    "ParamSchema",
    "OutputSchema",
    "ComputeRequirements",
    "ToolDefinition",
    "ToolHandler",
    "_FallbackBuilder",
    "_FallbackModel",
    "_SimpleParam",
    "INTERACTION_TYPE_OVERRIDES",
    "SAFE_DYNAMIC_TOOL_NAME_PATTERN",
    "SAFE_PACKAGE_NAME_PATTERN",
    "SAFE_SCOPED_NPM_PACKAGE_PATTERN",
    "VISION_TOOL_NAMES",
    "_csv_env",
    "_is_relative_to",
    "_is_safe_package_name",
    "_slugify",
    "_truthy_env",
    "fetch_url_bytes",
    "validate_http_url",
    "subprocess",
]


class _ThreadScoped:
    """A ToolManager field whose bound value belongs to the thread that set it.

    One ToolManager serves every tool call of a project, and the host runs
    parallel tool calls on separate threads. The scope a call binds
    (`access_scope_binding`, `execution_scope_binding`, the capability
    envelope) must not leak into, or be undone by, a sibling call. Before the
    first `_enable_thread_scoping()` (i.e. inside __init__) writes go to the
    shared default; after it, a write lands only in the writing thread and a
    thread that never wrote reads the shared default.
    """

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name
        self.default_key = f"_shared_default{name}"

    def __get__(self, obj: Any, objtype: Any = None) -> Any:
        if obj is None:
            return self
        local = obj.__dict__.get("_scope_local")
        if local is not None:
            values = getattr(local, "values", None)
            if values is not None and self.name in values:
                return values[self.name]
        try:
            return obj.__dict__[self.default_key]
        except KeyError:
            raise AttributeError(self.name) from None

    def __set__(self, obj: Any, value: Any) -> None:
        local = obj.__dict__.get("_scope_local")
        if local is None:
            obj.__dict__[self.default_key] = value
            return
        values = getattr(local, "values", None)
        if values is None:
            values = {}
            local.values = values
        values[self.name] = value


class ToolManager(
    ToolRegistryMixin,
    ToolConfirmationMixin,
    ToolSandboxMixin,
    ToolAuditMixin,
    ToolExecutionMixin,
):
    """Registers and executes tools exposed to the ReAct loop."""

    default_sandbox_timeout: int
    default_sandbox_memory_mb: int

    # Per-call scope: see _ThreadScoped. Parallel tool calls each see their own.
    _bound_access_scope = _ThreadScoped()
    _bound_project_id = _ThreadScoped()
    _bound_project_settings = _ThreadScoped()
    _bound_budget_policy = _ThreadScoped()
    _execution_scope = _ThreadScoped()
    _active_capability_envelope = _ThreadScoped()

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
        project_workspace: Optional[Path] = None,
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
        # User-visible project files are separate from Forge's internal state root.
        self.project_workspace: Optional[Path] = None
        self.bind_project_workspace(project_workspace)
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
        self._bound_access_scope = None
        self._bound_project_id = None
        self._bound_project_settings = {}
        self._bound_budget_policy = {}
        self._enable_thread_scoping()
        if register_builtin:
            self.register_builtin_tools()
        self._load_persisted_dynamic_tools()
        self._load_store_installed_capabilities()
    def _enable_thread_scoping(self) -> None:
        """From here on, scope writes are per thread (shared values stay the default)."""
        self.__dict__["_scope_local"] = threading.local()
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
