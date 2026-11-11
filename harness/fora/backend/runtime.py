"""Shared runtime state for API routes and websocket handlers."""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path
from threading import RLock
import sys
from typing import Any, Dict, List

API_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = API_ROOT.parent  # harness/fora
REPO_ROOT = API_ROOT.parents[2]  # JuLia

logger = logging.getLogger(__name__)

for _root in (REPO_ROOT, PROJECT_ROOT):
    token = str(_root)
    if token not in sys.path:
        sys.path.insert(0, token)

from agents import (
    AgentConfig,
    AgentDefinition,
    AgentManager,
    CodexExternalAdapter,
    FallbackAdapter,
    ReferenceExternalAdapter,
    ReactAgent,
)
from harness.fora.backend.services.memory_service import MemoryService
from harness.fora.backend.services.personalization_service import PersonalizationService
from agents.runtime import AdapterRegistry, AgentAttachmentStore
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.paths import (
    LOCAL_PROFILE_ROOT,
    PACKAGES_AVAILABLE_ROOT,
    PACKAGES_INSTALLED_ROOT,
    USER_SESSIONS_ROOT,
    USER_SETTINGS_ROOT,
    USER_STATE_ROOT,
    ensure_canonical_roots,
    migrate_workspace_data_once,
)
from system.kernel.scope_tokens import normalize_project_scope_token
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager, _FallbackBuilder
from views import ViewManager


SUPPORTED_MODELS = ("chair", "table", "shelf")


def _normalize_scope_token(value: Any) -> str | None:
    token = str(value or "").strip()
    return token or None


def _filesystem_token(value: str) -> str:
    token = str(value or "").strip()
    if not token:
        return "anonymous"
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]


def _resolve_runtime_roots(user_id: str | None) -> tuple[Path, Path, Path]:
    if user_id is None:
        return LOCAL_PROFILE_ROOT, USER_STATE_ROOT, USER_SESSIONS_ROOT / "exports"

    account_root = USER_STATE_ROOT / "accounts" / _filesystem_token(user_id)
    runtime_root = account_root / "runtime"
    working_dir = account_root / "state"
    exports_root = account_root / "exports"
    for path in (account_root, runtime_root, working_dir, exports_root):
        path.mkdir(parents=True, exist_ok=True)
    return runtime_root, working_dir, exports_root


def _resolve_settings_path(user_id: str | None) -> Path:
    if user_id is None:
        USER_SETTINGS_ROOT.mkdir(parents=True, exist_ok=True)
        return USER_SETTINGS_ROOT / "settings.json"

    settings_root = (
        USER_STATE_ROOT / "accounts" / _filesystem_token(user_id) / "settings"
    )
    settings_root.mkdir(parents=True, exist_ok=True)
    return settings_root / "settings.json"


def _build_model_builder(model_id: str) -> Any:
    token = str(model_id).strip().lower()
    if token not in SUPPORTED_MODELS:
        raise KeyError(f"Unsupported model: {model_id}")

    try:
        from models import Chair, Shelf, Table

        model_map = {"chair": Chair, "table": Table, "shelf": Shelf}
        return UniversalCodeBuilder(model_map[token]())
    except Exception:
        return _FallbackBuilder()


