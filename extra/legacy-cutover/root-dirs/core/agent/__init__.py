"""Agent package with ReactAgent and compatibility exports."""

from __future__ import annotations

from .legacy import UnifiedWorkflowAgent
from .react_agent import (
    ALL_MODELS,
    ANTIGRAVITY_MODELS,
    DEFAULT_NVIDIA_API_KEY,
    DEFAULT_PROXY_API_KEY,
    DEFAULT_PROXY_MODEL,
    DEFAULT_PROXY_URL,
    AgentConfig,
    AgentContext,
    AgentOutput,
    AgentStep,
    LLMResponse,
    NVIDIA_MODELS,
    Observation,
    ReactAgent,
    ToolCall,
)

__all__ = [
    "ToolCall",
    "Observation",
    "AgentStep",
    "AgentContext",
    "AgentConfig",
    "LLMResponse",
    "AgentOutput",
    "ReactAgent",
    "UnifiedWorkflowAgent",
    "DEFAULT_PROXY_URL",
    "DEFAULT_PROXY_MODEL",
    "DEFAULT_PROXY_API_KEY",
    "DEFAULT_NVIDIA_API_KEY",
    "NVIDIA_MODELS",
    "ANTIGRAVITY_MODELS",
    "ALL_MODELS",
]
