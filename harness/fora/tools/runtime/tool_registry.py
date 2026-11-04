"""Registration, schema, listing, and governance helpers for ToolManager."""

# ruff: noqa: F401
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from dataclasses import dataclass
import fnmatch
import json
import logging
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import uuid
from urllib import parse

from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.compute_bridge import ComputeBridge
from system.kernel.format_adapter import FormatAdapter
from system.kernel.http_client import fetch_url_bytes, validate_http_url
from system.kernel.audit import summarize_for_audit
from system.kernel.query_scope import normalize_access_scope
from system.kernel.project_workspace import list_workspace_files
from system.kernel.scope_tokens import normalize_project_scope_token
from system.kernel.script_forge import ScriptForge
from system.kernel.verification import ResultVerifier
from system.kernel.cost_controller import CostConfig, CostController
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.sandbox import SandboxManager, local_execution_profile_status
from system.settings.settings_registry import SettingsRegistry
from system.contracts.inventory_page_v1 import InventoryPage
from system.contracts.observation_record_v1 import Completeness
from system.contracts.runtime_axes_v1 import normalize_capability_selection
from system.storage.context_store import ContextStore
from system.storage.test_store import TestStore
from system.store.store_client import StoreClient
from tools.vision.media_tools import VisionToolbox
from system import (
    CapabilityEnvelope,
    CapabilityMatrixRecord,
    ConfirmationPolicyRecord,
    ConfirmationRule,
    PHASE1_CRUD_MATRIX_V1,
    PHASE1_OWNERSHIP_RULES_V1,
    ProvenanceMetadata,
    RUNTIME_SCHEMA_NAMES_V1,
    resolve_storage_ownership,
)
from tools.contracts import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
    ToolHandler,
)
from .inventory_tools_v2 import (
    RESOURCE_SPECS,
    aggregate_from_items,
    get_inventory_spec,
    legacy_payload_from_page,
    page_to_v2_payload,
)
from .tool_authority import (
    is_model_prompt_visible_tool,
    is_tool_allowed_by_capability_selection,
    resolve_tool_authority_metadata,
)
from .tool_persistence import ToolPersistence


SAFE_PACKAGE_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
SAFE_SCOPED_NPM_PACKAGE_PATTERN = re.compile(
    r"^@[a-zA-Z0-9][a-zA-Z0-9._-]*/[a-zA-Z0-9][a-zA-Z0-9._-]*$"
)
SAFE_DYNAMIC_TOOL_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{1,128}$")
logger = logging.getLogger(__name__)

VISION_TOOL_NAMES = {
    "create_vision",
    "generate_model",
    "generate_image",
    "capture_viewport",
    "fetch_reference",
    "export_model",
    "promote_item",
    "promote_to_vision",
    "set_parameter",
    "update_vision",
    "update_vision_metadata",
    "get_model_info",
    "register_tool",
    "register_vision_tool",
}

INTERACTION_TYPE_OVERRIDES = {
    "run_script": "choose",
    "search_store": "choose",
    "run_custom_test": "choose",
    "generate_test_code": "choose",
    "export_model": "choose",
}

_INSPECT_ROUTE_TOOL_HINTS = {
    "list_tools",
    "read_file",
    "read",
    "search_items",
    "list_items",
    "get_item",
}
_RECOVERY_ROUTE_TOOL_HINTS = {
    "search_store",
    "install_store_package",
    "register_tool",
}
_LIVE_CREATION_ROUTE_TOOL_HINTS = {
    "run_script",
    "write_file",
    "install_package",
    "register_tool",
    "update_tool",
    "delete_tool",
    "test_tool",
}
_DYNAMIC_BUILDER_TOOL_NAMES = {
    "register_tool",
    "update_tool",
    "delete_tool",
    "test_tool",
}
_DYNAMIC_TOOL_CRUD_QUERY_PATTERN = re.compile(
    r"\b(?:create|build|make|add|register|install|scaffold|wire|edit|update|"
    r"modify|delete|remove|drop|test)\b.{0,80}\btools?\b|"
    r"\btools?\b.{0,80}\b(?:create|build|make|add|register|install|scaffold|"
    r"wire|edit|update|modify|delete|remove|drop|test|crud)\b",
    re.IGNORECASE,
)
_LOCAL_ROUTE_CLASS_HINTS = {
    "meta": "local_inspect",
    "retrieval": "local_inspect",
    "creative": "local_artifact",
    "operational": "local_artifact",
    "destructive": "local_artifact",
    "external": "local_artifact",
}
_READ_ONLY_TOOL_PREFIXES = ("get_", "list_", "read_", "search_", "summarize_")
_ADMINISTRATIVE_TOOL_NAMES = {"spawn_agent"}
_PERMISSION_CONFIRMATION_TOOL_NAMES = {
    "delete_agent",
    "delete_file",
    "delete_item",
    "delete_saved_view",
    "delete_tool",
    "delete_vision",
    "disable_agent",
    "disable_plugin",
    "enable_plugin",
    "fetch_reference",
    "install_package",
    "install_store_package",
    "read_url",
    "register_tool",
    "register_vision_tool",
    "run_custom_test",
    "run_script",
    "spawn_agent",
    "test_tool",
    "toggle_tool",
    "uninstall_plugin",
    "update_setting",
    "update_tool",
    "web_search",
}


def _slugify(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9._-]+", "_", value.strip())
    text = text.strip("._-")
    return text.lower() or "test"


