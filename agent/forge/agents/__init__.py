"""Agent contracts and runtime-facing exports."""

from .contracts import (
    AgentAdapterManifest,
    AgentAdapterReference,
    AgentDefinition,
    AgentInstance,
    enforce_child_capability_inheritance,
)
from .implementations import (
    AgentConfig,
    AgentContext,
    AgentOutput,
    BaseExternalAdapter,
    CodexExternalAdapter,
    CodexExternalBrainService,
    FallbackAdapter,
    FallbackAgentAdapter,
    ReferenceExternalAdapter,
    ReactAgent,
)
from .runtime import (
    AdapterProvider,
    AdapterRegistry,
    AgentAttachmentStore,
    AgentManager,
)

__all__ = [
    "AgentConfig",
    "AgentContext",
    "AgentAdapterManifest",
    "AgentAdapterReference",
    "AdapterProvider",
    "AdapterRegistry",
    "AgentDefinition",
    "AgentAttachmentStore",
    "AgentManager",
    "AgentInstance",
    "AgentOutput",
    "BaseExternalAdapter",
    "CodexExternalAdapter",
    "CodexExternalBrainService",
    "FallbackAdapter",
    "FallbackAgentAdapter",
    "ReferenceExternalAdapter",
    "ReactAgent",
    "enforce_child_capability_inheritance",
]
