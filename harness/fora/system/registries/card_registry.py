"""Registry for UI card renderers."""

from __future__ import annotations

from .base_registry import BaseRegistry


class CardRegistry(BaseRegistry[type]):
    """Stores card widget classes."""
