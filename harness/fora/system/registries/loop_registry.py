"""Registry for loop pattern classes."""

from __future__ import annotations

from .base_registry import BaseRegistry


class LoopRegistry(BaseRegistry[type]):
    """Stores reasoning loop classes."""
