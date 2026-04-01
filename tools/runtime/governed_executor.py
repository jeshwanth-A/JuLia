"""Execution-scope-aware tool executor."""

from __future__ import annotations

from typing import Any, Dict


class GovernedToolExecutor:
    """Apply the current execution scope before dispatching a tool."""

    def __init__(self, tool_manager: Any) -> None:
        self.tool_manager = tool_manager

    def execute(self, name: str, args: Dict[str, Any]) -> Any:
        scope = None
        getter = getattr(self.tool_manager, "get_execution_scope", None)
        if callable(getter):
            scope = getter()
        tool_name = str(name or "").strip()
        if scope is not None and not scope.is_tool_allowed(tool_name):
            raise RuntimeError(
                f"Tool '{tool_name}' is outside the approved execution scope."
            )
        executor = getattr(self.tool_manager, "_execute_unguarded", None)
        if not callable(executor):
            raise RuntimeError("Tool manager is missing its guarded execution delegate.")
        return executor(tool_name, dict(args or {}))


__all__ = ["GovernedToolExecutor"]
