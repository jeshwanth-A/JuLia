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


def coerce_token_usage(source: Any) -> tuple[int, int]:
    """Extract (input_tokens, output_tokens) from SDK objects or usage dicts."""

    def _as_int(value: Any) -> int:
        try:
            return max(0, int(value or 0))
        except (TypeError, ValueError):
            return 0

    if source is None:
        return 0, 0

    data: Any = source
    if hasattr(source, "model_dump"):
        try:
            data = source.model_dump()
        except Exception:
            data = source
    elif hasattr(source, "to_dict"):
        try:
            data = source.to_dict()
        except Exception:
            data = source

    usage: Any = data
    if isinstance(data, dict):
        nested = data.get("usage")
        if isinstance(nested, dict):
            usage = nested
        else:
            usage = data
    elif not isinstance(data, dict):
        usage = {
            "prompt_tokens": getattr(source, "prompt_tokens", None),
            "completion_tokens": getattr(source, "completion_tokens", None),
            "input_tokens": getattr(source, "input_tokens", None),
            "output_tokens": getattr(source, "output_tokens", None),
            "input": getattr(source, "input", None),
            "output": getattr(source, "output", None),
        }

    if not isinstance(usage, dict):
        return 0, 0

    input_tokens = (
        usage.get("prompt_tokens")
        if usage.get("prompt_tokens") is not None
        else usage.get("input_tokens")
        if usage.get("input_tokens") is not None
        else usage.get("input")
        if usage.get("input") is not None
        else 0
    )
    output_tokens = (
        usage.get("completion_tokens")
        if usage.get("completion_tokens") is not None
        else usage.get("output_tokens")
        if usage.get("output_tokens") is not None
        else usage.get("output")
        if usage.get("output") is not None
        else 0
    )
    return _as_int(input_tokens), _as_int(output_tokens)


@dataclass
class LLMResponse:
    """Normalized response from any provider."""

    text: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0

    def __post_init__(self) -> None:
        if (not self.input_tokens and not self.output_tokens) and self.raw:
            prompt, completion = coerce_token_usage(self.raw)
            self.input_tokens = int(prompt or 0)
            self.output_tokens = int(completion or 0)


@dataclass
class ProviderCredentials:
    """Resolved credentials for a provider."""

    api_key: str = ""
    base_url: str = ""
    auth_type: str = "api"
    access_token: str = ""
    refresh_token: str = ""
    expires: int = 0
    account_id: str = ""
    is_connected: bool = False
    is_disconnected: bool = False


@dataclass
class ProviderHealth:
    """Soft provider health information."""

    ok: bool
    status: str = "unknown"
    provider_id: str = ""
    details: Dict[str, Any] = field(default_factory=dict)


class ProviderAdapter(ABC):
    """Abstract interface for LLM provider adapters."""

    provider_id: str
    display_name: str

    @abstractmethod
    def call(
        self,
        *,
        messages: List[Dict[str, Any]],
        model: str,
        tools: List[Dict[str, Any]],
        timeout_seconds: int = 60,
        session_id: str = "",
    ) -> LLMResponse:
        """Execute a chat completion request."""

    @abstractmethod
    def resolve_credentials(self) -> ProviderCredentials:
        """Resolve credentials through the workspace cascade."""

    def health_check(self) -> ProviderHealth:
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
        return True

    def default_model(self) -> str:
        return ""

    def list_models(self) -> List[str]:
        return []
