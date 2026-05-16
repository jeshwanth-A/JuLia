# Phase 2 Design Doc — runtime_agent.py Decomposition + Provider Extraction

> **Status:** Architecture-only. No code changes.
> **Source:** `agents/implementations/react/runtime_agent.py` (4287 lines, 169KB)
> **Target:** Split into 8 react modules + 7 provider package files. Facade under 400 lines.
> **Predecessor:** Phase 1 (tool_manager.py mixin split) — uses the same mixin pattern.

---

## 1. Current State Inventory

`runtime_agent.py` contains 10 distinct responsibility domains in one file:

| Domain | Lines | Methods |
|--------|-------|---------|
| Provider constants + auth I/O | L1–278 | 8 free functions, 12 constants |
| Data types | L284–664 | 7 dataclasses |
| Initialization + wiring | L666–875 | `__init__`, `bind_runtime`, `update_config`, `reset`, plugin mgmt |
| Adapter contract | L956–1090 | `get_settings_schema`, `get_manifest`, `get_health`, etc. |
| ReAct loop | L1094–1307 | `respond()` + intent/policy orchestration |
| Policy / deterministic responses | L1309–1527 | Action context, meta responses, confirmation |
| Inventory pre-routing | L1529–1872 | Kernel + legacy inventory patterns |
| Prompt building | L1877–2176 | 12 prompt block methods |
| LLM dispatch + providers | L2178–3255 | Provider sequencing, 5 call methods, multimodal |
| Tool execution + recovery | L3339–3688 | Extract, execute, recover, project state |
| Output shaping + fallback | L3735–4287 | Build output, parse blocks, deterministic, utilities |

---

## 2. Split Architecture

### 2.1 Pattern: Mixin Inheritance (react modules) + Composition (providers)

**React modules** use the same mixin pattern as Phase 1's tool_manager.py split:
- Each mixin file defines methods that operate on `self` (a `ReactAgent` instance)
- `ReactAgent` inherits from all mixins
- No new classes, no delegation objects — just organized method groups
- Import compatibility preserved: `from agents.implementations.react.runtime_agent import ReactAgent` still works

**Provider package** uses composition with an abstract base class:
- `ProviderAdapter` ABC defines the call interface
- Concrete providers are instantiated by `ProviderRegistry`
- `ReactAgent` holds a `ProviderRegistry` instance, calls `registry.call_with_fallback()`

### 2.2 File Map

```
agents/
├── providers/                          # NEW PACKAGE
│   ├── __init__.py                     # Re-exports (~30 lines)
│   ├── base.py                         # ProviderAdapter ABC + ToolCall + LLMResponse (~80 lines)
│   ├── credential_resolver.py          # Auth cascade functions (~170 lines)
│   ├── openai_provider.py              # OpenAI + Codex OAuth provider (~300 lines)
│   ├── nvidia_provider.py              # NVIDIA + generic streaming provider (~180 lines)
│   ├── proxy_provider.py               # Proxy dispatch provider (~170 lines)
│   └── provider_registry.py            # Orchestration, fallback chain, model mapping (~280 lines)
│
├── implementations/
│   └── react/
│       ├── __init__.py                 # Unchanged (re-exports ReactAgent)
│       ├── types.py                    # NEW: Dataclasses + patterns (~400 lines)
│       ├── prompt_builder.py           # NEW: PromptBuilderMixin (~280 lines)
│       ├── observation_handler.py      # NEW: ObservationHandlerMixin (~380 lines)
│       ├── react_loop.py              # NEW: ReactLoopMixin (~300 lines)
│       ├── runtime_agent.py           # SHRUNK: ReactAgent facade (~350 lines)
│       └── react_agent.py             # Unchanged (compatibility shim)
```

---

## 3. Provider Package Design

### 3.1 `agents/providers/base.py` — Core Types + Abstract Interface

