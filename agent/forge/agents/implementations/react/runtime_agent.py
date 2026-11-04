"""ReAct agent core facade over split runtime modules."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests as requests

from agents.providers import ProviderRegistry
from agents.providers.credential_resolver import (
    auth_json_path as _opencode_auth_json_path,
    auth_provider_candidates as _opencode_auth_provider_candidates,
    normalize_provider_id as _normalize_provider_id,
    read_auth_key as _read_opencode_auth_key,
    read_auth_state as _read_opencode_auth_state,
    refresh_openai_oauth as _refresh_openai_oauth_state,
    resolve_provider_key as _resolve_workspace_provider_key,
    write_auth_entry as _write_opencode_auth_entry,
)
from agents.providers.nvidia_provider import NVIDIA_BASE_URL, NVIDIA_MODELS
from agents.providers.openai_provider import OPENAI_CODEX_API_ENDPOINT, OPENAI_MODELS
from agents.providers.provider_registry import FALLBACK_CHAIN, LEGACY_REMOVED_MODELS
from system.kernel.inventory_query_service import InventoryQueryService
from system.kernel.model_router import ModelRouter
from system.kernel.paths import PACKAGES_INSTALLED_ROOT
from system.kernel.summarized_memory import SummarizedMemory
from system.kernel.turn_intent_resolver import TurnIntentResolver
from system.kernel.vision_context import VisionContext
from system.packages.plugin_manager import PluginManager
from system.storage.project_state import ProjectState
from tools.runtime.tool_manager import ToolManager

from .adapter_contract import AdapterContractMixin
from .observation_handler import ObservationHandlerMixin
from .prompt_builder import PromptBuilderMixin
from .react_loop import ReactLoopMixin
from .types import (
    ANTIGRAVITY_MODELS,
    DEFAULT_NVIDIA_API_KEY,
    DEFAULT_PROXY_API_KEY,
    DEFAULT_PROXY_MODEL,
    DEFAULT_PROXY_URL,
    TAG_KEYWORDS,
    VAGUE_WORDS,
    VISION_ENABLED_MODELS,
    AgentConfig,
    AgentContext,
    AgentOutput,
    AgentStep,
    LLMResponse,
    Observation,
    ToolCall,
)

ALL_MODELS = OPENAI_MODELS + NVIDIA_MODELS

__all__ = [
    "ReactAgent",
    "ToolCall",
    "Observation",
    "AgentStep",
    "AgentContext",
    "AgentConfig",
    "LLMResponse",
    "AgentOutput",
    "DEFAULT_PROXY_URL",
    "DEFAULT_PROXY_MODEL",
    "DEFAULT_PROXY_API_KEY",
    "DEFAULT_NVIDIA_API_KEY",
    "NVIDIA_BASE_URL",
    "OPENAI_CODEX_API_ENDPOINT",
    "OPENAI_MODELS",
    "NVIDIA_MODELS",
    "ANTIGRAVITY_MODELS",
    "ALL_MODELS",
    "FALLBACK_CHAIN",
    "LEGACY_REMOVED_MODELS",
    "VISION_ENABLED_MODELS",
    "_opencode_auth_json_path",
    "_opencode_auth_provider_candidates",
    "_read_opencode_auth_state",
    "_write_opencode_auth_entry",
    "_refresh_openai_oauth_state",
    "_read_opencode_auth_key",
    "_resolve_workspace_provider_key",
    "_normalize_provider_id",
]


class ReactAgent(
    AdapterContractMixin,
    PromptBuilderMixin,
    ObservationHandlerMixin,
    ReactLoopMixin,
):
    """ReAct loop agent with configurable tool belt and model routing."""

    adapter: str = "react"
    VAGUE_WORDS = VAGUE_WORDS
    TAG_KEYWORDS = TAG_KEYWORDS

    def __init__(
        self,
        config: Optional[AgentConfig] = None,
        *,
        tool_manager: Optional[ToolManager] = None,
        settings_path: Optional[Path] = None,
        project_state: Optional[ProjectState] = None,
        memory: Optional[SummarizedMemory] = None,
        model_router: Optional[ModelRouter] = None,
        vision_context: Optional[VisionContext] = None,
    ):
        self.config = config or AgentConfig()
        self.tool_manager = tool_manager or ToolManager(register_builtin=False)
        self.project_state = project_state or ProjectState()
        self.vision_context = vision_context or VisionContext()
        self.plugin_manager = PluginManager(
            tool_manager=self.tool_manager,
            settings_path=settings_path,
        )
        self.provider_registry = ProviderRegistry(
            settings_getter=lambda key, default=None: self.plugin_manager.get_setting(key, default),
            proxy_base_url=self.config.base_url,
            proxy_api_key=self.config.api_key,
            legacy_nvidia_api_key=self.config.nvidia_api_key,
        )
        if hasattr(self.tool_manager, "bind_management_context"):
            self.tool_manager.bind_management_context(
                plugin_manager=self.plugin_manager,
                settings_registry=self.plugin_manager.settings_registry,
                agent_controller=self,
            )
        self.model_plugins: Dict[str, Any] = {}
        self._external_memory = memory is not None
        self._external_router = model_router is not None
        self.memory = memory or SummarizedMemory(
            window_size=self.config.max_history_messages
        )
        self.model_router = model_router or ModelRouter(
            presets=self.config.model_presets,
            routing_mode=self.config.routing_mode,
            active_model=self.config.active_model,
        )

        self.steps: List[AgentStep] = []
        self.last_error: str = ""
        self._last_deterministic_payload: Optional[
            Tuple[str, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]
        ] = None
        self._last_output_annotation: Dict[str, Any] = {}
        self.turn_intent_resolver = TurnIntentResolver(tool_manager=self.tool_manager)
        self.inventory_query_service = InventoryQueryService(
            tool_manager=self.tool_manager
        )

        self.tool_manager.set_enabled_tools(self.config.enabled_tools)
        self.tool_manager.apply_runtime_settings(
            budget_limit=self.config.session_budget_usd,
            auto_approve_under=self.config.auto_approve_under_usd,
            ask_user_over=self.config.ask_user_over_usd,
            sandbox_timeout_seconds=self.config.sandbox_timeout_seconds,
            sandbox_memory_mb=self.config.sandbox_memory_mb,
            sandbox_allow_network=self.config.sandbox_allow_network,
        )
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        self.turn_intent_resolver.bind_runtime(tool_manager=self.tool_manager)
        self._load_plugins()
        self.tool_manager.set_enabled_tools(self.config.enabled_tools)
        self._configure_memory_from_registry()
        self._configure_router_from_registry()

    # ------------------------------------------------------------------
    # Runtime wiring
    # ------------------------------------------------------------------
    def bind_runtime(
        self,
        *,
        context_store=None,
        test_store=None,
        compute_bridge=None,
        vision_toolbox=None,
        builder=None,
        viewport_capturer: Optional[Callable[[], bytes]] = None,
        turn_kernel=None,
    ) -> None:
        """Inject shared app runtime dependencies."""
        if context_store is not None:
            self.tool_manager.context_store = context_store
            if hasattr(self.tool_manager.vision_toolbox, "store"):
                self.tool_manager.vision_toolbox.store = context_store
        if test_store is not None:
            self.tool_manager.test_store = test_store
        if compute_bridge is not None:
            self.tool_manager.compute_bridge = compute_bridge
        if vision_toolbox is not None:
            self.tool_manager.vision_toolbox = vision_toolbox
        if builder is not None:
            self.tool_manager.set_builder(builder)
        if viewport_capturer is not None:
            self.tool_manager.set_viewport_capturer(viewport_capturer)
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        self.turn_intent_resolver.bind_runtime(tool_manager=self.tool_manager)
        self.inventory_query_service.bind_runtime(
            tool_manager=self.tool_manager,
            turn_kernel=turn_kernel,
        )

    def update_config(self, **kwargs: Any) -> None:
        """Update runtime configuration and dependent components."""
        alias_map = {
            "agent_budget_limit": "session_budget_usd",
            "agent_auto_approve_usd": "auto_approve_under_usd",
            "agent_ask_user_over_usd": "ask_user_over_usd",
            "agent_sandbox_timeout_seconds": "sandbox_timeout_seconds",
            "agent_sandbox_memory_mb": "sandbox_memory_mb",
            "agent_sandbox_allow_network": "sandbox_allow_network",
        }
        for legacy_key, canonical_key in alias_map.items():
            if legacy_key in kwargs and canonical_key not in kwargs:
                kwargs[canonical_key] = kwargs.get(legacy_key)

        self.config = AgentConfig.from_legacy(**{**self.config.__dict__, **kwargs})
        if hasattr(self, "provider_registry"):
            self.provider_registry.update_runtime_config(
                proxy_base_url=self.config.base_url,
                proxy_api_key=self.config.api_key,
                legacy_nvidia_api_key=self.config.nvidia_api_key,
            )
        if hasattr(self.model_router, "apply_settings"):
            self.model_router.apply_settings(
                presets=self.config.model_presets,
                routing_mode=self.config.routing_mode,
                active_model=self.config.active_model,
            )
        self.tool_manager.apply_runtime_settings(
            budget_limit=self.config.session_budget_usd,
            auto_approve_under=self.config.auto_approve_under_usd,
            ask_user_over=self.config.ask_user_over_usd,
            sandbox_timeout_seconds=self.config.sandbox_timeout_seconds,
            sandbox_memory_mb=self.config.sandbox_memory_mb,
            sandbox_allow_network=self.config.sandbox_allow_network,
        )
        self._refresh_loaded_plugins()
        self._configure_memory_from_registry()
        self._configure_router_from_registry()
        self.tool_manager.set_enabled_tools(self.config.enabled_tools)
        if not self._external_memory and hasattr(self.memory, "window_size"):
            if self.config.summarize_memory:
                self.memory.window_size = max(6, self.config.max_history_messages)
            else:
                self.memory.window_size = 1000

    def reset(self) -> None:
        self.steps = []
        self.last_error = ""
        self.memory.clear()
        self._last_deterministic_payload = None
        self._last_output_annotation = {}

    def _load_plugins(self) -> None:
        plugins_root = PACKAGES_INSTALLED_ROOT
        self.plugin_manager.discover(plugins_root)
        self.plugin_manager.load_enabled_plugins()
        self.model_plugins = self.plugin_manager.model_registry.list_items()

    def _refresh_loaded_plugins(self) -> None:
        plugins_root = PACKAGES_INSTALLED_ROOT
        self.plugin_manager.discover(plugins_root)
        enabled = self.plugin_manager.get_setting("plugins.enabled", [])
        if not isinstance(enabled, (list, tuple, set)):
            enabled = []
        enabled_ids = {str(item).strip() for item in enabled if str(item).strip()}
        for plugin_id in self.plugin_manager.list_loaded():
            if plugin_id not in enabled_ids:
                self.plugin_manager.unload(plugin_id)
        for plugin_id in sorted(enabled_ids):
            self.plugin_manager.load(plugin_id)
        self.model_plugins = self.plugin_manager.model_registry.list_items()

    def _configure_memory_from_registry(self) -> None:
        if self._external_memory:
            return
        strategy = (
            str(
                self.plugin_manager.get_setting("plugin.memory.strategy", "summarized")
            ).strip()
            or "summarized"
        )
        raw_window_size = self.plugin_manager.get_setting(
            "plugin.memory.window_size", self.config.max_history_messages
        )
        try:
            window_size = int(raw_window_size or self.config.max_history_messages)
        except (TypeError, ValueError):
            window_size = self.config.max_history_messages
        memory_cls = self.plugin_manager.memory_registry.get(
            strategy
        ) or self.plugin_manager.memory_registry.get("summarized")
        previous_memory = self.memory
        previous_context = (
            previous_memory.get_context()
            if hasattr(previous_memory, "get_context")
            else []
        )
        if memory_cls is not None:
            requested_window = max(1, window_size)
            if memory_cls is SummarizedMemory:
                requested_window = max(6, requested_window)
            if type(self.memory) is memory_cls and hasattr(self.memory, "window_size"):
                self.memory.window_size = requested_window
                return
        if memory_cls is None:
            self.memory = SummarizedMemory(window_size=max(6, window_size))
            self._copy_memory_context(previous_context, self.memory)
            return
        try:
            self.memory = memory_cls(window_size=max(1, window_size))
        except TypeError:
            self.memory = memory_cls()
        self._copy_memory_context(previous_context, self.memory)

    @staticmethod
    def _copy_memory_context(context: Any, target: Any) -> None:
        add_turn = getattr(target, "add_turn", None)
        if not callable(add_turn) or not isinstance(context, list):
            return
        for message in context:
            if isinstance(message, dict) and "content" in message:
                add_turn(str(message.get("role", "user")), str(message["content"]))

    def _configure_router_from_registry(self) -> None:
        if self._external_router:
            return
        router_cls = self.plugin_manager.router_registry.get("default") or ModelRouter
        routing_mode = (
            str(
                self.plugin_manager.get_setting(
                    "plugin.router.mode", self.config.routing_mode
                )
            )
            .strip()
            .lower()
        )
        if routing_mode != "automatic":
            routing_mode = "manual"
        active_model = (
            str(
                self.plugin_manager.get_setting(
                    "plugin.router.active_model", self.config.active_model
                )
            ).strip()
            or self.config.active_model
        )
        presets = self.plugin_manager.get_setting(
            "plugin.router.presets", self.config.model_presets
        )
        if not isinstance(presets, dict):
            presets = dict(self.config.model_presets)
        current_presets = getattr(self.model_router, "presets", None)
        current_presets = (
            {name: getattr(preset, "model_id", preset) for name, preset in current_presets.items()}
            if isinstance(current_presets, dict)
            else None
        )
        if (
            type(self.model_router) is router_cls
            and getattr(self.model_router, "routing_mode", None) == routing_mode
            and getattr(self.model_router, "active_model", None) == active_model
            and current_presets == presets
        ):
            return
        try:
            self.model_router = router_cls(
                presets=presets,
                routing_mode=routing_mode,
                active_model=active_model,
            )
        except TypeError:
            self.model_router = router_cls()
            if hasattr(self.model_router, "apply_settings"):
                self.model_router.apply_settings(
                    presets=presets,
                    routing_mode=routing_mode,
                    active_model=active_model,
                )
