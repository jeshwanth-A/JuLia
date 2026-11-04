"""Agent API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import (
    get_agent_service,
    get_memory_service,
    get_personalization_service,
    get_project_service,
    get_runtime_backbone_service,
    get_tools_service,
)
from harness.fora.backend.services.contracts import (
    AgentServicePort,
    MemoryServicePort,
    PersonalizationServicePort,
    ProjectServicePort,
    RuntimeBackboneServicePort,
    ToolsServicePort,
)
from system.kernel.logging import get_logger, log_event
from system.kernel.query_scope import resolve_query_scopes
from tools.runtime.tool_payload_safety import strip_internal_tool_approval_flags


router = APIRouter(
    prefix="/api/agent",
    tags=["agent"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)
logger = get_logger(__name__)
JULIA_AGENT_CONNECTOR_PROTOCOL = "julia.external.rest.v1"
_SUPPORTED_CONNECTOR_LIFECYCLE_ACTIONS = {"enable", "disable", "switch"}
_UNSUPPORTED_CONNECTOR_LIFECYCLE_ACTIONS = {"pause", "resume"}


class AgentHealthResponse(BaseModel):
    ok: bool
    status: str
    connection_state: str | None = None
    details: Dict[str, Any] | None = None


class AgentDefinitionResponse(BaseModel):
    agent_id: str
    name: str
    description: str
    adapter: str
    system_prompt: str | None = None
    capabilities: Dict[str, bool]
    enabled: bool
    metadata: Dict[str, Any]
    active: bool
    connection_state: str
    health: AgentHealthResponse
    status: str
    adapter_ref: str | None = None
    profile: str | None = None
    settings_ref: str | None = None


class AgentLifecycleListResponse(BaseModel):
    active_agent_id: str | None = None
    agents: list[AgentDefinitionResponse]


class AdapterSettingsSchemaField(BaseModel):
    type: str
    description: str | None = None
    default: Any | None = None
    secret: bool | None = None
    enum: list[str] | None = None


class AdapterManifestResponse(BaseModel):
    adapter_id: str
    label: str
    mode: str
    description: str | None = None
    settings_schema: Dict[str, Any]
    health: AgentHealthResponse
    connection_state: str
    feature_flags: Dict[str, bool] | None = None
    metadata: Dict[str, Any] | None = None


class AdapterManifestListResponse(BaseModel):
    count: int
    adapters: list[AdapterManifestResponse]


class AdapterSchemaResponse(BaseModel):
    adapter_id: str
    settings_schema: Dict[str, Any]
    secret_fields: list[str]


class QueryRequest(BaseModel):
    text: str
    context: Dict[str, Any] = Field(default_factory=dict)
    parts: list[Dict[str, Any]] = Field(default_factory=list)
    project_id: str | None = None
    conversation_id: str | None = None
    session_id: str | None = None
    memory_scope: str | None = None
    access_scope: str | None = None
    context_type: str = "coding"
    session_overrides: Dict[str, Any] = Field(default_factory=dict)
    persist: bool = True


class ToolRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")
    args: Dict[str, Any] = Field(default_factory=dict)


class ScopedMemoryCreateRequest(BaseModel):
    scope: str = "conversation"
    project_id: str | None = None
    session_id: str | None = None
    text: str = Field(min_length=1)
    source: str | None = None
    anchor_message_id: str | None = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


def _legacy_memory_scope(value: str | None) -> str:
    token = str(value or "").strip().lower()
    if token in {"workspace", "project", "conversation"}:
        return token
    return "conversation"


def _source_kind(value: Any, fallback: str = "forge_memory") -> str:
    if isinstance(value, dict):
        kind = str(value.get("kind") or "").strip()
        if kind:
            return kind
    kind = str(value or "").strip()
    return kind or fallback


def _legacy_record_from_saved_note(note: Dict[str, Any]) -> Dict[str, Any]:
    source = note.get("source")
    return {
        "id": str(note.get("id") or ""),
        "user_id": str(note.get("user_id") or ""),
        "scope": "conversation",
        "project_id": note.get("project_id"),
        "session_id": note.get("session_id"),
        "text": str(note.get("content") or ""),
        "source": _source_kind(source, "forge_saved_context_note"),
        "anchor_message_id": note.get("assistant_message_id"),
        "metadata": {
            "compatibility_source": "forge_saved_context_note",
            "schema_version": note.get("schema_version"),
            "status": note.get("status"),
            "source": source,
        },
        "created_at": str(note.get("created_at") or ""),
        "updated_at": str(note.get("updated_at") or ""),
    }


def _legacy_record_from_durable_memory(memory: Dict[str, Any]) -> Dict[str, Any]:
    source = memory.get("source")
    scope = "workspace" if memory.get("scope") == "all_projects" else "project"
    raw_metadata = memory.get("metadata")
    metadata = dict(raw_metadata) if isinstance(raw_metadata, dict) else {}
    metadata.update(
        {
            "compatibility_source": "forge_durable_memory",
            "schema_version": memory.get("schema_version"),
            "status": memory.get("status"),
            "kind": memory.get("kind"),
            "tags": list(memory.get("tags") or []),
            "confidence": memory.get("confidence"),
            "importance": memory.get("importance"),
            "source": source,
        }
    )
    return {
        "id": str(memory.get("id") or ""),
        "user_id": str(memory.get("user_id") or ""),
        "scope": scope,
        "project_id": memory.get("project_id"),
        "session_id": None,
        "text": str(memory.get("content") or ""),
        "source": _source_kind(source, "forge_durable_memory"),
        "anchor_message_id": None,
        "metadata": metadata,
        "created_at": str(memory.get("created_at") or ""),
        "updated_at": str(memory.get("updated_at") or ""),
    }


def _sort_legacy_memory_records(records: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    return sorted(
        records,
        key=lambda row: str(row.get("updated_at") or row.get("created_at") or ""),
        reverse=True,
    )


def _legacy_memory_kind(scope: str, metadata: Dict[str, Any]) -> str:
    requested = str(metadata.get("kind") or "").strip()
    allowed = {
        "project_fact",
        "user_preference",
        "project_rule",
        "workflow_rule",
        "tooling_fact",
        "correction",
        "decision",
        "constraint",
    }
    if requested in allowed:
        return requested
    return "workflow_rule" if scope == "workspace" else "project_fact"


class SelectionProposalRequest(BaseModel):
    session_id: str = Field(min_length=1)
    turn_id: str | None = None
    proposal_id: str | None = None
    proposed_tool_ids: list[str] = Field(default_factory=list)
    proposed_agent_ids: list[str] = Field(default_factory=list)


class SelectionLockRequest(BaseModel):
    session_id: str = Field(min_length=1)
    turn_id: str | None = None
    proposal_id: str | None = None
    approved_tool_ids: list[str] = Field(default_factory=list)
    approved_agent_ids: list[str] = Field(default_factory=list)
    approved_by: str = "user"


class SelectionStateResponse(BaseModel):
    session_id: str
    turn_id: str | None = None
    source: str
    proposal_selection: Dict[str, Any] | None = None
    execution_scope: Dict[str, Any] | None = None


class ResponseInteractionRequest(BaseModel):
    session_id: str = Field(min_length=1)
    turn_id: str | None = None
    work_item_id: str | None = None
    project_id: str | None = None
    action_id: str | None = None
    state: Dict[str, Any] = Field(default_factory=dict)
    state_patch: Dict[str, Any] = Field(default_factory=dict)
    selection: Dict[str, Any] = Field(default_factory=dict)
    values: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)
    prompt: str | None = None
    field_id: str | None = None
    state_key: str | None = None
    value: Any | None = None


class ResponseInteractionEnvelopeResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    schema_: str | None = Field(default=None, alias="schema")
    project_id: str | None = None
    session_id: str
    turn_id: str | None = None
    work_item_id: str | None = None
    work_item_ref: str | None = None
    action_id: str | None = None
    irb: Dict[str, Any] | None = None
    continuation: Dict[str, Any] | None = None
    error: Dict[str, Any] | None = None
    response_interaction: Dict[str, Any] | None = None


class IrbActionRequest(BaseModel):
    irb_id: str | None = None
    project_id: str | None = None
    session_id: str = Field(min_length=1)
    turn_id: str | None = None
    work_item_id: str | None = None
    action_id: str | None = None
    action_type: str | None = None
    state: Dict[str, Any] = Field(default_factory=dict)
    state_patch: Dict[str, Any] = Field(default_factory=dict)
    values: Dict[str, Any] = Field(default_factory=dict)
    selection: Dict[str, Any] = Field(default_factory=dict)
    resource_id: str | None = None
    approval: Dict[str, Any] = Field(default_factory=dict)
    client_context: Dict[str, Any] = Field(default_factory=dict)
    prompt: str | None = None
    field_id: str | None = None
    state_key: str | None = None
    value: Any | None = None


def _scoped_response_interaction_payload(
    payload: ResponseInteractionRequest,
    current_user: Dict[str, Any],
) -> Dict[str, Any]:
    data = payload.model_dump(exclude_none=True)
    data["user_id"] = str(current_user.get("id", "") or "")
    return data


def _scoped_irb_payload(
    payload: IrbActionRequest,
    current_user: Dict[str, Any],
) -> Dict[str, Any]:
    data = payload.model_dump(exclude_none=True)
    data["user_id"] = str(current_user.get("id", "") or "")
    return data


class RegisterAgentRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")
    adapter: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    name: str = Field(default="")
    description: str = Field(default="")
    capabilities: Dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    metadata: Dict[str, Any] = Field(default_factory=dict)
    adapter_reference: Dict[str, Any] | None = None
    adapter_settings: Dict[str, Any] | None = None
    adapter_ref: str | None = None
    profile: str | None = None
    settings_ref: str | None = None
    status: str | None = None
    health: Dict[str, Any] = Field(default_factory=dict)
    creator_agent_id: str | None = None
    creator_capabilities: Dict[str, Any] | None = None


class UpdateAgentRequest(BaseModel):
    name: str | None = None
    adapter: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_.-]+$")
    description: str | None = None
    capabilities: Dict[str, Any] | None = None
    enabled: bool | None = None
    metadata: Dict[str, Any] | None = None
    adapter_reference: Dict[str, Any] | None = None
    adapter_settings: Dict[str, Any] | None = None
    adapter_ref: str | None = None
    profile: str | None = None
    settings_ref: str | None = None
    status: str | None = None
    health: Dict[str, Any] | None = None
    creator_agent_id: str | None = None
    creator_capabilities: Dict[str, Any] | None = None


class AgentLifecycleRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")


def _active_agent_payload(payload: Dict[str, Any]) -> Dict[str, Any] | None:
    active_agent_id = str(payload.get("active_agent_id", "") or "").strip()
    agents = payload.get("agents")
    if not active_agent_id or not isinstance(agents, list):
        return None
    for agent in agents:
        if not isinstance(agent, dict):
            continue
        if str(agent.get("agent_id", "")).strip() == active_agent_id:
            return agent
    return None


def _run_query_request(
    payload: QueryRequest,
    *,
    current_user: Dict[str, Any],
    service: AgentServicePort,
    project_service: ProjectServicePort,
) -> Dict[str, Any]:
    log_event(
        logger,
        "agent_query_start",
        user_id=current_user.get("id"),
        text_length=len(payload.text.strip()),
        persist=payload.persist,
    )
    context_payload = dict(payload.context or {})
    merged_overrides = context_payload.get("session_overrides")
    session_overrides = (
        dict(merged_overrides) if isinstance(merged_overrides, dict) else {}
    )
    session_overrides.update(dict(payload.session_overrides or {}))
    context_payload.update(
        {
            "user_id": str(current_user.get("id", "") or ""),
            "project_id": str(
                payload.project_id or context_payload.get("project_id", "") or ""
            ),
            "session_id": str(
                payload.session_id
                or payload.conversation_id
                or payload.project_id
                or context_payload.get("session_id", "")
                or ""
            ),
            "context_type": str(
                payload.context_type
                or context_payload.get("context_type", "coding")
                or "coding"
            ),
            "session_overrides": session_overrides,
        }
    )
    memory_scope, access_scope = resolve_query_scopes(
        memory_scope=payload.memory_scope,
        access_scope=payload.access_scope,
        context=context_payload,
        session_overrides=session_overrides,
    )
    context_payload["memory_scope"] = memory_scope
    context_payload["access_scope"] = access_scope
    session_overrides["memory_scope"] = memory_scope
    session_overrides["access_scope"] = access_scope
    if payload.parts:
        context_payload["attachment_parts"] = [
            dict(part) for part in payload.parts if isinstance(part, dict)
        ]
    project_id = str(context_payload.get("project_id") or "").strip()
    if project_id:
        project_service.get_project(current_user["id"], project_id)
    result = service.query(payload.text, context_payload)
    if payload.persist and project_id:
        conversation = project_service.record_agent_exchange(
            user_id=current_user["id"],
            project_id=project_id,
            query_text=payload.text,
            response_text=str(result.get("public_text", result.get("response", ""))),
            conversation_id=payload.conversation_id,
        )
        result["conversation_id"] = conversation["id"]
    log_event(
        logger,
        "agent_query_complete",
        user_id=current_user.get("id"),
        steps=len(result.get("steps", [])) if isinstance(result, dict) else 0,
    )
    return result


def _direct_tool_scope(args: Dict[str, Any] | None) -> tuple[str | None, str | None]:
    payload = args if isinstance(args, dict) else {}
    context = payload.get("context")
    context_payload = context if isinstance(context, dict) else {}
    project_id = str(
        payload.get("project_id")
        or payload.get("projectId")
        or context_payload.get("project_id")
        or ""
    ).strip()
    access_scope = str(
        payload.get("access_scope")
        or payload.get("accessScope")
        or context_payload.get("access_scope")
        or ""
    ).strip()
    return project_id or None, access_scope or None


def _direct_tool_args(args: Dict[str, Any] | None) -> Dict[str, Any]:
    return strip_internal_tool_approval_flags(args)


@router.get("/letter-runtime")
def get_letter_runtime(
    project_id: str = Query(""),
    session_id: str = Query(""),
    current_user: Dict[str, Any] = Depends(get_current_user),
    project_service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    """Last letter runtime snapshot for view work. Fora persist, not Forge.

    The snapshot is stored by project id alone, so the project must belong to
    the caller (404 otherwise): one user must not read another's runtime.
    """
    from harness.fora.session_runtime import load_session_runtime

    if str(project_id or "").strip():
        try:
            project_service.get_project(current_user["id"], project_id.strip())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    stored = load_session_runtime(project_id, session_id)
    return {
        "runtime_id": stored.get("runtime_id"),
        "runtime": stored.get("runtime") or {},
    }


@router.get("/adapters", response_model=AdapterManifestListResponse)
def list_adapter_manifests(
    service: AgentServicePort = Depends(get_agent_service),
) -> Any:
    return service.list_adapter_manifests()


@router.get(
    "/adapters/{adapter_id}/settings-schema", response_model=AdapterSchemaResponse
)
def get_adapter_settings_schema(
    adapter_id: str,
    service: AgentServicePort = Depends(get_agent_service),
) -> Any:
    try:
        return service.get_adapter_settings_schema(adapter_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/tools")
def list_tool_schemas(
    project_id: str | None = None,
    capability_selection: list[str] | None = Query(default=None),
    execution_mode: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    payload = service.list_tool_schemas(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
        capability_selection=capability_selection,
        execution_mode=execution_mode,
    )
    payload["protocol"] = JULIA_AGENT_CONNECTOR_PROTOCOL
    payload["tool_execution"] = "julia_managed"
    return payload


@router.get("/context")
def get_connector_context(
    project_id: str | None = None,
    context_type: str = "coding",
    session_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    agent_service: AgentServicePort = Depends(get_agent_service),
    personalization_service: PersonalizationServicePort = Depends(
        get_personalization_service
    ),
    runtime_backbone_service: RuntimeBackboneServicePort = Depends(
        get_runtime_backbone_service
    ),
) -> Dict[str, Any]:
    resolved_session_id = str(session_id or project_id or "")
    lifecycle = agent_service.list_agents()
    active_agent_id = lifecycle.get("active_agent_id")
    personalization = personalization_service.get_turn_injection_payload(
        current_user["id"],
        str(project_id or ""),
        context_type=str(context_type or "coding") or "coding",
        session_id=resolved_session_id,
        turn_id=f"context-preview:{active_agent_id or 'none'}",
        session_overrides=(
            {"active_brain_id": active_agent_id}
            if isinstance(active_agent_id, str) and active_agent_id.strip()
            else {}
        ),
    )
    selection_state = agent_service.get_selection_state(resolved_session_id)
    return {
        "protocol": JULIA_AGENT_CONNECTOR_PROTOCOL,
        "platform": {
            "authority": "JuLia",
            "tool_execution": "julia_managed",
        },
        "active_agent_id": active_agent_id,
        "active_agent": _active_agent_payload(lifecycle),
        "agents": lifecycle.get("agents", []),
        "capability_matrix": runtime_backbone_service.get_capability_matrix(
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        ),
        "view_state": runtime_backbone_service.get_view_state(
            user_id=str(current_user.get("id", "")).strip() or None,
            project_id=project_id,
        ),
        "personalization": personalization,
        "selection_state": selection_state,
        "supported_lifecycle_actions": sorted(_SUPPORTED_CONNECTOR_LIFECYCLE_ACTIONS),
    }


@router.get("/health")
def get_connector_health(
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    lifecycle = service.list_agents()
    adapters = service.list_adapter_manifests()
    active_agent = _active_agent_payload(lifecycle)
    return {
        "protocol": JULIA_AGENT_CONNECTOR_PROTOCOL,
        "active_agent_id": lifecycle.get("active_agent_id"),
        "active_agent": active_agent,
        "active_health": (
            dict(active_agent.get("health", {}))
            if isinstance(active_agent, dict)
            else {}
        ),
        "adapters": adapters.get("adapters", []),
        "count": adapters.get("count", 0),
        "supported_lifecycle_actions": sorted(_SUPPORTED_CONNECTOR_LIFECYCLE_ACTIONS),
    }


@router.get("/lifecycle", response_model=AgentLifecycleListResponse)
def list_agents(
    service: AgentServicePort = Depends(get_agent_service),
) -> Any:
    return service.list_agents()


@router.post("/register")
def register_agent(
    payload: RegisterAgentRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.register_agent(
            payload.model_dump(exclude_none=True),
            creator_agent_id=payload.creator_agent_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{agent_id}")
def update_agent(
    agent_id: str,
    payload: UpdateAgentRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.update_agent(
            agent_id,
            payload.model_dump(exclude_none=True),
            creator_agent_id=payload.creator_agent_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/enable")
def enable_agent(
    payload: AgentLifecycleRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.enable_agent(payload.agent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/disable")
def disable_agent(
    payload: AgentLifecycleRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.disable_agent(payload.agent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/switch")
def switch_agent(
    payload: AgentLifecycleRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.switch_agent(payload.agent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{agent_id}")
def delete_agent(
    agent_id: str,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.delete_agent(agent_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lifecycle/{action}")
def connector_lifecycle_action(
    action: str,
    payload: AgentLifecycleRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    token = str(action or "").strip().lower()
    try:
        if token == "enable":
            return service.enable_agent(payload.agent_id)
        if token == "disable":
            return service.disable_agent(payload.agent_id)
        if token == "switch":
            return service.switch_agent(payload.agent_id)
        if token in _UNSUPPORTED_CONNECTOR_LIFECYCLE_ACTIONS:
            raise HTTPException(
                status_code=501,
                detail=(
                    f"Lifecycle action '{token}' is not implemented. "
                    "Supported actions: enable, disable, switch."
                ),
            )
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported lifecycle action '{token}'. "
                "Supported actions: enable, disable, switch."
            ),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/selection", response_model=SelectionStateResponse)
def get_selection_state(
    session_id: str,
    turn_id: str | None = None,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    return service.get_selection_state(session_id, turn_id=turn_id)


@router.get("/proposals/current", response_model=SelectionStateResponse)
def get_current_selection_proposal(
    session_id: str,
    turn_id: str | None = None,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    return service.get_selection_state(session_id, turn_id=turn_id)


@router.get("/scope/current", response_model=SelectionStateResponse)
def get_current_execution_scope(
    session_id: str,
    turn_id: str | None = None,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    return service.get_selection_state(session_id, turn_id=turn_id)


@router.post("/selection/propose", response_model=SelectionStateResponse)
def create_selection_proposal(
    payload: SelectionProposalRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.create_selection_proposal(payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/selection/lock", response_model=SelectionStateResponse)
def lock_selection_proposal(
    payload: SelectionLockRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.lock_selection_proposal(payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/proposals/lock", response_model=SelectionStateResponse)
def lock_selection_proposal_alias(
    payload: SelectionLockRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.lock_selection_proposal(payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/irb/current", response_model=ResponseInteractionEnvelopeResponse)
def get_current_irb(
    session_id: str,
    turn_id: str | None = None,
    work_item_id: str | None = None,
    project_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.get_irb(
            session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            user_id=current_user.get("id"),
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/irb/actions", response_model=ResponseInteractionEnvelopeResponse)
def apply_irb_action(
    payload: IrbActionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.apply_irb_action(_scoped_irb_payload(payload, current_user))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/response-interaction", response_model=ResponseInteractionEnvelopeResponse)
def get_response_interaction(
    session_id: str,
    turn_id: str | None = None,
    work_item_id: str | None = None,
    project_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.get_response_interaction(
            session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            user_id=current_user.get("id"),
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/interactions/current", response_model=ResponseInteractionEnvelopeResponse)
def get_response_interaction_alias(
    session_id: str,
    turn_id: str | None = None,
    work_item_id: str | None = None,
    project_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.get_response_interaction(
            session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
            user_id=current_user.get("id"),
            project_id=project_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/response-interaction/apply", response_model=ResponseInteractionEnvelopeResponse
)
def apply_response_interaction(
    payload: ResponseInteractionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.apply_response_interaction(
            _scoped_response_interaction_payload(payload, current_user)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/interactions/apply", response_model=ResponseInteractionEnvelopeResponse)
def apply_response_interaction_alias(
    payload: ResponseInteractionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.apply_response_interaction(
            _scoped_response_interaction_payload(payload, current_user)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/response-interaction/continue")
def continue_response_interaction(
    payload: ResponseInteractionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.continue_response_interaction(
            _scoped_response_interaction_payload(payload, current_user)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/interactions/continue")
def continue_response_interaction_alias(
    payload: ResponseInteractionRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.continue_response_interaction(
            _scoped_response_interaction_payload(payload, current_user)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/query")
def query(
    payload: QueryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
    project_service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        return _run_query_request(
            payload,
            current_user=current_user,
            service=service,
            project_service=project_service,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/models")
def agent_models(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Model catalog via the selected agent — Fora does not call the engine."""
    del current_user
    import os

    from harness.fora.host_adapter import fetch_models

    agent_url = (
        os.environ.get("FORA_AGENT_URL") or "http://127.0.0.1:7201"
    ).rstrip("/")
    payload = fetch_models(agent_url)
    payload["agent_url"] = agent_url
    return payload


