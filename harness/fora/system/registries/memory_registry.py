"""Registry for memory strategies."""

from __future__ import annotations

from .base_registry import BaseRegistry


class MemoryRegistry(BaseRegistry[type]):
    """Stores memory strategy classes."""
