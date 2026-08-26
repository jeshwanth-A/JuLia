"""Registry for routing strategies."""

from __future__ import annotations

from .base_registry import BaseRegistry


class RouterRegistry(BaseRegistry[type]):
    """Stores router strategy classes."""
