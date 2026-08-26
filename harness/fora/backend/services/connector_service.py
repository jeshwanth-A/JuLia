"""External connector manifest and operation dispatch service."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Dict

from harness.fora.backend.runtime import get_runtime
from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.project_service import ProjectService
from harness.fora.backend.services.runtime_backbone_service import RuntimeBackboneService
from harness.fora.backend.services.tools_service import ToolsService
from harness.fora.backend.services.visions_service import VisionsService
from system.kernel.query_scope import resolve_query_scopes
from tools.runtime.tool_payload_safety import strip_internal_tool_approval_flags

CONNECTOR_ID = "julia.external.websocket"
CONNECTOR_PROTOCOL_ID = "julia.external.v1"
CONNECTOR_API_PREFIX = "/api/connectors/external"
CONNECTOR_MANIFEST_PATH = f"{CONNECTOR_API_PREFIX}/manifest"
CONNECTOR_INVOKE_PATH = f"{CONNECTOR_API_PREFIX}/invoke"
CONNECTOR_WS_PATH = "/ws/connectors/external"


def _schema_object(
    *,
    properties: Dict[str, Any] | None = None,
    required: tuple[str, ...] = (),
    additional_properties: bool = True,
) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": dict(properties or {}),
        "required": list(required),
        "additionalProperties": additional_properties,
    }


def _schema_array(items: Dict[str, Any] | None = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"type": "array"}
    if items is not None:
        payload["items"] = dict(items)
    return payload


def _schema_string(*, min_length: int | None = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"type": "string"}
    if min_length is not None:
        payload["minLength"] = int(min_length)
    return payload


def _schema_boolean() -> Dict[str, Any]:
    return {"type": "boolean"}


def _schema_integer() -> Dict[str, Any]:
    return {"type": "integer"}


def _operation_spec(
    name: str,
    *,
    resource: str,
    description: str,
    payload_schema: Dict[str, Any],
    result_schema: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "name": name,
        "resource": resource,
        "description": description,
        "transports": ["websocket", "http_invoke"],
        "payload_schema": deepcopy(payload_schema),
        "result_schema": deepcopy(result_schema),
    }


_GENERIC_OBJECT_SCHEMA = _schema_object()
_GENERIC_ARRAY_OF_OBJECTS = _schema_array(_schema_object())
_GENERIC_ARRAY_OF_STRINGS = _schema_array(_schema_string())
_QUERY_RESULT_SCHEMA = _schema_object(
    properties={
        "response": _schema_string(),
        "steps": _GENERIC_ARRAY_OF_OBJECTS,
        "work_item_id": _schema_string(),
        "conversation_id": _schema_string(),
    }
)
_CRUD_LIST_RESULT_SCHEMA = _schema_object(
    properties={
        "count": _schema_integer(),
    }
)

_OPERATION_SPECS: Dict[str, Dict[str, Any]] = {
    "connector.get_manifest": _operation_spec(
        "connector.get_manifest",
        resource="connector",
        description="Return the machine-readable Forge external connector manifest.",
        payload_schema=_schema_object(),
        result_schema=_schema_object(
            properties={
                "connector_id": _schema_string(),
                "protocol": _schema_object(),
                "operations": _schema_array(_schema_object()),
            }
        ),
    ),
    "query.respond": _operation_spec(
        "query.respond",
        resource="query",
        description="Send a prompt to the active Forge and receive the response payload.",
        payload_schema=_schema_object(
            properties={
                "text": _schema_string(min_length=1),
                "context": _schema_object(),
                "project_id": _schema_string(),
                "conversation_id": _schema_string(),
                "session_id": _schema_string(),
                "memory_scope": _schema_string(),
                "access_scope": _schema_string(),
                "context_type": _schema_string(),
                "session_overrides": _schema_object(),
                "persist": _schema_boolean(),
            },
            required=("text",),
        ),
        result_schema=_QUERY_RESULT_SCHEMA,
    ),
    "tool.execute": _operation_spec(
        "tool.execute",
        resource="tool_execution",
        description="Execute a Forge-managed tool through the active agent runtime.",
        payload_schema=_schema_object(
            properties={
                "name": _schema_string(min_length=1),
                "args": _schema_object(),
            },
            required=("name",),
        ),
        result_schema=_schema_object(
            properties={
                "tool_name": _schema_string(),
                "output": _GENERIC_OBJECT_SCHEMA,
            }
        ),
    ),
    "agent.list": _operation_spec(
        "agent.list",
        resource="agents",
        description="List registered agents and the currently active agent.",
        payload_schema=_schema_object(),
        result_schema=_schema_object(
            properties={
                "active_agent_id": _schema_string(),
                "agents": _GENERIC_ARRAY_OF_OBJECTS,
            }
        ),
    ),
    "agents.list": _operation_spec(
        "agents.list",
        resource="agents",
        description="Alias of agent.list for list registered agents and the active agent.",
        payload_schema=_schema_object(),
        result_schema=_schema_object(
            properties={
                "active_agent_id": _schema_string(),
                "agents": _GENERIC_ARRAY_OF_OBJECTS,
            }
        ),
    ),
    "agent.create": _operation_spec(
        "agent.create",
        resource="agents",
        description="Register a new agent definition through Forge authority boundaries.",
        payload_schema=_schema_object(
            properties={
                "agent_id": _schema_string(min_length=1),
                "adapter": _schema_string(min_length=1),
                "name": _schema_string(),
                "description": _schema_string(),
                "capabilities": _schema_object(),
                "enabled": _schema_boolean(),
                "metadata": _schema_object(),
                "adapter_reference": _schema_object(),
                "adapter_ref": _schema_string(),
                "profile": _schema_string(),
                "settings_ref": _schema_string(),
                "status": _schema_string(),
                "health": _schema_object(),
                "creator_agent_id": _schema_string(),
                "creator_capabilities": _schema_object(),
            },
            required=("agent_id", "adapter"),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agents.create": _operation_spec(
        "agents.create",
        resource="agents",
        description="Alias of agent.create for registering a new agent definition.",
        payload_schema=_schema_object(
            properties={
                "agent_id": _schema_string(min_length=1),
                "adapter": _schema_string(min_length=1),
                "name": _schema_string(),
                "description": _schema_string(),
                "capabilities": _schema_object(),
                "enabled": _schema_boolean(),
                "metadata": _schema_object(),
                "adapter_reference": _schema_object(),
                "adapter_ref": _schema_string(),
                "profile": _schema_string(),
                "settings_ref": _schema_string(),
                "status": _schema_string(),
                "health": _schema_object(),
                "creator_agent_id": _schema_string(),
                "creator_capabilities": _schema_object(),
            },
            required=("agent_id", "adapter"),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agent.update": _operation_spec(
        "agent.update",
        resource="agents",
        description="Update an existing agent definition.",
        payload_schema=_schema_object(
            properties={
                "agent_id": _schema_string(min_length=1),
                "changes": _schema_object(),
                "name": _schema_string(),
                "adapter": _schema_string(),
                "description": _schema_string(),
                "capabilities": _schema_object(),
                "enabled": _schema_boolean(),
                "metadata": _schema_object(),
                "adapter_reference": _schema_object(),
                "adapter_ref": _schema_string(),
                "profile": _schema_string(),
                "settings_ref": _schema_string(),
                "status": _schema_string(),
                "health": _schema_object(),
                "creator_agent_id": _schema_string(),
                "creator_capabilities": _schema_object(),
            },
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agents.update": _operation_spec(
        "agents.update",
        resource="agents",
        description="Alias of agent.update for updating an existing agent definition.",
        payload_schema=_schema_object(
            properties={
                "agent_id": _schema_string(min_length=1),
                "changes": _schema_object(),
                "name": _schema_string(),
                "adapter": _schema_string(),
                "description": _schema_string(),
                "capabilities": _schema_object(),
                "enabled": _schema_boolean(),
                "metadata": _schema_object(),
                "adapter_reference": _schema_object(),
                "adapter_ref": _schema_string(),
                "profile": _schema_string(),
                "settings_ref": _schema_string(),
                "status": _schema_string(),
                "health": _schema_object(),
                "creator_agent_id": _schema_string(),
                "creator_capabilities": _schema_object(),
            },
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agent.enable": _operation_spec(
        "agent.enable",
        resource="agents",
        description="Enable a registered agent.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agents.enable": _operation_spec(
        "agents.enable",
        resource="agents",
        description="Alias of agent.enable for enabling a registered agent.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agent.disable": _operation_spec(
        "agent.disable",
        resource="agents",
        description="Disable a registered agent.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agents.disable": _operation_spec(
        "agents.disable",
        resource="agents",
        description="Alias of agent.disable for disabling a registered agent.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
            }
        ),
    ),
    "agent.delete": _operation_spec(
        "agent.delete",
        resource="agents",
        description="Delete a registered agent.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
                "deleted": _schema_boolean(),
            }
        ),
    ),
    "agents.delete": _operation_spec(
        "agents.delete",
        resource="agents",
        description="Alias of agent.delete for deleting a registered agent.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
                "deleted": _schema_boolean(),
            }
        ),
    ),
    "agent.switch": _operation_spec(
        "agent.switch",
        resource="agents",
        description="Switch the active Forge.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
                "adapter": _schema_string(),
            }
        ),
    ),
    "agents.switch": _operation_spec(
        "agents.switch",
        resource="agents",
        description="Alias of agent.switch for switching the active Forge.",
        payload_schema=_schema_object(
            properties={"agent_id": _schema_string(min_length=1)},
            required=("agent_id",),
        ),
        result_schema=_schema_object(
            properties={
                "agent": _schema_object(),
                "active_agent_id": _schema_string(),
                "adapter": _schema_string(),
            }
        ),
    ),
    "tools.list": _operation_spec(
        "tools.list",
        resource="tools",
        description="List tools available to a Forge project or the global workspace.",
        payload_schema=_schema_object(
            properties={"project_id": _schema_string()},
        ),
        result_schema={
            **_CRUD_LIST_RESULT_SCHEMA,
            "properties": {
                "count": _schema_integer(),
                "tools": _GENERIC_ARRAY_OF_OBJECTS,
            },
        },
    ),
    "tools.create": _operation_spec(
        "tools.create",
        resource="tools",
        description="Create a Forge-managed dynamic tool.",
        payload_schema=_schema_object(
            properties={
                "project_id": _schema_string(),
                "name": _schema_string(min_length=1),
                "description": _schema_string(min_length=1),
                "interaction_type": _schema_string(),
                "category": _schema_string(),
                "tool_type": _schema_string(),
                "parameters": _schema_object(),
                "defaults": _schema_object(),
                "output_message": _schema_string(),
                "handler_code": _schema_string(),
                "blueprint": _schema_object(),
                "planning_status": _schema_string(),
                "install_status": _schema_string(),
                "test_status": _schema_string(),
                "secret_requirements": _GENERIC_ARRAY_OF_OBJECTS,
                "secret_values": _schema_object(),
                "network_access": _schema_boolean(),
                "network_allowlist": _GENERIC_ARRAY_OF_STRINGS,
                "metadata": _schema_object(),
                "output_schema": _schema_object(),
                "compute": _schema_object(),
                "enabled": _schema_boolean(),
                "source": _schema_string(),
            },
            required=("name", "description"),
        ),
        result_schema=_schema_object(
            properties={
                "registered": _schema_boolean(),
                "tool": _schema_object(),
            }
        ),
    ),
    "tools.update": _operation_spec(
        "tools.update",
        resource="tools",
        description="Update a tool's enabled state or parameter values.",
        payload_schema=_schema_object(
            properties={
                "tool_id": _schema_string(min_length=1),
                "project_id": _schema_string(),
                "enabled": _schema_boolean(),
                "parameters": _schema_object(),
            },
            required=("tool_id",),
        ),
        result_schema=_schema_object(properties={"tool": _schema_object()}),
    ),
    "tools.test": _operation_spec(
        "tools.test",
        resource="tools",
        description="Run a Forge-managed dynamic tool with test arguments and record its status.",
        payload_schema=_schema_object(
            properties={
                "tool_id": _schema_string(min_length=1),
                "project_id": _schema_string(),
                "arguments": _schema_object(),
            },
            required=("tool_id",),
        ),
        result_schema=_schema_object(
            properties={
                "tool_id": _schema_string(),
                "passed": _schema_boolean(),
                "status": _schema_string(),
                "tool": _schema_object(),
            }
        ),
    ),
    "tools.delete": _operation_spec(
        "tools.delete",
        resource="tools",
        description="Delete a Forge-managed dynamic tool.",
        payload_schema=_schema_object(
            properties={
                "tool_id": _schema_string(min_length=1),
                "project_id": _schema_string(),
            },
            required=("tool_id",),
        ),
        result_schema=_schema_object(
            properties={
                "tool_id": _schema_string(),
                "deleted": _schema_boolean(),
            }
        ),
    ),
    "views.list": _operation_spec(
        "views.list",
        resource="views",
        description="List saved workspace views.",
        payload_schema=_schema_object(properties={"limit": _schema_integer()}),
        result_schema={
            **_CRUD_LIST_RESULT_SCHEMA,
            "properties": {
                "count": _schema_integer(),
                "views": _GENERIC_ARRAY_OF_OBJECTS,
            },
        },
    ),
    "views.get": _operation_spec(
        "views.get",
        resource="views",
        description="Fetch one saved workspace view.",
        payload_schema=_schema_object(
            properties={"view_id": _schema_string(min_length=1)},
            required=("view_id",),
        ),
        result_schema=_schema_object(properties={"view_id": _schema_string()}),
    ),
    "views.create": _operation_spec(
        "views.create",
        resource="views",
        description="Create a saved workspace view.",
        payload_schema=_schema_object(
            properties={
                "name": _schema_string(),
                "description": _schema_string(),
                "view_id": _schema_string(),
                "view_type": _schema_string(),
                "state": _schema_object(),
            }
        ),
        result_schema=_schema_object(properties={"view_id": _schema_string()}),
    ),
    "views.update": _operation_spec(
        "views.update",
        resource="views",
        description="Update a saved workspace view.",
        payload_schema=_schema_object(
            properties={
                "view_id": _schema_string(min_length=1),
                "changes": _schema_object(),
                "name": _schema_string(),
                "description": _schema_string(),
                "view_type": _schema_string(),
                "state": _schema_object(),
            },
            required=("view_id",),
        ),
        result_schema=_schema_object(properties={"view_id": _schema_string()}),
    ),
    "views.delete": _operation_spec(
        "views.delete",
        resource="views",
        description="Delete a saved workspace view.",
        payload_schema=_schema_object(
            properties={"view_id": _schema_string(min_length=1)},
            required=("view_id",),
        ),
        result_schema=_schema_object(
            properties={
                "view_id": _schema_string(),
                "deleted": _schema_boolean(),
            }
        ),
    ),
    "views.apply": _operation_spec(
        "views.apply",
        resource="views",
        description="Apply a saved workspace view to the active session.",
        payload_schema=_schema_object(
            properties={"view_id": _schema_string(min_length=1)},
            required=("view_id",),
        ),
        result_schema=_schema_object(
            properties={
                "applied": _schema_boolean(),
                "saved_view": _schema_object(),
                "view_state": _schema_object(),
            }
        ),
    ),
    "visions.list": _operation_spec(
        "visions.list",
        resource="visions",
        description="List Forge vision records for a project or the global workspace.",
        payload_schema=_schema_object(
            properties={
                "project_id": _schema_string(),
                "limit": _schema_integer(),
                "kind": _schema_string(),
                "favorite": _schema_boolean(),
            }
        ),
        result_schema={
            **_CRUD_LIST_RESULT_SCHEMA,
            "properties": {
                "count": _schema_integer(),
                "visions": _GENERIC_ARRAY_OF_OBJECTS,
            },
        },
    ),
    "visions.get": _operation_spec(
        "visions.get",
        resource="visions",
        description="Fetch a Forge vision record.",
        payload_schema=_schema_object(
            properties={
                "vision_id": _schema_string(min_length=1),
                "project_id": _schema_string(),
            },
            required=("vision_id",),
        ),
        result_schema=_schema_object(properties={"vision_id": _schema_string()}),
    ),
    "visions.create": _operation_spec(
        "visions.create",
        resource="visions",
        description="Create a Forge vision record.",
        payload_schema=_schema_object(
            properties={
                "project_id": _schema_string(),
                "kind": _schema_string(),
                "title": _schema_string(),
                "source": _schema_string(),
                "location": _schema_string(),
                "preview": _schema_string(),
                "description": _schema_string(),
                "notes": _schema_string(),
                "tags": _schema_array(_schema_string()),
                "role": _schema_string(),
                "thumbnail_ref": _schema_string(),
                "favorite": _schema_boolean(),
                "archived": _schema_boolean(),
                "query_id": _schema_string(),
                "parent_vision_id": _schema_string(),
                "source_file_id": _schema_string(),
                "source_tool_name": _schema_string(),
            }
        ),
        result_schema=_schema_object(properties={"vision_id": _schema_string()}),
    ),
    "visions.update": _operation_spec(
        "visions.update",
        resource="visions",
        description="Update vision metadata.",
        payload_schema=_schema_object(
            properties={
                "vision_id": _schema_string(min_length=1),
                "project_id": _schema_string(),
                "changes": _schema_object(),
                "title": _schema_string(),
                "description": _schema_string(),
                "notes": _schema_string(),
                "tags": _schema_array(_schema_string()),
                "role": _schema_string(),
                "preview": _schema_string(),
                "thumbnail_ref": _schema_string(),
                "favorite": _schema_boolean(),
                "archived": _schema_boolean(),
            },
            required=("vision_id",),
        ),
        result_schema=_schema_object(properties={"vision_id": _schema_string()}),
    ),
    "visions.delete": _operation_spec(
        "visions.delete",
        resource="visions",
        description="Delete a Forge vision record.",
        payload_schema=_schema_object(
            properties={
                "vision_id": _schema_string(min_length=1),
                "project_id": _schema_string(),
                "delete_file": _schema_boolean(),
            },
            required=("vision_id",),
        ),
        result_schema=_schema_object(
            properties={
                "vision_id": _schema_string(),
                "deleted": _schema_boolean(),
                "delete_file": _schema_boolean(),
            }
        ),
    ),
}


def _coerce_payload(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object.")
    return dict(payload)


def _coerce_changes(
    payload: Dict[str, Any], identifier_key: str
) -> tuple[str, Dict[str, Any]]:
    request = dict(payload)
    identifier = str(request.pop(identifier_key, "")).strip()
    if not identifier:
        raise ValueError(f"{identifier_key} is required.")
    changes = request.pop("changes", None)
    if changes is None:
        return identifier, request
    if not isinstance(changes, dict):
        raise ValueError("changes must be an object.")
    merged = dict(changes)
    for key, value in request.items():
        merged.setdefault(key, value)
    return identifier, merged


def _user_id(current_user: Dict[str, Any] | None) -> str | None:
    if not isinstance(current_user, dict):
        return None
    token = str(current_user.get("id", "")).strip()
    return token or None


def _tool_execution_scope(
    payload: Dict[str, Any],
    args: Dict[str, Any],
) -> tuple[str | None, str | None]:
    context = args.get("context")
    context_payload = context if isinstance(context, dict) else {}
    project_id = str(
        payload.get("project_id")
        or args.get("project_id")
        or args.get("projectId")
        or context_payload.get("project_id")
        or ""
    ).strip()
    access_scope = str(
        payload.get("access_scope")
        or payload.get("accessScope")
        or args.get("access_scope")
        or args.get("accessScope")
        or context_payload.get("access_scope")
        or ""
    ).strip()
    return project_id or None, access_scope or None


class ConnectorService:
    """Expose a stable external control surface backed by Forge-owned services."""

    def __init__(self) -> None:
        self._agent_service = AgentService()
        self._project_service = ProjectService()
        self._runtime_backbone_service = RuntimeBackboneService()
        self._tools_service = ToolsService()
        self._visions_service = VisionsService()
        self._dispatch: Dict[str, Callable[..., Dict[str, Any]]] = {
            "connector.get_manifest": self._invoke_get_manifest,
            "query.respond": self._invoke_query_respond,
            "tool.execute": self._invoke_tool_execute,
            "agent.list": self._invoke_agent_list,
            "agents.list": self._invoke_agent_list,
            "agent.create": self._invoke_agent_create,
            "agents.create": self._invoke_agent_create,
            "agent.update": self._invoke_agent_update,
            "agents.update": self._invoke_agent_update,
            "agent.enable": self._invoke_agent_enable,
            "agents.enable": self._invoke_agent_enable,
            "agent.disable": self._invoke_agent_disable,
            "agents.disable": self._invoke_agent_disable,
            "agent.delete": self._invoke_agent_delete,
            "agents.delete": self._invoke_agent_delete,
            "agent.switch": self._invoke_agent_switch,
            "agents.switch": self._invoke_agent_switch,
            "tools.list": self._invoke_tools_list,
            "tools.create": self._invoke_tools_create,
            "tools.update": self._invoke_tools_update,
            "tools.test": self._invoke_tools_test,
            "tools.delete": self._invoke_tools_delete,
            "views.list": self._invoke_views_list,
            "views.get": self._invoke_views_get,
            "views.create": self._invoke_views_create,
            "views.update": self._invoke_views_update,
            "views.delete": self._invoke_views_delete,
            "views.apply": self._invoke_views_apply,
            "visions.list": self._invoke_visions_list,
            "visions.get": self._invoke_visions_get,
            "visions.create": self._invoke_visions_create,
            "visions.update": self._invoke_visions_update,
            "visions.delete": self._invoke_visions_delete,
        }

    def _active_agent_context(self) -> tuple[str | None, Any | None]:
        runtime = get_runtime()
        with runtime.agent_lock:
            active_agent_id = runtime.agent_manager.get_active_agent_id()
            if active_agent_id is None:
                return None, None
            return active_agent_id, runtime.agent_manager.get_definition(
                active_agent_id
            )

    def _require_agent_capability(self, capability_name: str) -> str | None:
        active_agent_id, definition = self._active_agent_context()
        if definition is None:
            return active_agent_id
        if not bool(getattr(definition.capabilities, capability_name, False)):
            raise PermissionError(
                f"Active agent '{definition.agent_id}' lacks {capability_name}"
            )
        return active_agent_id

    def get_manifest(self) -> Dict[str, Any]:
        capability_matrix = deepcopy(
            self._runtime_backbone_service.get_capability_matrix()
        )
        adapter_manifests = deepcopy(self._agent_service.list_adapter_manifests())
        ownership_rules = {}
        if isinstance(capability_matrix, dict):
            contract_metadata = capability_matrix.get("contract_metadata")
            if isinstance(contract_metadata, dict):
                raw_ownership = contract_metadata.get("ownership_rules")
                if isinstance(raw_ownership, dict):
                    ownership_rules = raw_ownership
        return {
            "connector_id": CONNECTOR_ID,
            "label": "Forge external agent connector",
            "description": (
                "Forge-owned connector surface for external agent runtimes. "
                "External clients discover capabilities through this manifest and "
                "drive lifecycle, tool, view, and vision operations without bypassing "
                "Forge authority boundaries."
            ),
            "protocol": {
                "name": CONNECTOR_PROTOCOL_ID,
                "transport": "websocket_session",
                "websocket_endpoint": CONNECTOR_WS_PATH,
                "manifest_endpoint": CONNECTOR_MANIFEST_PATH,
                "invoke_endpoint": CONNECTOR_INVOKE_PATH,
                "features": {
                    "request_response": True,
                    "streaming": False,
                    "machine_readable_manifest": True,
                    "server_ready_event": True,
                },
                "authentication": {
                    "http": "Authorization: Bearer <token>",
                    "websocket": [
                        "Authorization: Bearer <token>",
                        "julia_access_token cookie",
                        "token query parameter (development only)",
                        "access_token query parameter (development only)",
                    ],
                },
                "message_envelopes": {
                    "client_invoke": _schema_object(
                        properties={
                            "type": _schema_string(),
                            "request_id": _schema_string(),
                            "operation": _schema_string(),
                            "payload": _schema_object(),
                        },
                        required=("type",),
                    ),
                    "server_result": _schema_object(
                        properties={
                            "protocol": _schema_string(),
                            "type": _schema_string(),
                            "request_id": _schema_string(),
                            "operation": _schema_string(),
                            "result": _schema_object(),
                        },
                        required=("protocol", "type"),
                    ),
                },
            },
            "authority": {
                "platform": ownership_rules.get("platform_authority") or "JuLia",
                "state_owner": "Forge",
                "tool_execution_owner": "Forge",
                "permissions": "Capability envelopes remain Forge-enforced.",
                "audit": (
                    "Connector dispatch routes through Forge backend services and "
                    "persistent runtime records."
                ),
            },
            "resources": {
                "agents": {
                    "rest_base": "/api/agent",
                    "lifecycle_endpoint": "/api/agent/lifecycle",
                    "adapter_manifest_endpoint": "/api/agent/adapters",
                },
                "tools": {"rest_base": "/api/tools"},
                "views": {"rest_base": "/api/runtime/views"},
                "visions": {"rest_base": "/api/visions"},
            },
            "operations": deepcopy(
                [spec for _, spec in sorted(_OPERATION_SPECS.items())]
            ),
            "operation_count": len(_OPERATION_SPECS),
            "adapter_manifests": adapter_manifests,
            "capability_matrix": capability_matrix,
            "examples": {
                "http_invoke": {
                    "method": "POST",
                    "path": CONNECTOR_INVOKE_PATH,
                    "body": {
                        "operation": "agent.list",
                        "payload": {},
                    },
                },
                "websocket_invoke": {
                    "path": CONNECTOR_WS_PATH,
                    "message": {
                        "type": "invoke",
                        "request_id": "req-1",
                        "operation": "query.respond",
                        "payload": {
                            "text": "Summarize the active agent.",
                            "persist": False,
                        },
                    },
                },
            },
        }

    def invoke(
        self,
        operation: str,
        payload: Dict[str, Any] | None = None,
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        token = str(operation or "").strip().lower()
        if not token:
            raise ValueError("operation is required.")
        handler = self._dispatch.get(token)
        if handler is None:
            raise ValueError(f"Unsupported connector operation: {operation}")
        return handler(_coerce_payload(payload), current_user=current_user)

    def _invoke_get_manifest(
        self,
        _payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self.get_manifest()

    def _invoke_query_respond(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        text = str(payload.get("text", "")).strip()
        if not text:
            raise ValueError("text is required.")
        raw_context = payload.get("context")
        if raw_context is None:
            context = {}
        elif isinstance(raw_context, dict):
            context = raw_context
        else:
            raise ValueError("context must be an object.")

        session_overrides = context.get("session_overrides")
        merged_overrides = (
            dict(session_overrides) if isinstance(session_overrides, dict) else {}
        )
        raw_session_overrides = payload.get("session_overrides")
        if raw_session_overrides is not None and not isinstance(
            raw_session_overrides, dict
        ):
            raise ValueError("session_overrides must be an object.")
        merged_overrides.update(dict(raw_session_overrides or {}))

        memory_scope, access_scope = resolve_query_scopes(
            memory_scope=payload.get("memory_scope"),
            access_scope=payload.get("access_scope"),
            context=context,
            session_overrides=merged_overrides,
        )

        context = {
            **context,
            "user_id": str(_user_id(current_user) or ""),
            "project_id": str(
                payload.get("project_id", "") or context.get("project_id", "") or ""
            ),
            "session_id": str(
                payload.get("session_id")
                or payload.get("conversation_id")
                or payload.get("project_id")
                or context.get("session_id", "")
                or ""
            ),
            "memory_scope": memory_scope,
            "access_scope": access_scope,
            "context_type": str(
                payload.get("context_type")
                or context.get("context_type", "coding")
                or "coding"
            ),
            "session_overrides": merged_overrides,
        }
        merged_overrides["memory_scope"] = memory_scope
        merged_overrides["access_scope"] = access_scope

        result = self._agent_service.query(text, context)
        project_id = str(payload.get("project_id", "")).strip()
        if not bool(payload.get("persist", True)) or not project_id:
            return result

        user_id = _user_id(current_user)
        if user_id is None:
            raise ValueError(
                "current_user is required when persist=true and project_id is provided."
            )
        conversation = self._project_service.record_agent_exchange(
            user_id=user_id,
            project_id=project_id,
            query_text=text,
            response_text=str(result.get("response", "")),
            conversation_id=str(payload.get("conversation_id", "")).strip() or None,
        )
        response = dict(result)
        response["conversation_id"] = conversation["id"]
        return response

    def _invoke_tool_execute(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        tool_name = str(payload.get("name", "")).strip()
        if not tool_name:
            raise ValueError("name is required.")
        raw_args = payload.get("args")
        if raw_args is None:
            args = {}
        elif isinstance(raw_args, dict):
            args = strip_internal_tool_approval_flags(raw_args)
        else:
            raise ValueError("args must be an object.")
        user_id = _user_id(current_user)
        if user_id is None:
            raise ValueError("current_user is required for tool.execute.")
        project_id, access_scope = _tool_execution_scope(payload, args)
        if project_id:
            self._project_service.get_project(user_id, project_id)
        return {
            "tool_name": tool_name,
            "output": self._agent_service.run_tool(
                tool_name,
                args,
                user_id=user_id,
                project_id=project_id,
                access_scope=access_scope,
            ),
        }

    def _invoke_agent_list(
        self,
        _payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self._agent_service.list_agents()

    def _invoke_agent_create(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        creator_agent_id = self._require_agent_capability("can_manage_agents")
        return self._agent_service.register_agent(
            payload,
            creator_agent_id=creator_agent_id,
            audit_actor="agent",
        )

    def _invoke_agent_update(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        creator_agent_id = self._require_agent_capability("can_manage_agents")
        agent_id, changes = _coerce_changes(payload, "agent_id")
        return self._agent_service.update_agent(
            agent_id,
            changes,
            creator_agent_id=creator_agent_id,
            audit_actor="agent",
        )

    def _invoke_agent_enable(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_agents")
        agent_id = str(payload.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("agent_id is required.")
        return self._agent_service.enable_agent(agent_id, audit_actor="agent")

    def _invoke_agent_disable(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_agents")
        agent_id = str(payload.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("agent_id is required.")
        return self._agent_service.disable_agent(agent_id, audit_actor="agent")

    def _invoke_agent_delete(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_agents")
        agent_id = str(payload.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("agent_id is required.")
        return self._agent_service.delete_agent(agent_id, audit_actor="agent")

    def _invoke_agent_switch(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_agents")
        agent_id = str(payload.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("agent_id is required.")
        return self._agent_service.switch_agent(agent_id, audit_actor="agent")

    def _invoke_tools_list(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self._tools_service.list_tools(
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
        )

    def _invoke_tools_create(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_register_tools")
        project_id = payload.get("project_id")
        request = dict(payload)
        request.pop("project_id", None)
        return self._tools_service.create_tool(
            request,
            user_id=_user_id(current_user),
            project_id=project_id,
            audit_actor="agent",
        )

    def _invoke_tools_update(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_register_tools")
        tool_id = str(payload.get("tool_id", "")).strip()
        if not tool_id:
            raise ValueError("tool_id is required.")
        updated = self._tools_service.update_tool(
            tool_id,
            enabled=payload.get("enabled"),
            parameters=payload.get("parameters"),
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
            audit_actor="agent",
        )
        return {"tool": updated}

    def _invoke_tools_test(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_register_tools")
        tool_id = str(payload.get("tool_id", "")).strip()
        if not tool_id:
            raise ValueError("tool_id is required.")
        arguments = payload.get("arguments", {})
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be an object.")
        return self._tools_service.test_tool(
            tool_id,
            arguments=arguments,
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
            audit_actor="agent",
        )

    def _invoke_tools_delete(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_register_tools")
        tool_id = str(payload.get("tool_id", "")).strip()
        if not tool_id:
            raise ValueError("tool_id is required.")
        return self._tools_service.delete_tool(
            tool_id,
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
            audit_actor="agent",
        )

    def _invoke_views_list(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self._runtime_backbone_service.list_saved_views(
            limit=payload.get("limit", 50),
            user_id=_user_id(current_user),
        )

    def _invoke_views_get(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        view_id = str(payload.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("view_id is required.")
        return self._runtime_backbone_service.get_saved_view(
            view_id,
            user_id=_user_id(current_user),
        )

    def _invoke_views_create(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_views")
        return self._runtime_backbone_service.save_view(
            payload,
            user_id=_user_id(current_user),
            audit_actor="agent",
        )

    def _invoke_views_update(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_views")
        view_id, changes = _coerce_changes(payload, "view_id")
        return self._runtime_backbone_service.update_saved_view(
            view_id,
            changes,
            user_id=_user_id(current_user),
            audit_actor="agent",
        )

    def _invoke_views_delete(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_views")
        view_id = str(payload.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("view_id is required.")
        return self._runtime_backbone_service.delete_saved_view(
            view_id,
            user_id=_user_id(current_user),
            audit_actor="agent",
        )

    def _invoke_views_apply(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_views")
        view_id = str(payload.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("view_id is required.")
        return self._runtime_backbone_service.apply_saved_view(
            view_id,
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
        )

    def _invoke_visions_list(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self._visions_service.list_visions(
            limit=payload.get("limit", 50),
            kind=payload.get("kind"),
            favorite=payload.get("favorite"),
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
        )

    def _invoke_visions_get(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        vision_id = str(payload.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("vision_id is required.")
        return self._visions_service.get_vision(
            vision_id,
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
        )

    def _invoke_visions_create(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_visions")
        project_id = payload.get("project_id")
        request = dict(payload)
        request.pop("project_id", None)
        return self._visions_service.create_vision(
            request,
            user_id=_user_id(current_user),
            project_id=project_id,
            audit_actor="agent",
        )

    def _invoke_visions_update(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_visions")
        vision_id, changes = _coerce_changes(payload, "vision_id")
        project_id = changes.pop("project_id", payload.get("project_id"))
        return self._visions_service.update_vision(
            vision_id,
            changes,
            user_id=_user_id(current_user),
            project_id=project_id,
            audit_actor="agent",
        )

    def _invoke_visions_delete(
        self,
        payload: Dict[str, Any],
        *,
        current_user: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        self._require_agent_capability("can_manage_visions")
        vision_id = str(payload.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("vision_id is required.")
        return self._visions_service.delete_vision(
            vision_id,
            delete_file=bool(payload.get("delete_file", True)),
            user_id=_user_id(current_user),
            project_id=payload.get("project_id"),
            audit_actor="agent",
        )


__all__ = [
    "CONNECTOR_API_PREFIX",
    "CONNECTOR_ID",
    "CONNECTOR_INVOKE_PATH",
    "CONNECTOR_MANIFEST_PATH",
    "CONNECTOR_PROTOCOL_ID",
    "CONNECTOR_WS_PATH",
    "ConnectorService",
]
