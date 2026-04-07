"""Shared runtime state for API routes and websocket handlers."""

from __future__ import annotations

import os
from pathlib import Path
from threading import RLock
import sys
from typing import Any, Dict, List

API_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = API_ROOT.parents[1]
REPO_ROOT = API_ROOT.parents[2]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents import (
    AgentConfig,
    AgentDefinition,
    AgentManager,
    CodexExternalAdapter,
    FallbackAdapter,
    ReferenceExternalAdapter,
    ReactAgent,
)
from dev.backend.services.personalization_service import PersonalizationService
from agents.runtime import AdapterRegistry, AgentAttachmentStore
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.paths import (
    PACKAGES_AVAILABLE_ROOT,
    PACKAGES_INSTALLED_ROOT,
    USER_SESSIONS_ROOT,
    USER_STATE_ROOT,
    ensure_canonical_roots,
    migrate_workspace_data_once,
)
from tools.runtime.tool_manager import ToolManager, _FallbackBuilder
from views import ViewManager


SUPPORTED_MODELS = ("chair", "table", "shelf")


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
    """Singleton runtime that reuses core state between requests."""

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
        defaults = {
            "api_key": str(
                os.getenv("OPENAI_API_KEY")
                or plugin_manager.get_setting("plugin.providers.codex_lb.api_key", "")
                or plugin_manager.get_setting("plugin.providers.openai.api_key", "")
            ).strip(),
            "base_url": str(
                os.getenv("OPENAI_BASE_URL")
                or plugin_manager.get_setting("plugin.providers.codex_lb.base_url", "")
                or plugin_manager.get_setting("plugin.providers.openai.base_url", "")
                or "https://api.openai.com/v1"
            ).strip()
            or "https://api.openai.com/v1",
            "model": "gpt-5.3-codex",
            "reasoning_effort": str(
                plugin_manager.get_setting(
                    "plugin.providers.codex_lb.reasoning_effort", "medium"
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

    def __init__(self):
        ensure_canonical_roots()
        self.migration_summary = migrate_workspace_data_once()
        self.project_root = PROJECT_ROOT
        self.workspace_root = USER_STATE_ROOT
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.exports_root = USER_SESSIONS_ROOT / "exports"
        self.exports_root.mkdir(parents=True, exist_ok=True)
        self.packages_installed_root = PACKAGES_INSTALLED_ROOT
        self.packages_available_root = PACKAGES_AVAILABLE_ROOT
        self.packages_installed_root.mkdir(parents=True, exist_ok=True)
        self.packages_available_root.mkdir(parents=True, exist_ok=True)

        self.model_builders: Dict[str, Any] = {
            model_id: _build_model_builder(model_id) for model_id in SUPPORTED_MODELS
        }
        self.active_model_id = "chair"

        self.tool_manager = ToolManager(working_dir=self.workspace_root)
        self.tool_manager.set_builder(self.model_builders[self.active_model_id])
        self.personalization_service = PersonalizationService()

        self.react_agent = ReactAgent(
            config=AgentConfig(), tool_manager=self.tool_manager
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
        self.view_manager = ViewManager(settings_registry=self.settings_registry)
        if hasattr(self.tool_manager, "bind_view_manager"):
            self.tool_manager.bind_view_manager(self.view_manager)
        self.agent_manager.bind_runtime(
            view_manager=self.view_manager,
            tool_manager=self.tool_manager,
            tool_executor=self.tool_manager.execute,
            personalization_resolver=self.personalization_service.get_turn_injection_payload,
        )
        self.test_results: List[Dict[str, Any]] = []
        self.lock = RLock()
        self.agent_lock = RLock()
        self.model_revision = 0

    def activate_model(self, model_id: str) -> Any:
        token = str(model_id).strip().lower()
        if token not in SUPPORTED_MODELS:
            raise KeyError(f"Unknown model '{model_id}'")
        model_changed = token != self.active_model_id
        self.active_model_id = token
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
        )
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
        self.test_results.append(dict(payload))
        self.test_results = self.test_results[-100:]

    def mark_model_dirty(self) -> int:
        with self.lock:
            self.model_revision += 1
            return self.model_revision


_runtime: APIRuntime | None = None
_runtime_lock = RLock()


def get_runtime() -> APIRuntime:
    global _runtime
    with _runtime_lock:
        if _runtime is None:
            _runtime = APIRuntime()
        return _runtime
