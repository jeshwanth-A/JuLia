"""Agent API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dev.backend.routers.deps import ErrorHandlingRoute, get_current_user
from dev.backend.services.container import (
    get_agent_service,
    get_personalization_service,
    get_project_service,
    get_runtime_backbone_service,
    get_tools_service,
)
from dev.backend.services.contracts import (
    AgentServicePort,
    PersonalizationServicePort,
    ProjectServicePort,
    RuntimeBackboneServicePort,
    ToolsServicePort,
)
from system.kernel.logging import get_logger, log_event
from system.kernel.query_scope import resolve_query_scopes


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
    session_id: str
    turn_id: str | None = None
    work_item_id: str | None = None
    work_item_ref: str | None = None
    action_id: str | None = None
    response_interaction: Dict[str, Any] | None = None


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
    result = service.query(payload.text, context_payload)
    project_id = str(payload.project_id or "").strip()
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: ToolsServicePort = Depends(get_tools_service),
) -> Dict[str, Any]:
    payload = service.list_tool_schemas(
        user_id=str(current_user.get("id", "")).strip() or None,
        project_id=project_id,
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


@router.get("/response-interaction", response_model=ResponseInteractionEnvelopeResponse)
def get_response_interaction(
    session_id: str,
    turn_id: str | None = None,
    work_item_id: str | None = None,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.get_response_interaction(
            session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/interactions/current", response_model=ResponseInteractionEnvelopeResponse)
def get_response_interaction_alias(
    session_id: str,
    turn_id: str | None = None,
    work_item_id: str | None = None,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.get_response_interaction(
            session_id,
            turn_id=turn_id,
            work_item_id=work_item_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/response-interaction/apply", response_model=ResponseInteractionEnvelopeResponse
)
def apply_response_interaction(
    payload: ResponseInteractionRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.apply_response_interaction(payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/interactions/apply", response_model=ResponseInteractionEnvelopeResponse)
def apply_response_interaction_alias(
    payload: ResponseInteractionRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.apply_response_interaction(payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/response-interaction/continue")
def continue_response_interaction(
    payload: ResponseInteractionRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.continue_response_interaction(
            payload.model_dump(exclude_none=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/interactions/continue")
def continue_response_interaction_alias(
    payload: ResponseInteractionRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        return service.continue_response_interaction(
            payload.model_dump(exclude_none=True)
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
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        log_event(logger, "agent_tool_start", tool_name=payload.name)
        result = service.run_tool(payload.name, payload.args)
        log_event(logger, "agent_tool_complete", tool_name=payload.name)
        return {"result": result}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/tool-call")
def tool_call(
    payload: ToolRequest,
    service: AgentServicePort = Depends(get_agent_service),
) -> Dict[str, Any]:
    try:
        result = service.run_tool(payload.name, payload.args)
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
    personalization_service: PersonalizationServicePort = Depends(
        get_personalization_service
    ),
) -> Dict[str, Any]:
    try:
        return personalization_service.list_scoped_memory(
            current_user["id"],
            scope=scope,
            project_id=str(project_id or ""),
            session_id=str(session_id or ""),
            include_inherited=include_inherited,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/memory")
def create_scoped_memory(
    payload: ScopedMemoryCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    personalization_service: PersonalizationServicePort = Depends(
        get_personalization_service
    ),
) -> Dict[str, Any]:
    try:
        return personalization_service.create_scoped_memory(
            current_user["id"],
            payload.model_dump(exclude_none=True),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.delete("/memory/{memory_id}")
def delete_scoped_memory(
    memory_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    personalization_service: PersonalizationServicePort = Depends(
        get_personalization_service
    ),
) -> Dict[str, Any]:
    try:
        return personalization_service.delete_scoped_memory(
            current_user["id"], memory_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
