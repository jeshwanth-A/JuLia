"""Schema helpers for tool definitions."""

from __future__ import annotations

import copy
from typing import Any, Dict, List

from tools.contracts import ToolDefinition


def build_tool_schemas(tools: List[ToolDefinition]) -> List[Dict[str, Any]]:
    schemas: List[Dict[str, Any]] = []
    for tool in tools:
        properties: Dict[str, Any] = {}
        required: List[str] = []
        for name, schema in tool.parameters.items():
            properties[name] = schema.to_json_schema()
            if schema.required:
                required.append(name)
        tool_type = getattr(getattr(tool, "tool_type", None), "value", getattr(tool, "tool_type", None))
        interaction_type = getattr(
            getattr(tool, "interaction_type", None), "value", getattr(tool, "interaction_type", None)
        )
        enabled = getattr(tool, "enabled", True)
        if isinstance(enabled, str):
            enabled = enabled.strip().lower() not in ("false", "0", "no", "")
        else:
            enabled = bool(enabled)
        schemas.append(
            {
                "name": tool.name,
                "description": tool.description,
                "tool_type": str(tool_type or "system"),
                "interaction_type": str(interaction_type or "toggle"),
                "enabled": enabled,
                "parameters": copy.deepcopy(getattr(tool, "parameter_values", None) or {}),
                "input_schema": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            }
        )
    return schemas