```python
"""Core types and abstract interface for LLM provider adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class ToolCall:
    """A tool invocation extracted from an LLM response."""
    name: str
    arguments: Dict[str, Any]


@dataclass
class LLMResponse:
    """Normalized response from any provider."""
    text: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)
    model: str = ""


@dataclass
class ProviderCredentials:
    """Resolved credentials for a provider."""
    api_key: str = ""
    base_url: str = ""
    auth_type: str = "api"          # api | oauth | wellknown
    access_token: str = ""
    refresh_token: str = ""
    expires: int = 0
    account_id: str = ""
    is_connected: bool = False
    is_disconnected: bool = False


@dataclass
class ProviderHealth:
    """Health probe result for a provider."""
    ok: bool
    status: str = "unknown"         # ready | degraded | unavailable | no_credentials | disconnected
    provider_id: str = ""
    details: Dict[str, Any] = field(default_factory=dict)


class ProviderAdapter(ABC):
    """Abstract interface for LLM provider adapters.
    
    Contract:
    - call() accepts OpenAI-format messages and returns a normalized LLMResponse.
    - Providers handle their own message format conversion internally.
    - Providers handle multimodal retry (strip images on unsupported error) internally.
    - Providers MUST raise RuntimeError with descriptive keywords on failure
      (see is_provider_availability_error() in provider_registry).
    - Providers MUST NOT import from agents/implementations/react/.
    """

    provider_id: str            # Canonical ID: "openai", "nvidia_nim", "proxy", etc.
    display_name: str           # Human label: "OpenAI", "NVIDIA", "Proxy"

    @abstractmethod
    def call(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
    ) -> LLMResponse:
        """Execute a chat completion request.
        
        Args:
            messages: OpenAI chat-format messages (system/user/assistant roles).
                      May contain multimodal content blocks (image_url type).
            model: Model identifier (e.g., "gpt-5", "deepseek-ai/deepseek-v3.2").
            tools: OpenAI function-calling format tool definitions.
            timeout_seconds: HTTP request timeout.
            
        Returns:
            LLMResponse with text and/or tool_calls populated.
            
        Raises:
            RuntimeError with keywords matching AVAILABILITY_ERROR_MARKERS
            when the provider is unreachable, unauthenticated, or rate-limited.
        """
        ...

    @abstractmethod
    def resolve_credentials(self) -> ProviderCredentials:
        """Resolve current credentials through the cascade.
        
        Called before each request. Must be safe to call frequently.
        Returns credentials with is_disconnected=True if explicitly disconnected.
        """
        ...

    def health_check(self) -> ProviderHealth:
        """Soft health check (credential presence, not live connectivity)."""
        creds = self.resolve_credentials()
        if creds.is_disconnected:
            return ProviderHealth(
                ok=False, status="disconnected", provider_id=self.provider_id
            )
        if not creds.api_key and not creds.access_token:
            return ProviderHealth(
                ok=False, status="no_credentials", provider_id=self.provider_id
            )
        return ProviderHealth(ok=True, status="ready", provider_id=self.provider_id)

    def supports_model(self, model: str) -> bool:
        """Return whether this provider can serve the given model."""
        return True

    def default_model(self) -> str:
        """Fallback model when the requested model isn't valid for this provider."""
        return ""

    def list_models(self) -> List[str]:
        """Known model identifiers for this provider."""
        return []
```

### 3.2 `agents/providers/credential_resolver.py` — Auth Cascade

Extracted verbatim from `runtime_agent.py` L80–237 plus related constants.

```python
"""Credential resolution cascade for LLM providers.

Resolution order (first non-empty wins):
  1. Explicit environment variable values
  2. OpenCode auth.json entry (user/profiles/local/state/opencode/auth.json)
  3. Plugin settings value (plugin.providers.<id>.api_key)
  4. Legacy fallback value

This module has NO imports from agents/ or tools/.
"""

# Extracted constants
OPENAI_OAUTH_ISSUER: str
OPENAI_OAUTH_CLIENT_ID: str
PROVIDER_ID_ALIASES: Dict[str, str]     # was _PROVIDER_ID_ALIASES
SUPPORTED_PROVIDER_IDS: set[str]        # was _SUPPORTED_PROVIDER_IDS

# Extracted functions (exact current signatures preserved)
def auth_json_path() -> str: ...
def auth_provider_candidates(provider_id: str) -> List[str]: ...
def read_auth_state(provider_id: str) -> Dict[str, Any]: ...
def write_auth_entry(provider_id: str, entry: Dict[str, Any]) -> None: ...
def refresh_openai_oauth(auth_state: Dict[str, Any]) -> Dict[str, Any]: ...
def read_auth_key(provider_id: str) -> str: ...
def resolve_provider_key(
    provider_id: str,
    *env_values: Any,
    legacy_key: Any = "",
) -> str: ...
def normalize_provider_id(provider_id: Any) -> str: ...
```

**Imports:** `json`, `os`, `time`, `requests`, `system.kernel.paths.USER_STATE_ROOT`

### 3.3 `agents/providers/openai_provider.py` — OpenAI Provider

