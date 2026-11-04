"""Shared data types and constants for the ReAct agent runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import math
import os
import re

from agents.providers.base import LLMResponse, ToolCall
from system.contracts.runtime_axes_v1 import (
    capability_selection_to_execution_mode,
    control_policy_to_query_mode,
    normalize_agent_structure_mode,
    normalize_capability_selection,
    normalize_continuation_mode,
    normalize_control_policy,
)
from system.kernel.query_scope import normalize_access_scope, normalize_memory_scope

DEFAULT_PROXY_URL = "http://localhost:8080"
DEFAULT_PROXY_MODEL = "gpt-5"
DEFAULT_PROXY_API_KEY = str(
    os.getenv("JULIA_PROXY_API_KEY") or os.getenv("PROXY_API_KEY") or ""
).strip()
DEFAULT_NVIDIA_API_KEY = ""
ANTIGRAVITY_MODELS: List[str] = []
VISION_ENABLED_MODELS: set[str] = set()

VISUAL_MUTATION_QUERY_PATTERN = re.compile(
    r"\b(build|implement|edit|write|save|create|generate|modify|update|change|fix|patch|refactor|run|execute|commit|apply|delete|remove|export)\b",
    re.IGNORECASE,
)
VISUAL_ANALYSIS_QUERY_PATTERN = re.compile(
    r"\b(what(?:'s|\s+is)|describe|explain|summari[sz]e|analy[sz]e|inspect|identify|read|ocr|transcribe|solve|understand|interpret|tell\s+me|what\s+do\s+you\s+see)\b",
    re.IGNORECASE,
)
MULTIMODAL_UNSUPPORTED_ERROR_TOKENS = (
    "image",
    "vision",
    "multimodal",
    "image_url",
    "unsupported content type",
    "does not support images",
    "media type",
)
NAME_MEMORY_PATTERN = re.compile(
    (
        r"\b(?:i am|i'm|my name is|call me|"
        r"user(?:'s)? name is|user name is|"
        r"you told me (?:your|my) name is)\s+"
        r"([A-Za-z][A-Za-z .'-]{0,60})"
    ),
    re.IGNORECASE,
)
WORK_MODES = {"build", "plan"}
VAGUE_WORDS = {
    "something", "anything", "good", "nice", "better", "best", "maybe",
    "somehow", "kind of", "sort of", "around", "etc", "whatever", "cool",
}

TAG_KEYWORDS = {
    "image": "image", "photo": "image", "visual": "image", "3d": "3d",
    "model": "3d", "mesh": "3d", "geometry": "3d", "draw": "sketch",
    "sketch": "sketch", "style": "style", "material": "material",
    "color": "style", "reference": "context", "file": "context",
    "test": "test", "stress": "test", "load": "test", "stability": "test",
    "impact": "test", "physics": "test",
}


def normalize_work_mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    return token if token in WORK_MODES else "build"


def normalize_query_mode(value: Any) -> str:
    return control_policy_to_query_mode(value)


def normalize_execution_mode(value: Any) -> str:
    return capability_selection_to_execution_mode(
        normalize_capability_selection(None, legacy_execution_mode=value)
    )


def normalize_taskation_mode(value: Any) -> str:
    return normalize_agent_structure_mode(value)


def first_present(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def truthy_flag(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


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
    work_mode: str = "build"
    agent_mode: str = "build"
    capability_selection: List[str] = field(default_factory=lambda: ["use_existing_tools", "create_tools"])
    control_policy: str = "forge_chooses"
    continuation_mode: str = "reply_once"
    execution_mode: str = "dynamic_both"
    query_mode: str = "forge_choose"
    taskation_mode: str = "single_agent"
    session_overrides: Dict[str, Any] = field(default_factory=dict)
    captured_turn_context: Dict[str, Any] = field(default_factory=dict)
    attached_context_items: int = 0
    unresolved_vagueness_count: int = 0
    test_catalog: str = ""
    allow_custom_tests: bool = False
    attachment_paths: List[str] = field(default_factory=list)
    attachment_documents: List[Dict[str, Any]] = field(default_factory=list)
    attachment_annotations: List[Dict[str, Any]] = field(default_factory=list)
    image_bytes: List[bytes] = field(default_factory=list)
    has_images: bool = False
    viewport_widget: Any = None
    viewport_bytes: bytes = b""
    personalization: Optional[Any] = None
    selected_tool_ids: List[str] = field(default_factory=list)
    selected_agent_ids: List[str] = field(default_factory=list)
    selected_file_refs: List[str] = field(default_factory=list)
    selected_program_refs: List[str] = field(default_factory=list)
    route_candidates: List[Dict[str, Any]] = field(default_factory=list)
    proposal_selection: Dict[str, Any] = field(default_factory=dict)
    execution_scope: Dict[str, Any] = field(default_factory=dict)
    response_interaction: Dict[str, Any] = field(default_factory=dict)
    response_interaction_state: Dict[str, Any] = field(default_factory=dict)
    continuation: Dict[str, Any] = field(default_factory=dict)
    memory_context_bundle: Dict[str, Any] = field(default_factory=dict)
    memory_context_error: Dict[str, Any] = field(default_factory=dict)
    turn_intent: Dict[str, Any] = field(default_factory=dict)
    capability_snapshot: Dict[str, Any] = field(default_factory=dict)
    serious_mission: Dict[str, Any] = field(default_factory=dict)
    action_class: str = ""
    hierarchy_instructions: str = ""
    hierarchy_internal_turn: bool = False
    multi_agent_parent_run_id: str = ""
    multi_agent_child_task_id: str = ""
    multi_agent_child_role: str = ""
    multi_agent_spawn_depth: int = 0
    super_multi_agent_parent_run_id: str = ""
    super_multi_agent_command_id: str = ""
    super_multi_agent_owner_id: str = ""
    super_multi_agent_child_task_id: str = ""
    super_multi_agent_child_role: str = ""
    super_multi_agent_spawn_depth: int = 0

    @classmethod
    def from_legacy(cls, **kwargs: Any) -> "AgentContext":
        attachment_paths = kwargs.get("attachment_paths")
        if not isinstance(attachment_paths, list):
            attachment_paths = []
        attachment_documents = kwargs.get("attachment_documents")
        if not isinstance(attachment_documents, list):
            attachment_documents = []
        attachment_annotations = kwargs.get("attachment_annotations")
        if not isinstance(attachment_annotations, list):
            attachment_annotations = []

        raw_images = kwargs.get("image_bytes")
        image_bytes: List[bytes] = []
        if isinstance(raw_images, list):
            for blob in raw_images:
                if isinstance(blob, (bytes, bytearray)):
                    image_bytes.append(bytes(blob))

        has_images = truthy_flag(kwargs.get("has_images", False)) or bool(image_bytes)
        raw_session_overrides = kwargs.get("session_overrides")
        session_overrides = (
            dict(raw_session_overrides)
            if isinstance(raw_session_overrides, dict)
            else {}
        )
        captured_turn_context = (
            dict(kwargs.get("captured_turn_context"))
            if isinstance(kwargs.get("captured_turn_context"), dict)
            else {}
        )
        work_mode = normalize_work_mode(
            kwargs.get("work_mode")
            or kwargs.get("agent_mode")
            or session_overrides.get("work_mode")
            or session_overrides.get("agent_mode")
            or captured_turn_context.get("work_mode")
            or captured_turn_context.get("agent_mode")
        )
        capability_selection = normalize_capability_selection(
            first_present(
                kwargs.get("capability_selection"),
                session_overrides.get("capability_selection"),
                captured_turn_context.get("capability_selection"),
            ),
            legacy_execution_mode=(
                kwargs.get("execution_mode")
                or session_overrides.get("execution_mode")
                or captured_turn_context.get("execution_mode")
            ),
        )
        execution_mode = capability_selection_to_execution_mode(capability_selection)
        control_policy = normalize_control_policy(
            kwargs.get("control_policy")
            or session_overrides.get("control_policy")
            or captured_turn_context.get("control_policy")
            or kwargs.get("query_mode")
            or session_overrides.get("query_mode")
            or captured_turn_context.get("query_mode")
        )
        query_mode = control_policy_to_query_mode(control_policy)
        continuation_mode = normalize_continuation_mode(
            kwargs.get("continuation_mode")
            or session_overrides.get("continuation_mode")
            or captured_turn_context.get("continuation_mode")
        )
        taskation_mode = normalize_taskation_mode(
            kwargs.get("taskation_mode")
            or session_overrides.get("taskation_mode")
            or captured_turn_context.get("taskation_mode")
        )
        session_overrides["work_mode"] = work_mode
        session_overrides["agent_mode"] = work_mode
        session_overrides["capability_selection"] = list(capability_selection)
        session_overrides["control_policy"] = control_policy
        session_overrides["continuation_mode"] = continuation_mode
        session_overrides["execution_mode"] = execution_mode
        session_overrides["query_mode"] = query_mode
        session_overrides["taskation_mode"] = taskation_mode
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
            work_mode=work_mode,
            agent_mode=work_mode,
            capability_selection=list(capability_selection),
            control_policy=control_policy,
            continuation_mode=continuation_mode,
            execution_mode=execution_mode,
            query_mode=query_mode,
            taskation_mode=taskation_mode,
            session_overrides=session_overrides,
            captured_turn_context=captured_turn_context,
            attached_context_items=_safe_int(
                kwargs.get(
                    "attached_context_items", kwargs.get("attached_visions_count", 0)
                )
                or 0
            ),
            unresolved_vagueness_count=_safe_int(
                kwargs.get("unresolved_vagueness_count", 0) or 0
            ),
            test_catalog=str(kwargs.get("test_catalog", "") or ""),
            allow_custom_tests=truthy_flag(kwargs.get("allow_custom_tests", False)),
            attachment_paths=[str(item) for item in attachment_paths],
            attachment_documents=[
                dict(item) for item in attachment_documents if isinstance(item, dict)
            ],
            attachment_annotations=[
                dict(item) for item in attachment_annotations if isinstance(item, dict)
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
            selected_file_refs=[
                str(item).strip()
                for item in list(kwargs.get("selected_file_refs") or [])
                if str(item).strip()
            ],
            selected_program_refs=[
                str(item).strip()
                for item in list(kwargs.get("selected_program_refs") or [])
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
            memory_context_bundle=(
                dict(kwargs.get("memory_context_bundle"))
                if isinstance(kwargs.get("memory_context_bundle"), dict)
                else {}
            ),
            memory_context_error=(
                dict(kwargs.get("memory_context_error"))
                if isinstance(kwargs.get("memory_context_error"), dict)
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
            serious_mission=(
                dict(kwargs.get("serious_mission"))
                if isinstance(kwargs.get("serious_mission"), dict)
                else {}
            ),
            action_class=str(kwargs.get("action_class", "") or ""),
            hierarchy_instructions=str(
                kwargs.get("hierarchy_instructions")
                or session_overrides.get("hierarchy_instructions")
                or captured_turn_context.get("hierarchy_instructions")
                or ""
            ),
            hierarchy_internal_turn=truthy_flag(
                kwargs.get("hierarchy_internal_turn")
                or session_overrides.get("hierarchy_internal_turn")
                or captured_turn_context.get("hierarchy_internal_turn")
            ),
            multi_agent_parent_run_id=str(
                kwargs.get("multi_agent_parent_run_id", "") or ""
            ),
            multi_agent_child_task_id=str(
                kwargs.get("multi_agent_child_task_id", "") or ""
            ),
            multi_agent_child_role=str(kwargs.get("multi_agent_child_role", "") or ""),
            multi_agent_spawn_depth=max(
                0, _safe_int(kwargs.get("multi_agent_spawn_depth", 0) or 0)
            ),
            super_multi_agent_parent_run_id=str(
                kwargs.get("super_multi_agent_parent_run_id", "") or ""
            ),
            super_multi_agent_command_id=str(
                kwargs.get("super_multi_agent_command_id", "") or ""
            ),
            super_multi_agent_owner_id=str(
                kwargs.get("super_multi_agent_owner_id", "") or ""
            ),
            super_multi_agent_child_task_id=str(
                kwargs.get("super_multi_agent_child_task_id", "") or ""
            ),
            super_multi_agent_child_role=str(
                kwargs.get("super_multi_agent_child_role", "") or ""
            ),
            super_multi_agent_spawn_depth=max(
                0, _safe_int(kwargs.get("super_multi_agent_spawn_depth", 0) or 0)
            ),
        )


@dataclass
class AgentConfig:
    """Configuration for ReactAgent behavior."""

    base_url: str = DEFAULT_PROXY_URL
    active_model: str = DEFAULT_PROXY_MODEL
    api_key: str = field(default=DEFAULT_PROXY_API_KEY, repr=False)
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
        api_key = kwargs.get("api_key")
        if api_key is None or not str(api_key).strip():
            api_key = config.api_key if "base_url" not in kwargs else ""
        config.api_key = str(api_key).strip()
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
        config.auto_test = truthy_flag(
            kwargs.get("auto_test", kwargs.get("agent_auto_test", config.auto_test))
        )
        config.self_correct = truthy_flag(
            kwargs.get(
                "self_correct", kwargs.get("agent_self_correct", config.self_correct)
            )
        )
        config.include_viewport = truthy_flag(
            kwargs.get(
                "include_viewport",
                kwargs.get("agent_include_viewport", config.include_viewport),
            )
        )
        config.summarize_memory = truthy_flag(
            kwargs.get(
                "summarize_memory",
                kwargs.get("agent_summarize_memory", config.summarize_memory),
            )
        )

        def _float_value(primary: str, fallback: str, current: float) -> float:
            value = kwargs.get(primary, kwargs.get(fallback, current))
            try:
                result = float(value)
            except Exception:
                return float(current)
            return result if math.isfinite(result) else float(current)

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
        config.sandbox_allow_network = truthy_flag(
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
class AgentOutput:
    response: str
    clarifying_questions: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    test_proposals: List[Dict[str, Any]] = field(default_factory=list)
    custom_tests: List[Dict[str, Any]] = field(default_factory=list)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    model_used: str = ""
    annotation: Dict[str, Any] = field(default_factory=dict)
    tokens: Dict[str, int] = field(default_factory=lambda: {"input": 0, "output": 0})


__all__ = [
    "ToolCall", "LLMResponse", "Observation", "AgentStep", "AgentContext",
    "AgentConfig", "AgentOutput", "DEFAULT_PROXY_URL", "DEFAULT_PROXY_MODEL",
    "DEFAULT_PROXY_API_KEY", "DEFAULT_NVIDIA_API_KEY", "ANTIGRAVITY_MODELS",
    "VISION_ENABLED_MODELS", "VISUAL_MUTATION_QUERY_PATTERN",
    "VISUAL_ANALYSIS_QUERY_PATTERN", "MULTIMODAL_UNSUPPORTED_ERROR_TOKENS",
    "NAME_MEMORY_PATTERN", "VAGUE_WORDS", "TAG_KEYWORDS",
]
