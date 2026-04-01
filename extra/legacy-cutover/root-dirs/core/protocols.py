"""Formal plugin protocols for plugin authors and internal loaders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from system.registries.tool_registry import ToolRegistry


@dataclass(frozen=True)
class PluginMetadata:
    """Minimal metadata contract for plugin implementations."""

    id: str
    name: str
    version: str
    type: str
    description: str = ""


@runtime_checkable
class PluginProtocol(Protocol):
    """Base plugin protocol contract."""

    def register(self, registry: ToolRegistry) -> None: ...

    def unregister(self) -> None: ...

    def get_metadata(self) -> PluginMetadata: ...


__all__ = ["PluginMetadata", "PluginProtocol"]