```python
"""OpenAI provider adapter (API key + OAuth/Codex paths)."""

class OpenAIProvider(ProviderAdapter):
    provider_id = "openai"
    display_name = "OpenAI"
    
    MODELS = ["gpt-5", "gpt-5-mini", "gpt-4o"]
    CODEX_API_ENDPOINT = "https://chatgpt.com/backend-api/codex/responses"

    def __init__(self, *, settings_getter: Callable[[str, Any], Any]):
        """
        Args:
            settings_getter: Callable that reads plugin settings.
                             Signature: (key: str, default: Any) -> Any
                             Example: plugin_manager.get_setting
        """
        self._get_setting = settings_getter

    def call(self, *, messages, model, tools, timeout_seconds=60) -> LLMResponse:
        """Route to API key path or OAuth/Codex path based on auth state."""
        ...

    def resolve_credentials(self) -> ProviderCredentials:
        """Resolve from env → auth.json → settings. Detect OAuth vs API key."""
        ...

    # --- Internal methods (moved from ReactAgent) ---
    def _call_api_key(self, ...) -> LLMResponse: ...      # was _call_openai_compatible
    def _call_codex_oauth(self, ...) -> LLMResponse: ...   # was _call_openai_codex_oauth
    def _to_openai_message(self, msg) -> Dict: ...         # was ReactAgent._to_openai_message
    def _to_openai_tools(self, tools) -> List: ...         # was ReactAgent._to_openai_tools
    def _sanitize_tool_schema(self, schema) -> Dict: ...   # was ReactAgent._sanitize_openai_tool_schema

    def supports_model(self, model: str) -> bool:
        return model in self.MODELS

    def default_model(self) -> str:
        return self.MODELS[0]  # "gpt-5"

    def list_models(self) -> List[str]:
        return list(self.MODELS)
```

**Imports:** `openai.OpenAI`, `requests`, `.base`, `.credential_resolver`

### 3.4 `agents/providers/nvidia_provider.py` — NVIDIA + Generic Streaming Provider

```python
"""NVIDIA NIM provider and generic OpenAI-compatible streaming provider."""

class NvidiaProvider(ProviderAdapter):
    provider_id = "nvidia_nim"
    display_name = "NVIDIA"
    
    MODELS = [
        "deepseek-ai/deepseek-v3.2", "deepseek-ai/deepseek-v3.1",
        "deepseek-ai/deepseek-r1-distill-llama-8b",
        "deepseek-ai/deepseek-r1-distill-qwen-32b",
        "google/gemma-3-4b-it", "google/gemma-3-12b-it",
        "google/gemma-3-27b-it", "google/gemma-4-31b-it",
    ]
    DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"

    def __init__(self, *, settings_getter: Callable[[str, Any], Any]): ...
    def call(self, *, messages, model, tools, timeout_seconds=60) -> LLMResponse: ...
    def resolve_credentials(self) -> ProviderCredentials: ...

    # Internal: OpenAI-compatible streaming (was _call_openai_compatible_streaming)
    def _call_streaming(self, *, base_url, api_key, messages, model, tools, timeout) -> LLMResponse: ...


class GenericOpenAIProvider(ProviderAdapter):
    """Configurable OpenAI-compatible provider for groq, mistral, openrouter, xai, together, etc."""
    
    KNOWN_BASE_URLS = {
        "groq": "https://api.groq.com/openai/v1",
        "mistral": "https://api.mistral.ai/v1",
        "openrouter": "https://openrouter.ai/api/v1",
        "xai": "https://api.x.ai/v1",
        "together": "https://api.together.xyz/v1",
    }

    def __init__(self, *, provider_id: str, display_name: str,
                 base_url: str, settings_getter: Callable): ...
    def call(self, ...) -> LLMResponse: ...
    def resolve_credentials(self) -> ProviderCredentials: ...
```

**Imports:** `requests`, `json`, `.base`, `.credential_resolver`

Note: `NvidiaProvider._call_streaming` consolidates `_call_openai_compatible_streaming` + the duplicate `_call_via_nvidia`. `GenericOpenAIProvider` reuses the non-streaming OpenAI-compatible call path (can import from `openai_provider` or duplicate the ~80-line method).

### 3.5 `agents/providers/proxy_provider.py` — Proxy Provider

```python
"""Legacy Anthropic-style proxy provider."""

class ProxyProvider(ProviderAdapter):
    provider_id = "proxy"
    display_name = "Proxy"

    def __init__(self, *, base_url: str = "http://localhost:8080",
                 settings_getter: Callable): ...
    def call(self, *, messages, model, tools, timeout_seconds=60) -> LLMResponse: ...
    def resolve_credentials(self) -> ProviderCredentials: ...

    # Internal (moved from ReactAgent)
    def _post_messages(self, payload) -> Dict: ...           # was ReactAgent._post_messages
    def _extract_response_payload(self, payload) -> Tuple: ...  # was ReactAgent._extract_response_payload
    def _to_messages_api_item(self, role, content) -> Dict: ... # was ReactAgent._to_messages_api_item
```

