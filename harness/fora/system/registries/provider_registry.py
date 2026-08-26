"""Registry for provider backends."""

from __future__ import annotations

from .base_registry import BaseRegistry


class ProviderRegistry(BaseRegistry[type]):
    """Stores LLM provider classes."""
