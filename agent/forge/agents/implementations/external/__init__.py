"""External agent implementations."""

from .base_external_adapter import BaseExternalAdapter
from .codex_adapter import CodexExternalAdapter
from .codex_protocol_service import CodexExternalBrainService
from .reference_adapter import ReferenceExternalAdapter

__all__ = [
    "BaseExternalAdapter",
    "CodexExternalAdapter",
    "CodexExternalBrainService",
    "ReferenceExternalAdapter",
]