@router.post("/respond")
def respond(
    payload: QueryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
    project_service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        result = _run_query_request(
            payload,
            current_user=current_user,
            service=service,
            project_service=project_service,
        )
        result["protocol"] = JULIA_AGENT_CONNECTOR_PROTOCOL
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/tool")
def run_tool(
    payload: ToolRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
    project_service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        args = _direct_tool_args(payload.args)
        project_id, access_scope = _direct_tool_scope(args)
        if project_id:
            project_service.get_project(current_user["id"], project_id)
        log_event(logger, "agent_tool_start", tool_name=payload.name)
        result = service.run_tool(
            payload.name,
            args,
            user_id=current_user["id"],
            project_id=project_id,
            access_scope=access_scope,
        )
        log_event(logger, "agent_tool_complete", tool_name=payload.name)
        return {"result": result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/tool-call")
def tool_call(
    payload: ToolRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: AgentServicePort = Depends(get_agent_service),
    project_service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    try:
        args = _direct_tool_args(payload.args)
        project_id, access_scope = _direct_tool_scope(args)
        if project_id:
            project_service.get_project(current_user["id"], project_id)
        result = service.run_tool(
            payload.name,
            args,
            user_id=current_user["id"],
            project_id=project_id,
            access_scope=access_scope,
        )
        return {
            "protocol": JULIA_AGENT_CONNECTOR_PROTOCOL,
            "tool_name": payload.name,
            "output": result,
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reset")
def reset(service: AgentServicePort = Depends(get_agent_service)) -> Dict[str, bool]:
    return service.reset()


@router.get("/budget")
def budget(service: AgentServicePort = Depends(get_agent_service)) -> Dict[str, Any]:
    return service.budget()


@router.get("/memory")
def list_scoped_memory(
    scope: str = "conversation",
    project_id: str | None = None,
    session_id: str | None = None,
    include_inherited: bool = False,
    limit: int = 50,
    current_user: Dict[str, Any] = Depends(get_current_user),
    memory_service: MemoryServicePort = Depends(get_memory_service),
    personalization_service: PersonalizationServicePort = Depends(
        get_personalization_service
    ),
) -> Dict[str, Any]:
    try:
        user_id = current_user["id"]
        scope_token = _legacy_memory_scope(scope)
        project_token = str(project_id or "").strip() or None
        session_token = str(session_id or "").strip() or None
        records: list[Dict[str, Any]] = []

        if scope_token == "project" and not project_token:
            raise ValueError("project_id is required for project memory.")

        if scope_token == "conversation":
            notes = memory_service.list_saved_context_notes(
                user_id,
                project_id=project_token,
                session_id=session_token,
                status="active",
            )
            records.extend(
                _legacy_record_from_saved_note(row)
                for row in list(notes.get("records") or [])
                if isinstance(row, dict)
            )
            if include_inherited and project_token:
                project_memories = memory_service.list_durable_memories(
                    user_id,
                    project_id=project_token,
                    scope="project",
                    status="active",
                )
                records.extend(
                    _legacy_record_from_durable_memory(row)
                    for row in list(project_memories.get("records") or [])
                    if isinstance(row, dict)
                )

        if scope_token == "project":
            project_memories = memory_service.list_durable_memories(
                user_id,
                project_id=project_token,
                scope="project",
                status="active",
            )
            records.extend(
                _legacy_record_from_durable_memory(row)
                for row in list(project_memories.get("records") or [])
                if isinstance(row, dict)
            )

        if scope_token == "workspace" or include_inherited:
            workspace_memories = memory_service.list_durable_memories(
                user_id,
                scope="all_projects",
                status="active",
            )
            records.extend(
                _legacy_record_from_durable_memory(row)
                for row in list(workspace_memories.get("records") or [])
                if isinstance(row, dict)
            )

        records = _sort_legacy_memory_records(records)
        row_limit = max(1, min(int(limit or 50), 200))
        try:
            shadow = personalization_service.list_scoped_memory(
                user_id,
                scope=scope_token,
                project_id=str(project_token or ""),
                session_id=str(session_token or ""),
                include_inherited=include_inherited,
                limit=row_limit,
            )
            shadow_count = int(shadow.get("count") or 0)
            if shadow_count:
                log_event(
                    logger,
                    "memory.legacy_agent_memory.shadow_read",
                    legacy_count=shadow_count,
                    forge_count=len(records),
                    scope=scope_token,
                )
        except Exception:
            pass
        return {
            "count": len(records[:row_limit]),
            "records": records[:row_limit],
            "compatibility": {
                "source": "forge_memory_service",
                "legacy_endpoint": "/api/agent/memory",
            },
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/memory")
def create_scoped_memory(
    payload: ScopedMemoryCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    memory_service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    try:
        user_id = current_user["id"]
        data = payload.model_dump(exclude_none=True)
        scope_token = _legacy_memory_scope(payload.scope)
        metadata = dict(payload.metadata or {})
        text = " ".join(str(payload.text or "").split())
        if scope_token == "conversation":
            note = memory_service.create_saved_context_note(
                user_id,
                {
                    "project_id": payload.project_id,
                    "session_id": payload.session_id,
                    "assistant_message_id": (
                        payload.anchor_message_id
                        or str(metadata.get("assistant_message_id") or "").strip()
                        or "legacy-agent-memory"
                    ),
                    "content": text,
                    "order_index": int(metadata.get("order_index") or 0),
                    "source": {
                        "kind": "legacy_agent_memory",
                        "project_id": payload.project_id,
                        "session_id": payload.session_id,
                        "message_id": payload.anchor_message_id,
                    },
                },
            )
            return {"record": _legacy_record_from_saved_note(note)}

        memory = memory_service.create_durable_memory(
            user_id,
            {
                "project_id": payload.project_id,
                "session_id": payload.session_id,
                "scope": "all_projects" if scope_token == "workspace" else "project",
                "kind": _legacy_memory_kind(scope_token, metadata),
                "content": text,
                "confidence": 1.0,
                "importance": metadata.get("importance", 0.5),
                "source": {
                    "kind": "legacy_agent_memory",
                    "project_id": payload.project_id,
                    "session_id": payload.session_id,
                    "message_id": payload.anchor_message_id,
                },
                "metadata": {
                    **metadata,
                    "legacy_agent_memory": True,
                    "legacy_scope": scope_token,
                    "legacy_source": data.get("source"),
                },
            },
        )
        return {"record": _legacy_record_from_durable_memory(memory)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.delete("/memory/{memory_id}")
def delete_scoped_memory(
    memory_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    memory_service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    try:
        try:
            memory_service.delete_durable_memory(
                current_user["id"], memory_id, reason="user_forget"
            )
        except KeyError:
            memory_service.delete_saved_context_note(
                current_user["id"], memory_id, reason="user_forget"
            )
        return {
            "memory_id": str(memory_id),
            "deleted": True,
            "compatibility": {
                "source": "forge_memory_service",
                "legacy_endpoint": "/api/agent/memory/{memory_id}",
            },
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class GrokBuildLoopRequest(BaseModel):
    text: str = Field(min_length=1)
    project_id: str | None = None
    session_id: str | None = None
    model: str | None = None
    cwd: str | None = None
    timeout_seconds: int | None = Field(default=None, ge=15, le=900)
    max_turns: int | None = Field(default=None, ge=1, le=40)
    yolo: bool = True


@router.get("/loops")
def list_agent_loops(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    del current_user
    from harness.fora.backend.services.grok_build_loop_service import grok_build_status

    grok = grok_build_status()
    return {
        "loops": [
            {
                "id": "forge",
                "label": "Forge",
                "description": "Forge ReAct product agent (memory, IRB, Forge tools).",
                "available": True,
                "detail": "Default governed product loop.",
            },
            {
                "id": "opencode",
                "label": "OpenCode",
                "description": "Embedded OpenCode engine coding agent loop.",
                "available": True,
                "detail": "Uses the embedded engine session/tool loop.",
            },
            {
                "id": "grok_build",
                "label": "Grok Build",
                "description": "Grok Build CLI harness agent loop (headless).",
                "available": bool(grok.get("available")),
                "detail": str(grok.get("detail") or ""),
                "binary": str(grok.get("binary") or ""),
                "version": str(grok.get("version") or ""),
            },
        ],
        "default": "forge",
        "grok_build": grok,
    }


@router.get("/loops/grok-build/status")
def get_grok_build_loop_status(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    del current_user
    from harness.fora.backend.services.grok_build_loop_service import grok_build_status

    return grok_build_status()


@router.post("/loops/grok-build")
def run_grok_build_agent_loop(
    payload: GrokBuildLoopRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    project_service: ProjectServicePort = Depends(get_project_service),
) -> Dict[str, Any]:
    from harness.fora.backend.services.grok_build_loop_service import (
        GrokBuildLoopError,
        run_grok_build_loop,
    )

    user_id = str((current_user or {}).get("id") or "").strip()
    project_id = str(payload.project_id or "").strip()
    cwd = str(payload.cwd or "").strip() or None

    if project_id:
        try:
            project = project_service.get_project(user_id, project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        if not cwd:
            try:
                from system.kernel.project_workspace import workspace_path_from_project

                resolved = workspace_path_from_project(project if isinstance(project, dict) else {})
                cwd = str(resolved or "").strip() or None
            except Exception:
                state = {}
                if isinstance(project, dict):
                    state = dict(project.get("state") or {})
                raw = state.get("workspace_path")
                cwd = str(raw or "").strip() or None

    try:
        result = run_grok_build_loop(
            prompt=payload.text,
            cwd=cwd,
            model=payload.model,
            timeout_seconds=payload.timeout_seconds,
            max_turns=payload.max_turns,
            yolo=bool(payload.yolo),
        )
    except GrokBuildLoopError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Grok Build loop failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    log_event(
        logger,
        "grok_build_loop_complete",
        ok=bool(result.get("ok")),
        elapsed_ms=int(result.get("elapsed_ms") or 0),
        project_id=project_id or None,
    )
    return {
        "loop": "grok_build",
        "output": {
            "response": str(result.get("response") or ""),
            "model_used": str(result.get("model") or "grok-build"),
            "steps": [],
            "annotation": {
                "agent_loop": "grok_build",
                "ok": bool(result.get("ok")),
                "elapsed_ms": int(result.get("elapsed_ms") or 0),
                "cwd": str(result.get("cwd") or ""),
                "exit_code": int(result.get("exit_code") or 0),
            },
        },
        "result": result,
        "session_id": payload.session_id,
        "project_id": project_id or None,
    }