**Imports:** `json`, `.base`, `.credential_resolver`, `system.kernel.http_client`

### 3.6 `agents/providers/provider_registry.py` — Provider Orchestration

```python
"""Provider registry: sequencing, fallback chain, model mapping, and availability detection."""

FALLBACK_CHAIN = ["gpt-5", "gpt-5-mini"]
LEGACY_REMOVED_MODELS = {"gpt-5.4", "gpt-5.3-codex", "gpt-5.3-codex-spark"}

# Error markers for fallback chain decisions
AVAILABILITY_ERROR_MARKERS = (
    "api key is required", "invalid api key", "authentication",
    "unauthorized", "forbidden", "insufficient_quota", "rate limit",
    "connection error", "connection refused", "timed out", "timeout",
    "proxy unavailable", "service unavailable", "temporarily unavailable",
    # ... full list from current _is_provider_availability_error
)


class ProviderRegistry:
    """Manages provider instances and executes the fallback chain.
    
    Construction:
        registry = ProviderRegistry(settings_getter=plugin_manager.get_setting)
        
    The registry lazily instantiates providers on first use.
    Adding a new provider = create a ProviderAdapter subclass + register it here.
    """

    def __init__(self, *, settings_getter: Callable[[str, Any], Any],
                 proxy_base_url: str = "http://localhost:8080",
                 proxy_api_key: str = ""): ...

    def call_with_fallback(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_overrides: Dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Execute model call with automatic provider fallback.
        
        1. Determine provider sequence for the requested model
        2. Try each provider in sequence
        3. On availability errors, fall through to next provider
        4. On exhaustion, return deterministic fallback (empty text triggers
           deterministic path in react_loop)
           
        Returns:
            LLMResponse from the first successful provider.
            
        Raises:
            RuntimeError if no provider succeeds and the error is not
            an availability error.
        """
        ...

    def provider_sequence_for_model(self, model: str) -> List[str]:
        """Determine ordered provider sequence for a model.
        
        Order:
        1. Provider hinted by model token (e.g., "openai/gpt-5" → openai first)
        2. Explicitly active providers from settings
        3. Model-family inference (NVIDIA models → nvidia_nim)
        4. Auto-discovered providers with valid credentials
        5. Proxy as last resort
        """
        ...

    def resolve_active_provider_ids(self) -> Tuple[List[str], bool]:
        """Read plugin.providers.active setting. Returns (ids, is_explicit)."""
        ...

    def get_provider(self, provider_id: str) -> ProviderAdapter:
        """Get or lazily create a provider instance."""
        ...

    def model_for_provider(self, provider_id: str, base_model: str) -> str:
        """Map a model name to a valid model for a specific provider.
        
        E.g., "gpt-5" on nvidia_nim → "deepseek-ai/deepseek-v3.2"
        """
        ...

    @staticmethod
    def is_availability_error(exc: Exception) -> bool:
        """Check if an exception indicates provider unavailability (should fallback)."""
        ...

    @staticmethod
    def availability_hint(exc: Exception) -> str:
        """Human-readable hint for why a provider is unavailable."""
        ...

    @staticmethod
    def split_provider_scoped_model(model: str) -> Tuple[str, str]:
        """Split "provider/model" into (provider_id, model_name)."""
        ...
```

**Imports:** `.base`, `.credential_resolver`, `.openai_provider`, `.nvidia_provider`, `.proxy_provider`

### 3.7 `agents/providers/__init__.py` — Re-exports

```python
"""LLM provider package for Forge agent runtime."""

from .base import (
    LLMResponse,
    ProviderAdapter,
    ProviderCredentials,
    ProviderHealth,
    ToolCall,
)
from .credential_resolver import (
    read_auth_state,
    resolve_provider_key,
    normalize_provider_id,
)
from .provider_registry import ProviderRegistry

__all__ = [
    "LLMResponse",
    "ProviderAdapter",
    "ProviderCredentials",
    "ProviderHealth",
    "ProviderRegistry",
    "ToolCall",
    "read_auth_state",
    "resolve_provider_key",
    "normalize_provider_id",
]
```

---

## 4. React Module Design

### 4.1 `agents/implementations/react/types.py` — Shared Types

Contains all dataclasses currently in `runtime_agent.py` **except** `ToolCall` and `LLMResponse` (which move to `agents/providers/base.py`).

