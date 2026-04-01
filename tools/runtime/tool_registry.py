"""Tool registry helper functions."""

from __future__ import annotations

from typing import Dict, List

from tools.contracts import ToolDefinition


def register_tool(registry: Dict[str, ToolDefinition], tool: ToolDefinition) -> None:
    registry[tool.name] = tool


def unregister_tool(registry: Dict[str, ToolDefinition], name: str) -> None:
    registry.pop(name, None)


def set_tool_enabled(
    registry: Dict[str, ToolDefinition], name: str, enabled: bool
) -> None:
    tool = registry.get(name)
    if tool is not None:
        tool.enabled = bool(enabled)


def get_enabled_tools(registry: Dict[str, ToolDefinition]) -> List[ToolDefinition]:
    return [tool for tool in registry.values() if tool.enabled]
