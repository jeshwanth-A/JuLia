"""Builtin tool registration helpers."""

from __future__ import annotations

from .tool_manager import ToolManager


def register_builtin_tools(manager: ToolManager) -> None:
    manager.register_builtin_tools()