```python
"""Shared data types for the ReAct agent runtime."""

# Re-export from providers for convenience
from agents.providers.base import ToolCall, LLMResponse

# Defined here:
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
    # ... all fields unchanged from current L307-449
    
    @classmethod
    def from_legacy(cls, **kwargs) -> "AgentContext": ...

@dataclass
class AgentConfig:
    """Configuration for ReactAgent behavior."""
    # ... all fields unchanged from current L452-643
    
    @classmethod
    def from_legacy(cls, **kwargs) -> "AgentConfig": ...

@dataclass
class AgentOutput:
    response: str
    clarifying_questions: List[str] = ...
    tags: List[str] = ...
    test_proposals: List[Dict] = ...
    custom_tests: List[Dict] = ...
    steps: List[Dict] = ...
    model_used: str = ""
    annotation: Dict[str, Any] = ...

# Regex patterns (moved from module-level + class-level constants)
VISUAL_MUTATION_QUERY_PATTERN: re.Pattern
VISUAL_ANALYSIS_QUERY_PATTERN: re.Pattern
MULTIMODAL_UNSUPPORTED_ERROR_TOKENS: tuple
NAME_MEMORY_PATTERN: re.Pattern
VISION_ENABLED_MODELS: set[str]
VAGUE_WORDS: set[str]
TAG_KEYWORDS: Dict[str, str]
```

**Imports:** `dataclasses`, `typing`, `re`, `agents.providers.base`, `system.kernel.query_scope`

### 4.2 `agents/implementations/react/prompt_builder.py` — PromptBuilderMixin

```python
"""System prompt construction for the ReAct agent."""

class PromptBuilderMixin:
    """Mixin providing prompt construction methods.
    
    All methods operate on `self` (a ReactAgent instance).
    Requires self.config, self.tool_manager, self.project_state,
    self.steps, self.vision_context, self.memory.
    """

    def _build_prompt(self, query: str, context: AgentContext) -> List[Dict]: ...
    def _system_prompt(self, context: AgentContext) -> str: ...
    def _system_prompt_blocks(self, context: AgentContext) -> List[str]: ...
    
    # Block builders
    def _identity_prompt_block(self) -> str: ...
    def _personalization_prompt_block(self, context: AgentContext) -> str: ...
    def _capability_prompt_block(self, context: AgentContext) -> str: ...
    def _confirmation_policy_prompt_block(self) -> str: ...
    def _runtime_state_prompt_block(self, context: AgentContext) -> str: ...
    def _attachment_documents_prompt_block(self, context: AgentContext) -> str: ...
    def _visual_attachment_prompt_block(self) -> str: ...
    def _proactive_decision_prompt_block(self) -> str: ...
    def _output_discipline_prompt_block(self) -> str: ...
    def _tool_instruction_text(self) -> str: ...
    
    # Helpers
    def _build_capability_matrix(self, context: AgentContext) -> Dict: ...
    def _build_confirmation_policy(self) -> Dict: ...
    def _prompt_json(self, payload: Any) -> str: ...
```

**Imports:** `json`, `.types`, `system` (vocabulary + schema names + TurnInjectionPayload)

### 4.3 `agents/implementations/react/observation_handler.py` — ObservationHandlerMixin

```python
"""Tool execution, observation management, and recovery logic."""

class ObservationHandlerMixin:
    """Mixin providing tool execution and observation handling.
    
    Requires self.tool_manager, self.project_state, self.config, self.steps.
    """

    # Tool call extraction
    def _extract_tool_calls(self, response: LLMResponse) -> List[ToolCall]: ...
    def _parse_text_tool_calls(self, text: str) -> List[ToolCall]: ...
    
    # Execution
    def _execute_tools(self, tool_calls: List[ToolCall]) -> List[Observation]: ...
    def _execute_tools_with_recovery(
        self, tool_calls, *, query, context, turn_intent, action_context
    ) -> List[Observation]: ...
    
    # Recovery
    def _recover_tool_failure(self, tool_call, *, query, context, turn_intent, action_context) -> List[Observation]: ...
    def _recover_missing_tool_via_store(self, tool_call, *, query) -> List[Observation]: ...
    def _execute_internal_recovery_tool(self, tool_name, arguments) -> Any: ...
    def _tool_recovery_query(self, tool_call, *, query) -> str: ...
    def _extract_recovery_package_id(self, search_result) -> str: ...
    def _extract_registered_recovery_tool(self, install_result) -> str: ...
    def _tool_exists(self, tool_name: str) -> bool: ...
    
    # State updates
    def _update_project_state(self, observations: List[Observation]) -> None: ...
    def _on_parameter_changed(self, name: str, value: Any) -> List[Dict]: ...
    
    # Inventory pre-routing
    def _try_kernel_inventory_pre_route(self, query, *, context) -> Optional[AgentOutput]: ...
    def _try_inventory_pre_route(self, query: str) -> Optional[AgentOutput]: ...
    def _execute_inventory_count(self, query, tool_name, resource_label) -> AgentOutput: ...
    def _execute_inventory_list(self, query, tool_name, resource_label, extra_args) -> AgentOutput: ...
    def _inventory_output_from_single_result(self, query, result) -> AgentOutput: ...
    def _inventory_output_from_batch_result(self, query, result) -> AgentOutput: ...
    
    # Class-level patterns
    _INVENTORY_COUNT_PATTERNS: List[Tuple[re.Pattern, str, str]]
    _INVENTORY_LIST_PATTERNS: List[Tuple[re.Pattern, str, str, Dict]]
```