class APIRuntime:
    """Cached API runtime scoped to a user/project tuple."""

    def _register_builtin_adapter(
        self,
        adapter_id: str,
        adapter: Any,
        *,
        factory: Any,
    ) -> None:
        manifest_getter = getattr(adapter, "get_manifest", None)
        manifest = manifest_getter() if callable(manifest_getter) else None
        payload = manifest.to_dict() if manifest is not None else {}
        metadata = (
            dict(payload.get("metadata") or {}) if isinstance(payload, dict) else {}
        )
        self.adapter_registry.register(
            adapter_id,
            factory=factory,
            label=str(
                payload.get("label") or metadata.get("display_name") or adapter_id
            ),
            mode=str(payload.get("mode") or "embedded"),
            description=str(payload.get("description") or ""),
            settings_schema=dict(payload.get("settings_schema") or {}),
            health_schema=dict(payload.get("health_schema") or {}),
            capability_discovery=dict(payload.get("capability_discovery") or {}),
            feature_flags=dict(payload.get("feature_flags") or {}),
            metadata=metadata,
        )

    def _create_react_adapter(self, **_kwargs: Any) -> Any:
        return self.react_agent

    def _create_fallback_adapter(self, **_kwargs: Any) -> Any:
        return self.fallback_agent

    def _create_reference_external_adapter(self, **kwargs: Any) -> Any:
        return ReferenceExternalAdapter(**kwargs)

    def _create_codex_adapter(self, **kwargs: Any) -> Any:
        return CodexExternalAdapter(**kwargs)

    def _seed_builtin_codex_settings(self) -> None:
        settings_ref = "settings://agents/codex/default"
        existing = self.settings_registry.get_settings_by_ref(
            settings_ref, default=None
        )
        merged = dict(existing) if isinstance(existing, dict) else {}

        plugin_manager = self.react_agent.plugin_manager
        environment_api_key = str(os.getenv("OPENAI_API_KEY") or "").strip()
        plugin_api_key = str(
            plugin_manager.get_setting("plugin.providers.openai.api_key", "")
        ).strip()
        if environment_api_key and merged.get("api_key") == environment_api_key:
            merged.pop("api_key")
            changed = True
        if plugin_api_key == environment_api_key:
            plugin_api_key = ""
        defaults = {
            "api_key": plugin_api_key,
            "base_url": str(
                os.getenv("OPENAI_BASE_URL")
                or plugin_manager.get_setting("plugin.providers.openai.base_url", "")
                or "https://api.openai.com/v1"
            ).strip()
            or "https://api.openai.com/v1",
            "model": "gpt-5.3-codex",
            "reasoning_effort": str(
                plugin_manager.get_setting(
                    "agent_settings.entries.agents.codex.default.reasoning_effort",
                    "medium",
                )
                or "medium"
            ).strip()
            or "medium",
        }
        if defaults["reasoning_effort"] not in {"low", "medium", "high", "xhigh"}:
            defaults["reasoning_effort"] = "medium"

        changed = False
        for key, value in defaults.items():
            if not merged.get(key):
                merged[key] = value
                changed = True
        if changed or existing is None:
            self.settings_registry.put_settings_by_ref(settings_ref, merged)

    def _builtin_agent_definitions(self) -> list[AgentDefinition]:
        return [
            AgentDefinition(
                agent_id="agent.react",
                name="ReAct",
                adapter="react",
                description="Embedded ReAct runtime adapter",
            ),
            AgentDefinition(
                agent_id="agent.fallback",
                name="Fallback",
                adapter="fallback",
                description="Transparent fallback adapter backed by ReAct",
            ),
            AgentDefinition(
                agent_id="agent.codex",
                name="Codex",
                adapter="codex",
                description="Codex external brain with Forge-managed tool execution",
                settings_ref="settings://agents/codex/default",
            ),
        ]

    def __init__(
        self,
        *,
        user_id: str | None = None,
        project_id: str | None = None,
    ):
        ensure_canonical_roots()
        self.user_id = _normalize_scope_token(user_id)
        self.project_id = normalize_project_scope_token(project_id)
        self.migration_summary = migrate_workspace_data_once()
        self.project_root = PROJECT_ROOT
        self.settings_path = _resolve_settings_path(self.user_id)
        self.context_root, self.workspace_root, self.exports_root = (
            _resolve_runtime_roots(self.user_id)
        )
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.exports_root.mkdir(parents=True, exist_ok=True)
        self.packages_installed_root = PACKAGES_INSTALLED_ROOT
        self.packages_available_root = PACKAGES_AVAILABLE_ROOT
        self.packages_installed_root.mkdir(parents=True, exist_ok=True)
        self.packages_available_root.mkdir(parents=True, exist_ok=True)

        self.model_builders: Dict[str, Any] = {
            model_id: _build_model_builder(model_id) for model_id in SUPPORTED_MODELS
        }
        self.active_model_id = "chair"

        if self.user_id is None and self.project_id is None:
            self.tool_manager = ToolManager(working_dir=self.workspace_root)
        else:
            self.tool_manager = ToolManager(
                project_id=self.project_id,
                context_store=ContextStore(
                    root=self.context_root,
                    project_id=self.project_id,
                ),
                working_dir=self.workspace_root,
            )
        self.tool_manager.set_builder(self.model_builders[self.active_model_id])
        self.personalization_service = PersonalizationService()
        self.memory_service = MemoryService()

        self.react_agent = ReactAgent(
            config=AgentConfig(),
            tool_manager=self.tool_manager,
            settings_path=self.settings_path,
        )
        self.settings_registry = self.react_agent.plugin_manager.settings_registry
        self._seed_builtin_codex_settings()
        self.fallback_agent = FallbackAdapter(fallback_agent=self.react_agent)
        self.agent_attachment_store = AgentAttachmentStore(self.workspace_root)
        self.adapter_registry = AdapterRegistry()
        self.agent_manager = AgentManager(
            default_agent_id="agent.react",
            fallback_agent_id="agent.fallback",
            adapter_registry=self.adapter_registry,
            attachment_store=self.agent_attachment_store,
            settings_registry=self.settings_registry,
        )
        self._register_builtin_adapter(
            "react",
            self.react_agent,
            factory=self._create_react_adapter,
        )
        self._register_builtin_adapter(
            "fallback",
            self.fallback_agent,
            factory=self._create_fallback_adapter,
        )
        self._register_builtin_adapter(
            "reference_external",
            ReferenceExternalAdapter(),
            factory=self._create_reference_external_adapter,
        )
        self._register_builtin_adapter(
            "codex",
            CodexExternalAdapter(),
            factory=self._create_codex_adapter,
        )
        self.agent_manager.load_persisted_agents(
            seed_definitions=self._builtin_agent_definitions(),
            restore_active=True,
        )
        self.agent_manager.bind_runtime(
            context_store=self.tool_manager.context_store,
            builder=self.model_builders[self.active_model_id],
            test_store=self.tool_manager.test_store,
            compute_bridge=self.tool_manager.compute_bridge,
            vision_toolbox=self.tool_manager.vision_toolbox,
            tool_manager=self.tool_manager,
            tool_executor=self.tool_manager.execute,
            personalization_resolver=self.personalization_service.get_turn_injection_payload,
            memory_context_resolver=self.memory_service.resolve,
        )
        try:
            active_management_agent = self.agent_manager.get_active_agent()
        except RuntimeError:
            active_management_agent = self.react_agent
        management_plugin_manager = getattr(
            active_management_agent, "plugin_manager", None
        )
        if management_plugin_manager is None or not hasattr(
            management_plugin_manager, "settings_registry"
        ):
            management_plugin_manager = self.react_agent.plugin_manager
        self.tool_manager.bind_management_context(
            plugin_manager=management_plugin_manager,
            settings_registry=management_plugin_manager.settings_registry,
            agent_controller=self.agent_manager,
        )
        self.plugin_manager = management_plugin_manager
        self.settings_registry = self.plugin_manager.settings_registry
        try:
            self.ensure_enabled_plugins_loaded()
        except Exception:
            logger.exception("Failed to load enabled plugins during runtime startup")
        self.view_manager = ViewManager(settings_registry=self.settings_registry)
        if hasattr(self.tool_manager, "bind_view_manager"):
            self.tool_manager.bind_view_manager(self.view_manager)
        self.agent_manager.bind_runtime(
            view_manager=self.view_manager,
            tool_manager=self.tool_manager,
            tool_executor=self.tool_manager.execute,
            personalization_resolver=self.personalization_service.get_turn_injection_payload,
            memory_context_resolver=self.memory_service.resolve,
        )
        self.test_results: List[Dict[str, Any]] = []
        self.lock = RLock()
        # agent_lock guards scope binding and runtime state; tool bodies run
        # outside it (see AgentService.run_tool). Tools outside
        # PARALLEL_SAFE_TOOLS still take serial_tool_lock, one at a time.
        self.agent_lock = RLock()
        self.serial_tool_lock = RLock()
        self.model_revision = 0

    def activate_model(self, model_id: str) -> Any:
        token = str(model_id).strip().lower()
        if token not in SUPPORTED_MODELS:
            raise KeyError(f"Unknown model '{model_id}'")
        with self.lock:
            model_changed = token != self.active_model_id
            builder = self.model_builders[token]
            self.tool_manager.set_builder(builder)
            self.agent_manager.bind_runtime(
                builder=builder,
                test_store=self.tool_manager.test_store,
                compute_bridge=self.tool_manager.compute_bridge,
                tool_manager=self.tool_manager,
                view_manager=self.view_manager,
                tool_executor=self.tool_manager.execute,
                personalization_resolver=self.personalization_service.get_turn_injection_payload,
                memory_context_resolver=self.memory_service.resolve,
            )
            self.active_model_id = token
            if model_changed:
                self.mark_model_dirty()
            return builder

    def current_builder(self) -> Any:
        return self.model_builders[self.active_model_id]

    @property
    def agent(self) -> Any:
        return self.agent_manager.get_active_agent()

    def list_models(self) -> List[Dict[str, Any]]:
        return [
            {
                "id": model_id,
                "active": model_id == self.active_model_id,
            }
            for model_id in SUPPORTED_MODELS
        ]

    def record_test_result(self, payload: Dict[str, Any]) -> None:
        with self.lock:
            self.test_results.append(dict(payload))
            self.test_results = self.test_results[-100:]

    def mark_model_dirty(self) -> int:
        with self.lock:
            self.model_revision += 1
            return self.model_revision

    def ensure_enabled_plugins_loaded(self) -> list[str]:
        """Load enabled plugins on this runtime; drop user plugins that were turned off."""
        loaded: list[str] = []
        lock = getattr(self, "lock", None)

        def _sync() -> list[str]:
            out: list[str] = []
            manager = getattr(self, "plugin_manager", None)
            if manager is None:
                return out
            try:
                manager.discover()
            except Exception:
                return out
            try:
                enabled_ids = [
                    str(item.id).strip()
                    for item in manager.list_enabled()
                    if str(getattr(item, "id", "") or "").strip()
                ]
            except Exception:
                enabled_ids = []
            enabled_set = set(enabled_ids)
            try:
                currently = set(manager.list_loaded())
            except Exception:
                currently = set()
            for plugin_id in enabled_ids:
                if plugin_id in currently:
                    continue
                try:
                    if manager.load(plugin_id):
                        out.append(plugin_id)
                except Exception:
                    continue
            for plugin_id in list(currently):
                if plugin_id in enabled_set:
                    continue
                if plugin_id in getattr(self.settings_registry, "BASE_PLUGIN_IDS", ()):
                    continue
                try:
                    manager.unload(plugin_id)
                except Exception:
                    continue
            return out

        if lock is None:
            return _sync()
        with lock:
            return _sync()