def _truthy_env(name: str) -> bool:
    token = str(os.getenv(name, "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


def _csv_env(name: str) -> set[str]:
    raw = str(os.getenv(name, "")).strip()
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


def _normalize_project_id(project_id: Any) -> Optional[str]:
    return normalize_project_scope_token(project_id)


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _is_safe_package_name(token: str) -> bool:
    if SAFE_PACKAGE_NAME_PATTERN.fullmatch(token):
        return True
    return bool(SAFE_SCOPED_NPM_PACKAGE_PATTERN.fullmatch(token))


@dataclass
class _SimpleParam:
    value: float
    min: Optional[float] = None
    max: Optional[float] = None
    unit: str = "mm"
    description: str = ""


class _FallbackModel:
    def __init__(self):
        self.material = type("_Material", (), {"name": ""})()


class _FallbackBuilder:
    """Lightweight builder used when 3D geometry dependencies are unavailable."""

    def __init__(self):
        self.model = _FallbackModel()
        self._params: Dict[str, _SimpleParam] = {}

    def get_params(self) -> Dict[str, _SimpleParam]:
        return self._params

    def set_param(self, name: str, value: float) -> None:
        if name not in self._params:
            self._params[name] = _SimpleParam(
                value, None, None, "", "Dynamic parameter"
            )
            return
        param = self._params[name]
        candidate = value
        if isinstance(param.min, (int, float)):
            candidate = max(float(param.min), candidate)
        if isinstance(param.max, (int, float)):
            candidate = min(float(param.max), candidate)
        param.value = candidate

    def get_bounding_box(self):
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)

    def get_size(self):
        _minimum, maximum = self.get_bounding_box()
        return maximum

    def export_stl(self, filename: str):
        Path(filename).write_text("Fallback STL export\n", encoding="utf-8")

    def export_step(self, filename: str):
        Path(filename).write_text("Fallback STEP export\n", encoding="utf-8")

    def export_obj(self, filename: str):
        Path(filename).write_text("# Fallback OBJ export\n", encoding="utf-8")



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

class ToolRegistryMixin:
    @property
    def registry(self) -> Dict[str, ToolDefinition]:
        return dict(self._registry)
    def _normalize_tool_type(self, tool: ToolDefinition) -> str:
        token = str(getattr(tool, "tool_type", "") or "").strip().lower()
        if token:
            return token
        if tool.name in VISION_TOOL_NAMES:
            return "vision"
        if str(getattr(tool, "category", "") or "").strip().lower() == "vision":
            return "vision"
        return "system"
    def _normalize_interaction_type(self, tool: ToolDefinition) -> str:
        token = str(getattr(tool, "interaction_type", "") or "").strip().lower()
        if token in {"choose", "configure"}:
            return token
        if token == "toggle":
            if any(schema.enum for schema in tool.parameters.values()):
                return "choose"
            if tool.parameters:
                return "configure"
            return "toggle"
        override = INTERACTION_TYPE_OVERRIDES.get(tool.name)
        if override:
            return override
        if any(schema.enum for schema in tool.parameters.values()):
            return "choose"
        if tool.parameters:
            return "configure"
        return "toggle"
    def _coerce_parameter_value(self, schema: ParamSchema, value: Any) -> Any:
        schema_type = str(schema.type or "string").strip().lower()
        coerced: Any
        if schema_type == "boolean":
            if isinstance(value, bool):
                coerced = value
            elif isinstance(value, (int, float)):
                coerced = bool(value)
            else:
                token = str(value).strip().lower()
                if token in {"1", "true", "yes", "on"}:
                    coerced = True
                elif token in {"0", "false", "no", "off"}:
                    coerced = False
                else:
                    raise ValueError(f"Invalid boolean value '{value}'")
        elif schema_type == "integer":
            coerced = int(value)
        elif schema_type == "number":
            coerced = float(value)
            if not math.isfinite(coerced):
                raise ValueError(f"Non-finite number '{value}' is not allowed")
        elif schema_type == "array":
            if isinstance(value, list):
                coerced = list(value)
            else:
                raise ValueError("Expected array value")
        elif schema_type == "object":
            if isinstance(value, dict):
                coerced = dict(value)
            else:
                raise ValueError("Expected object value")
        else:
            coerced = str(value)

        if schema.enum and coerced not in set(schema.enum) and str(coerced) not in set(schema.enum):
            raise ValueError(
                f"Invalid value '{coerced}' for enum parameter. "
                f"Allowed: {', '.join(schema.enum)}"
            )
        return coerced
    def _parse_param_schema(self, raw_schema: Dict[str, Any]) -> ParamSchema:
        if not isinstance(raw_schema, dict):
            raise ValueError("Parameter schema must be an object")
        param_type = str(raw_schema.get("type", "string") or "string").strip().lower()
        if param_type not in {
            "string",
            "integer",
            "number",
            "boolean",
            "array",
            "object",
        }:
            raise ValueError(f"Unsupported parameter type '{param_type}'")
        enum_values: Optional[List[str]] = None
        raw_enum = raw_schema.get("enum")
        if isinstance(raw_enum, list) and raw_enum:
            enum_values = [str(item) for item in raw_enum]
        minimum_raw = raw_schema.get("minimum")
        maximum_raw = raw_schema.get("maximum")
        minimum = float(minimum_raw) if isinstance(minimum_raw, (int, float)) else None
        maximum = float(maximum_raw) if isinstance(maximum_raw, (int, float)) else None
        raw_items = raw_schema.get("items")
        items = dict(raw_items) if isinstance(raw_items, dict) else None
        return ParamSchema(
            type=param_type,
            description=str(raw_schema.get("description", "") or "").strip(),
            required=bool(raw_schema.get("required", False)),
            enum=enum_values,
            minimum=minimum,
            maximum=maximum,
            default=raw_schema.get("default"),
            items=items,
        )
    def _parse_output_schema(self, raw_schema: Any) -> Optional[OutputSchema]:
        if raw_schema in (None, ""):
            return None
        if not isinstance(raw_schema, dict):
            raise ValueError("output_schema must be an object")
        schema_type = str(raw_schema.get("type", "object")).strip() or "object"
        properties: Dict[str, ParamSchema] = {}
        raw_properties = raw_schema.get("properties", {})
        if isinstance(raw_properties, dict):
            for key, value in raw_properties.items():
                token = str(key).strip()
                if not token:
                    continue
                if not isinstance(value, dict):
                    raise ValueError(
                        f"Output schema property '{token}' must be an object"
                    )
                properties[token] = self._parse_param_schema(value)
        mime_type = raw_schema.get("mime_type")
        return OutputSchema(
            type=schema_type,
            description=str(raw_schema.get("description", "")).strip(),
            properties=properties,
            mime_type=str(mime_type).strip() if mime_type else None,
        )
    def _parse_compute_requirements(
        self,
        raw_compute: Any,
    ) -> Optional[ComputeRequirements]:
        if raw_compute in (None, ""):
            return None
        if not isinstance(raw_compute, dict):
            raise ValueError("compute must be an object")
        prefer = str(raw_compute.get("prefer", "cpu")).strip().lower() or "cpu"
        if prefer not in {"cpu", "gpu"}:
            prefer = "cpu"
        node = str(raw_compute.get("node", "small")).strip().lower() or "small"
        return ComputeRequirements(
            prefer=prefer,
            node=node,
            memory_mb=max(32, int(raw_compute.get("memory_mb", 512) or 512)),
            timeout_seconds=max(
                1,
                int(
                    raw_compute.get("timeout_seconds", self.default_sandbox_timeout)
                    or self.default_sandbox_timeout
                ),
            ),
            estimated_cost_usd=max(
                0.0, float(raw_compute.get("estimated_cost_usd", 0.0) or 0.0)
            ),
        )
    def _default_output_schema(self, tool: ToolDefinition) -> OutputSchema:
        name = str(tool.name).strip()
        if name in {"generate_image", "capture_viewport"}:
            return OutputSchema(
                type="image",
                mime_type="image/png",
                description=f"Image output from {name}",
            )
        if name in {"generate_model", "export_model"}:
            return OutputSchema(
                type="model_3d",
                description=f"3D model output from {name}",
            )
        return OutputSchema(
            type="object",
            description=f"Structured response payload from {name}",
        )
    def _validate_execute_args(
        self,
        tool: ToolDefinition,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        validated: Dict[str, Any] = {}
        for param_name, schema in tool.parameters.items():
            if param_name in payload:
                candidate = self._coerce_parameter_value(schema, payload[param_name])
                if schema.minimum is not None and isinstance(candidate, (int, float)):
                    if candidate < schema.minimum:
                        raise ValueError(
                            f"Parameter '{param_name}' value {candidate} is below minimum {schema.minimum}"
                        )
                if schema.maximum is not None and isinstance(candidate, (int, float)):
                    if candidate > schema.maximum:
                        raise ValueError(
                            f"Parameter '{param_name}' value {candidate} exceeds maximum {schema.maximum}"
                        )
                validated[param_name] = candidate
            elif schema.required:
                raise ValueError(
                    f"Missing required parameter: '{param_name}' for tool '{tool.name}'"
                )

        for key, value in payload.items():
            if key in validated:
                continue
            if key.startswith("_"):
                validated[key] = value
                continue
            if key not in tool.parameters:
                logger.warning(
                    "Tool '%s' received unknown parameter '%s'; passing through.",
                    tool.name,
                    key,
                )
            validated[key] = value
        return validated
    def _default_parameter_values(self, tool: ToolDefinition) -> Dict[str, Any]:
        defaults: Dict[str, Any] = {}
        for name, schema in tool.parameters.items():
            if schema.default is not None:
                defaults[name] = deepcopy(schema.default)
            elif schema.enum:
                defaults[name] = schema.enum[0]
        return defaults
    def _normalize_parameter_values(
        self,
        tool: ToolDefinition,
        values: Dict[str, Any],
    ) -> Dict[str, Any]:
        updates: Dict[str, Any] = {}
        for raw_key, raw_value in values.items():
            key = str(raw_key).strip()
            if not key:
                continue
            schema = tool.parameters.get(key)
            if schema is None:
                raise ValueError(f"Unknown parameter '{key}' for tool '{tool.name}'")
            updates[key] = self._coerce_parameter_value(schema, raw_value)
        return updates
    def _prepare_tool_definition(self, tool: ToolDefinition) -> ToolDefinition:
        tool.tool_type = self._normalize_tool_type(tool)
        tool.interaction_type = self._normalize_interaction_type(tool)
        if not isinstance(getattr(tool, "metadata", None), dict):
            tool.metadata = {}
        if tool.output_schema is None:
            tool.output_schema = self._default_output_schema(tool)
        defaults = self._default_parameter_values(tool)
        current_values: Dict[str, Any] = {}
        if isinstance(getattr(tool, "parameter_values", None), dict):
            current_values = self._normalize_parameter_values(
                tool, tool.parameter_values
            )
        tool.parameter_values = {**defaults, **current_values}
        return tool
    def _build_input_schema(self, tool: ToolDefinition) -> Dict[str, Any]:
        properties: Dict[str, Any] = {}
        required: List[str] = []
        for name, schema in tool.parameters.items():
            properties[name] = schema.to_json_schema()
            if schema.required:
                required.append(name)
        return {
            "type": "object",
            "properties": properties,
            "required": required,
        }
    def _redacted_tool_metadata(self, tool: ToolDefinition) -> Dict[str, Any]:
        metadata = dict(getattr(tool, "metadata", {}) or {})
        return self._redacted_public_metadata(metadata)
    def _redacted_public_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        metadata = dict(metadata or {})
        for key in (
            "secret_values",
            "secrets",
            "api_key",
            "apiKey",
            "token",
            "password",
        ):
            metadata.pop(key, None)
        return metadata
    def _dynamic_status_fields(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        fields: Dict[str, Any] = {}
        for key in (
            "blueprint",
            "planning_status",
            "install_status",
            "test_status",
            "secret_requirements",
            "secret_refs",
            "network_access",
            "network_allowlist",
        ):
            if key in metadata:
                fields[key] = metadata.get(key)
        return fields
    def _tool_to_payload(self, tool: ToolDefinition) -> Dict[str, Any]:
        package_id = self._tool_package_id(tool)
        scope_class = self._tool_scope_class(tool)
        authority_metadata = resolve_tool_authority_metadata(
            tool,
            scope_class=scope_class,
            package_id=package_id,
        ).to_dict()
        metadata = self._redacted_tool_metadata(tool)
        payload: Dict[str, Any] = {
            "id": tool.name,
            "name": tool.name,
            "description": tool.description,
            "category": tool.category,
            "tool_type": tool.tool_type,
            "interaction_type": tool.interaction_type,
            "enabled": bool(tool.enabled),
            "requires_model": bool(tool.requires_model),
            "parameters": dict(tool.parameter_values),
            "schema": self._build_input_schema(tool),
            "output_schema": tool.output_schema.to_json_schema()
            if tool.output_schema
            else None,
            "compute": tool.compute.to_dict() if tool.compute else None,
            "is_dynamic": bool(getattr(tool, "is_dynamic", False)),
            "source": str(getattr(tool, "source", "builtin") or "builtin"),
            "project_id": _normalize_project_id(getattr(tool, "project_id", None)),
            "package_id": package_id,
            "scope_class": scope_class,
            "provenance": tool.provenance.to_dict(),
            "metadata": metadata,
            **authority_metadata,
        }
        payload.update(self._dynamic_status_fields(metadata))
        payload.update(self._tool_schema_metadata.get(tool.name, {}))
        if tool.interaction_type == "choose":
            for param_name, schema in tool.parameters.items():
                if schema.enum:
                    payload["choice"] = {
                        "parameter": param_name,
                        "options": list(schema.enum),
                        "value": tool.parameter_values.get(
                            param_name,
                            schema.default
                            if schema.default is not None
                            else schema.enum[0],
                        ),
                    }
                    break
        return payload
    def list_tools(
        self,
        *,
        include_disabled: bool = True,
        project_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        tools = (
            list(self._registry.values())
            if include_disabled
            else self.get_enabled_tools()
        )
        tools = self._filter_tools_for_scope(tools, project_id)
        return [
            self._tool_to_payload(tool)
            for tool in sorted(tools, key=lambda item: item.name.lower())
        ]
    def get_inventory_records(
        self,
        resource_type: str,
        **filters: Any,
    ) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
        token = str(resource_type or "").strip().lower()
        if token == "tools":
            return (
                self.list_tools(
                    include_disabled=bool(filters.get("include_disabled", True)),
                    project_id=_normalize_project_id(filters.get("project_id")),
                ),
                {},
            )

        if token == "agents":
            controller = self.agent_controller
            lister = getattr(controller, "list_agents", None)
            if not callable(lister):
                return [], {}
            payload = lister()
            records = [
                dict(item)
                for item in list(payload.get("agents") or [])
                if isinstance(item, dict)
            ]
            extras: Dict[str, Any] = {}
            active_agent_id = str(payload.get("active_agent_id", "") or "").strip()
            if active_agent_id:
                extras["active_agent_id"] = active_agent_id
            return records, extras

        if token == "projects":
            user_id = str(filters.get("user_id", "") or "").strip()
            if not user_id:
                return [], {}
            try:
                from harness.fora.backend.services.persistence_service import PersistenceService
            except Exception:
                return [], {"user_id": user_id}
            rows = PersistenceService().list_projects(
                user_id,
                include_archived=bool(filters.get("include_archived", False)),
            )
            requested_project_id = _normalize_project_id(filters.get("project_id"))
            records: List[Dict[str, Any]] = []
            for row in rows:
                payload = dict(row)
                payload.setdefault("workspace_type", "workspace")
                if (
                    requested_project_id
                    and str(payload.get("id", "")).strip() != requested_project_id
                ):
                    continue
                records.append(payload)
            extras = {"user_id": user_id}
            if requested_project_id:
                extras["project_id"] = requested_project_id
            return records, extras

        if token == "files":
            role = str(filters.get("role", "all") or "all").strip().lower() or "all"
            stored_rows = self.context_store.list_file_records(
                limit=None,
                role=None if role == "all" else role,
            )
            records: List[Dict[str, Any]] = []
            project_root = self._project_file_root()
            if project_root is not None and role in {"all", "file", "repo"}:
                records.extend(
                    list_workspace_files(
                        project_root,
                        project_id=self._active_scope_project_id(),
                        limit=max(1, min(int(filters.get("limit", 500) or 500), 500)),
                        path=str(filters.get("path", "") or "").strip() or None,
                        query=str(filters.get("query", "") or "").strip() or None,
                        glob=str(filters.get("glob", "") or "").strip() or None,
                        max_depth=max(
                            0,
                            min(int(filters.get("max_depth", 32) or 32), 64),
                        ),
                    )
                )

            path_prefix = (
                str(filters.get("path", "") or "")
                .strip()
                .replace("\\", "/")
                .removeprefix("./")
                .strip("/")
                .lower()
            )
            query_token = str(filters.get("query", "") or "").strip().lower()
            glob_token = (
                str(filters.get("glob", "") or "")
                .strip()
                .replace("\\", "/")
                .lower()
            )
            for row in stored_rows:
                payload = row.to_dict()
                location = str(payload.get("location", "") or "").replace("\\", "/")
                searchable = f"{payload.get('title', '')} {location}".lower()
                if path_prefix and not location.lower().lstrip("/").startswith(path_prefix):
                    continue
                if query_token and query_token not in searchable:
                    continue
                if glob_token and not (
                    fnmatch.fnmatchcase(location.lower(), glob_token)
                    or fnmatch.fnmatchcase(Path(location).name.lower(), glob_token)
                ):
                    continue
                records.append(payload)

            deduped: List[Dict[str, Any]] = []
            seen: set[str] = set()
            for payload in records:
                storage_ref = str(payload.get("storage_ref", "") or "").strip()
                if storage_ref:
                    try:
                        key = f"path:{Path(storage_ref).expanduser().resolve()}".lower()
                    except OSError:
                        key = f"path:{storage_ref}".lower()
                else:
                    key = f"id:{payload.get('file_id', '')}".lower()
                if key in seen:
                    continue
                seen.add(key)
                deduped.append(payload)
            extras: Dict[str, Any] = {}
            if project_root is not None:
                extras["workspace_path"] = str(project_root)
            return deduped, extras

        if token == "items":
            kind = str(filters.get("kind", "") or "").strip() or None
            session_id = str(filters.get("session_id", "") or "").strip() or None
            rows = self.context_store.list_items(
                limit=None,
                kind=kind,
                session_id=session_id,
            )
            return [row.to_dict() for row in rows], {}

        if token == "visions":
            kind = str(filters.get("kind", "all") or "all").strip().lower() or "all"
            rows = self.context_store.list_vision_records(
                limit=None,
                kind=None if kind == "all" else kind,
            )
            return [row.to_dict() for row in rows], {}

        raise KeyError(f"Unknown inventory resource type: {resource_type}")
    def _set_tool_schema_metadata(self, name: str, **metadata: Any) -> None:
        token = str(name or "").strip()
        if not token:
            return
        payload = dict(self._tool_schema_metadata.get(token, {}))
        payload.update(metadata)
        self._tool_schema_metadata[token] = payload
    def _inventory_filters_for_resource(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(resource_type or "").strip().lower()
        if token == "tools":
            return {"include_disabled": bool(args.get("include_disabled", True))}
        if token == "projects":
            return {
                "user_id": str(args.get("user_id", "") or "").strip(),
                "include_archived": bool(args.get("include_archived", False)),
                "project_id": _normalize_project_id(args.get("project_id")),
            }
        if token == "files":
            return {
                "role": str(args.get("role", "all") or "all").strip().lower() or "all",
                "path": str(args.get("path", "") or "").strip(),
                "query": str(args.get("query", "") or "").strip(),
                "glob": str(args.get("glob", "") or "").strip(),
                "max_depth": max(0, min(int(args.get("max_depth", 32) or 32), 64)),
                "limit": max(1, min(int(args.get("limit", 500) or 500), 500)),
            }
        if token == "items":
            return {
                "kind": str(args.get("kind", "") or "").strip(),
                "session_id": str(args.get("session_id", "") or "").strip(),
            }
        if token == "visions":
            return {
                "kind": str(args.get("kind", "all") or "all").strip().lower() or "all"
            }
        return {}
    def _inventory_page_from_records(
        self,
        resource_type: str,
        records: List[Dict[str, Any]],
        *,
        page_size: int,
        cursor: Optional[str] = None,
    ) -> InventoryPage:
        normalized_page_size = max(1, int(page_size or 50))
        start_index = 0
        cursor_token = str(cursor or "").strip()
        if cursor_token:
            try:
                start_index = max(0, int(cursor_token))
            except ValueError:
                start_index = 0
        total_count = len(records)
        end_index = min(total_count, start_index + normalized_page_size)
        page_items = list(records[start_index:end_index])
        has_more = end_index < total_count
        is_paginated = start_index > 0 or has_more
        return InventoryPage(
            resource_type=resource_type,
            page_items=page_items,
            total_count=total_count,
            page_number=(start_index // normalized_page_size) + 1,
            page_size=normalized_page_size,
            has_more=has_more,
            completeness=(
                Completeness.PAGINATED if is_paginated else Completeness.COMPLETE
            ),
        )
    def _legacy_inventory_result(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        spec = get_inventory_spec(resource_type)
        records, extras = self.get_inventory_records(
            resource_type,
            **self._inventory_filters_for_resource(resource_type, args),
        )
        raw_limit = args.get("limit")
        page_size = (
            len(records) or 50 if raw_limit in (None, "") else int(raw_limit or 20)
        )
        page_size = max(1, min(100, page_size))
        cursor = str(args.get("cursor", "") or "").strip() or None
        page = self._inventory_page_from_records(
            resource_type,
            records,
            page_size=page_size,
            cursor=cursor,
        )
        return legacy_payload_from_page(spec, page, cursor=cursor, extras=extras)
    def _v2_inventory_result(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        records, extras = self.get_inventory_records(
            resource_type,
            **self._inventory_filters_for_resource(resource_type, args),
        )
        page_size = max(1, min(100, int(args.get("page_size", 50) or 50)))
        cursor = str(args.get("cursor", "") or "").strip() or None
        page = self._inventory_page_from_records(
            resource_type,
            records,
            page_size=page_size,
            cursor=cursor,
        )
        return page_to_v2_payload(page, cursor=cursor, extras=extras)
    def _summary_inventory_result(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        spec = get_inventory_spec(resource_type)
        records, extras = self.get_inventory_records(
            resource_type,
            **self._inventory_filters_for_resource(resource_type, args),
        )
        group_field = str(
            args.get("group_by", spec.default_group_field) or spec.default_group_field
        ).strip() or str(spec.default_group_field)
        payload = aggregate_from_items(
            resource_type,
            records,
            group_field=group_field,
        ).to_dict()
        payload.update(extras)
        return payload
    def update_tool(
        self,
        name: str,
        *,
        enabled: Optional[bool] = None,
        parameter_values: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        tool = self._registry.get(name)
        if tool is None:
            raise KeyError(f"Unknown tool: {name}")
        before_payload = self._tool_to_payload(tool)

        if enabled is not None:
            tool.enabled = bool(enabled)

        if parameter_values is not None:
            if not isinstance(parameter_values, dict):
                raise ValueError("parameter_values must be an object")
            updates = self._normalize_parameter_values(tool, parameter_values)
            merged = dict(tool.parameter_values)
            merged.update(updates)
            tool.parameter_values = merged

        if metadata is not None:
            if not isinstance(metadata, dict):
                raise ValueError("metadata must be an object")
            merged_metadata = dict(getattr(tool, "metadata", {}) or {})
            merged_metadata.update(self._redacted_public_metadata(metadata))
            tool.metadata = merged_metadata

        if bool(getattr(tool, "is_dynamic", False)):
            self.tool_persistence.save(
                tool,
                self._dynamic_handler_sources.get(name, ""),
                project_id=(
                    _normalize_project_id(getattr(tool, "project_id", None))
                    or self.project_id
                ),
            )

        payload = self._tool_to_payload(tool)
        self._audit_tool_crud(
            operation="update",
            before=before_payload,
            after=payload,
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return payload
    def _redact_secret_like_values(self, payload: Any) -> Any:
        if isinstance(payload, dict):
            redacted: Dict[str, Any] = {}
            for key, value in payload.items():
                token = str(key).lower()
                if any(marker in token for marker in ("secret", "token", "key", "password")):
                    redacted[str(key)] = "[REDACTED]"
                else:
                    redacted[str(key)] = self._redact_secret_like_values(value)
            return redacted
        if isinstance(payload, list):
            return [self._redact_secret_like_values(item) for item in payload]
        return payload
    def test_tool(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
        *,
        approved_for_execution: bool = False,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        token = str(name or "").strip()
        if not token:
            raise ValueError("tool_name is required")
        tool = self._registry.get(token)
        if tool is None:
            raise KeyError(f"Unknown tool: {token}")
        if not bool(getattr(tool, "is_dynamic", False)):
            raise ValueError(f"Cannot test builtin tool: {token}")
        test_args = dict(arguments or {})
        test_args.pop("_permission_approved", None)
        if approved_for_execution and local_execution_profile_status()["enabled"]:
            test_args["_permission_approved"] = True
        started = time.time()
        status = "passed"
        error = ""
        result: Any = None
        try:
            result = self.execute(token, test_args)
        except Exception as exc:
            status = "failed"
            error = str(exc)
        metadata = dict(getattr(tool, "metadata", {}) or {})
        metadata["test_status"] = status
        metadata["last_test"] = {
            "status": status,
            "ran_at": started,
            "arguments": self._redact_secret_like_values(test_args),
            "error": error,
        }
        if status == "passed":
            current_install_status = str(metadata.get("install_status", "") or "").strip().lower()
            if current_install_status in {"", "draft", "untested", "failed"}:
                metadata["install_status"] = "tested"
        updated = self.update_tool(
            token,
            metadata=metadata,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
        return {
            "tool_id": token,
            "passed": status == "passed",
            "status": status,
            "result": result if status == "passed" else None,
            "error": error,
            "tool": updated,
        }
    def create_tool(
        self,
        payload: Dict[str, Any] | None = None,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        request = payload if isinstance(payload, dict) else {}
        return self._register_dynamic_tool(
            request,
            check_capability=False,
            persist=True,
            legacy_vision_defaults=False,
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
    def delete_dynamic_tool(
        self,
        name: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        token = str(name).strip()
        if not token:
            raise ValueError("tool_name is required")
        tool = self._registry.get(token)
        if tool is None:
            raise KeyError(f"Unknown tool: {token}")
        if not bool(getattr(tool, "is_dynamic", False)):
            raise ValueError(f"Cannot delete builtin tool: {token}")
        before_payload = self._tool_to_payload(tool)
        self.unregister(token)
        self._audit_tool_crud(
            operation="delete",
            before=before_payload,
            after={"id": token, "name": token, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return {"tool_name": token, "deleted": True}
    def register(self, tool: ToolDefinition) -> None:
        prepared = self._prepare_tool_definition(tool)
        system_registry = self._system_tool_registry
        if system_registry is not None and not self._routing_through_system_registry:
            self._routing_through_system_registry = True
            try:
                system_registry.register(prepared)
                return
            finally:
                self._routing_through_system_registry = False
        self._registry[prepared.name] = prepared
    def unregister(self, name: str) -> None:
        token = str(name).strip()
        if not token:
            return
        system_registry = self._system_tool_registry
        if system_registry is not None and not self._routing_through_system_registry:
            self._routing_through_system_registry = True
            try:
                system_registry.unregister(token)
                return
            finally:
                self._routing_through_system_registry = False
        removed = self._registry.pop(token, None)
        self._dynamic_handler_sources.pop(token, None)
        if removed is not None and bool(getattr(removed, "is_dynamic", False)):
            self.tool_persistence.delete(
                token,
                project_id=(
                    _normalize_project_id(getattr(removed, "project_id", None))
                    or self.project_id
                ),
            )
    def set_enabled(self, name: str, enabled: bool) -> None:
        if name in self._registry:
            self.update_tool(name, enabled=enabled)
    def set_enabled_tools(self, enabled_tools: List[str]) -> None:
        names = {str(item).strip() for item in enabled_tools if str(item).strip()}
        if "__none__" in names:
            for tool in self._registry.values():
                tool.enabled = False
            return
        if not names or "all" in names:
            for tool in self._registry.values():
                tool.enabled = True
            return
        for name, tool in self._registry.items():
            tool.enabled = name in names
    def get_enabled_tools(self) -> List[ToolDefinition]:
        effective_project_id = self._active_scope_project_id()
        return [
            tool
            for tool in self._filter_tools_for_scope(
                list(self._registry.values()), effective_project_id
            )
            if tool.enabled
        ]
    def get_tool_schemas(
        self,
        *,
        include_hidden: bool = False,
        execution_mode: Optional[str] = None,
        capability_selection: Any = None,
        explicit_dynamic_tool_intent: bool = False,
    ) -> List[Dict[str, Any]]:
        mode = str(execution_mode or "").strip().lower() or "dynamic_both"
        if mode == "ai_tool_live_creation":
            mode = "dynamic_both"
        if mode not in {"local_files", "dynamic_both"}:
            mode = "dynamic_both"
        explicit_dynamic_tool_intent_allowed = capability_selection is None
        schemas: List[Dict[str, Any]] = []
        for tool in self._filter_tools_for_scope(self.get_enabled_tools()):
            input_schema = self._build_input_schema(tool)
            package_id = self._tool_package_id(tool)
            scope_class = self._tool_scope_class(tool)
            authority_metadata = resolve_tool_authority_metadata(
                tool,
                scope_class=scope_class,
                package_id=package_id,
            ).to_dict()
            metadata = self._redacted_tool_metadata(tool)
            payload = {
                "id": tool.name,
                "name": tool.name,
                "description": tool.description,
                "category": getattr(tool, "category", "") or "",
                "tool_type": tool.tool_type,
                "interaction_type": tool.interaction_type,
                "enabled": bool(tool.enabled),
                "parameters": dict(tool.parameter_values),
                "input_schema": input_schema,
                "output_schema": tool.output_schema.to_json_schema()
                if tool.output_schema
                else None,
                "compute": tool.compute.to_dict() if tool.compute else None,
                "source": str(getattr(tool, "source", "builtin") or "builtin"),
                "project_id": _normalize_project_id(getattr(tool, "project_id", None)),
                "package_id": package_id,
                "scope_class": scope_class,
                "provenance": tool.provenance.to_dict(),
                "metadata": metadata,
                **authority_metadata,
            }
            payload.update(self._dynamic_status_fields(metadata))
            payload.update(self._tool_schema_metadata.get(tool.name, {}))
            if not include_hidden and not is_model_prompt_visible_tool(payload):
                continue
            if (
                not include_hidden
                and not is_tool_allowed_by_capability_selection(
                    payload,
                    capability_selection,
                    execution_mode=mode,
                    explicit_dynamic_tool_intent=(
                        explicit_dynamic_tool_intent
                        and explicit_dynamic_tool_intent_allowed
                    ),
                )
            ):
                continue
            schemas.append(payload)
        return schemas
    def get_route_candidates(
        self,
        *,
        turn_class: str,
        query: str = "",
        selected_tool_ids: Optional[List[str]] = None,
        execution_mode: Optional[str] = None,
        capability_selection: Any = None,
    ) -> List[Dict[str, Any]]:
        mode = str(execution_mode or "").strip().lower() or "dynamic_both"
        if mode == "ai_tool_live_creation":
            mode = "dynamic_both"
        if mode not in {"local_files", "dynamic_both"}:
            mode = "dynamic_both"
        explicit_dynamic_tool_intent_allowed = capability_selection is None
        selected_capabilities = {
            str(item)
            for item in normalize_capability_selection(
                capability_selection,
                legacy_execution_mode=mode,
            )
        }
        explicit_dynamic_tool_intent = bool(
            _DYNAMIC_TOOL_CRUD_QUERY_PATTERN.search(str(query or ""))
        )
        enabled_tools = self._filter_tools_for_scope(self.get_enabled_tools())
        allowed_tools = []
        for tool in enabled_tools:
            package_id = self._tool_package_id(tool)
            scope_class = self._tool_scope_class(tool)
            authority_metadata = resolve_tool_authority_metadata(
                tool,
                scope_class=scope_class,
                package_id=package_id,
            ).to_dict()
            if is_tool_allowed_by_capability_selection(
                {
                    "id": tool.name,
                    "name": tool.name,
                    "category": getattr(tool, "category", ""),
                    "source": str(getattr(tool, "source", "builtin") or "builtin"),
                    "scope_class": scope_class,
                    "package_id": package_id,
                    "is_dynamic": bool(getattr(tool, "is_dynamic", False)),
                    **authority_metadata,
                },
                selected_capabilities,
                execution_mode=mode,
                explicit_dynamic_tool_intent=(
                    explicit_dynamic_tool_intent
                    and explicit_dynamic_tool_intent_allowed
                ),
            ):
                allowed_tools.append(tool)
        enabled_tool_names = [tool.name for tool in allowed_tools]
        enabled_tool_set = set(enabled_tool_names)
        selected_names = [
            str(item).strip()
            for item in list(selected_tool_ids or [])
            if str(item).strip()
        ]
        selected_tool_set = {
            name for name in selected_names if name in enabled_tool_set
        }

        def _dedupe(values: List[str]) -> List[str]:
            seen: set[str] = set()
            rows: List[str] = []
            for value in values:
                token = str(value or "").strip()
                if not token or token in seen:
                    continue
                seen.add(token)
                rows.append(token)
            return rows

        def _tool_names_for(
            route_id: str,
            *,
            preferred: Optional[set[str]] = None,
        ) -> List[str]:
            if route_id != "recovery" and selected_tool_set:
                return [name for name in selected_names if name in enabled_tool_set]
            if preferred:
                preferred_names = [
                    name for name in enabled_tool_names if name in preferred
                ]
                if preferred_names:
                    return _dedupe(preferred_names)
            return _dedupe(enabled_tool_names[:6])

        def _candidate(
            route_id: str,
            *,
            label: str,
            locality: str,
            is_external: bool,
            cost_hint: str,
            privacy_hint: str,
            tool_names: List[str],
        ) -> Dict[str, Any]:
            return {
                "route_id": route_id,
                "label": label,
                "allowed": True,
                "configured": True,
                "locality": locality,
                "is_external": is_external,
                "cost_hint": cost_hint,
                "privacy_hint": privacy_hint,
                "tool_names": _dedupe(tool_names),
                "metadata": {
                    "turn_class": str(turn_class or "").strip(),
                    "mode_selector_only": True,
                    "execution_mode": mode,
                    "capability_selection": sorted(selected_capabilities),
                },
            }

        local_route_id = _LOCAL_ROUTE_CLASS_HINTS.get(
            str(turn_class or "").strip().lower(),
            "local_artifact",
        )
        candidates: List[Dict[str, Any]] = []
        if local_route_id == "local_inspect":
            candidates.append(
                _candidate(
                    "local_inspect",
                    label="Use local inspection and inventory tools",
                    locality="local",
                    is_external=False,
                    cost_hint="low",
                    privacy_hint="workspace",
                    tool_names=_tool_names_for(
                        "local_inspect",
                        preferred=_INSPECT_ROUTE_TOOL_HINTS,
                    ),
                )
            )
        else:
            candidates.append(
                _candidate(
                    "local_artifact",
                    label="Use local artifact tools",
                    locality="local",
                    is_external=False,
                    cost_hint="low",
                    privacy_hint="workspace",
                    tool_names=_tool_names_for("local_artifact"),
                )
            )

        live_creation_tool_names = _tool_names_for(
            "live_creation",
            preferred=_LIVE_CREATION_ROUTE_TOOL_HINTS,
        )
        if (
            (
                "create_tools" in selected_capabilities
                or (
                    explicit_dynamic_tool_intent
                    and explicit_dynamic_tool_intent_allowed
                )
            )
            and live_creation_tool_names
        ):
            candidates.append(
                _candidate(
                    "live_creation",
                    label="Create or adapt a local helper live",
                    locality="local",
                    is_external=False,
                    cost_hint="medium",
                    privacy_hint="workspace",
                    tool_names=live_creation_tool_names,
                )
            )
        store_tool_names = _tool_names_for(
            "store_capability",
            preferred=_RECOVERY_ROUTE_TOOL_HINTS,
        )
        if "use_store" in selected_capabilities and store_tool_names:
            candidates.append(
                _candidate(
                    "store_capability",
                    label="Discover or install a store capability",
                    locality="store",
                    is_external=True,
                    cost_hint="review",
                    privacy_hint="package",
                    tool_names=store_tool_names,
                )
            )
        if "use_existing_tools" not in selected_capabilities:
            candidates = [
                candidate
                for candidate in candidates
                if candidate.get("route_id") not in {"local_inspect", "local_artifact"}
            ]
        if (
            "create_tools" not in selected_capabilities
            and not (
                explicit_dynamic_tool_intent
                and explicit_dynamic_tool_intent_allowed
            )
        ):
            candidates = [
                candidate
                for candidate in candidates
                if candidate.get("route_id") != "live_creation"
            ]
        budget_snapshot = self.get_budget_snapshot()
        warning_reached = bool(budget_snapshot.get("warning_reached"))
        hard_cap_reached = bool(budget_snapshot.get("hard_cap_reached"))
        for candidate in candidates:
            metadata = dict(candidate.get("metadata") or {})
            metadata["budget"] = {
                "project_id": budget_snapshot.get("project_id"),
                "warning_reached": warning_reached,
                "hard_cap_reached": hard_cap_reached,
            }
            if warning_reached:
                metadata["budget_warning"] = "Project warning threshold reached."
            if hard_cap_reached:
                candidate["allowed"] = False
                candidate["blocked_reason"] = "Project hard cap reached."
            candidate["metadata"] = metadata
        return candidates
    def get_execution_scope(self):
        return self._execution_scope
    def get_tool_definition(self, tool_name: str) -> Optional[ToolDefinition]:
        token = str(tool_name or "").strip()
        if not token:
            return None
        return self._registry.get(token)
    def is_tool_read_only(self, tool_name: str) -> bool:
        token = str(tool_name or "").strip().lower()
        if not token:
            return False
        if token.startswith(_READ_ONLY_TOOL_PREFIXES):
            return True
        tool = self.get_tool_definition(token)
        if tool is None:
            return False
        output_schema = getattr(tool, "output_schema", None)
        if output_schema is not None and str(
            getattr(output_schema, "type", "")
        ).strip().lower() in {
            "inventory_page_v1",
            "inventory_aggregate_v1",
        }:
            return True
        return False
    def is_administrative_tool(self, tool_name: str) -> bool:
        token = str(tool_name or "").strip().lower()
        return token in _ADMINISTRATIVE_TOOL_NAMES
    def describe_tool_for_governance(
        self,
        tool_name: str,
        *,
        arguments: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        token = str(tool_name or "").strip()
        tool = self.get_tool_definition(token)
        read_only = self.is_tool_read_only(token)
        metadata: Dict[str, Any] = {
            "tool_name": token,
            "read_only": read_only,
            "administrative": self.is_administrative_tool(token),
            "category": str(getattr(tool, "category", "") or "") if tool else "",
            "tool_type": str(getattr(tool, "tool_type", "") or "") if tool else "",
            "interaction_type": (
                str(getattr(tool, "interaction_type", "") or "") if tool else ""
            ),
            "resource_locks": [],
        }
        metadata.update(self._tool_schema_metadata.get(token, {}))
        if tool is not None:
            metadata["project_id"] = _normalize_project_id(
                getattr(tool, "project_id", None)
            )
            metadata["package_id"] = self._tool_package_id(tool)
            metadata["scope_class"] = self._tool_scope_class(tool)
        if read_only:
            return metadata
        payload = dict(arguments or {})
        locks: List[str] = []
        for key in (
            "path",
            "target_path",
            "work_item_id",
            "item_id",
            "file_id",
            "vision_id",
        ):
            value = str(payload.get(key, "")).strip()
            if value:
                locks.append(f"{key}:{value}")
        if not locks:
            locks.append(f"tool:{token.lower()}")
        metadata["resource_locks"] = sorted(set(locks))
        return metadata
    def _load_persisted_dynamic_tools(self) -> int:
        loaded = 0
        for meta in self.tool_persistence.load_all(project_id=self.project_id):
            name = str(meta.get("name", "")).strip()
            if not name or name in self._registry:
                continue
            try:
                self._register_dynamic_tool(
                    meta,
                    check_capability=False,
                    persist=False,
                    legacy_vision_defaults=False,
                    audit=False,
                )
                loaded += 1
            except Exception:
                logger.warning("Failed to load persisted tool '%s'.", name, exc_info=True)
                continue
        return loaded
    def _load_store_installed_capabilities(self) -> int:
        loaded = 0
        for package in self.store_client.list_installed_capabilities():
            package_id = str(package.get("package_id", "") or "").strip()
            package_path = Path(str(package.get("path", "") or "")).resolve()
            if not package_id or not package_path.exists():
                continue
            for capability in list(package.get("capabilities", []) or []):
                if not isinstance(capability, dict):
                    continue
                name = str(capability.get("name", "") or "").strip()
                if not name or name in self._registry:
                    continue
                try:
                    self._register_store_package_capability(
                        package_id=package_id,
                        package_path=package_path,
                        capability=capability,
                        persist=True,
                    )
                    loaded += 1
                except Exception:
                    logger.warning(
                        "Failed to load store capability '%s' from package '%s'.",
                        name,
                        package_id,
                        exc_info=True,
                    )
                    continue
        return loaded