**Imports:** `re`, `json`, `pathlib`, `.types`, `tools.runtime.tool_manager`

### 4.4 `agents/implementations/react/react_loop.py` — ReactLoopMixin

```python
"""Core ReAct loop: respond(), policy evaluation, and multimodal handling."""

class ReactLoopMixin:
    """Mixin providing the main respond() loop and policy orchestration.
    
    Requires all other mixins to be composed into the same class.
    Requires self.config, self.tool_manager, self.model_router,
    self.memory, self.steps, self.vision_context, self.provider_registry,
    self.turn_intent_resolver, self.inventory_query_service, self.policy_engine.
    """

    def respond(self, query: str, context: AgentContext) -> AgentOutput:
        """Main entry point for the ReAct loop.
        
        Flow:
        1. Clean query, init policy engine from personalization
        2. Resolve turn intent
        3. Check deterministic pre-routes (inventory, meta)
        4. Enter ReAct loop: prompt → LLM call → tool extraction → execution → observe
        5. Build and return AgentOutput
        
        LLM calls go through self.provider_registry.call_with_fallback()
        instead of the old _call_llm_with_fallback / _call_llm_single chain.
        """
        ...

    # Policy / intent helpers
    def _build_action_context(self, query, *, context, turn_intent, tool_calls=None) -> ActionContext: ...
    def _decision_annotation_payload(self, decision, *, turn_intent, action_context) -> Dict: ...
    def _build_output_annotation(self, *, turn_intent, action_context, policy_decision) -> Dict: ...
    def _deterministic_meta_response(self, query, *, context) -> str: ...
    def _deterministic_confirmation_response(self, *, turn_intent, action_context, decision) -> str: ...
    
    # Multimodal
    def _should_prefer_direct_visual_response(self, query, context) -> bool: ...
    def _build_multimodal_messages_for_model(self, model, context, *, text_only=False) -> List[Dict]: ...
    def _merge_messages_with_visual_context(self, messages, *, model, context, text_only=False) -> List[Dict]: ...
    def _should_send_multimodal_messages(self, model: str) -> bool: ...
    def _looks_like_multimodal_unsupported_error(self, exc: Exception) -> bool: ...
```

**Imports:** `.types`, `agents.providers` (ProviderRegistry, LLMResponse), `system` (TurnInjectionPayload, CollaborationPolicy), `system.collaboration.policy_engine`, `system.kernel.turn_intent_resolver`

### 4.5 `agents/implementations/react/runtime_agent.py` — Facade (~350 lines)

