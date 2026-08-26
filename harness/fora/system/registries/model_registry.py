"""Registry for model classes."""

from __future__ import annotations

from .base_registry import BaseRegistry


class ModelRegistry(BaseRegistry[type]):
    """Stores parametric model classes."""
