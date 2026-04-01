"""ReAct agent core with tool routing, memory, and fallback models."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from system.kernel.http_client import HttpRequestError, fetch_url_bytes
from ..model_router import ModelRouter
from system.kernel.paths import PACKAGES_INSTALLED_ROOT
from system.packages.plugin_manager import PluginManager
from system.storage.project_state import ProjectState
from ..summarized_memory import SummarizedMemory
from ..tool_manager import ToolManager
from ..vision_context import VisionContext


DEFAULT_PROXY_URL = "http://localhost:8080"
DEFAULT_PROXY_MODEL = "gpt-5.3-codex"
DEFAULT_PROXY_API_KEY = str(
    os.getenv("JULIA_PROXY_API_KEY") or os.getenv("PROXY_API_KEY") or ""
).strip()
DEFAULT_NVIDIA_API_KEY = ""
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"

NVIDIA_MODELS = [
    "deepseek-ai/deepseek-v3.2",
]

CODEX_LB_MODELS = [
    "gpt-5.3-codex",
    "gpt-5.3-codex-spark",
]

ANTIGRAVITY_MODELS: List[str] = []

ALL_MODELS = CODEX_LB_MODELS + NVIDIA_MODELS

FALLBACK_CHAIN = ["gpt-5.3-codex", "gpt-5.3-codex-spark"]

VISION_ENABLED_MODELS: set[str] = set()


@dataclass
class ToolCall:
    name: str
    arguments: Dict[str, Any]


@dataclass
class Observation:
    tool_name: str
    result: Any
    success: bool
    error: str = ""


@dataclass
class AgentStep:
    thought: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    observations: List[Observation] = field(default_factory=list)


@dataclass
class AgentContext:
    """Runtime context for a single respond() call."""

    attached_visions_count: int = 0
    unresolved_vagueness_count: int = 0
    test_catalog: str = ""
    allow_custom_tests: bool = False
    attachment_paths: List[str] = field(default_factory=list)
    image_bytes: List[bytes] = field(default_factory=list)
    has_images: bool = False
    viewport_widget: Any = None
    viewport_bytes: bytes = b""

    @classmethod
    def from_legacy(cls, **kwargs: Any) -> "AgentContext":
        attachment_paths = kwargs.get("attachment_paths")
        if not isinstance(attachment_paths, list):
            attachment_paths = []

        raw_images = kwargs.get("image_bytes")
        image_bytes: List[bytes] = []
        if isinstance(raw_images, list):
            for blob in raw_images:
                if isinstance(blob, (bytes, bytearray)):
                    image_bytes.append(bytes(blob))

        has_images = bool(kwargs.get("has_images", False)) or bool(image_bytes)

        return cls(
            attached_visions_count=int(kwargs.get("attached_visions_count", 0) or 0),
            unresolved_vagueness_count=int(
                kwargs.get("unresolved_vagueness_count", 0) or 0
            ),
            test_catalog=str(kwargs.get("test_catalog", "") or ""),
            allow_custom_tests=bool(kwargs.get("allow_custom_tests", False)),
            attachment_paths=[str(item) for item in attachment_paths],
            image_bytes=image_bytes,
            has_images=has_images,
            viewport_widget=kwargs.get("viewport_widget"),
        )


@dataclass
class AgentConfig:
    """Configuration for ReactAgent behavior."""

    base_url: str = DEFAULT_PROXY_URL
    active_model: str = DEFAULT_PROXY_MODEL
    api_key: str = DEFAULT_PROXY_API_KEY
    nvidia_api_key: str = DEFAULT_NVIDIA_API_KEY
    timeout_seconds: int = 18
    max_history_messages: int = 30

    tool_mode: str = "function_calling"  # text_parse | function_calling | mcp
    max_iterations: int = 5
    auto_test: bool = False
    self_correct: bool = True
    include_viewport: bool = True
    summarize_memory: bool = True
    enabled_tools: List[str] = field(default_factory=lambda: ["all"])
    session_budget_usd: float = 10.0
    auto_approve_under_usd: float = 0.10
    ask_user_over_usd: float = 5.0
    sandbox_timeout_seconds: int = 30
    sandbox_memory_mb: int = 512
    sandbox_allow_network: bool = False

    model_presets: Dict[str, str] = field(
        default_factory=lambda: {
            "quick": "gpt-5.3-codex",
            "design": "gpt-5.3-codex",
            "tools": "gpt-5.3-codex",
            "reasoning": "gpt-5.3-codex",
            "codegen": "gpt-5.3-codex",
        }
    )
    routing_mode: str = "manual"  # manual | automatic

    @classmethod
    def from_legacy(cls, **kwargs: Any) -> "AgentConfig":
        config = cls()
        config.base_url = str(
            kwargs.get("base_url", config.base_url) or config.base_url
        )
        config.active_model = str(
            kwargs.get("model", kwargs.get("active_model", config.active_model))
            or config.active_model
        )
        config.api_key = str(kwargs.get("api_key", config.api_key) or config.api_key)
        config.nvidia_api_key = str(
            kwargs.get("nvidia_api_key", config.nvidia_api_key) or config.nvidia_api_key
        )
        config.timeout_seconds = max(5, int(kwargs.get("timeout_seconds", 18) or 18))
        config.max_history_messages = max(
            6, int(kwargs.get("max_history_messages", 30) or 30)
        )
        config.tool_mode = str(
            kwargs.get("tool_mode", kwargs.get("agent_tool_mode", config.tool_mode))
            or config.tool_mode
        )
        config.max_iterations = max(
            1,
            min(
                10,
                int(
                    kwargs.get(
                        "max_iterations",
                        kwargs.get("agent_max_iterations", config.max_iterations),
                    )
                    or config.max_iterations
                ),
            ),
        )
        config.auto_test = bool(
            kwargs.get("auto_test", kwargs.get("agent_auto_test", config.auto_test))
        )
        config.self_correct = bool(
            kwargs.get(
                "self_correct", kwargs.get("agent_self_correct", config.self_correct)
            )
        )
        config.include_viewport = bool(
            kwargs.get(
                "include_viewport",
                kwargs.get("agent_include_viewport", config.include_viewport),
            )
        )
        config.summarize_memory = bool(
            kwargs.get(
                "summarize_memory",
                kwargs.get("agent_summarize_memory", config.summarize_memory),
            )
        )

        def _float_value(primary: str, fallback: str, current: float) -> float:
            value = kwargs.get(primary, kwargs.get(fallback, current))
            try:
                return float(value)
            except Exception:
                return float(current)

        config.session_budget_usd = max(
            0.0,
            _float_value(
                "session_budget_usd", "agent_budget_limit", config.session_budget_usd
            ),
        )
        config.auto_approve_under_usd = max(
            0.0,
            _float_value(
                "auto_approve_under_usd",
                "agent_auto_approve_usd",
                config.auto_approve_under_usd,
            ),
        )
        config.ask_user_over_usd = max(
            0.0,
            _float_value(
                "ask_user_over_usd",
                "agent_ask_user_over_usd",
                config.ask_user_over_usd,
            ),
        )
        config.sandbox_timeout_seconds = max(
            1,
            int(
                kwargs.get(
                    "sandbox_timeout_seconds",
                    kwargs.get(
                        "agent_sandbox_timeout_seconds",
                        config.sandbox_timeout_seconds,
                    ),
                )
                or config.sandbox_timeout_seconds
            ),
        )
        config.sandbox_memory_mb = max(
            32,
            int(
                kwargs.get(
                    "sandbox_memory_mb",
                    kwargs.get("agent_sandbox_memory_mb", config.sandbox_memory_mb),
                )
                or config.sandbox_memory_mb
            ),
        )
        config.sandbox_allow_network = bool(
            kwargs.get(
                "sandbox_allow_network",
                kwargs.get(
                    "agent_sandbox_allow_network",
                    config.sandbox_allow_network,
                ),
            )
        )

        raw_enabled = kwargs.get("enabled_tools", kwargs.get("agent_enabled_tools"))
        if isinstance(raw_enabled, list) and raw_enabled:
            config.enabled_tools = [str(item) for item in raw_enabled]

        raw_presets = kwargs.get("model_presets", kwargs.get("agent_model_presets"))
        if isinstance(raw_presets, dict):
            merged = dict(config.model_presets)
            for key, value in raw_presets.items():
                token = str(key).strip().lower()
                if token in merged and str(value).strip():
                    merged[token] = str(value).strip()
            config.model_presets = merged

        config.routing_mode = (
            str(
                kwargs.get("routing_mode", kwargs.get("agent_routing_mode", "manual"))
                or "manual"
            )
            .strip()
            .lower()
        )
        if config.routing_mode != "automatic":
            config.routing_mode = "manual"

        active = str(
            kwargs.get(
                "agent_active_model",
                kwargs.get("active_model", kwargs.get("model", config.active_model)),
            )
            or config.active_model
        ).strip()
        if active:
            config.active_model = active

        if config.tool_mode not in {"text_parse", "function_calling", "mcp"}:
            config.tool_mode = "function_calling"

        return config


@dataclass
class LLMResponse:
    text: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)
    model: str = ""


@dataclass
class AgentOutput:
    response: str
    clarifying_questions: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    test_proposals: List[Dict[str, Any]] = field(default_factory=list)
    custom_tests: List[Dict[str, Any]] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    model_used: str = ""


class ReactAgent:
    """ReAct loop agent with configurable tool belt and model routing."""

    VAGUE_WORDS = {
        "something",
        "anything",
        "good",
        "nice",
        "better",
        "best",
        "maybe",
        "somehow",
        "kind of",
        "sort of",
        "around",
        "etc",
        "whatever",
        "cool",
    }

    TAG_KEYWORDS = {
        "image": "image",
        "photo": "image",
        "visual": "image",
        "3d": "3d",
        "model": "3d",
        "mesh": "3d",
        "cad": "3d",
        "draw": "sketch",
        "sketch": "sketch",
        "style": "style",
        "material": "material",
        "color": "style",
        "reference": "context",
        "file": "context",
        "test": "test",
        "stress": "test",
        "load": "test",
        "stability": "test",
        "impact": "test",
        "physics": "test",
    }

    def __init__(
        self,
        config: Optional[AgentConfig] = None,
        *,
        tool_manager: Optional[ToolManager] = None,
        project_state: Optional[ProjectState] = None,
        memory: Optional[SummarizedMemory] = None,
        model_router: Optional[ModelRouter] = None,
        vision_context: Optional[VisionContext] = None,
    ):
        self.config = config or AgentConfig()
        self.tool_manager = tool_manager or ToolManager(register_builtin=False)
        self.project_state = project_state or ProjectState()
        self.vision_context = vision_context or VisionContext()
        self.plugin_manager = PluginManager(tool_manager=self.tool_manager)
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
        if hasattr(self.memory, "window_size"):
            if self.config.summarize_memory:
                self.memory.window_size = max(6, self.config.max_history_messages)
            else:
                self.memory.window_size = 1000

    def reset(self) -> None:
        self.steps = []
        self.last_error = ""
        self.memory.clear()
        self._last_deterministic_payload = None

    def _load_plugins(self) -> None:
        plugins_root = PACKAGES_INSTALLED_ROOT
        self.plugin_manager.discover(plugins_root)
        self.plugin_manager.load_enabled_plugins()
        self.model_plugins = self.plugin_manager.model_registry.list_items()

    def _refresh_loaded_plugins(self) -> None:
        plugins_root = PACKAGES_INSTALLED_ROOT
        self.plugin_manager.discover(plugins_root)
        enabled = self.plugin_manager.get_setting("plugins.enabled", [])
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
        window_size = int(
            self.plugin_manager.get_setting(
                "plugin.memory.window_size", self.config.max_history_messages
            )
            or self.config.max_history_messages
        )
        memory_cls = self.plugin_manager.memory_registry.get(
            strategy
        ) or self.plugin_manager.memory_registry.get("summarized")
        if memory_cls is None:
            self.memory = SummarizedMemory(window_size=max(6, window_size))
            return
        try:
            self.memory = memory_cls(window_size=max(1, window_size))
        except TypeError:
            self.memory = memory_cls()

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

    def run_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Execute a tool directly from UI interactions."""
        result = self.tool_manager.execute(name, arguments)
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        return result

    def get_budget_snapshot(self) -> Dict[str, Any]:
        return self.tool_manager.get_budget_snapshot()

    # ------------------------------------------------------------------
    # Main ReAct loop
    # ------------------------------------------------------------------
    def respond(self, query: str, context: AgentContext) -> AgentOutput:
        cleaned = " ".join(str(query).split())
        if not cleaned:
            return AgentOutput(
                response="Please share what you want to work on.",
                tags=["general"],
            )

        self._last_deterministic_payload = None
        self.steps = []
        self.last_error = ""
        self.project_state.update_context_counts(
            context.attached_visions_count,
            context.unresolved_vagueness_count,
        )
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        self.tool_manager.set_enabled_tools(self.config.enabled_tools)

        if self.config.include_viewport and context.viewport_widget is not None:
            context.viewport_bytes = self.vision_context.capture_viewport(
                context.viewport_widget
            )
            if context.viewport_bytes:
                context.has_images = True

        self.memory.add_turn("user", cleaned)

        final_text = ""
        model_used = self.model_router.route("quick")

        for _iteration in range(self.config.max_iterations):
            messages = self._build_prompt(cleaned, context)
            has_tools = bool(self.tool_manager.get_enabled_tools())
            task_type = self.model_router.classify_task(
                cleaned,
                has_tools=has_tools,
                has_images=context.has_images,
            )
            model_used = self.model_router.route(task_type)

            tool_schemas = []
            if self.config.tool_mode == "function_calling":
                tool_schemas = self.tool_manager.get_tool_schemas()

            response = self._call_llm_with_fallback(
                messages=messages,
                model=model_used,
                tools=tool_schemas,
                context=context,
            )
            model_used = response.model or model_used

            tool_calls = self._extract_tool_calls(response)
            if not tool_calls:
                thought = response.text.strip()
                self.steps.append(AgentStep(thought=thought))
                final_text = thought
                break

            observations = self._execute_tools(tool_calls)
            step = AgentStep(
                thought=response.text.strip(),
                tool_calls=tool_calls,
                observations=observations,
            )
            self.steps.append(step)
            self._update_project_state(observations)

            if not self.config.self_correct:
                final_text = response.text.strip()
                break

        if not final_text:
            final_text = self._final_response_from_steps()

        self.memory.add_turn("assistant", final_text)
        return self._build_output(cleaned, final_text, model_used)

    # ------------------------------------------------------------------
    # Prompt + model calls
    # ------------------------------------------------------------------
    def _build_prompt(self, query: str, context: AgentContext) -> List[Dict[str, Any]]:
        system_blocks = [
            self._system_prompt(context),
            f"PROJECT_STATE_JSON:{self.project_state.to_prompt_json()}",
        ]
        if context.test_catalog.strip():
            system_blocks.append("TEST_CATALOG:\n" + context.test_catalog.strip())

        if self.steps:
            system_blocks.append(
                "PRIOR_STEPS_JSON:"
                + json.dumps(self._steps_to_dict(), ensure_ascii=True)
            )

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": "\n\n".join(system_blocks)}
        ]
        messages.extend(self.memory.get_context())

        if not any(
            message.get("role") == "user"
            and str(message.get("content", "")).strip().lower() == query.lower()
            for message in messages
        ):
            messages.append({"role": "user", "content": query})

        return messages

    def _system_prompt(self, context: AgentContext) -> str:
        tool_mode = self.config.tool_mode
        tool_instructions = ""
        if tool_mode == "function_calling":
            tool_instructions = (
                "Use native tool calls when actions are required. "
                "Only call enabled tools and keep arguments minimal."
            )
        else:
            tool_instructions = (
                "If you need tools, output a TOOL_CALLS section in strict JSON list format. "
                "Example: TOOL_CALLS:\n"
                '[{"name":"set_parameter","arguments":{"name":"seat_width","value":50}}]'
            )

        return (
            "You are JuLia, a concise design and simulation assistant. "
            "Follow ReAct behavior: reason briefly, call tools if needed, then use observations. "
            "When clarification is required, add a CLARIFY: section with bullet questions. "
            "When proposing catalog tests, add PROPOSE_TEST: with strict JSON. "
            "When proposing custom tests, add CUSTOM_TEST: with strict JSON. "
            f"Current turn has {context.attached_visions_count} attached context item(s). "
            f"There are {context.unresolved_vagueness_count} unresolved clarification item(s). "
            + tool_instructions
        )

    def _call_llm_with_fallback(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        chain = [model] + [
            candidate for candidate in FALLBACK_CHAIN if candidate != model
        ]
        last_error: Optional[Exception] = None

        for candidate in chain:
            try:
                response = self._call_llm_single(
                    messages=messages,
                    model=candidate,
                    tools=tools,
                    context=context,
                )
                response.model = candidate
                self.last_error = ""
                return response
            except Exception as exc:
                last_error = exc
                self.last_error = str(exc)

        text, clarifiers, test_proposals, custom_tests = self._deterministic_response(
            query=self._latest_user_text(messages),
            attached_visions_count=context.attached_visions_count,
            unresolved_vagueness_count=context.unresolved_vagueness_count,
            test_catalog=context.test_catalog,
        )
        self._last_deterministic_payload = (
            text,
            clarifiers,
            test_proposals,
            custom_tests,
        )
        if last_error is not None:
            text = text + f"\n\n(LLM fallback reason: {last_error})"
        return LLMResponse(text=text, tool_calls=[], raw={}, model="deterministic")

    def _call_llm_single(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        codex_lb_base_url = (
            str(
                self.plugin_manager.get_setting(
                    "plugin.providers.codex_lb.base_url",
                    "http://127.0.0.1:2455/v1",
                )
            ).strip()
            or "http://127.0.0.1:2455/v1"
        )
        codex_lb_api_key = str(
            os.getenv("CODEX_LB_API_KEY")
            or os.getenv("JULIA_CODEX_LB_API_KEY")
            or self.plugin_manager.get_setting("plugin.providers.codex_lb.api_key", "")
        ).strip()
        codex_lb_reasoning_effort = (
            str(
                os.getenv("CODEX_LB_REASONING_EFFORT")
                or os.getenv("JULIA_CODEX_LB_REASONING_EFFORT")
                or self.plugin_manager.get_setting(
                    "plugin.providers.codex_lb.reasoning_effort",
                    "xhigh",
                )
            )
            .strip()
            .lower()
        )
        if codex_lb_reasoning_effort not in {"low", "medium", "high", "xhigh"}:
            codex_lb_reasoning_effort = "xhigh"

        active_providers = self.plugin_manager.get_setting(
            "plugin.providers.active", ["codex_lb"]
        )
        provider_is_active = True
        if isinstance(active_providers, list):
            provider_is_active = any(
                str(item).strip() == "codex_lb" for item in active_providers
            )

        if provider_is_active and codex_lb_base_url:
            return self._call_openai_compatible(
                base_url=codex_lb_base_url,
                api_key=codex_lb_api_key or "codex-lb-public",
                provider_name="codex-lb",
                missing_api_key_message="codex-lb API key is required. Set CODEX_LB_API_KEY or update Settings > APIs > codex-lb API key.",
                no_choices_message="codex-lb returned no choices",
                empty_response_message="codex-lb returned an empty response",
                messages=messages,
                model=model,
                tools=tools,
                reasoning_effort=codex_lb_reasoning_effort,
            )

        if model in NVIDIA_MODELS or model.startswith("deepseek-ai/"):
            return self._call_via_nvidia(messages=messages, model=model, tools=tools)
        return self._call_via_proxy(
            messages=messages,
            model=model,
            tools=tools,
            context=context,
        )

    def _call_via_proxy(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        system_parts: List[str] = []
        non_system_messages: List[Dict[str, Any]] = []

        for message in messages:
            role = str(message.get("role", "user"))
            content = message.get("content", "")
            if role == "system":
                if isinstance(content, str):
                    system_parts.append(content)
                elif isinstance(content, list):
                    text_fragments: List[str] = []
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            text_fragments.append(str(block.get("text", "")))
                    if text_fragments:
                        system_parts.append("\n".join(text_fragments))
                continue

            non_system_messages.append(self._to_messages_api_item(role, content))

        multimodal_messages = self._build_multimodal_messages_for_model(model, context)
        non_system_messages.extend(multimodal_messages)

        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": 1800,
            "system": "\n\n".join([item for item in system_parts if item]),
            "messages": non_system_messages,
        }

        if tools and self.config.tool_mode == "function_calling":
            payload["tools"] = tools

        response_json = self._post_messages(payload)
        text, tool_calls = self._extract_response_payload(response_json)
        if not text and not tool_calls:
            raise RuntimeError("Proxy returned an empty response")
        return LLMResponse(text=text, tool_calls=tool_calls, raw=response_json)

    def _call_openai_compatible(
        self,
        *,
        base_url: str,
        api_key: str,
        provider_name: str,
        missing_api_key_message: str,
        no_choices_message: str,
        empty_response_message: str,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        reasoning_effort: str = "",
    ) -> LLMResponse:
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                f"openai package is required for {provider_name} models. Install with: pip install openai"
            ) from exc

        if not api_key:
            raise RuntimeError(missing_api_key_message)

        client = OpenAI(base_url=base_url, api_key=api_key)
        openai_messages = [self._to_openai_message(message) for message in messages]
        openai_tools = self._to_openai_tools(tools)

        request_payload: Dict[str, Any] = {
            "model": model,
            "messages": openai_messages,
            "temperature": 0.7,
            "top_p": 0.95,
            "max_tokens": 4096,
        }
        if openai_tools:
            request_payload["tools"] = openai_tools
            request_payload["tool_choice"] = "auto"

        completion = None
        if reasoning_effort:
            payload_with_reasoning = dict(request_payload)
            payload_with_reasoning["reasoning_effort"] = reasoning_effort
            try:
                completion = client.chat.completions.create(**payload_with_reasoning)
            except TypeError:
                completion = None
            except Exception as exc:
                message = str(exc).lower()
                if "reasoning" in message and any(
                    token in message
                    for token in {"unknown", "unsupported", "invalid", "unrecognized"}
                ):
                    completion = None
                else:
                    raise

        if completion is None:
            completion = client.chat.completions.create(**request_payload)
        if not getattr(completion, "choices", None):
            raise RuntimeError(no_choices_message)

        message = completion.choices[0].message
        text = ""
        if isinstance(message.content, str):
            text = message.content.strip()
        elif isinstance(message.content, list):
            parts: List[str] = []
            for part in message.content:
                if isinstance(part, dict) and part.get("type") == "text":
                    parts.append(str(part.get("text", "")).strip())
            text = "\n".join([item for item in parts if item]).strip()

        tool_calls: List[ToolCall] = []
        raw_tool_calls = getattr(message, "tool_calls", None)
        if raw_tool_calls:
            for item in raw_tool_calls:
                function = getattr(item, "function", None)
                name = str(getattr(function, "name", "") or "").strip()
                args_raw = getattr(function, "arguments", {})
                args = self._coerce_json_object(args_raw)
                if name:
                    tool_calls.append(ToolCall(name=name, arguments=args))

        if not text and not tool_calls:
            raise RuntimeError(empty_response_message)

        return LLMResponse(text=text, tool_calls=tool_calls, raw={})

    def _call_via_nvidia(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
    ) -> LLMResponse:
        return self._call_openai_compatible(
            base_url=NVIDIA_BASE_URL,
            api_key=self.config.nvidia_api_key,
            provider_name="NVIDIA",
            missing_api_key_message="NVIDIA API key is required. Set it in Settings > NVIDIA API key.",
            no_choices_message="NVIDIA NIM returned no choices",
            empty_response_message="NVIDIA NIM returned an empty response",
            messages=messages,
            model=model,
            tools=tools,
        )

    def _build_multimodal_messages_for_model(
        self, model: str, context: AgentContext
    ) -> List[Dict[str, Any]]:
        images = [blob for blob in context.image_bytes if blob]
        viewport = context.viewport_bytes if context.viewport_bytes else None
        if not images and not viewport:
            return []

        if model in VISION_ENABLED_MODELS:
            return self.vision_context.build_multimodal_messages(
                text="Attached visual context for this turn.",
                images=images,
                viewport=viewport,
            )

        description = self.vision_context.describe_images_for_text_only(
            images, viewport
        )
        if not description:
            return []
        return [{"role": "user", "content": description}]

    def _post_messages(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        api_key = str(self.config.api_key or "").strip()
        if not api_key:
            raise RuntimeError(
                "Proxy API key is required. Set JULIA_PROXY_API_KEY/PROXY_API_KEY or update settings."
            )
        body = json.dumps(payload).encode("utf-8")

        try:
            response = fetch_url_bytes(
                f"{self.config.base_url.rstrip('/')}/v1/messages",
                method="POST",
                data=body,
                headers={
                    "content-type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                timeout=self.config.timeout_seconds,
            )
            raw = response.body.decode("utf-8", errors="replace")
        except HttpRequestError as exc:
            detail = exc.body.decode("utf-8", errors="replace")
            message = detail.strip().splitlines()[0] if detail.strip() else str(exc)
            raise RuntimeError(f"Proxy HTTP error {exc.status}: {message}") from exc
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Proxy unavailable: {exc}") from exc

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Proxy returned non-JSON response") from exc

        if not isinstance(parsed, dict):
            raise RuntimeError("Unexpected proxy response shape")
        return parsed

    def _extract_response_payload(
        self, payload: Dict[str, Any]
    ) -> Tuple[str, List[ToolCall]]:
        text_parts: List[str] = []
        tool_calls: List[ToolCall] = []

        content = payload.get("content")
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    text = str(block.get("text", "")).strip()
                    if text:
                        text_parts.append(text)
                elif block_type in {"tool_use", "tool_call", "function_call"}:
                    name = str(
                        block.get("name") or block.get("tool_name") or ""
                    ).strip()
                    args = self._coerce_json_object(
                        block.get("input", block.get("arguments", {}))
                    )
                    if name:
                        tool_calls.append(ToolCall(name=name, arguments=args))

        output_text = payload.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            text_parts.append(output_text.strip())

        text_value = payload.get("text")
        if isinstance(text_value, str) and text_value.strip():
            text_parts.append(text_value.strip())

        payload_tool_calls = payload.get("tool_calls")
        if isinstance(payload_tool_calls, list):
            for item in payload_tool_calls:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()
                args = self._coerce_json_object(item.get("arguments", {}))
                if name:
                    tool_calls.append(ToolCall(name=name, arguments=args))

        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                message = first.get("message")
                if isinstance(message, dict):
                    message_text = message.get("content")
                    if isinstance(message_text, str) and message_text.strip():
                        text_parts.append(message_text.strip())

                    message_tool_calls = message.get("tool_calls")
                    if isinstance(message_tool_calls, list):
                        for item in message_tool_calls:
                            if not isinstance(item, dict):
                                continue
                            function = item.get("function")
                            if isinstance(function, dict):
                                name = str(function.get("name", "")).strip()
                                args = self._coerce_json_object(
                                    function.get("arguments", {})
                                )
                            else:
                                name = str(item.get("name", "")).strip()
                                args = self._coerce_json_object(
                                    item.get("arguments", {})
                                )
                            if name:
                                tool_calls.append(ToolCall(name=name, arguments=args))

        text = "\n".join(
            [
                fragment
                for fragment in text_parts
                if isinstance(fragment, str) and fragment
            ]
        ).strip()
        return text, tool_calls

    # ------------------------------------------------------------------
    # Tool extraction and execution
    # ------------------------------------------------------------------
    def _extract_tool_calls(self, response: LLMResponse) -> List[ToolCall]:
        if response.tool_calls:
            return response.tool_calls

        if self.config.tool_mode in {"text_parse", "mcp", "function_calling"}:
            return self._parse_text_tool_calls(response.text)

        return []

    def _parse_text_tool_calls(self, text: str) -> List[ToolCall]:
        if not text.strip():
            return []

        payloads: List[Any] = []

        marker_match = re.search(
            r"TOOL_CALLS\s*:\s*(\[[\s\S]*\]|\{[\s\S]*\})",
            text,
            re.IGNORECASE,
        )
        if marker_match:
            parsed = self._try_json_load(marker_match.group(1).strip())
            if parsed is not None:
                payloads.append(parsed)

        for fence in re.findall(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE):
            if "name" not in fence or "arguments" not in fence:
                continue
            parsed = self._try_json_load(fence.strip())
            if parsed is not None:
                payloads.append(parsed)

        calls: List[ToolCall] = []
        for payload in payloads:
            if isinstance(payload, dict):
                payload = [payload]
            if not isinstance(payload, list):
                continue
            for item in payload:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name", "")).strip()
                arguments = self._coerce_json_object(item.get("arguments", {}))
                if name:
                    calls.append(ToolCall(name=name, arguments=arguments))

        return calls

    def _execute_tools(self, tool_calls: List[ToolCall]) -> List[Observation]:
        observations: List[Observation] = []
        for tool_call in tool_calls:
            try:
                result = self.tool_manager.execute(tool_call.name, tool_call.arguments)
                if tool_call.name == "set_parameter":
                    auto_test_results = self._on_parameter_changed(
                        str(tool_call.arguments.get("name", "")),
                        tool_call.arguments.get("value", 0),
                    )
                    if auto_test_results and isinstance(result, dict):
                        result["auto_test_results"] = auto_test_results
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=result,
                        success=True,
                        error="",
                    )
                )
            except Exception as exc:
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=None,
                        success=False,
                        error=str(exc),
                    )
                )
        return observations

    def _update_project_state(self, observations: List[Observation]) -> None:
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)

        for observation in observations:
            if not observation.success:
                self.project_state.record_decision(
                    f"Tool error ({observation.tool_name}): {observation.error}"
                )
                continue

            if observation.tool_name in {"run_test", "run_custom_test"} and isinstance(
                observation.result, dict
            ):
                self.project_state.record_test(observation.result)
            elif observation.tool_name == "set_parameter" and isinstance(
                observation.result, dict
            ):
                parameter = str(observation.result.get("parameter", ""))
                value = observation.result.get("value")
                self.project_state.record_decision(
                    f"Set parameter {parameter} to {value}"
                )

    def _on_parameter_changed(self, name: str, value: Any) -> List[Dict[str, Any]]:
        if not self.config.auto_test:
            return []

        critical_tests = self.project_state.get_critical_tests(limit=3)
        executed: List[Dict[str, Any]] = []
        for test_id in critical_tests:
            try:
                result = self.tool_manager.execute("run_test", {"test_id": test_id})
                if isinstance(result, dict):
                    self.project_state.record_test(result)
                    executed.append(result)
            except Exception as exc:
                executed.append(
                    {
                        "status": "error",
                        "test_id": test_id,
                        "message": f"Auto-test failed after {name} update to {value}: {exc}",
                    }
                )
        return executed

    # ------------------------------------------------------------------
    # Output shaping
    # ------------------------------------------------------------------
    def _build_output(
        self, query: str, final_text: str, model_used: str
    ) -> AgentOutput:
        tags = self._extract_tags(query)

        if self._last_deterministic_payload is not None:
            response_text, clarifiers, test_proposals, custom_tests = (
                self._last_deterministic_payload
            )
        else:
            (
                response_text,
                clarifiers,
                test_proposals,
                custom_tests,
            ) = self._parse_structured_blocks(final_text)

        if not response_text.strip():
            response_text = final_text.strip() or "Done."

        return AgentOutput(
            response=response_text,
            clarifying_questions=clarifiers,
            tags=tags,
            test_proposals=test_proposals,
            custom_tests=custom_tests,
            steps=self._steps_to_dict(),
            model_used=model_used,
        )

    def _steps_to_dict(self) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        for step in self.steps:
            payload.append(
                {
                    "thought": step.thought,
                    "tool_calls": [
                        {"name": call.name, "arguments": dict(call.arguments)}
                        for call in step.tool_calls
                    ],
                    "observations": [
                        {
                            "tool_name": observation.tool_name,
                            "result": observation.result,
                            "success": observation.success,
                            "error": observation.error,
                        }
                        for observation in step.observations
                    ],
                }
            )
        return payload

    def _final_response_from_steps(self) -> str:
        if not self.steps:
            return "I processed your request."
        for step in reversed(self.steps):
            if step.thought.strip():
                return step.thought.strip()
            if step.observations:
                summaries = []
                for observation in step.observations:
                    if observation.success:
                        summaries.append(f"{observation.tool_name}: ok")
                    else:
                        summaries.append(
                            f"{observation.tool_name}: {observation.error}"
                        )
                if summaries:
                    return "; ".join(summaries)
        return "Done."

    # ------------------------------------------------------------------
    # Shared parsing logic (compatible with previous agent format)
    # ------------------------------------------------------------------
    def _parse_structured_blocks(
        self, text: str
    ) -> Tuple[str, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
        marker_pattern = re.compile(
            r"^\s*(CLARIFY|PROPOSE_TEST|CUSTOM_TEST)\s*:\s*$",
            re.IGNORECASE,
        )

        response_lines: List[str] = []
        blocks: Dict[str, List[str]] = {
            "CLARIFY": [],
            "PROPOSE_TEST": [],
            "CUSTOM_TEST": [],
        }
        active: Optional[str] = None

        for raw_line in text.splitlines():
            match = marker_pattern.match(raw_line)
            if match:
                active = match.group(1).upper()
                continue
            if active is None:
                response_lines.append(raw_line)
                continue
            blocks[active].append(raw_line)

        response_text = "\n".join(response_lines).strip()
        clarifiers = self._extract_clarifiers("\n".join(blocks["CLARIFY"]))
        test_proposals = self._parse_structured_payload(blocks["PROPOSE_TEST"])
        custom_tests = self._parse_structured_payload(blocks["CUSTOM_TEST"])

        if not response_text:
            if clarifiers:
                response_text = "I need a few clarifications before proceeding."
            elif test_proposals or custom_tests:
                response_text = "I prepared test options for you."

        return response_text, clarifiers, test_proposals, custom_tests

    def _extract_clarifiers(self, text: str) -> List[str]:
        clarifiers: List[str] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            line = re.sub(r"^[-*]\s*", "", line)
            line = re.sub(r"^\d+[.)]\s*", "", line)
            if line:
                clarifiers.append(line)
        return clarifiers

    def _parse_structured_payload(self, lines: List[str]) -> List[Dict[str, Any]]:
        payload_text = "\n".join(lines).strip()
        if not payload_text:
            return []

        parsed_items: List[Dict[str, Any]] = []
        if payload_text.startswith("{") or payload_text.startswith("["):
            parsed = self._try_json_load(payload_text)
            if isinstance(parsed, dict):
                parsed_items.append(parsed)
            elif isinstance(parsed, list):
                parsed_items.extend([item for item in parsed if isinstance(item, dict)])

        if parsed_items:
            return parsed_items

        fallback = self._parse_legacy_payload(payload_text)
        return [fallback] if fallback else []

    def _parse_legacy_payload(self, payload_text: str) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        parameter_lines: List[str] = []
        lines = payload_text.splitlines()
        index = 0
        while index < len(lines):
            raw_line = lines[index]
            stripped = raw_line.strip()
            if not stripped:
                index += 1
                continue

            if stripped.lower() == "parameters:":
                index += 1
                while index < len(lines):
                    child = lines[index]
                    child_text = child.strip()
                    if not child_text:
                        index += 1
                        continue
                    if child.startswith("  ") or child.startswith("\t"):
                        parameter_lines.append(child_text)
                        index += 1
                        continue
                    break
                continue

            if stripped.lower() == "code:":
                code_lines: List[str] = []
                index += 1
                while index < len(lines):
                    child = lines[index]
                    child_text = child.strip()
                    if not child_text:
                        code_lines.append("")
                        index += 1
                        continue
                    if child.startswith("  "):
                        code_lines.append(child[2:])
                        index += 1
                        continue
                    if child.startswith("\t"):
                        code_lines.append(child.lstrip("\t"))
                        index += 1
                        continue
                    break
                data["code"] = "\n".join(code_lines).rstrip("\n")
                continue

            if ":" in stripped:
                key, value = stripped.split(":", 1)
                data[key.strip().lower().replace(" ", "_")] = value.strip()
            index += 1

        if parameter_lines:
            parameters: Dict[str, Any] = {}
            for line in parameter_lines:
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip()
                parsed_value: Any = value.strip()
                if re.fullmatch(r"-?\d+", str(parsed_value)):
                    parsed_value = int(str(parsed_value))
                elif re.fullmatch(r"-?\d+(\.\d+)?", str(parsed_value)):
                    parsed_value = float(str(parsed_value))
                elif str(parsed_value).lower() in {"true", "false"}:
                    parsed_value = str(parsed_value).lower() == "true"
                parameters[key] = parsed_value
            data["parameters"] = parameters

        return data

    # ------------------------------------------------------------------
    # Deterministic fallback + heuristics
    # ------------------------------------------------------------------
    def _deterministic_response(
        self,
        query: str,
        attached_visions_count: int,
        unresolved_vagueness_count: int,
        test_catalog: str,
    ) -> Tuple[str, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
        clarifiers = self._build_clarifiers(query)
        response_lines = [
            "Model providers are unavailable, so I switched to local fallback mode.",
            "I kept your context and can continue once providers recover.",
        ]
        test_proposals: List[Dict[str, Any]] = []
        custom_tests: List[Dict[str, Any]] = []

        if attached_visions_count > 0:
            response_lines.append(
                f"Using {attached_visions_count} attached context item(s) for this turn."
            )

        if unresolved_vagueness_count > 0:
            response_lines.append(
                f"There are {unresolved_vagueness_count} unresolved clarification item(s)."
            )

        if clarifiers:
            response_lines.append("I need these clarifications:")
            response_lines.extend([f"- {question}" for question in clarifiers])

        if test_catalog.strip() and self._looks_like_test_query(query):
            fallback_proposal = self._fallback_test_proposal(query)
            if fallback_proposal:
                test_proposals.append(fallback_proposal)
                response_lines.append(
                    "I prepared a fallback test option. Review parameters and run when ready."
                )

        return "\n".join(response_lines), clarifiers, test_proposals, custom_tests

    def _extract_tags(self, query: str) -> List[str]:
        lower = query.lower()
        tags: List[str] = []
        for keyword, tag in self.TAG_KEYWORDS.items():
            if keyword in lower and tag not in tags:
                tags.append(tag)
        if not tags:
            tags.append("general")
        return tags

    def _looks_vague(self, query: str) -> bool:
        lower = query.lower()
        if len(lower) < 30:
            return True

        word_hits = sum(1 for token in self.VAGUE_WORDS if token in lower)
        open_ended = bool(re.search(r"\b(help|make|build|create)\b", lower))
        has_numbers = bool(re.search(r"\d", lower))

        if word_hits >= 1:
            return True
        if open_ended and not has_numbers:
            return True
        return False

    def _build_clarifiers(self, query: str) -> List[str]:
        if not self._looks_vague(query):
            return []

        lower = query.lower()
        questions = [
            "What specific outcome should this produce for you?",
            "Which constraints matter most right now: style, dimensions, or speed?",
        ]

        if any(token in lower for token in ("3d", "model", "mesh", "cad")):
            questions.append(
                "Do you want a quick concept model or a more detailed geometry draft?"
            )
        elif any(token in lower for token in ("image", "look", "visual", "reference")):
            questions.append(
                "Should the visual direction be realistic, stylized, or diagram-like?"
            )
        else:
            questions.append(
                "Should I prepare image context, 3D context, or both for the next step?"
            )

        return questions

    def _looks_like_test_query(self, query: str) -> bool:
        lower = query.lower()
        return any(
            token in lower
            for token in (
                "test",
                "stress",
                "load",
                "stability",
                "impact",
                "drop",
                "validate",
                "simulation",
            )
        )

    def _fallback_test_proposal(self, query: str) -> Dict[str, Any]:
        lower = query.lower()
        if any(token in lower for token in ("drop", "impact")):
            return {
                "id": "drop_impact",
                "name": "Drop Impact Test",
                "reason": "Query mentions impact/drop behavior.",
                "parameters": {"drop_height_m": 0.3, "mass_kg": 20, "surface": "wood"},
                "compute": "cpu/small",
                "model": "chair",
            }
        if any(token in lower for token in ("stability", "tilt", "tip")):
            return {
                "id": "stability_tilt",
                "name": "Stability Tilt Test",
                "reason": "Query asks about stability behavior.",
                "parameters": {"tilt_angle_deg": 15, "direction": "forward"},
                "compute": "cpu/micro",
                "model": "chair",
            }
        if any(token in lower for token in ("fit", "clearance", "dimension")):
            return {
                "id": "bounding_fit",
                "name": "Bounding Fit Test",
                "reason": "Query asks about dimension and fit constraints.",
                "parameters": {
                    "max_width_cm": 120,
                    "max_depth_cm": 80,
                    "max_height_cm": 100,
                },
                "compute": "cpu/micro",
                "model": "chair",
            }
        if "stress" in lower:
            return {
                "id": "stress_analysis",
                "name": "Mesh Stress Scan",
                "reason": "Query asks for stress analysis.",
                "parameters": {"load_kg": 120, "safety_target": 2.0},
                "compute": "gpu/xsmall",
                "model": "chair",
            }
        return {
            "id": "load_static",
            "name": "Static Load Test",
            "reason": "Default fallback test for structural validation.",
            "parameters": {"load_kg": 100, "load_point": "center_top"},
            "compute": "cpu/small",
            "model": "chair",
        }

    # ------------------------------------------------------------------
    # Utility helpers
    # ------------------------------------------------------------------
    def _latest_user_text(self, messages: List[Dict[str, Any]]) -> str:
        for message in reversed(messages):
            if message.get("role") != "user":
                continue
            content = message.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text = str(block.get("text", "")).strip()
                        if text:
                            return text
        return ""

    def _to_messages_api_item(self, role: str, content: Any) -> Dict[str, Any]:
        if isinstance(content, list):
            blocks: List[Dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    blocks.append({"type": "text", "text": str(block.get("text", ""))})
                elif block_type == "image":
                    source = block.get("source")
                    if isinstance(source, dict):
                        blocks.append({"type": "image", "source": source})
            if not blocks:
                blocks = [{"type": "text", "text": str(content)}]
            return {"role": role, "content": blocks}
        return {"role": role, "content": [{"type": "text", "text": str(content)}]}

    def _to_openai_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        role = str(message.get("role", "user"))
        content = message.get("content", "")
        if isinstance(content, str):
            return {"role": role, "content": content}

        if isinstance(content, list):
            chunks: List[Dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                block_type = str(block.get("type", "")).strip().lower()
                if block_type == "text":
                    chunks.append({"type": "text", "text": str(block.get("text", ""))})
                elif block_type == "image":
                    source = block.get("source")
                    if not isinstance(source, dict):
                        continue
                    data = str(source.get("data", "")).strip()
                    media_type = str(source.get("media_type", "image/png"))
                    if data:
                        chunks.append(
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:{media_type};base64,{data}",
                                },
                            }
                        )
            if chunks:
                return {"role": role, "content": chunks}

        return {"role": role, "content": str(content)}

    def _to_openai_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        payload: List[Dict[str, Any]] = []
        for tool in tools:
            name = str(tool.get("name", "")).strip()
            if not name:
                continue
            payload.append(
                {
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": str(tool.get("description", "")),
                        "parameters": tool.get("input_schema", {}),
                    },
                }
            )
        return payload

    def _coerce_json_object(self, value: Any) -> Dict[str, Any]:
        if isinstance(value, dict):
            return dict(value)
        if isinstance(value, str):
            parsed = self._try_json_load(value)
            if isinstance(parsed, dict):
                return parsed
        return {}

    def _try_json_load(self, text: str) -> Any:
        try:
            return json.loads(text)
        except Exception:
            return None