_runtime: APIRuntime | None = None
_scoped_runtimes: Dict[tuple[str | None, str | None], APIRuntime] = {}
_runtime_lock = RLock()


def clear_runtime_cache() -> None:
    global _runtime
    with _runtime_lock:
        _runtime = None
        _scoped_runtimes.clear()


def list_cached_runtimes() -> list[APIRuntime]:
    with _runtime_lock:
        runtimes: list[APIRuntime] = []
        if _runtime is not None:
            runtimes.append(_runtime)
        runtimes.extend(_scoped_runtimes.values())
        return list(runtimes)


def _apply_project_workspace(
    runtime: APIRuntime,
    *,
    user_id: str | None,
    project_id: str | None,
) -> None:
    """Bind tool file scope to the project's real directory when set."""
    path: Path | None = None
    if user_id and project_id:
        try:
            from harness.fora.backend.services.persistence_service import PersistenceService
            from system.kernel.project_workspace import get_project_file_root

            project = PersistenceService().get_project(user_id, project_id)
            path = get_project_file_root(project)
        except KeyError:
            path = None
    try:
        tool_manager = getattr(runtime, "tool_manager", None)
        if tool_manager is not None:
            binder = getattr(tool_manager, "bind_project_workspace", None)
            if callable(binder):
                binder(path)
            else:
                tool_manager.project_workspace = path
    except Exception:
        return


def get_runtime(
    *,
    user_id: str | None = None,
    project_id: str | None = None,
) -> APIRuntime:
    global _runtime
    normalized_user_id = _normalize_scope_token(user_id)
    normalized_project_id = normalize_project_scope_token(project_id)
    with _runtime_lock:
        if normalized_user_id is None and normalized_project_id is None:
            if _runtime is None:
                _runtime = APIRuntime()
            return _runtime

        key = (normalized_user_id, normalized_project_id)
        runtime = _scoped_runtimes.get(key)
        if runtime is None:
            runtime = APIRuntime(
                user_id=normalized_user_id,
                project_id=normalized_project_id,
            )
            _scoped_runtimes[key] = runtime
        _apply_project_workspace(
            runtime,
            user_id=normalized_user_id,
            project_id=normalized_project_id,
        )
        return runtime
