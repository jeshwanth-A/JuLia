"""Package installation helpers for ToolManager."""

from __future__ import annotations

from typing import Any, Dict

from .tool_manager import ToolManager


def install_package(manager: ToolManager, args: Dict[str, Any]) -> Dict[str, Any]:
    return manager._handle_install_package(args)
