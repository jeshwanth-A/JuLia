"""Schema helpers for tool definitions."""

from __future__ import annotations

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
        schemas.append(
            {
                "name": tool.name,
                "description": tool.description,
                "tool_type": str(getattr(tool, "tool_type", "system") or "system"),
                "interaction_type": str(
                    getattr(tool, "interaction_type", "toggle") or "toggle"
                ),
                "enabled": bool(getattr(tool, "enabled", True)),
                "parameters": dict(getattr(tool, "parameter_values", {}) or {}),
                "input_schema": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            }
        )
    return schemas
