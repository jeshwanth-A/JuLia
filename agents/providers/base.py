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