```python
"""ReAct agent core — thin facade over split modules + provider package."""

from .types import (
    ToolCall, Observation, AgentStep, AgentContext, AgentConfig,
    LLMResponse, AgentOutput,
)
from .prompt_builder import PromptBuilderMixin
from .observation_handler import ObservationHandlerMixin
from .react_loop import ReactLoopMixin
from agents.providers import ProviderRegistry

# Re-export all types for import compatibility
__all__ = [
    "ReactAgent", "ToolCall", "Observation", "AgentStep",
    "AgentContext", "AgentConfig", "LLMResponse", "AgentOutput",
    # Legacy constants for downstream import compatibility
    "OPENAI_MODELS", "NVIDIA_MODELS", "ALL_MODELS", "FALLBACK_CHAIN",
]

# Constants re-exported from providers for compatibility
from agents.providers.provider_registry import FALLBACK_CHAIN
from agents.providers.openai_provider import OpenAIProvider
from agents.providers.nvidia_provider import NvidiaProvider
OPENAI_MODELS = OpenAIProvider.MODELS
NVIDIA_MODELS = NvidiaProvider.MODELS
ALL_MODELS = OPENAI_MODELS + NVIDIA_MODELS


class ReactAgent(
    PromptBuilderMixin,
    ObservationHandlerMixin,
    ReactLoopMixin,
):
    """ReAct loop agent with configurable tool belt and model routing."""

    adapter: str = "react"

    def __init__(self, config=None, *, tool_manager=None, settings_path=None,
                 project_state=None, memory=None, model_router=None,
                 vision_context=None):
        # ... same init logic, but creates self.provider_registry:
        self.provider_registry = ProviderRegistry(
            settings_getter=self.plugin_manager.get_setting,
            proxy_base_url=self.config.base_url,
            proxy_api_key=self.config.api_key,
        )
        ...

    def bind_runtime(self, **kwargs) -> None: ...
    def update_config(self, **kwargs) -> None: ...
    def reset(self) -> None: ...

    # Plugin management
    def _load_plugins(self) -> None: ...
    def _refresh_loaded_plugins(self) -> None: ...
    def _configure_memory_from_registry(self) -> None: ...
    def _configure_router_from_registry(self) -> None: ...

    # Adapter contract (public API — stays here)
    def run_tool(self, name, arguments) -> Any: ...
    def get_budget_snapshot(self) -> Dict: ...
    def is_native(self) -> bool: ...
    def get_settings_schema(self) -> Dict: ...
    def get_manifest(self) -> AgentAdapterManifest: ...
    def describe_adapter(self) -> Dict: ...
    def validate_settings(self, settings) -> Dict: ...
    def get_health(self) -> AdapterHealth: ...
    def healthcheck(self) -> Dict: ...

    # Output shaping (stays here — called by react_loop.respond())
    def _build_output(self, query, final_text, model_used) -> AgentOutput: ...
    def _steps_to_dict(self) -> List[Dict]: ...
    def _final_response_from_steps(self, query=None) -> str: ...
    def _parse_structured_blocks(self, text) -> Tuple: ...
    def _extract_clarifiers(self, text) -> List[str]: ...
    def _parse_structured_payload(self, lines) -> List[Dict]: ...
    def _parse_legacy_payload(self, text) -> Dict: ...

    # Deterministic fallback
    def _deterministic_response(self, query, ...) -> Tuple: ...
    def _extract_tags(self, query) -> List[str]: ...
    def _looks_vague(self, query) -> bool: ...
    def _build_clarifiers(self, query) -> List[str]: ...
    def _looks_like_test_query(self, query) -> bool: ...
    def _fallback_test_proposal(self, query) -> Dict: ...

    # Utilities
    def _latest_user_text(self, messages) -> str: ...
    def _coerce_json_object(self, value) -> Dict: ...
    def _try_json_load(self, text) -> Any: ...
```

---

## 5. Dependency Rules

### 5.1 Dependency DAG (no cycles allowed)

```
system.kernel.paths
        ↑
credential_resolver.py ←── system.kernel.paths
        ↑
     base.py  (no imports from agents/ or system/)
        ↑
   ┌────┼────────┬──────────────┐
   │    │        │              │
openai  nvidia   proxy    generic
   │    │        │              │
   └────┼────────┴──────────────┘
        ↑
provider_registry.py
        ↑
  ┌─────┤
  │     │
types.py (re-exports ToolCall, LLMResponse from base.py)
  ↑     ↑
  │   prompt_builder.py
  │     ↑
  │   observation_handler.py
  │     ↑
  │   react_loop.py  ←── provider_registry
  │     ↑
  └── runtime_agent.py (facade)
```

### 5.2 Hard Rules

| Rule | Rationale |
|------|-----------|
| `agents/providers/` MUST NOT import from `agents/implementations/react/` | Providers are upstream of react modules |
| `credential_resolver.py` MUST NOT import from `agents/` | Pure utility with no agent coupling |
| `base.py` MUST NOT import from `system/` | Provider interface is self-contained |
| Providers MUST NOT reference `AgentContext` | React-specific context stays in react modules |
| `prompt_builder.py` MUST NOT import from `agents/providers/` | Prompt building doesn't call providers |
| `observation_handler.py` MUST NOT import from `agents/providers/` | Tool execution doesn't call providers |
| Only `react_loop.py` and `runtime_agent.py` may import `ProviderRegistry` | Single point of provider access |
| `types.py` re-exports `ToolCall` and `LLMResponse` from `base.py` | Import compatibility across both packages |

### 5.3 Where AgentContext Data Goes

Currently `_call_llm_single` receives the full `AgentContext`. In the new design:

| AgentContext field | Used by | Passed how |
|---|---|---|
| `session_overrides.selected_model_token` | `react_loop.respond()` | Extracted before calling registry |
| `session_id` | `OpenAIProvider._call_codex_oauth` | Passed as `session_id` kwarg on `call()` |
| `image_bytes`, `viewport_bytes`, `has_images` | `react_loop._merge_messages_with_visual_context` | Processed in react_loop, feeds into messages |

