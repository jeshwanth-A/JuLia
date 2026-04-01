"""Compatibility wrapper for ToolManager package split."""

from __future__ import annotations

from tools.contracts import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
)

from .tools.tool_manager import (
    SAFE_PACKAGE_NAME_PATTERN,
    ToolManager,
    _FallbackBuilder,
    _FallbackModel,
    _SimpleParam,
    _slugify,
)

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
