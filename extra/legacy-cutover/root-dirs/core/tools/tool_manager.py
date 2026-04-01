"""Compatibility wrapper for ToolManager tools move."""

from __future__ import annotations

from tools.contracts import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
)
from tools.runtime import tool_manager as _runtime_tool_manager

SAFE_PACKAGE_NAME_PATTERN = _runtime_tool_manager.SAFE_PACKAGE_NAME_PATTERN
ToolManager = _runtime_tool_manager.ToolManager
_FallbackBuilder = _runtime_tool_manager._FallbackBuilder
_FallbackModel = _runtime_tool_manager._FallbackModel
_SimpleParam = _runtime_tool_manager._SimpleParam
_slugify = _runtime_tool_manager._slugify

# Keep module-level objects addressable for legacy monkeypatch paths.
subprocess = _runtime_tool_manager.subprocess
request = _runtime_tool_manager.request

__all__ = [
    "ToolManager",
    "ToolDefinition",
    "ParamSchema",
    "OutputSchema",
    "ComputeRequirements",
    "SAFE_PACKAGE_NAME_PATTERN",
    "_slugify",
    "_SimpleParam",
    "_FallbackModel",
    "_FallbackBuilder",
]
