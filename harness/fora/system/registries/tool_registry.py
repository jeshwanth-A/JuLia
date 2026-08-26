"""Tool registry adapter over ToolManager."""

from __future__ import annotations

from typing import Dict, Optional

from tools.contracts import ToolDefinition

from tools.runtime.tool_manager import ToolManager


class ToolRegistry:
    """Registry interface exposed to tool plugins."""

    def __init__(self, manager: ToolManager):
        self.manager = manager

    def register(self, tool: ToolDefinition) -> None:
        self.manager.register(tool)

    def unregister(self, name: str) -> None:
        self.manager.unregister(name)

    def get(self, name: str) -> Optional[ToolDefinition]:
        return self.manager.registry.get(str(name).strip())

    def list_items(self) -> Dict[str, ToolDefinition]:
        return self.manager.registry

    def list_names(self):
        return sorted(self.manager.registry.keys())