The `ProviderAdapter.call()` method gets clean `messages` already containing visual content. The only extra kwarg is `session_id` for OAuth providers (optional).

---

## 6. Migration Strategy for Phase 3

### 6.1 Order of Execution

```
Step 1: Create agents/providers/ package (credential_resolver → base → providers → registry)
Step 2: Create types.py (extract dataclasses from runtime_agent.py)
Step 3: Create prompt_builder.py (extract prompt methods)
Step 4: Create observation_handler.py (extract tool execution)
Step 5: Create react_loop.py (extract respond() + policy + multimodal)
Step 6: Shrink runtime_agent.py to facade (add mixin inheritance, delete moved code)
Step 7: Verify all 62 tests pass
Step 8: Manual end-to-end query test
```

### 6.2 Import Compatibility Bridge

During migration, `runtime_agent.py` must re-export everything that downstream code imports:

```python
# These imports MUST continue to work after the split:
from agents.implementations.react.runtime_agent import ReactAgent
from agents.implementations.react.runtime_agent import AgentContext, AgentConfig, AgentOutput
from agents.implementations.react.runtime_agent import ToolCall, Observation, AgentStep, LLMResponse
from agents.implementations.react.runtime_agent import OPENAI_MODELS, NVIDIA_MODELS, ALL_MODELS
from agents.implementations.react.runtime_agent import _resolve_workspace_provider_key  # if used externally
```

### 6.3 Test Changes Expected

- **Zero test file changes** — all behavior is preserved, only internal organization changes
- Tests that monkeypatch `_call_llm_with_fallback` or `_call_llm_single` will need path updates to point at `ProviderRegistry.call_with_fallback` or the specific provider
- Tests that import from `runtime_agent` will work via re-exports

### 6.4 Adding a New Provider After Phase 3

```python
# 1. Create agents/providers/my_provider.py
class MyProvider(ProviderAdapter):
    provider_id = "my_provider"
    display_name = "My Provider"
    
    def call(self, *, messages, model, tools, timeout_seconds=60):
        # ... your API call
        return LLMResponse(text=response_text, tool_calls=parsed_calls)
    
    def resolve_credentials(self):
        key = resolve_provider_key("my_provider", os.getenv("MY_PROVIDER_API_KEY"))
        return ProviderCredentials(api_key=key, is_connected=bool(key))

# 2. Register in provider_registry.py
#    Add to _PROVIDER_FACTORY map and KNOWN_PROVIDERS

# 3. Done. No changes to react modules, runtime_agent, or any other file.
```

---

## 7. Estimated Line Counts

| File | Lines | Domain |
|------|-------|--------|
| `agents/providers/__init__.py` | ~30 | Re-exports |
| `agents/providers/base.py` | ~80 | ABC + ToolCall + LLMResponse |
| `agents/providers/credential_resolver.py` | ~170 | Auth cascade |
| `agents/providers/openai_provider.py` | ~300 | OpenAI API + OAuth/Codex |
| `agents/providers/nvidia_provider.py` | ~180 | NVIDIA streaming + generic |
| `agents/providers/proxy_provider.py` | ~170 | Proxy dispatch |
| `agents/providers/provider_registry.py` | ~280 | Orchestration + fallback |
| `agents/implementations/react/types.py` | ~400 | All dataclasses + patterns |
| `agents/implementations/react/prompt_builder.py` | ~280 | Prompt blocks |
| `agents/implementations/react/observation_handler.py` | ~380 | Tool exec + recovery |
| `agents/implementations/react/react_loop.py` | ~300 | respond() + policy |
| `agents/implementations/react/runtime_agent.py` | ~350 | Facade |
| **Total** | **~2920** | Original: 4287 (~32% reduction from dedup) |

---

## 8. Abort Conditions

| Condition | Action |
|-----------|--------|
| ReAct loop is more coupled to provider internals than this design anticipated | Stop Phase 3, return to Phase 2 for design revision |
| >3 unexpected test failures after Step 7 | Investigate before continuing |
| Circular imports between providers and react modules | Design error — revisit dependency rules |
| >30% of methods can't cleanly assign to one module | Design error — revisit boundaries |
| `ProviderAdapter.call()` needs `AgentContext` directly | Design error — must pass clean data instead |

---

## 9. Phase 3 Done-When Criteria

- [ ] All 62 tests pass
- [ ] `runtime_agent.py` under 400 lines
- [ ] Each provider file under 350 lines
- [ ] Manual query works end-to-end (OpenAI + NVIDIA paths verified)
- [ ] Adding a new provider = create file + register (no react module changes)
- [ ] Zero downstream import breakage (all re-exports in place)
- [ ] `ruff` passes on all new files
