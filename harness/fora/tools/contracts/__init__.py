"""Canonical tool contracts used by runtime and persistence layers."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from system import ProvenanceMetadata


ToolHandler = Callable[[Dict[str, Any]], Any]


@dataclass
class ParamSchema:
    """Single parameter schema used in tool definitions."""

    type: str = "string"
    description: str = ""
    required: bool = False
    enum: Optional[List[str]] = None
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    default: Any = None
    items: Optional[Dict[str, Any]] = None

    def to_json_schema(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "type": self.type,
            "description": self.description,
        }
        if self.enum:
            payload["enum"] = list(self.enum)
        if self.minimum is not None:
            payload["minimum"] = self.minimum
        if self.maximum is not None:
            payload["maximum"] = self.maximum
        if self.default is not None:
            payload["default"] = deepcopy(self.default)
        if str(self.type).strip().lower() == "array":
            # Gemini's function schema requires an item schema for every array.
            # Keep older callers valid by treating unspecified arrays as string
            # lists; callers with structured arrays can provide ``items``.
            payload["items"] = (
                deepcopy(self.items)
                if isinstance(self.items, dict)
                else {"type": "string"}
            )
        return payload


@dataclass
class OutputSchema:
    """Declares what a tool returns."""

    type: str = "object"
    description: str = ""
    properties: Dict[str, ParamSchema] = field(default_factory=dict)
    mime_type: Optional[str] = None

    def to_json_schema(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "type": self.type,
            "description": self.description,
        }
        if self.properties:
            payload["properties"] = {
                key: schema.to_json_schema() for key, schema in self.properties.items()
            }
        if self.mime_type:
            payload["mime_type"] = self.mime_type
        return payload


@dataclass
class ComputeRequirements:
    """Declares compute resources a tool expects."""

    prefer: str = "cpu"
    node: str = "small"
    memory_mb: int = 512
    timeout_seconds: int = 30
    estimated_cost_usd: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prefer": self.prefer,
            "node": self.node,
            "memory_mb": int(self.memory_mb),
            "timeout_seconds": int(self.timeout_seconds),
            "estimated_cost_usd": float(self.estimated_cost_usd),
        }


@dataclass
class ToolDefinition:
    """Tool metadata and execution callback."""

    name: str
    description: str
    parameters: Dict[str, ParamSchema]
    handler: ToolHandler
    enabled: bool = True
    category: str = "general"
    tool_type: str = "system"
    interaction_type: str = "toggle"
    parameter_values: Dict[str, Any] = field(default_factory=dict)
    requires_model: bool = False
    output_schema: Optional[OutputSchema] = None
    compute: Optional[ComputeRequirements] = None
    is_dynamic: bool = False
    source: str = "builtin"
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(
            created_by="tools.runtime",
            source="builtin",
        )
    )
    project_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


__all__ = [
    "ComputeRequirements",
    "OutputSchema",
    "ParamSchema",
    "ToolDefinition",
    "ToolHandler",
]
