"""ReAct agent core with tool routing, memory, and fallback models."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from ...adapter_contract import AdapterHealth
from ...contracts import AgentAdapterManifest
from system import (
    RUNTIME_CONTRACT_VOCABULARY_V1,
    RUNTIME_SCHEMA_NAMES_V1,
)
from system.kernel.http_client import HttpRequestError, fetch_url_bytes
from system.kernel.model_router import ModelRouter
from system.kernel.paths import PACKAGES_INSTALLED_ROOT, USER_STATE_ROOT
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope
from system.packages.plugin_manager import PluginManager
from system.storage.project_state import ProjectState
from system.kernel.summarized_memory import SummarizedMemory
from tools.runtime.tool_manager import ToolManager
from system.kernel.vision_context import VisionContext
from system import (
    RUNTIME_CONTRACT_VOCABULARY_V1,
    RUNTIME_SCHEMA_NAMES_V1,
    TurnInjectionPayload,
    CollaborationPolicy,
)
from system.collaboration.policy_engine import (
    ActionClassification,
    ActionContext,
    CollaborationPolicyEngine,
)
from system.kernel.inventory_query_service import InventoryQueryService
from system.kernel.turn_intent_resolver import TurnClass, TurnIntent, TurnIntentResolver


DEFAULT_PROXY_URL = "http://localhost:8080"
DEFAULT_PROXY_MODEL = "gpt-5"
DEFAULT_PROXY_API_KEY = str(
    os.getenv("JULIA_PROXY_API_KEY") or os.getenv("PROXY_API_KEY") or ""
).strip()
DEFAULT_NVIDIA_API_KEY = ""
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
OPENAI_CODEX_API_ENDPOINT = "https://chatgpt.com/backend-api/codex/responses"
OPENAI_OAUTH_ISSUER = "https://auth.openai.com"
OPENAI_OAUTH_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
OPENAI_MODELS = [
    "gpt-5",
    "gpt-5-mini",
    "gpt-4o",
]

NVIDIA_MODELS = [
    "deepseek-ai/deepseek-v3.2",
    "deepseek-ai/deepseek-v3.1",
    "deepseek-ai/deepseek-r1-distill-llama-8b",
    "deepseek-ai/deepseek-r1-distill-qwen-32b",
    "google/gemma-3-4b-it",
    "google/gemma-3-12b-it",
    "google/gemma-3-27b-it",
    "google/gemma-4-31b-it",
]

ANTIGRAVITY_MODELS: List[str] = []
LEGACY_REMOVED_MODELS = {
    "gpt-5.4",
    "gpt-5.3-codex",
    "gpt-5.3-codex-spark",
}


def _opencode_auth_json_path() -> str:
    """Return the repo-local OpenCode auth.json path used by Forge."""
    return str(USER_STATE_ROOT / "opencode" / "auth.json")


def _opencode_auth_provider_candidates(provider_id: str) -> List[str]:
    token = str(provider_id or "").strip().lower()
    if not token:
        return []
    normalized = _PROVIDER_ID_ALIASES.get(token, token)
    primary = {
        "nvidia_nim": "nvidia",
        "netmind_nim": "netmind",
    }.get(normalized, normalized)
    candidates: List[str] = []
    for candidate in (primary, normalized, token):
        value = str(candidate or "").strip().lower()
        if value and value not in candidates:
            candidates.append(value)
    return candidates


def _read_opencode_auth_state(provider_id: str) -> Dict[str, Any]:
    """Read the OpenCode auth state for a provider, including disconnect state."""
    try:
        auth_path = _opencode_auth_json_path()
        if not os.path.isfile(auth_path):
            return {"present": False, "disconnected": False, "token": ""}
        with open(auth_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for candidate in _opencode_auth_provider_candidates(provider_id):
            entry = data.get(candidate)
            if not isinstance(entry, dict):
                continue
            auth_type = str(entry.get("type", "")).strip()
            token = ""
            if auth_type in {"api", "wellknown"}:
                token = str(entry.get("key", "")).strip()
            elif auth_type == "oauth":
                token = str(entry.get("access", "")).strip()
            return {
                "present": True,
                "disconnected": bool(entry.get("disconnected", False)),
                "type": auth_type,
                "token": token,
                "access": str(entry.get("access", "")).strip(),
                "refresh": str(entry.get("refresh", "")).strip(),
                "expires": int(entry.get("expires", 0) or 0),
                "account_id": str(entry.get("accountId", "")).strip(),
            }
    except Exception:
        pass
    return {
        "present": False,
        "disconnected": False,
        "type": "",
        "token": "",
        "access": "",
        "refresh": "",
        "expires": 0,
        "account_id": "",
    }


def _write_opencode_auth_entry(provider_id: str, entry: Dict[str, Any]) -> None:
    auth_path = _opencode_auth_json_path()
    auth_dir = os.path.dirname(auth_path)
    if auth_dir:
        os.makedirs(auth_dir, exist_ok=True)
    try:
        with open(auth_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data[str(provider_id).strip().lower()] = entry
    with open(auth_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def _refresh_openai_oauth_state(auth_state: Dict[str, Any]) -> Dict[str, Any]:
    refresh_token = str(auth_state.get("refresh", "") or "").strip()
    if not refresh_token:
        return auth_state

    response = requests.post(
        f"{OPENAI_OAUTH_ISSUER}/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": OPENAI_OAUTH_CLIENT_ID,
        },
        timeout=20,
    )
    response.raise_for_status()
    tokens = response.json() if response.content else {}
    next_state = {
        "type": "oauth",
        "refresh": str(tokens.get("refresh_token") or refresh_token).strip(),
        "access": str(
            tokens.get("access_token") or auth_state.get("access") or ""
        ).strip(),
        "expires": int(time.time() * 1000)
        + int(tokens.get("expires_in") or 3600) * 1000,
        "accountId": str(
            auth_state.get("account_id") or auth_state.get("accountId") or ""
        ).strip(),
        "disconnected": False,
    }
    _write_opencode_auth_entry("openai", next_state)
    return {
        "present": True,
        "disconnected": False,
        "type": "oauth",
        "token": next_state["access"],
        "access": next_state["access"],
        "refresh": next_state["refresh"],
        "expires": next_state["expires"],
        "account_id": next_state["accountId"],
    }


def _read_opencode_auth_key(provider_id: str) -> str:
    """Read an API key from the OpenCode engine's auth.json.

    The OpenCode engine (TypeScript) stores provider credentials set via
    the 'Model Connections' UI in a JSON file.  This helper lets the Python
    backend read those same credentials so there is a single source of
    truth for provider keys.

    Returns the key string (possibly empty) on success, or "" on any error.
    """
    auth = _read_opencode_auth_state(provider_id)
    if bool(auth.get("disconnected")):
        return ""
    return str(auth.get("token", "") or "").strip()


def _resolve_workspace_provider_key(
    provider_id: str,
    *env_values: Any,
    legacy_key: Any = "",
) -> str:
    for value in env_values:
        token = str(value or "").strip()
        if token:
            return token

    auth = _read_opencode_auth_state(provider_id)
    if bool(auth.get("present")):
        if bool(auth.get("disconnected")):
            return ""
        return str(auth.get("token", "") or "").strip()

    return str(legacy_key or "").strip()


ALL_MODELS = OPENAI_MODELS + NVIDIA_MODELS

FALLBACK_CHAIN = ["gpt-5", "gpt-5-mini"]

_PROVIDER_ID_ALIASES = {
    "openai": "openai",
    "nvidia": "nvidia_nim",
    "nvidia_nim": "nvidia_nim",
    "netmind": "netmind_nim",
    "netmind_nim": "netmind_nim",
    "proxy": "proxy",
}

_SUPPORTED_PROVIDER_IDS = {
    "openai",
    "nvidia_nim",
    "netmind_nim",
    "proxy",
}

VISION_ENABLED_MODELS: set[str] = set()

_VISUAL_MUTATION_QUERY_PATTERN = re.compile(
    r"\b(build|implement|edit|write|save|create|generate|modify|update|change|fix|patch|refactor|run|execute|commit|apply|delete|remove|export)\b",
    re.IGNORECASE,
)
_VISUAL_ANALYSIS_QUERY_PATTERN = re.compile(
    r"\b(what(?:'s|\s+is)|describe|explain|summari[sz]e|analy[sz]e|inspect|identify|read|ocr|transcribe|solve|understand|interpret|tell\s+me|what\s+do\s+you\s+see)\b",
    re.IGNORECASE,
)
_MULTIMODAL_UNSUPPORTED_ERROR_TOKENS = (
    "image",
    "vision",
    "multimodal",
    "image_url",
    "unsupported content type",
    "does not support images",
    "media type",
)
_NAME_MEMORY_PATTERN = re.compile(
    r"\b(?:i am|i'm|my name is|call me)\s+([A-Za-z][A-Za-z .'-]{0,60})",
    re.IGNORECASE,
)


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
    annotation: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentContext:
    """Runtime context for a single respond() call."""

    user_id: str = ""
    project_id: str = ""
    session_id: str = ""
    turn_id: str = ""
    memory_scope: str = "conversation"
    access_scope: str = "project"
    context_type: str = "coding"
    session_overrides: Dict[str, Any] = field(default_factory=dict)
    attached_context_items: int = 0
    unresolved_vagueness_count: int = 0
    test_catalog: str = ""
    allow_custom_tests: bool = False
    attachment_paths: List[str] = field(default_factory=list)
    attachment_documents: List[Dict[str, Any]] = field(default_factory=list)
    image_bytes: List[bytes] = field(default_factory=list)
    has_images: bool = False
    viewport_widget: Any = None
    viewport_bytes: bytes = b""
    personalization: Optional[Any] = None
    selected_tool_ids: List[str] = field(default_factory=list)
    selected_agent_ids: List[str] = field(default_factory=list)
    route_candidates: List[Dict[str, Any]] = field(default_factory=list)
    proposal_selection: Dict[str, Any] = field(default_factory=dict)
    execution_scope: Dict[str, Any] = field(default_factory=dict)
    response_interaction: Dict[str, Any] = field(default_factory=dict)
    response_interaction_state: Dict[str, Any] = field(default_factory=dict)
    continuation: Dict[str, Any] = field(default_factory=dict)
    turn_intent: Dict[str, Any] = field(default_factory=dict)
    capability_snapshot: Dict[str, Any] = field(default_factory=dict)
    action_class: str = ""

    @classmethod
    def from_legacy(cls, **kwargs: Any) -> "AgentContext":
        attachment_paths = kwargs.get("attachment_paths")
        if not isinstance(attachment_paths, list):
            attachment_paths = []
        attachment_documents = kwargs.get("attachment_documents")
        if not isinstance(attachment_documents, list):
            attachment_documents = []

        raw_images = kwargs.get("image_bytes")
        image_bytes: List[bytes] = []
        if isinstance(raw_images, list):
            for blob in raw_images:
                if isinstance(blob, (bytes, bytearray)):
                    image_bytes.append(bytes(blob))

        has_images = bool(kwargs.get("has_images", False)) or bool(image_bytes)
        raw_session_overrides = kwargs.get("session_overrides")
        session_overrides = (
            dict(raw_session_overrides)
            if isinstance(raw_session_overrides, dict)
            else {}
        )
        route_candidates = kwargs.get("route_candidates")
        if not isinstance(route_candidates, list):
            route_candidates = []

        return cls(
            user_id=str(kwargs.get("user_id", "") or ""),
            project_id=str(kwargs.get("project_id", "") or ""),
            session_id=str(kwargs.get("session_id", "") or ""),
            turn_id=str(kwargs.get("turn_id", "") or ""),
            memory_scope=normalize_memory_scope(
                kwargs.get("memory_scope") or session_overrides.get("memory_scope")
            ),
            access_scope=normalize_access_scope(
                kwargs.get("access_scope") or session_overrides.get("access_scope")
            ),
            context_type=str(kwargs.get("context_type", "coding") or "coding"),
            session_overrides=session_overrides,
            attached_context_items=int(
                kwargs.get(
                    "attached_context_items", kwargs.get("attached_visions_count", 0)
                )
                or 0
            ),
            unresolved_vagueness_count=int(
                kwargs.get("unresolved_vagueness_count", 0) or 0
            ),
            test_catalog=str(kwargs.get("test_catalog", "") or ""),
            allow_custom_tests=bool(kwargs.get("allow_custom_tests", False)),
            attachment_paths=[str(item) for item in attachment_paths],
            attachment_documents=[
                dict(item) for item in attachment_documents if isinstance(item, dict)
            ],
            image_bytes=image_bytes,
            has_images=has_images,
            viewport_widget=kwargs.get("viewport_widget"),
            personalization=kwargs.get("personalization"),
            selected_tool_ids=[
                str(item).strip()
                for item in list(kwargs.get("selected_tool_ids") or [])
                if str(item).strip()
            ],
            selected_agent_ids=[
                str(item).strip()
                for item in list(kwargs.get("selected_agent_ids") or [])
                if str(item).strip()
            ],
            route_candidates=[
                dict(item) for item in route_candidates if isinstance(item, dict)
            ],
            proposal_selection=(
                dict(kwargs.get("proposal_selection"))
                if isinstance(kwargs.get("proposal_selection"), dict)
                else {}
            ),
            execution_scope=(
                dict(kwargs.get("execution_scope"))
                if isinstance(kwargs.get("execution_scope"), dict)
                else {}
            ),
            response_interaction=(
                dict(kwargs.get("response_interaction"))
                if isinstance(kwargs.get("response_interaction"), dict)
                else {}
            ),
            response_interaction_state=(
                dict(kwargs.get("response_interaction_state"))
                if isinstance(kwargs.get("response_interaction_state"), dict)
                else {}
            ),
            continuation=(
                dict(kwargs.get("continuation"))
                if isinstance(kwargs.get("continuation"), dict)
                else {}
            ),
            turn_intent=(
                dict(kwargs.get("turn_intent"))
                if isinstance(kwargs.get("turn_intent"), dict)
                else {}
            ),
            capability_snapshot=(
                dict(kwargs.get("capability_snapshot"))
                if isinstance(kwargs.get("capability_snapshot"), dict)
                else {}
            ),
            action_class=str(kwargs.get("action_class", "") or ""),
        )


@dataclass
class AgentConfig:
    """Configuration for ReactAgent behavior."""

    base_url: str = DEFAULT_PROXY_URL
    active_model: str = DEFAULT_PROXY_MODEL
    api_key: str = DEFAULT_PROXY_API_KEY
    nvidia_api_key: str = DEFAULT_NVIDIA_API_KEY
    timeout_seconds: int = 60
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
            "quick": "gpt-5-mini",
            "design": "gpt-5",
            "tools": "gpt-5",
            "reasoning": "gpt-5",
            "codegen": "gpt-5",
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
    annotation: Dict[str, Any] = field(default_factory=dict)


class ReactAgent:
    """ReAct loop agent with configurable tool belt and model routing."""

    adapter: str = "react"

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
        "geometry": "3d",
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

    def is_native(self) -> bool:
        return True

    def get_settings_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "string",
                    "description": "Optional named profile reference for the embedded ReAct runtime.",
                },
                "settings_ref": {
                    "type": "string",
                    "description": "Opaque JuLia-managed settings reference.",
                },
                "base_url": {
                    "type": "string",
                    "default": self.config.base_url,
                    "description": "OpenAI-compatible proxy base URL used by the embedded ReAct runtime.",
                },
                "model": {
                    "type": "string",
                    "default": self.config.active_model,
                    "description": "Primary model identifier used by ReAct.",
                },
                "api_key": {
                    "type": "string",
                    "format": "password",
                    "description": "Credential used for the configured model proxy when required.",
                },
                "tool_mode": {
                    "type": "string",
                    "enum": ["text_parse", "function_calling", "mcp"],
                    "default": self.config.tool_mode,
                    "description": "Tool-calling strategy used by the embedded ReAct runtime.",
                },
                "include_viewport": {
                    "type": "boolean",
                    "default": bool(self.config.include_viewport),
                    "description": "Whether viewport capture is included in turn context when available.",
                },
                "self_correct": {
                    "type": "boolean",
                    "default": bool(self.config.self_correct),
                    "description": "Whether the ReAct loop continues after tool observations.",
                },
                "max_iterations": {
                    "type": "integer",
                    "minimum": 1,
                    "default": int(self.config.max_iterations),
                    "description": "Maximum number of reasoning/tool iterations per turn.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "minimum": 1,
                    "default": int(self.config.timeout_seconds),
                    "description": "HTTP timeout used for model calls.",
                },
            },
        }

    def get_manifest(self) -> AgentAdapterManifest:
        return AgentAdapterManifest(
            adapter_id="react",
            label="ReAct",
            mode="embedded",
            description="Embedded ReAct runtime adapter",
            settings_schema=self.get_settings_schema(),
            health_schema={
                "type": "object",
                "properties": {
                    "ok": {"type": "boolean"},
                    "status": {"type": "string"},
                    "details": {"type": "object"},
                },
            },
            capability_discovery={
                "native_runtime": True,
                "tool_execution": "julia_managed",
                "tool_discovery_endpoint": "/api/agent/tools",
            },
            feature_flags={
                "supports_runtime_tools": True,
                "supports_connector_protocol": False,
            },
            metadata={
                "display_name": "ReAct",
                "supports_streaming": False,
                "supports_tool_calling": True,
                "runtime_binding_key": "shared.react",
                "native_implementation": True,
            },
        )

    def describe_adapter(self) -> Dict[str, Any]:
        manifest = self.get_manifest().to_dict()
        manifest["display_name"] = "ReAct"
        manifest["supports_streaming"] = False
        manifest["supports_tool_calling"] = True
        manifest["runtime_binding_key"] = "shared.react"
        return manifest

    def validate_settings(self, settings: Dict[str, Any]) -> Dict[str, Any]:
        payload = dict(settings or {})
        validated: Dict[str, Any] = {}
        for key in ("profile", "settings_ref", "base_url", "api_key", "tool_mode"):
            if key in payload:
                validated[key] = str(payload.get(key) or "").strip()
        if "model" in payload:
            validated["model"] = str(payload.get("model") or "").strip()
        for key in ("include_viewport", "self_correct"):
            if key in payload:
                validated[key] = bool(payload.get(key))
        for key in ("max_iterations", "timeout_seconds"):
            if key in payload:
                value = int(payload.get(key) or 0)
                if value < 1:
                    raise ValueError(f"{key} must be >= 1")
                validated[key] = value
        return {"validated": True, "settings": validated}

    def get_health(self) -> AdapterHealth:
        details: Dict[str, Any] = {
            "adapter": "react",
            "active_model": self.model_router.active_model,
            "tool_mode": self.config.tool_mode,
        }
        if self.last_error:
            details["error"] = self.last_error
            return AdapterHealth(ok=False, status="degraded", details=details)
        return AdapterHealth(ok=True, status="ready", details=details)

    def healthcheck(self) -> Dict[str, Any]:
        return self.get_health().to_dict()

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

        policy = None
        provenance = {}
        if context.personalization and isinstance(context.personalization, dict):
            try:
                payload = TurnInjectionPayload.from_mapping(context.personalization)
                policy = payload.collaboration_policy
                provenance = payload.merge_provenance
            except Exception:
                pass

        self.policy_engine = CollaborationPolicyEngine(
            policy=(policy or CollaborationPolicy()),
            merge_provenance=provenance,
        )

        self._last_deterministic_payload = None
        self._last_output_annotation = {}
        self.steps = []
        self.last_error = ""
        self.project_state.update_context_counts(
            context.attached_context_items,
            context.unresolved_vagueness_count,
        )
        if self.tool_manager.builder is not None:
            self.project_state.update_from_builder(self.tool_manager.builder)
        self.tool_manager.set_enabled_tools(self.config.enabled_tools)
        self.turn_intent_resolver.bind_runtime(tool_manager=self.tool_manager)

        if self.config.include_viewport and context.viewport_widget is not None:
            context.viewport_bytes = self.vision_context.capture_viewport(
                context.viewport_widget
            )
            if context.viewport_bytes:
                context.has_images = True

        turn_intent = self.turn_intent_resolver.resolve(cleaned, context=context)
        base_action_context = self._build_action_context(
            cleaned,
            context=context,
            turn_intent=turn_intent,
        )
        preflight_decision = self.policy_engine.evaluate(base_action_context)
        self._last_output_annotation = self._build_output_annotation(
            turn_intent=turn_intent,
            action_context=base_action_context,
            policy_decision=preflight_decision,
        )

        # --- Deterministic pre-routing for inventory queries ---
        inventory_result = self._try_kernel_inventory_pre_route(
            cleaned, context=context
        )
        if inventory_result is None:
            inventory_result = self._try_inventory_pre_route(cleaned)
        if inventory_result is not None:
            inventory_result.annotation = dict(self._last_output_annotation)
            self.memory.add_turn("user", cleaned)
            self.memory.add_turn("assistant", inventory_result.response)
            return inventory_result

        self.memory.add_turn("user", cleaned)

        if turn_intent.primary_class == TurnClass.META:
            final_text = self._deterministic_meta_response(cleaned, context=context)
            self.steps.append(
                AgentStep(
                    thought=final_text,
                    annotation=self._decision_annotation_payload(
                        preflight_decision,
                        turn_intent=turn_intent,
                        action_context=base_action_context,
                    ),
                )
            )
            self.memory.add_turn("assistant", final_text)
            return self._build_output(cleaned, final_text, "deterministic")

        if preflight_decision.classification == ActionClassification.ASK:
            final_text = self._deterministic_confirmation_response(
                turn_intent=turn_intent,
                action_context=base_action_context,
                decision=preflight_decision,
            )
            self.steps.append(
                AgentStep(
                    thought=final_text,
                    annotation=self._decision_annotation_payload(
                        preflight_decision,
                        turn_intent=turn_intent,
                        action_context=base_action_context,
                    ),
                )
            )
            self.policy_engine.register_question_asked()
            self.memory.add_turn("assistant", final_text)
            return self._build_output(cleaned, final_text, "policy")

        final_text = ""
        model_used = self.model_router.route("quick")
        prefer_direct_visual_response = self._should_prefer_direct_visual_response(
            cleaned, context
        )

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
            if (
                self.config.tool_mode == "function_calling"
                and not prefer_direct_visual_response
            ):
                tool_schemas = self.tool_manager.get_tool_schemas()

            response = self._call_llm_with_fallback(
                messages=messages,
                model=model_used,
                tools=tool_schemas,
                context=context,
            )
            model_used = response.model or model_used

            tool_calls = (
                []
                if prefer_direct_visual_response
                else self._extract_tool_calls(response)
            )
            if not tool_calls:
                thought = response.text.strip()
                self.steps.append(
                    AgentStep(
                        thought=thought,
                        annotation=self._decision_annotation_payload(
                            preflight_decision,
                            turn_intent=turn_intent,
                            action_context=base_action_context,
                        ),
                    )
                )
                final_text = thought
                break

            tool_action_context = self._build_action_context(
                cleaned,
                context=context,
                turn_intent=turn_intent,
                tool_calls=tool_calls,
            )
            decision = self.policy_engine.evaluate(tool_action_context)
            self._last_output_annotation = self._build_output_annotation(
                turn_intent=turn_intent,
                action_context=tool_action_context,
                policy_decision=decision,
            )

            if decision.classification == ActionClassification.ASK:
                thought = f"I need to ask in order to proceed safely: {decision.reason}"
                self.steps.append(
                    AgentStep(
                        thought=thought,
                        annotation=self._decision_annotation_payload(
                            decision,
                            turn_intent=turn_intent,
                            action_context=tool_action_context,
                        ),
                    )
                )
                self.policy_engine.register_question_asked()
                final_text = thought
                break

            observations = self._execute_tools_with_recovery(
                tool_calls,
                query=cleaned,
                context=context,
                turn_intent=turn_intent,
                action_context=tool_action_context,
            )
            step = AgentStep(
                thought=response.text.strip(),
                tool_calls=tool_calls,
                observations=observations,
                annotation=self._decision_annotation_payload(
                    decision,
                    turn_intent=turn_intent,
                    action_context=tool_action_context,
                ),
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

    def _build_action_context(
        self,
        query: str,
        *,
        context: AgentContext,
        turn_intent: TurnIntent,
        tool_calls: List[ToolCall] | None = None,
    ) -> ActionContext:
        primary_class = str(turn_intent.primary_class or TurnClass.OPERATIONAL)
        action_type = "tool_exec"
        risk_level = "routine"
        is_external = primary_class == TurnClass.EXTERNAL
        if primary_class == TurnClass.META:
            action_type = "meta"
        elif primary_class == TurnClass.RETRIEVAL:
            action_type = "inspect"
        elif primary_class == TurnClass.CREATIVE:
            action_type = "artifact_create"
        elif primary_class == TurnClass.DESTRUCTIVE:
            action_type = "file_delete"
            risk_level = "destructive"
        elif primary_class == TurnClass.EXTERNAL:
            action_type = "external_call"
            risk_level = "moderate"

        route_candidates = [
            dict(item)
            for item in list(getattr(context, "route_candidates", []) or [])
            if isinstance(item, dict)
        ]
        if not route_candidates:
            route_candidates = [
                dict(item) for item in list(turn_intent.route_candidates or [])
            ]
        effective_tool_calls = list(tool_calls or [])
        tool_name = effective_tool_calls[0].name if effective_tool_calls else ""
        estimated_steps = max(
            1,
            len(effective_tool_calls)
            or len(list(getattr(context, "selected_tool_ids", []) or []))
            or len(list(getattr(context, "selected_agent_ids", []) or [])),
        )
        return ActionContext(
            action_type=action_type,
            risk_level=risk_level,
            is_multi_step=estimated_steps > 1,
            estimated_steps=estimated_steps,
            has_ambiguity=bool(turn_intent.has_ambiguity),
            missing_information=list(turn_intent.missing_user_facts),
            missing_user_facts=list(turn_intent.missing_user_facts),
            action_description=str(turn_intent.action_summary or query),
            tool_name=tool_name,
            is_external=is_external,
            turn_class=primary_class,
            route_candidates=route_candidates,
        )

    def _decision_annotation_payload(
        self,
        decision: Any,
        *,
        turn_intent: TurnIntent,
        action_context: ActionContext,
    ) -> Dict[str, Any]:
        payload = (
            decision.to_dict()
            if hasattr(decision, "to_dict")
            else {"classification": str(getattr(decision, "classification", ""))}
        )
        classification = getattr(decision, "classification", None)
        if classification is not None:
            payload["classification"] = str(
                getattr(classification, "value", classification)
            )
        payload["turn_intent"] = turn_intent.to_dict()
        payload["action_context"] = action_context.to_dict()
        return payload

    def _build_output_annotation(
        self,
        *,
        turn_intent: TurnIntent,
        action_context: ActionContext,
        policy_decision: Any,
    ) -> Dict[str, Any]:
        return {
            "turn_intent": turn_intent.to_dict(),
            "action_context": action_context.to_dict(),
            "policy_decision": (
                policy_decision.to_dict() if hasattr(policy_decision, "to_dict") else {}
            ),
            "route_candidates": [
                dict(item) for item in list(turn_intent.route_candidates or [])
            ],
        }

    def _deterministic_meta_response(
        self,
        _query: str,
        *,
        context: AgentContext,
    ) -> str:
        personalization = (
            dict(context.personalization)
            if isinstance(context.personalization, dict)
            else {}
        )
        user_profile = (
            dict(personalization.get("user_profile_slice"))
            if isinstance(personalization.get("user_profile_slice"), dict)
            else {}
        )
        project_profile = (
            dict(personalization.get("project_profile_slice"))
            if isinstance(personalization.get("project_profile_slice"), dict)
            else {}
        )
        project_conventions = (
            dict(project_profile.get("project_conventions"))
            if isinstance(project_profile.get("project_conventions"), dict)
            else {}
        )
        ephemeral_hints = (
            dict(personalization.get("ephemeral_session_hints"))
            if isinstance(personalization.get("ephemeral_session_hints"), dict)
            else {}
        )
        chat_memory_notes = [
            str(note).strip()
            for note in list(ephemeral_hints.get("chat_memory_notes") or [])
            if str(note).strip()
        ]
        remembered_name = ""
        for note in reversed(chat_memory_notes):
            match = _NAME_MEMORY_PATTERN.search(note)
            if not match:
                continue
            candidate = re.split(r"[,.!?;]|\s+(?:and|but|because)\b", match.group(1))[0]
            remembered_name = " ".join(candidate.split()).strip(" .,-")
            if remembered_name:
                break

        known: List[str] = []
        if remembered_name:
            known.append(f"you told me your name is {remembered_name}")
        language = str(user_profile.get("language", "") or "").strip()
        if language:
            known.append(f"your visible response language is {language}")
        tone = str(user_profile.get("tone", "") or "").strip()
        if tone:
            known.append(f"your preferred tone currently looks {tone}")
        project_id = str(context.project_id or "").strip()
        if project_id:
            known.append(f"we are working in project `{project_id}`")
        if context.attachment_paths:
            known.append(
                f"you attached {len(context.attachment_paths)} file(s) for this turn"
            )

        likely: List[str] = []
        description = str(project_conventions.get("description", "") or "").strip()
        if description:
            likely.append(description)
        if not likely and context.attachment_paths:
            likely.append("the attached files are probably relevant to the next step")

        unknown = [
            "the exact next outcome you want beyond the visible workspace context"
        ]
        if not remembered_name:
            unknown.insert(
                0, "your personal name or private details unless you tell me"
            )

        lines = [
            "I'm Forge, the intelligence working inside this workspace.",
            "",
            "Known right now:",
        ]
        lines.extend(
            [f"- {item}" for item in known]
            or ["- I only know the context that is visible in this workspace turn."]
        )
        lines.append("")
        lines.append("Likely context:")
        lines.extend(
            [f"- {item}" for item in likely]
            or ["- I can infer only limited local context from this turn."]
        )
        lines.append("")
        lines.append("I don't yet know:")
        lines.extend([f"- {item}" for item in unknown])
        return "\n".join(lines)

    def _deterministic_confirmation_response(
        self,
        *,
        turn_intent: TurnIntent,
        action_context: ActionContext,
        decision: Any,
    ) -> str:
        missing_information = list(turn_intent.missing_user_facts or [])
        if missing_information:
            return (
                "I need one focused confirmation before I proceed: "
                + ", ".join(missing_information)
                + "."
            )
        if turn_intent.primary_class == TurnClass.DESTRUCTIVE:
            return "This would cross that boundary and requires confirmation before I proceed."
        if (
            turn_intent.primary_class == TurnClass.EXTERNAL
            or action_context.is_external
        ):
            return "This requires confirmation before I use an external path."
        reason = str(getattr(decision, "reason", "") or "").strip()
        if reason:
            return f"This requires confirmation before I proceed: {reason}"
        return "This requires confirmation before I proceed."

    # ------------------------------------------------------------------
    # Deterministic pre-routing for inventory queries (Phase 3)
    # ------------------------------------------------------------------

    def _try_kernel_inventory_pre_route(
        self,
        query: str,
        *,
        context: AgentContext,
    ) -> Optional[AgentOutput]:
        if not any(
            str(token).strip()
            for token in (
                context.session_id,
                context.turn_id,
                context.user_id,
                context.project_id,
            )
        ):
            return None
        batch_result = self.inventory_query_service.handle_batch_query(
            query,
            session_id=context.session_id,
            turn_id=context.turn_id,
            user_id=context.user_id,
            project_id=context.project_id,
        )
        if batch_result is not None:
            return self._inventory_output_from_batch_result(query, batch_result)

        single_result = self.inventory_query_service.handle_query(
            query,
            session_id=context.session_id,
            turn_id=context.turn_id,
            user_id=context.user_id,
            project_id=context.project_id,
        )
        if single_result is not None:
            return self._inventory_output_from_single_result(query, single_result)
        return None

    def _inventory_output_from_single_result(
        self,
        query: str,
        result: Any,
    ) -> AgentOutput:
        self.steps.append(
            AgentStep(
                thought=result.response_text,
                tool_calls=[
                    ToolCall(
                        name=result.tool_name, arguments=dict(result.tool_arguments)
                    )
                ],
                observations=[
                    Observation(
                        tool_name=result.tool_name,
                        result=dict(result.result_payload),
                        success=True,
                    )
                ],
            )
        )
        return AgentOutput(
            response=result.response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    def _inventory_output_from_batch_result(
        self,
        query: str,
        result: Any,
    ) -> AgentOutput:
        for entry in list(result.results or []):
            self.steps.append(
                AgentStep(
                    thought=entry.response_text,
                    tool_calls=[
                        ToolCall(
                            name=entry.tool_name,
                            arguments=dict(entry.tool_arguments),
                        )
                    ],
                    observations=[
                        Observation(
                            tool_name=entry.tool_name,
                            result=dict(entry.result_payload),
                            success=True,
                        )
                    ],
                )
            )
        return AgentOutput(
            response=result.response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    # Patterns that map inventory queries to tool calls, bypassing the LLM.
    _INVENTORY_COUNT_PATTERNS: List[Tuple[re.Pattern, str, str]] = [
        (
            re.compile(r"\bhow\s+many\s+vision", re.IGNORECASE),
            "list_visions",
            "visions",
        ),
        (re.compile(r"\bhow\s+many\s+file", re.IGNORECASE), "list_files", "files"),
        (re.compile(r"\bhow\s+many\s+tool", re.IGNORECASE), "list_tools", "tools"),
        (re.compile(r"\bhow\s+many\s+agent", re.IGNORECASE), "list_agents", "agents"),
        (
            re.compile(r"\bhow\s+many\s+saved\s+view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
        ),
        (
            re.compile(r"\bhow\s+many\s+view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
        ),
        (re.compile(r"\bhow\s+many\s+item", re.IGNORECASE), "list_items", "items"),
    ]

    _INVENTORY_LIST_PATTERNS: List[Tuple[re.Pattern, str, str, Dict[str, Any]]] = [
        (
            re.compile(r"\blist\s+(all\s+)?vision", re.IGNORECASE),
            "list_visions",
            "visions",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?file", re.IGNORECASE),
            "list_files",
            "files",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?tool", re.IGNORECASE),
            "list_tools",
            "tools",
            {"include_disabled": True, "limit": 100},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?agent", re.IGNORECASE),
            "list_agents",
            "agents",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?saved\s+view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?view", re.IGNORECASE),
            "list_saved_views",
            "saved views",
            {},
        ),
        (
            re.compile(r"\blist\s+(all\s+)?item", re.IGNORECASE),
            "list_items",
            "items",
            {},
        ),
    ]

    def _try_inventory_pre_route(self, query: str) -> Optional[AgentOutput]:
        """Intercept inventory/count queries and force deterministic tool use.

        Returns an AgentOutput if the query was handled, None otherwise.
        """
        # Check count patterns first (how many X?)
        for pattern, tool_name, resource_label in self._INVENTORY_COUNT_PATTERNS:
            if pattern.search(query):
                return self._execute_inventory_count(query, tool_name, resource_label)

        # Check list patterns (list all X)
        for (
            pattern,
            tool_name,
            resource_label,
            extra_args,
        ) in self._INVENTORY_LIST_PATTERNS:
            if pattern.search(query):
                return self._execute_inventory_list(
                    query, tool_name, resource_label, extra_args
                )

        return None

    def _execute_inventory_count(
        self, query: str, tool_name: str, resource_label: str
    ) -> AgentOutput:
        """Execute a count-style inventory query deterministically."""
        try:
            result = self.tool_manager.execute(tool_name, {})
        except Exception as exc:
            self.steps.append(
                AgentStep(
                    thought=f"Attempted to count {resource_label} but the tool call failed.",
                    tool_calls=[ToolCall(name=tool_name, arguments={})],
                    observations=[
                        Observation(
                            tool_name=tool_name,
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ],
                )
            )
            return AgentOutput(
                response=f"I tried to count {resource_label} but the operation failed: {exc}",
                tags=self._extract_tags(query),
                steps=self._steps_to_dict(),
                model_used="deterministic",
            )

        # Derive count from the result
        count = 0
        if isinstance(result, dict):
            if "count" in result:
                count = int(result["count"])
            elif "agents" in result:
                count = len(result["agents"])
            elif "visions" in result:
                count = len(result["visions"])
            elif "files" in result:
                count = len(result["files"])
            elif "tools" in result:
                count = len(result["tools"])
            elif "views" in result:
                count = len(result["views"])
            elif "items" in result:
                count = len(result["items"])

        if count == 1:
            response_text = f"There is 1 {resource_label[:-1] if resource_label.endswith('s') else resource_label}."
        else:
            response_text = f"There are {count} {resource_label}."

        self.steps.append(
            AgentStep(
                thought=f"Counted {resource_label} using {tool_name}.",
                tool_calls=[ToolCall(name=tool_name, arguments={})],
                observations=[
                    Observation(tool_name=tool_name, result=result, success=True)
                ],
            )
        )

        return AgentOutput(
            response=response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    def _execute_inventory_list(
        self,
        query: str,
        tool_name: str,
        resource_label: str,
        extra_args: Dict[str, Any],
    ) -> AgentOutput:
        """Execute a list-style inventory query deterministically."""
        try:
            result = self.tool_manager.execute(tool_name, extra_args)
        except Exception as exc:
            self.steps.append(
                AgentStep(
                    thought=f"Attempted to list {resource_label} but the tool call failed.",
                    tool_calls=[ToolCall(name=tool_name, arguments=extra_args)],
                    observations=[
                        Observation(
                            tool_name=tool_name,
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ],
                )
            )
            return AgentOutput(
                response=f"I tried to list {resource_label} but the operation failed: {exc}",
                tags=self._extract_tags(query),
                steps=self._steps_to_dict(),
                model_used="deterministic",
            )

        # Build a human-readable summary
        items_list: List[Any] = []
        count = 0
        if isinstance(result, dict):
            count = int(result.get("count", 0))
            for key in ("visions", "files", "tools", "agents", "views", "items"):
                if key in result and isinstance(result[key], list):
                    items_list = result[key]
                    if not count:
                        count = len(items_list)
                    break

        lines = [f"Found {count} {resource_label}:"]
        for item in items_list:
            if isinstance(item, dict):
                name = (
                    item.get("name")
                    or item.get("title")
                    or item.get("vision_id")
                    or item.get("file_id")
                    or item.get("view_id")
                    or item.get("agent_id")
                    or item.get("item_id")
                    or str(item)
                )
                desc = item.get("description", "")
                if desc:
                    lines.append(f"- {name}: {desc}")
                else:
                    lines.append(f"- {name}")
            else:
                lines.append(f"- {item}")

        response_text = "\n".join(lines)

        self.steps.append(
            AgentStep(
                thought=f"Listed {resource_label} using {tool_name}.",
                tool_calls=[ToolCall(name=tool_name, arguments=extra_args)],
                observations=[
                    Observation(tool_name=tool_name, result=result, success=True)
                ],
            )
        )

        return AgentOutput(
            response=response_text,
            tags=self._extract_tags(query),
            steps=self._steps_to_dict(),
            model_used="deterministic",
        )

    # ------------------------------------------------------------------
    # Prompt + model calls
    # ------------------------------------------------------------------
    def _build_prompt(self, query: str, context: AgentContext) -> List[Dict[str, Any]]:
        system_blocks = self._system_prompt_blocks(context)
        if context.test_catalog.strip():
            system_blocks.append("TEST_CATALOG:\n" + context.test_catalog.strip())
        if context.attachment_documents:
            system_blocks.append(self._attachment_documents_prompt_block(context))
        if self._should_prefer_direct_visual_response(query, context):
            system_blocks.append(self._visual_attachment_prompt_block())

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
        return "\n\n".join(self._system_prompt_blocks(context))

    def _system_prompt_blocks(self, context: AgentContext) -> List[str]:
        blocks = [self._identity_prompt_block()]
        personalization_block = self._personalization_prompt_block(context)
        if personalization_block:
            blocks.append(personalization_block)
        blocks.extend(
            [
                self._capability_prompt_block(context),
                self._confirmation_policy_prompt_block(),
                self._runtime_state_prompt_block(context),
                self._proactive_decision_prompt_block(),
                self._output_discipline_prompt_block(),
            ]
        )
        return blocks

    def _personalization_prompt_block(self, context: AgentContext) -> str:
        if not isinstance(context.personalization, dict):
            return ""
        try:
            payload = TurnInjectionPayload.from_mapping(context.personalization)
        except Exception:
            return ""

        user_profile = dict(payload.user_profile_slice or {})
        project_profile = dict(payload.project_profile_slice or {})
        coding_style = (
            dict(user_profile.get("coding_style"))
            if isinstance(user_profile.get("coding_style"), dict)
            else {}
        )
        project_conventions = (
            dict(project_profile.get("project_conventions"))
            if isinstance(project_profile.get("project_conventions"), dict)
            else {}
        )
        verification_flow = (
            dict(project_profile.get("verification_flow"))
            if isinstance(project_profile.get("verification_flow"), dict)
            else {}
        )

        workspace_instructions = str(coding_style.get("extra_notes", "") or "").strip()
        project_instructions = str(
            project_conventions.get("description", "") or ""
        ).strip()
        if not workspace_instructions and not project_instructions:
            return ""

        blocks = [
            "PERSONALIZATION_CONTEXT_BLOCK:",
            "Respect these persisted workspace and project instructions when they are relevant.",
            "Project instructions override conflicting workspace instructions.",
        ]
        if workspace_instructions:
            blocks.extend(["Workspace instructions:", workspace_instructions])
        if project_instructions:
            blocks.extend(["Project instructions:", project_instructions])

        local_test_command = str(
            verification_flow.get("local_test_command", "") or ""
        ).strip()
        if local_test_command:
            blocks.append(f"Preferred local verification command: {local_test_command}")

        return "\n".join(blocks)

    def _identity_prompt_block(self) -> str:
        return "\n".join(
            [
                "IDENTITY_BLOCK (julia_identity_v2):",
                "You are Forge, the workspace intelligence for this local Forge workspace, not a generic assistant.",
                "Convert user intent into bounded local actions and durable outputs.",
                "Inspect first, act locally when intent is clear, and stop at destructive, external, or policy boundaries.",
                "Prefer current local state, exact paths, and concrete runtime facts over generic advice.",
            ]
        )

    def _capability_prompt_block(self, context: AgentContext) -> str:
        capability_matrix = self._build_capability_matrix(context)
        return "\n".join(
            [
                f"CAPABILITY_BLOCK ({RUNTIME_SCHEMA_NAMES_V1['capability_matrix']}):",
                self._tool_instruction_text(),
                "Use bounded initiative with this ladder:",
                "- Ask when the request is ambiguous, destructive, external, or blocked by current policy or capability boundaries.",
                "- Inspect safe local context, files, tools, and runtime state before acting.",
                "- Prepare the next local action or plan before higher-impact work.",
                "- Act only within enabled tools, current permissions, and safe local scope.",
                "- Continue only for routine, safe, local follow-through after a completed step.",
                f"CAPABILITY_MATRIX_JSON:{self._prompt_json(capability_matrix)}",
            ]
        )

    def _confirmation_policy_prompt_block(self) -> str:
        confirmation_policy = self._build_confirmation_policy()
        return "\n".join(
            [
                f"CONFIRMATION_POLICY_BLOCK ({RUNTIME_SCHEMA_NAMES_V1['confirmation_policy']}):",
                "Keep confirmation/risk policy separate from permissions, tool exposure, backend API exposure, and UI exposure.",
                f"CONFIRMATION_POLICY_JSON:{self._prompt_json(confirmation_policy)}",
            ]
        )

    def _runtime_state_prompt_block(self, context: AgentContext) -> str:
        runtime_state = {
            "current_turn_attached_files": int(context.attached_context_items),
            "attached_readable_documents": int(len(context.attachment_documents)),
            "unresolved_clarification_items": int(context.unresolved_vagueness_count),
            "allow_custom_tests": bool(context.allow_custom_tests),
            "attachment_paths": [str(item) for item in context.attachment_paths],
            "has_images": bool(context.has_images or context.image_bytes),
            "include_viewport": bool(self.config.include_viewport),
        }
        return "\n".join(
            [
                "RUNTIME_STATE_BLOCK:",
                "Inspect the current local workspace state before choosing actions.",
                f"Current message has {context.attached_context_items} file(s) attached by the user.",
                (
                    "THIS IS NOT the total vision or file count in the project store; "
                    "use the appropriate list tool to obtain actual counts."
                ),
                f"There are {context.unresolved_vagueness_count} unresolved clarification item(s).",
                (
                    "For counts, quantities, or lists of visions/files/tools/agents/saved views, "
                    "always call the corresponding list tool instead of guessing."
                ),
                "If a tool call fails, report the failure honestly.",
                f"RUNTIME_STATE_JSON:{self._prompt_json(runtime_state)}",
                f"PROJECT_STATE_JSON:{self.project_state.to_prompt_json()}",
            ]
        )

    def _attachment_documents_prompt_block(self, context: AgentContext) -> str:
        blocks: List[str] = [
            "ATTACHED_FILE_CONTENT_BLOCK:",
            "Use the extracted file content below as turn-local context when it is relevant.",
        ]
        for item in context.attachment_documents:
            filename = str(item.get("filename", "attachment") or "attachment").strip()
            media_type = str(item.get("media_type", "") or "").strip()
            file_format = str(item.get("format", "text") or "text").strip()
            truncated = bool(item.get("truncated"))
            content = str(item.get("content", "") or "").strip()
            if not content:
                continue
            metadata = [f"format={file_format}"]
            if media_type:
                metadata.append(f"media_type={media_type}")
            if truncated:
                metadata.append("truncated=true")
            blocks.append(f"FILE: {filename} ({', '.join(metadata)})")
            blocks.append(content)
        return "\n\n".join(blocks)

    def _visual_attachment_prompt_block(self) -> str:
        return "\n".join(
            [
                "VISUAL_ATTACHMENT_RESPONSE_BLOCK:",
                "The user attached visual context for this turn.",
                "Prefer answering directly from the image content when the request is interpretive or analytical.",
                "Do not call tools, create items, write files, or save artifacts unless the user explicitly asks for a mutation or execution step.",
                "If the image is insufficient or unclear, say exactly what is missing.",
            ]
        )

    def _proactive_decision_prompt_block(self) -> str:
        return "\n".join(
            [
                "PROACTIVE_DECISION_BLOCK:",
                "When the user's intent is clear and local, prefer acting over asking.",
                "Act: search_store to find existing visions, register_tool to add or update tools,",
                "  create_vision to produce durable outputs, and other enabled tools for local work.",
                "Ask: ONLY if the request is ambiguous, destructive, external, or requires",
                "  information the workspace does not contain.",
                "If you can infer reasonable defaults from context, act with those defaults",
                "  and note what you inferred.",
            ]
        )

    def _output_discipline_prompt_block(self) -> str:
        return "\n".join(
            [
                "OUTPUT_DISCIPLINE_BLOCK:",
                "Keep JuLia's language truthful and type-aware.",
                "Vision = durable meaningful artifact (the primary JuLia content object).",
                (
                    "Work item = agent-written workspace/chat object that can "
                    "contain or reference visions, files, tools, actions, "
                    "clarifications, or results."
                ),
                (
                    "View = workspace presentation/state layer, including "
                    "layout, camera, panels, overlays, selection, and related "
                    "frontend state."
                ),
                "File = path-backed object on disk.",
                "Tool = executable capability or action surface.",
                (
                    "Response/message = transport only; JuLia's product "
                    "object is usually a work item."
                ),
                "Preview = temporary display surface inside a view.",
                f"SCHEMA_NAMES_JSON:{self._prompt_json(RUNTIME_SCHEMA_NAMES_V1)}",
                f"CONTRACT_VOCABULARY_JSON:{self._prompt_json(RUNTIME_CONTRACT_VOCABULARY_V1)}",
                (
                    "Do not use asset or artifact as JuLia's preferred "
                    "primary nouns; use vision, item, and tool instead."
                ),
                (
                    "Do not claim created, saved, imported, promoted, or "
                    "updated unless a tool observation confirms a durable "
                    "write plus a machine-readable record."
                ),
                (
                    "Keep vision, work_item, view, file, tool, "
                    "response/message, and preview language distinct."
                ),
                (
                    "When a durable destination or identifier is known, "
                    "include the exact path, storage ref, vision id, work "
                    "item id, tool id, or view id."
                ),
                "If work is only prepared or pending, say so explicitly instead of implying completion.",
                (
                    "Do not emit CLARIFY:, PROPOSE_TEST:, or CUSTOM_TEST: "
                    "control markers as the normal hot-path output."
                ),
                (
                    "State missing information plainly in the response text; "
                    "the runtime spine owns interaction canvases, proposal "
                    "cards, and the final public response envelope."
                ),
            ]
        )

    def _tool_instruction_text(self) -> str:
        tool_mode = self.config.tool_mode
        if tool_mode == "function_calling":
            return (
                "Use native tool calls when actions are required. "
                "Only call enabled tools and keep arguments minimal."
            )
        return (
            "If you need tools, output a TOOL_CALLS section in strict JSON list format. "
            "Example: TOOL_CALLS:\n"
            '[{"name":"set_parameter","arguments":{"name":"seat_width","value":50}}]'
        )

    def _build_capability_matrix(self, context: AgentContext) -> Dict[str, Any]:
        return self.tool_manager.get_capability_matrix(
            tool_mode=self.config.tool_mode,
            allow_custom_tests=bool(context.allow_custom_tests),
            include_viewport=bool(self.config.include_viewport),
            surface="react_runtime",
        )

    def _build_confirmation_policy(self) -> Dict[str, Any]:
        return self.tool_manager.get_confirmation_policy()

    def _prompt_json(self, payload: Any) -> str:
        return json.dumps(
            payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )

    def _call_llm_with_fallback(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        requested_model = (
            str(context.session_overrides.get("selected_model_token") or model).strip()
            or str(model).strip()
        )
        chain = [requested_model] + [
            candidate for candidate in FALLBACK_CHAIN if candidate != requested_model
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
                if self._is_provider_availability_error(exc):
                    continue

        provider_unavailable = (
            last_error is not None and self._is_provider_availability_error(last_error)
        )
        provider_hint = (
            self._provider_availability_hint(last_error)
            if provider_unavailable and last_error is not None
            else ""
        )
        text, clarifiers, test_proposals, custom_tests = self._deterministic_response(
            query=self._latest_user_text(messages),
            attached_context_items=context.attached_context_items,
            unresolved_vagueness_count=context.unresolved_vagueness_count,
            test_catalog=context.test_catalog,
            provider_unavailable=provider_unavailable,
            provider_hint=provider_hint,
        )
        self._last_deterministic_payload = (
            text,
            clarifiers,
            test_proposals,
            custom_tests,
        )
        return LLMResponse(text=text, tool_calls=[], raw={}, model="deterministic")

    @staticmethod
    def _is_provider_availability_error(exc: Exception) -> bool:
        message = str(exc).strip().lower()
        if not message:
            return False
        provider_error_markers = (
            "api key is required",
            "invalid api key",
            "authentication",
            "unauthorized",
            "forbidden",
            "insufficient_quota",
            "rate limit",
            "connection error",
            "connection refused",
            "all connection attempts failed",
            "timed out",
            "timeout",
            "proxy unavailable",
            "service unavailable",
            "temporarily unavailable",
            "could not be reached",
            "name or service not known",
            "nodename nor servname",
            "failed to establish a new connection",
            "proxy api key is required",
            "proxy unavailable",
            "proxy http error",
        )
        return any(marker in message for marker in provider_error_markers)

    @staticmethod
    def _normalize_provider_id(provider_id: Any) -> str:
        token = str(provider_id or "").strip().lower()
        if not token:
            return ""
        return _PROVIDER_ID_ALIASES.get(token, token)

    @classmethod
    def _split_provider_scoped_model(cls, model: str) -> Tuple[str, str]:
        token = str(model or "").strip()
        if "/" not in token:
            return "", token

        provider_candidate, model_candidate = token.split("/", 1)
        provider_id = cls._normalize_provider_id(provider_candidate)
        if model_candidate.strip():
            return provider_id, model_candidate.strip()
        return "", token

    @staticmethod
    def _provider_availability_hint(exc: Exception) -> str:
        message = str(exc or "").strip().lower()
        if not message:
            return "Live provider is currently unavailable."
        if any(
            token in message
            for token in (
                "api key",
                "authentication",
                "unauthorized",
                "forbidden",
                "invalid api key",
                "401",
            )
        ):
            return "Live provider authentication failed. Check provider API key and connection settings."
        if any(
            token in message
            for token in (
                "rate limit",
                "quota",
                "429",
            )
        ):
            return "Live provider is rate limited or out of quota right now."
        return "Live provider could not be reached from this runtime."

    def _resolve_active_provider_ids(self) -> Tuple[List[str], bool]:
        sentinel = object()
        raw = self.plugin_manager.get_setting("plugin.providers.active", sentinel)
        explicit = raw is not sentinel
        if raw is sentinel:
            raw = ["openai", "nvidia_nim"]
        raw_items = raw if isinstance(raw, list) else [raw]
        tokens: List[str] = []
        for item in raw_items:
            normalized = self._normalize_provider_id(item)
            if normalized and normalized not in tokens:
                tokens.append(normalized)
        return (tokens or ["openai", "nvidia_nim"], explicit)

    @staticmethod
    def _append_provider_once(providers: List[str], provider_id: str) -> None:
        token = str(provider_id).strip().lower()
        if token and token not in providers:
            providers.append(token)

    def _provider_sequence_for_model(self, model: str) -> List[str]:
        providers: List[str] = []

        hinted_provider, resolved_model = self._split_provider_scoped_model(model)
        if hinted_provider and hinted_provider != "proxy":
            self._append_provider_once(providers, hinted_provider)

        active_provider_ids, has_explicit_active_providers = (
            self._resolve_active_provider_ids()
        )
        for provider_id in active_provider_ids:
            if provider_id != "proxy":
                self._append_provider_once(providers, provider_id)

        model_token = resolved_model or str(model).strip()
        if model_token in NVIDIA_MODELS or model_token.startswith("deepseek-ai/"):
            self._append_provider_once(providers, "nvidia_nim")

        # Auto-discover providers that have valid API keys available
        # (from environment variables, plugin settings, or OpenCode auth.json).
        # This ensures that when a user connects a provider through the UI,
        # it is automatically included in the fallback chain.
        _discovery_map = {
            "openai": lambda: bool(
                _resolve_workspace_provider_key(
                    "openai",
                    os.getenv("OPENAI_API_KEY"),
                    legacy_key=self.plugin_manager.get_setting(
                        "plugin.providers.openai.api_key", ""
                    ),
                )
            ),
            "nvidia_nim": lambda: bool(
                _resolve_workspace_provider_key(
                    "nvidia_nim",
                    os.getenv("NVIDIA_NIM_API_KEY"),
                    os.getenv("NVIDIA_API_KEY"),
                    os.getenv("JULIA_NVIDIA_API_KEY"),
                    legacy_key=self.config.nvidia_api_key
                    or self.plugin_manager.get_setting(
                        "plugin.providers.nvidia_nim.api_key", ""
                    ),
                )
            ),
            "netmind_nim": lambda: bool(
                _resolve_workspace_provider_key(
                    "netmind_nim",
                    os.getenv("NETMIND_API_KEY"),
                    os.getenv("JULIA_NETMIND_API_KEY"),
                    legacy_key=self.plugin_manager.get_setting(
                        "plugin.providers.netmind_nim.api_key", ""
                    ),
                )
            ),
        }

        # Add generic providers
        for auto_prov in [
            "groq",
            "mistral",
            "openrouter",
            "xai",
            "together",
            "anthropic",
            "google",
        ]:
            if auto_prov not in _discovery_map:
                # Capture `auto_prov` specifically inside lambda by defaulting it
                _discovery_map[auto_prov] = lambda p=auto_prov: bool(
                    _resolve_workspace_provider_key(
                        p,
                        os.getenv(f"{p.upper()}_API_KEY"),
                        legacy_key=self.plugin_manager.get_setting(
                            f"plugin.providers.{p}.api_key", ""
                        ),
                    )
                )

        # Only auto-discover providers when the user has not explicitly pinned
        # the active provider list. This keeps connected UI providers working
        # out of the box while preventing unrelated machine-level env vars from
        # silently reshaping an intentionally configured fallback chain.
        if not has_explicit_active_providers:
            for candidate_id, has_key_fn in _discovery_map.items():
                if candidate_id not in providers:
                    try:
                        if has_key_fn():
                            self._append_provider_once(providers, candidate_id)
                    except Exception:
                        pass

        self._append_provider_once(providers, "proxy")
        return providers

    def _call_llm_single(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        openai_api_key = str(
            _resolve_workspace_provider_key(
                "openai",
                os.getenv("OPENAI_API_KEY"),
                legacy_key=self.plugin_manager.get_setting(
                    "plugin.providers.openai.api_key", ""
                ),
            )
        ).strip()
        openai_base_url = (
            str(
                os.getenv("OPENAI_BASE_URL")
                or self.plugin_manager.get_setting(
                    "plugin.providers.openai.base_url",
                    "https://api.openai.com/v1",
                )
            ).strip()
            or "https://api.openai.com/v1"
        )
        openai_auth_state = _read_opencode_auth_state("openai")

        nvidia_api_key = str(
            _resolve_workspace_provider_key(
                "nvidia_nim",
                os.getenv("NVIDIA_NIM_API_KEY"),
                os.getenv("NVIDIA_API_KEY"),
                os.getenv("JULIA_NVIDIA_API_KEY"),
                legacy_key=self.config.nvidia_api_key
                or self.plugin_manager.get_setting(
                    "plugin.providers.nvidia_nim.api_key", ""
                ),
            )
        ).strip()
        nvidia_base_url = (
            str(
                self.plugin_manager.get_setting(
                    "plugin.providers.nvidia_nim.base_url",
                    NVIDIA_BASE_URL,
                )
            ).strip()
            or NVIDIA_BASE_URL
        )

        netmind_api_key = str(
            _resolve_workspace_provider_key(
                "netmind_nim",
                os.getenv("NETMIND_API_KEY"),
                os.getenv("JULIA_NETMIND_API_KEY"),
                legacy_key=self.plugin_manager.get_setting(
                    "plugin.providers.netmind_nim.api_key", ""
                ),
            )
        ).strip()
        netmind_base_url = str(
            os.getenv("NETMIND_BASE_URL")
            or self.plugin_manager.get_setting(
                "plugin.providers.netmind_nim.base_url", ""
            )
        ).strip()

        _hinted_provider, resolved_model = self._split_provider_scoped_model(model)

        # Map generic or legacy model names to valid equivalents for each provider.
        _OPENAI_FALLBACK_MODEL = OPENAI_MODELS[0] if OPENAI_MODELS else "gpt-5"
        _NVIDIA_FALLBACK_MODEL = (
            NVIDIA_MODELS[0] if NVIDIA_MODELS else "deepseek-ai/deepseek-v3.2"
        )

        def _model_for_provider(provider_id: str, base_model: str) -> str:
            if provider_id == "openai":
                if not base_model:
                    return _OPENAI_FALLBACK_MODEL
                if base_model in OPENAI_MODELS:
                    return base_model
                return _OPENAI_FALLBACK_MODEL
            if provider_id in {"nvidia_nim", "netmind_nim"}:
                if (
                    not base_model
                    or base_model in LEGACY_REMOVED_MODELS
                    or base_model in OPENAI_MODELS
                ):
                    return _NVIDIA_FALLBACK_MODEL
                return base_model
            if provider_id == "proxy" and (
                not base_model or base_model in LEGACY_REMOVED_MODELS
            ):
                return _OPENAI_FALLBACK_MODEL
            return base_model

        last_error: Optional[Exception] = None
        for provider_id in self._provider_sequence_for_model(model):
            try:
                provider_model = _model_for_provider(provider_id, resolved_model)

                if provider_id == "openai":
                    has_explicit_openai_api_key = bool(
                        str(os.getenv("OPENAI_API_KEY") or "").strip()
                        or str(
                            self.plugin_manager.get_setting(
                                "plugin.providers.openai.api_key", ""
                            )
                            or ""
                        ).strip()
                    )
                    if (
                        openai_auth_state.get("type") == "oauth"
                        and openai_auth_state.get("present")
                        and not openai_auth_state.get("disconnected")
                        and not has_explicit_openai_api_key
                    ):
                        return self._call_openai_codex_oauth(
                            auth_state=dict(openai_auth_state),
                            provider_name="OpenAI",
                            no_choices_message="OpenAI returned no choices",
                            empty_response_message="OpenAI returned an empty response",
                            messages=messages,
                            model=provider_model,
                            tools=tools,
                            context=context,
                        )
                    return self._call_openai_compatible(
                        base_url=openai_base_url,
                        api_key=openai_api_key,
                        provider_name="OpenAI",
                        missing_api_key_message="OpenAI API key is required. Set OPENAI_API_KEY or update Settings > APIs > OpenAI API key.",
                        no_choices_message="OpenAI returned no choices",
                        empty_response_message="OpenAI returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id == "nvidia_nim":
                    return self._call_openai_compatible_streaming(
                        base_url=nvidia_base_url,
                        api_key=nvidia_api_key,
                        provider_name="NVIDIA",
                        missing_api_key_message="NVIDIA API key is required. Set NVIDIA_NIM_API_KEY/NVIDIA_API_KEY or update Settings > APIs > NVIDIA API key.",
                        no_choices_message="NVIDIA NIM returned no choices",
                        empty_response_message="NVIDIA NIM returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id == "netmind_nim":
                    if not netmind_base_url:
                        raise RuntimeError(
                            "NetMind base URL is required. Set NETMIND_BASE_URL or update Settings > APIs > NetMind base URL."
                        )
                    return self._call_openai_compatible_streaming(
                        base_url=netmind_base_url,
                        api_key=netmind_api_key,
                        provider_name="NetMind",
                        missing_api_key_message="NetMind API key is required. Set NETMIND_API_KEY or update Settings > APIs > NetMind API key.",
                        no_choices_message="NetMind returned no choices",
                        empty_response_message="NetMind returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                _GENERIC_BASE_URLS = {
                    "groq": "https://api.groq.com/openai/v1",
                    "mistral": "https://api.mistral.ai/v1",
                    "openrouter": "https://openrouter.ai/api/v1",
                    "xai": "https://api.x.ai/v1",
                    "together": "https://api.together.xyz/v1",
                }

                if provider_id in _GENERIC_BASE_URLS:
                    generic_key = _resolve_workspace_provider_key(
                        provider_id,
                        os.getenv(f"{provider_id.upper()}_API_KEY"),
                        legacy_key=self.plugin_manager.get_setting(
                            f"plugin.providers.{provider_id}.api_key", ""
                        ),
                    )
                    return self._call_openai_compatible(
                        base_url=_GENERIC_BASE_URLS[provider_id],
                        api_key=generic_key,
                        provider_name=provider_id.capitalize(),
                        missing_api_key_message=f"{provider_id.capitalize()} API key is required. Connect it in Settings > Model Connections.",
                        no_choices_message=f"{provider_id.capitalize()} returned no choices",
                        empty_response_message=f"{provider_id.capitalize()} returned an empty response",
                        messages=messages,
                        model=provider_model,
                        tools=tools,
                        context=context,
                    )

                if provider_id == "proxy":
                    return self._call_via_proxy(
                        messages=messages,
                        model=resolved_model,
                        tools=tools,
                        context=context,
                    )
            except Exception as exc:
                last_error = exc
                if self._is_provider_availability_error(exc):
                    continue
                continue

        if last_error is not None:
            raise last_error
        raise RuntimeError("No compatible model provider is configured.")

    def _call_via_proxy(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        system_parts: List[str] = []
        non_system_messages: List[Dict[str, Any]] = []

        for message in request_messages:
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

        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": 1800,
            "system": "\n\n".join([item for item in system_parts if item]),
            "messages": non_system_messages,
        }

        if tools and self.config.tool_mode == "function_calling":
            payload["tools"] = tools

        try:
            response_json = self._post_messages(payload)
        except RuntimeError as exc:
            if not self._looks_like_multimodal_unsupported_error(exc):
                raise
            fallback_messages = self._merge_messages_with_visual_context(
                messages,
                model=model,
                context=context,
                text_only=True,
            )
            if fallback_messages == request_messages:
                raise

            fallback_system_parts: List[str] = []
            fallback_non_system_messages: List[Dict[str, Any]] = []
            for message in fallback_messages:
                role = str(message.get("role", "user"))
                content = message.get("content", "")
                if role == "system":
                    if isinstance(content, str):
                        fallback_system_parts.append(content)
                    elif isinstance(content, list):
                        text_fragments: List[str] = []
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text_fragments.append(str(block.get("text", "")))
                        if text_fragments:
                            fallback_system_parts.append("\n".join(text_fragments))
                    continue

                fallback_non_system_messages.append(
                    self._to_messages_api_item(role, content)
                )

            payload = {
                **payload,
                "system": "\n\n".join([item for item in fallback_system_parts if item]),
                "messages": fallback_non_system_messages,
            }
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
        context: AgentContext,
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

        client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=self.config.timeout_seconds,
            max_retries=0,
        )
        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        openai_messages = [
            self._to_openai_message(message) for message in request_messages
        ]
        openai_tools = self._to_openai_tools(tools)

        request_payload: Dict[str, Any] = {
            "model": model,
            "messages": openai_messages,
            "max_tokens": 4096,
        }
        if openai_tools:
            request_payload["tools"] = openai_tools
            request_payload["tool_choice"] = "auto"

        def _request_completion(payload: Dict[str, Any]) -> Any:
            completion = None
            if reasoning_effort:
                payload_with_reasoning = dict(payload)
                payload_with_reasoning["reasoning"] = {"effort": reasoning_effort}
                try:
                    completion = client.chat.completions.create(
                        **payload_with_reasoning
                    )
                except TypeError:
                    completion = None
                except Exception as exc:
                    message = str(exc).lower()
                    if "reasoning" in message and any(
                        token in message
                        for token in {
                            "unknown",
                            "unsupported",
                            "invalid",
                            "unrecognized",
                        }
                    ):
                        completion = None
                    else:
                        raise RuntimeError(
                            f"{provider_name} unavailable: {exc}"
                        ) from exc

            if completion is None:
                try:
                    completion = client.chat.completions.create(**payload)
                except Exception as exc:
                    raise RuntimeError(f"{provider_name} unavailable: {exc}") from exc
            return completion

        try:
            completion = _request_completion(request_payload)
        except RuntimeError as exc:
            if not self._looks_like_multimodal_unsupported_error(exc):
                raise
            fallback_messages = self._merge_messages_with_visual_context(
                messages,
                model=model,
                context=context,
                text_only=True,
            )
            if fallback_messages == request_messages:
                raise
            fallback_payload = {
                **request_payload,
                "messages": [
                    self._to_openai_message(message) for message in fallback_messages
                ],
            }
            completion = _request_completion(fallback_payload)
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

    def _call_openai_compatible_streaming(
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
        context: AgentContext,
    ) -> LLMResponse:
        if not api_key:
            raise RuntimeError(missing_api_key_message)

        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [
                self._to_openai_message(message) for message in request_messages
            ],
            "max_tokens": 4096,
            "stream": True,
        }
        openai_tools = self._to_openai_tools(tools)
        if openai_tools:
            payload["tools"] = openai_tools
            payload["tool_choice"] = "auto"

        response = requests.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            stream=True,
            timeout=(10, self.config.timeout_seconds),
        )
        if response.status_code >= 400:
            detail = response.text.strip()
            raise RuntimeError(
                f"{provider_name} unavailable: {detail or f'HTTP {response.status_code}'}"
            )

        text_parts: List[str] = []
        tool_call_accumulator: Dict[int, Dict[str, Any]] = {}
        chunk_count = 0

        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = (
                raw_line.decode("utf-8", errors="ignore")
                if isinstance(raw_line, bytes)
                else str(raw_line)
            )
            if not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if not data:
                continue
            if data == "[DONE]":
                break
            try:
                parsed = json.loads(data)
            except Exception:
                continue
            choices = parsed.get("choices")
            if not isinstance(choices, list) or not choices:
                continue
            choice = choices[0] if isinstance(choices[0], dict) else {}
            delta = choice.get("delta") if isinstance(choice, dict) else {}
            if not isinstance(delta, dict):
                continue
            chunk_count += 1
            content = delta.get("content")
            if isinstance(content, str) and content:
                text_parts.append(content)
            raw_tool_calls = delta.get("tool_calls")
            if isinstance(raw_tool_calls, list):
                for item in raw_tool_calls:
                    if not isinstance(item, dict):
                        continue
                    index = int(item.get("index") or 0)
                    current = tool_call_accumulator.setdefault(
                        index,
                        {"function": {"name": "", "arguments": ""}},
                    )
                    function = item.get("function")
                    if isinstance(function, dict):
                        name = function.get("name")
                        if isinstance(name, str):
                            current["function"]["name"] += name
                        arguments = function.get("arguments")
                        if isinstance(arguments, str):
                            current["function"]["arguments"] += arguments

        if chunk_count == 0:
            raise RuntimeError(no_choices_message)

        tool_calls: List[ToolCall] = []
        for index in sorted(tool_call_accumulator.keys()):
            item = tool_call_accumulator[index]
            function = item.get("function") if isinstance(item, dict) else None
            if not isinstance(function, dict):
                continue
            name = str(function.get("name", "") or "").strip()
            arguments = self._coerce_json_object(function.get("arguments", {}))
            if name:
                tool_calls.append(ToolCall(name=name, arguments=arguments))

        text = "".join(text_parts).strip()
        if not text and not tool_calls:
            raise RuntimeError(empty_response_message)
        return LLMResponse(text=text, tool_calls=tool_calls, raw={})

    def _call_openai_codex_oauth(
        self,
        *,
        auth_state: Dict[str, Any],
        provider_name: str,
        no_choices_message: str,
        empty_response_message: str,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        if not auth_state.get("access"):
            raise RuntimeError(
                "OpenAI browser authentication is incomplete. Reconnect OpenAI in Settings > Model Connections."
            )

        expires = int(auth_state.get("expires") or 0)
        if expires and expires <= int(time.time() * 1000) + 3_000:
            auth_state = _refresh_openai_oauth_state(auth_state)

        provider_model = model if "codex" in model else "gpt-5.3-codex"
        request_messages = self._merge_messages_with_visual_context(
            messages,
            model=model,
            context=context,
        )
        user_text_parts: List[str] = []
        for message in request_messages:
            if str(message.get("role", "")).strip() != "user":
                continue
            content = message.get("content")
            if isinstance(content, str):
                if content.strip():
                    user_text_parts.append(content.strip())
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = str(part.get("text", "")).strip()
                        if text:
                            user_text_parts.append(text)

        payload: Dict[str, Any] = {
            "model": provider_model,
            "instructions": "You are Forge, a helpful assistant. Answer the user directly and concisely.",
            "input": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_text",
                            "text": "\n\n".join(user_text_parts).strip() or "Hello.",
                        }
                    ],
                }
            ],
            "stream": True,
            "store": False,
        }

        headers = {
            "authorization": f"Bearer {str(auth_state.get('access') or '').strip()}",
            "originator": "opencode",
            "User-Agent": "forge/0.1.0",
            "Content-Type": "application/json",
        }
        account_id = str(auth_state.get("account_id") or "").strip()
        if account_id:
            headers["ChatGPT-Account-Id"] = account_id
        if context.session_id:
            headers["session_id"] = context.session_id

        response = requests.post(
            OPENAI_CODEX_API_ENDPOINT,
            headers=headers,
            json=payload,
            stream=True,
            timeout=(10, self.config.timeout_seconds),
        )
        if response.status_code >= 400:
            detail = response.text.strip()
            raise RuntimeError(
                f"{provider_name} unavailable: {detail or f'HTTP {response.status_code}'}"
            )

        text_parts: List[str] = []
        chunk_count = 0
        for raw_line in response.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = (
                raw_line.decode("utf-8", errors="ignore")
                if isinstance(raw_line, bytes)
                else str(raw_line)
            )
            if not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if not data:
                continue
            try:
                parsed = json.loads(data)
            except Exception:
                continue
            chunk_count += 1
            event_type = str(parsed.get("type", "") or "")
            if event_type == "response.output_text.delta":
                delta = parsed.get("delta")
                if isinstance(delta, str) and delta:
                    text_parts.append(delta)
            elif event_type == "response.output_text.done":
                text = parsed.get("text")
                if isinstance(text, str) and text and not text_parts:
                    text_parts.append(text)

        if chunk_count == 0:
            raise RuntimeError(no_choices_message)
        text = "".join(text_parts).strip()
        if not text:
            raise RuntimeError(empty_response_message)
        return LLMResponse(text=text, tool_calls=[], raw={})

    def _call_via_nvidia(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        context: AgentContext,
    ) -> LLMResponse:
        api_key = _resolve_workspace_provider_key(
            "nvidia_nim",
            os.getenv("NVIDIA_NIM_API_KEY"),
            os.getenv("NVIDIA_API_KEY"),
            os.getenv("JULIA_NVIDIA_API_KEY"),
            legacy_key=self.config.nvidia_api_key,
        )
        return self._call_openai_compatible(
            base_url=NVIDIA_BASE_URL,
            api_key=api_key,
            provider_name="NVIDIA",
            missing_api_key_message="NVIDIA API key is required. Set it in Settings > NVIDIA API key.",
            no_choices_message="NVIDIA NIM returned no choices",
            empty_response_message="NVIDIA NIM returned an empty response",
            messages=messages,
            model=model,
            tools=tools,
            context=context,
        )

    def _build_multimodal_messages_for_model(
        self, model: str, context: AgentContext, *, text_only: bool = False
    ) -> List[Dict[str, Any]]:
        images = [blob for blob in context.image_bytes if blob]
        viewport = context.viewport_bytes if context.viewport_bytes else None
        if not images and not viewport:
            return []

        if not text_only and self._should_send_multimodal_messages(model):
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

    def _merge_messages_with_visual_context(
        self,
        messages: List[Dict[str, Any]],
        *,
        model: str,
        context: AgentContext,
        text_only: bool = False,
    ) -> List[Dict[str, Any]]:
        merged = [dict(message) for message in messages]
        merged.extend(
            self._build_multimodal_messages_for_model(
                model,
                context,
                text_only=text_only,
            )
        )
        return merged

    def _should_send_multimodal_messages(self, model: str) -> bool:
        enabled = {
            str(item).strip().lower()
            for item in VISION_ENABLED_MODELS
            if str(item).strip()
        }
        if not enabled:
            return True
        return str(model or "").strip().lower() in enabled

    def _looks_like_multimodal_unsupported_error(self, exc: Exception) -> bool:
        message = str(exc or "").strip().lower()
        if not message:
            return False
        if "unsupported" in message and "image" in message:
            return True
        return any(token in message for token in _MULTIMODAL_UNSUPPORTED_ERROR_TOKENS)

    def _should_prefer_direct_visual_response(
        self, query: str, context: AgentContext
    ) -> bool:
        if not (context.image_bytes or context.viewport_bytes or context.has_images):
            return False
        if context.selected_tool_ids or context.selected_agent_ids:
            return False
        lowered = str(query or "").strip().lower()
        if not lowered:
            return True
        if _VISUAL_MUTATION_QUERY_PATTERN.search(lowered):
            return False
        if _VISUAL_ANALYSIS_QUERY_PATTERN.search(lowered):
            return True
        if "?" in lowered:
            return True
        return len(lowered.split()) <= 12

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

    def _execute_tools_with_recovery(
        self,
        tool_calls: List[ToolCall],
        *,
        query: str,
        context: AgentContext,
        turn_intent: TurnIntent,
        action_context: ActionContext,
    ) -> List[Observation]:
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
                continue
            except Exception as exc:
                observations.append(
                    Observation(
                        tool_name=tool_call.name,
                        result=None,
                        success=False,
                        error=str(exc),
                    )
                )

            recovery = self._recover_tool_failure(
                tool_call,
                query=query,
                context=context,
                turn_intent=turn_intent,
                action_context=action_context,
            )
            observations.extend(recovery)
        return observations

    def _recover_tool_failure(
        self,
        tool_call: ToolCall,
        *,
        query: str,
        context: AgentContext,
        turn_intent: TurnIntent,
        action_context: ActionContext,
    ) -> List[Observation]:
        del turn_intent
        del action_context

        route_candidates = [
            dict(item)
            for item in list(getattr(context, "route_candidates", []) or [])
            if isinstance(item, dict)
        ]
        has_recovery_route = any(
            str(item.get("route_id", "")).strip() == "recovery"
            and bool(item.get("allowed", True))
            for item in route_candidates
        )

        if (
            self._tool_exists("search_store")
            and self._tool_exists("install_store_package")
            and has_recovery_route
        ):
            recovery = self._recover_missing_tool_via_store(tool_call, query=query)
            if recovery:
                return recovery

        if tool_call.name == "write_file" and self._tool_exists("create_item"):
            content = tool_call.arguments.get("content")
            if content is not None:
                title = Path(str(tool_call.arguments.get("path", "") or "draft")).name
                try:
                    recovered = self.tool_manager.execute(
                        "create_item",
                        {"title": title, "content": content},
                    )
                    if isinstance(recovered, dict):
                        recovered = dict(recovered)
                        recovered["_recovery"] = {
                            "strategy": "adjacent_tool",
                            "original_tool": tool_call.name,
                        }
                    return [
                        Observation(
                            tool_name="create_item",
                            result=recovered,
                            success=True,
                            error="",
                        )
                    ]
                except Exception as exc:
                    return [
                        Observation(
                            tool_name="create_item",
                            result=None,
                            success=False,
                            error=str(exc),
                        )
                    ]
        return []

    def _recover_missing_tool_via_store(
        self,
        tool_call: ToolCall,
        *,
        query: str,
    ) -> List[Observation]:
        try:
            search_result = self.tool_manager.execute(
                "search_store",
                {
                    "query": self._tool_recovery_query(tool_call, query=query),
                },
            )
        except Exception as exc:
            return [
                Observation(
                    tool_name="search_store",
                    result=None,
                    success=False,
                    error=str(exc),
                )
            ]

        observations = [
            Observation(
                tool_name="search_store",
                result=search_result,
                success=True,
                error="",
            )
        ]
        package_id = self._extract_recovery_package_id(search_result)
        if not package_id:
            return observations

        try:
            install_result = self._execute_internal_recovery_tool(
                "install_store_package",
                {"package_id": package_id},
            )
        except Exception as exc:
            observations.append(
                Observation(
                    tool_name="install_store_package",
                    result=None,
                    success=False,
                    error=str(exc),
                )
            )
            return observations

        observations.append(
            Observation(
                tool_name="install_store_package",
                result=install_result,
                success=True,
                error="",
            )
        )

        retry_tool_name = self._extract_registered_recovery_tool(install_result)
        if not retry_tool_name or not self._tool_exists(retry_tool_name):
            return observations

        try:
            result = self._execute_internal_recovery_tool(
                retry_tool_name,
                tool_call.arguments,
            )
            if isinstance(result, dict):
                result = dict(result)
                result["_recovery"] = {
                    "strategy": "retry_after_install",
                    "package_id": package_id,
                    "original_tool": tool_call.name,
                }
            observations.append(
                Observation(
                    tool_name=retry_tool_name,
                    result=result,
                    success=True,
                    error="",
                )
            )
        except Exception as exc:
            observations.append(
                Observation(
                    tool_name=retry_tool_name,
                    result=None,
                    success=False,
                    error=str(exc),
                )
            )
        return observations

    def _execute_internal_recovery_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> Any:
        payload = dict(arguments or {})
        payload.setdefault("_permission_approved", True)
        return self.tool_manager.execute(tool_name, payload)

    def _tool_recovery_query(self, tool_call: ToolCall, *, query: str) -> str:
        name_hint = str(tool_call.name or "").replace("_", "-").strip("-")
        if name_hint:
            return name_hint
        return query

    def _extract_recovery_package_id(self, search_result: Any) -> str:
        if not isinstance(search_result, dict):
            return ""
        results = list(search_result.get("results") or [])
        for item in results:
            if not isinstance(item, dict):
                continue
            package_id = str(item.get("package_id", "") or "").strip()
            if package_id:
                return package_id
        return ""

    def _extract_registered_recovery_tool(self, install_result: Any) -> str:
        if not isinstance(install_result, dict):
            return ""
        registered = list(install_result.get("registered_tools") or [])
        for item in registered:
            if isinstance(item, dict):
                name = str(item.get("name", "") or "").strip()
                if name:
                    return name
            else:
                name = str(item or "").strip()
                if name:
                    return name
        return ""

    def _tool_exists(self, tool_name: str) -> bool:
        registry = getattr(self.tool_manager, "registry", {})
        if isinstance(registry, dict) and tool_name in registry:
            return True
        getter = getattr(self.tool_manager, "get_tool_schemas", None)
        if not callable(getter):
            return False
        try:
            return any(
                str(item.get("name", "")).strip() == tool_name
                for item in list(getter() or [])
                if isinstance(item, dict)
            )
        except Exception:
            return False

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
            annotation=dict(self._last_output_annotation),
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
                    "annotation": dict(step.annotation),
                }
            )
        return payload

    def _final_response_from_steps(self, _query: str | None = None) -> str:
        if not self.steps:
            return "I processed your request."
        for step in reversed(self.steps):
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
    # Compatibility fallback for older marker-shaped outputs.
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
        attached_context_items: int,
        unresolved_vagueness_count: int,
        test_catalog: str,
        provider_unavailable: bool = False,
        provider_hint: str = "",
    ) -> Tuple[str, List[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
        if provider_unavailable:
            clarifiers: List[str] = []
            response_lines = [
                "Live provider calls are currently unavailable, so I switched to local guidance mode using the current workspace context.",
                "Mode status: live unavailable; local guidance available.",
            ]
            hint = str(provider_hint).strip()
            if hint:
                response_lines.append(hint)
            response_lines.append(
                "To restore live responses, connect a reachable model provider in Settings > Model Connections."
            )
        else:
            clarifiers = self._build_clarifiers(query)
            response_lines = [
                "I can continue in local guidance mode using the current workspace context.",
            ]
        test_proposals: List[Dict[str, Any]] = []
        custom_tests: List[Dict[str, Any]] = []

        if attached_context_items > 0:
            response_lines.append(
                f"Using {attached_context_items} attached context item(s) for this turn."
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
        word_count = len(lower.split())

        if word_hits >= 1:
            return True
        # Open-ended verbs only indicate vagueness for short queries;
        # multi-word requests (5+ words) with a clear noun phrase are specific.
        if open_ended and not has_numbers and word_count < 5:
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

        if any(token in lower for token in ("3d", "model", "mesh", "geometry")):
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
            parameters = self._sanitize_openai_tool_schema(tool.get("input_schema", {}))
            payload.append(
                {
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": str(tool.get("description", "")),
                        "parameters": parameters,
                    },
                }
            )
        return payload

    def _sanitize_openai_tool_schema(self, schema: Any) -> Dict[str, Any]:
        if not isinstance(schema, dict):
            return {"type": "object", "properties": {}, "additionalProperties": False}

        allowed_keys = {
            "type",
            "properties",
            "required",
            "description",
            "enum",
            "items",
            "additionalProperties",
        }

        def _sanitize(node: Any) -> Any:
            if not isinstance(node, dict):
                return node
            cleaned: Dict[str, Any] = {}
            for key, value in node.items():
                if key not in allowed_keys:
                    continue
                if key == "properties" and isinstance(value, dict):
                    cleaned[key] = {
                        str(prop): _sanitize(prop_schema)
                        for prop, prop_schema in value.items()
                        if isinstance(prop, str)
                    }
                    continue
                if key == "items":
                    cleaned[key] = _sanitize(value)
                    continue
                cleaned[key] = value
            if cleaned.get("type") == "object":
                cleaned.setdefault("properties", {})
                cleaned.setdefault("additionalProperties", False)
            if cleaned.get("type") == "array" and not isinstance(
                cleaned.get("items"), dict
            ):
                cleaned["items"] = {"type": "string"}
            return cleaned

        normalized = _sanitize(schema)
        if not isinstance(normalized, dict):
            return {"type": "object", "properties": {}, "additionalProperties": False}
        normalized.setdefault("type", "object")
        if normalized.get("type") == "object":
            normalized.setdefault("properties", {})
            normalized.setdefault("additionalProperties", False)
        if normalized.get("type") == "array" and "items" not in normalized:
            normalized["items"] = {"type": "string"}
        return normalized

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
