"""Forge memory API routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from harness.fora.backend.routers.deps import ErrorHandlingRoute, get_current_user
from harness.fora.backend.services.container import get_memory_service
from harness.fora.backend.services.contracts import MemoryServicePort


router = APIRouter(
    prefix="/api/memory",
    tags=["memory"],
    dependencies=[Depends(get_current_user)],
    route_class=ErrorHandlingRoute,
)


class SavedContextNoteCreateRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    assistant_message_id: str = Field(min_length=1)
    scope: str = "project"
    content: str = Field(min_length=1)
    order_index: int = 0
    source: Dict[str, Any] | None = None
    privacy: Dict[str, Any] | None = None


class SavedContextNoteUpdateRequest(BaseModel):
    content: str | None = None
    order_index: int | None = None
    privacy: Dict[str, Any] | None = None


class DurableMemoryCreateRequest(BaseModel):
    project_id: str | None = None
    scope: str = "project"
    kind: str = "project_fact"
    content: str = Field(min_length=1)
    normalized_subject: str | None = None
    tags: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    importance: float = 0.5
    status: str = "active"
    pinned: bool = False
    deprioritized: bool = False
    injection_disabled: bool = False
    source: Dict[str, Any] | None = None
    source_refs: list[Dict[str, Any]] = Field(default_factory=list)
    privacy: Dict[str, Any] | None = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    valid_from: str | None = None
    valid_until: str | None = None
    allow_tombstone_restore: bool = False


class ExplicitRememberRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str | None = None
    message_id: str | None = None
    assistant_message_id: str | None = None
    scope: str = "project"
    kind: str = "project_fact"
    content: str = Field(min_length=1)
    normalized_subject: str | None = None
    tags: list[str] = Field(default_factory=list)
    confidence: float = 1.0
    importance: float = 0.8
    pinned: bool = False
    injection_disabled: bool = False
    source: Dict[str, Any] | None = None
    source_refs: list[Dict[str, Any]] = Field(default_factory=list)
    privacy: Dict[str, Any] | None = None
    valid_from: str | None = None
    valid_until: str | None = None
    allow_tombstone_restore: bool = False


class ExplicitForgetRequest(BaseModel):
    memory_id: str | None = None
    note_id: str | None = None
    project_id: str | None = None
    content: str | None = None
    reason: str = "user_forget"
    incorrect: bool = False


class DurableMemoryUpdateRequest(BaseModel):
    kind: str | None = None
    content: str | None = None
    normalized_subject: str | None = None
    tags: list[str] | None = None
    confidence: float | None = None
    importance: float | None = None
    status: str | None = None
    pinned: bool | None = None
    deprioritized: bool | None = None
    injection_disabled: bool | None = None
    privacy: Dict[str, Any] | None = None
    metadata: Dict[str, Any] | None = None
    valid_from: str | None = None
    valid_until: str | None = None


class SummaryCreateRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str | None = None
    scope: str = "session"
    summary_kind: str = "compaction"
    covered_turn_ids: list[str] = Field(default_factory=list)
    covered_message_ids: list[str] = Field(default_factory=list)
    covered_note_ids: list[str] = Field(default_factory=list)
    content: Dict[str, Any] = Field(default_factory=dict)
    token_count_estimate: int = 0
    source: Dict[str, Any] | None = None
    privacy: Dict[str, Any] | None = None
    status: str = "active"
    supersedes_summary_id: str | None = None
    superseded_by_summary_id: str | None = None


class CompactRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    recent_turns_to_keep: int = 4
    include_project_summary: bool = True
    regenerate: bool = False
    trigger: str = "manual"


class AssemblyTraceCreateRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    turn_id: str = Field(min_length=1)
    selected_memory_scope: str = "current_session"
    included_recent_message_ids: list[str] = Field(default_factory=list)
    included_summary_ids: list[str] = Field(default_factory=list)
    included_note_ids: list[str] = Field(default_factory=list)
    included_durable_memory_ids: list[str] = Field(default_factory=list)
    excluded_candidates: list[Dict[str, Any]] = Field(default_factory=list)
    conflicts: list[Dict[str, Any]] = Field(default_factory=list)
    token_budget: Dict[str, Any] = Field(default_factory=dict)
    prompt_block_order: list[str] = Field(default_factory=list)


class CandidateCreateRequest(BaseModel):
    project_id: str = Field(min_length=1)
    content: str = Field(min_length=1)
    kind: str = "project_fact"
    proposed_scope: str = "project"
    normalized_subject: str | None = None
    tags: list[str] = Field(default_factory=list)
    confidence: float = 0.5
    importance: float = 0.5
    reason: str = ""
    source: Dict[str, Any] | None = None
    source_refs: list[Dict[str, Any]] = Field(default_factory=list)
    should_auto_save: bool = False
    needs_user_review: bool = True
    privacy: Dict[str, Any] | None = None
    status: str = "needs_review"
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ExtractCandidatesRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str | None = None
    turn_id: str | None = None
    messages: list[Dict[str, Any]] = Field(default_factory=list)
    current_user_message: str | None = None
    current_user_message_id: str | None = None
    assistant_message: str | None = None
    assistant_message_id: str | None = None
    tool_results: list[Dict[str, Any]] = Field(default_factory=list)
    trigger: str = "turn_finalized"
    auto_accept: bool = True


class CandidateRejectRequest(BaseModel):
    reason: str = ""


class ResolveRequest(BaseModel):
    project_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    turn_id: str | None = None
    current_user_message: str | None = None
    selected_memory_scope: str = "current_session"
    max_context_tokens: int = 0
    token_budget: Dict[str, Any] = Field(default_factory=dict)
    response_policy: Dict[str, Any] = Field(default_factory=dict)
    workspace_instructions: str | None = None
    project_instructions: str | None = None
    continuation_state: Dict[str, Any] = Field(default_factory=dict)
    response_interaction: Dict[str, Any] = Field(default_factory=dict)
    response_interaction_state: Dict[str, Any] = Field(default_factory=dict)
    retrieval_options: Dict[str, Any] = Field(default_factory=dict)
    memory_retrieval: Dict[str, Any] = Field(default_factory=dict)


def _payload(model: BaseModel) -> Dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_none=True)
    return model.dict(exclude_none=True)


def _ensure_existing_session(
    service: MemoryServicePort,
    *,
    user_id: str,
    project_id: str,
    session_id: str,
) -> None:
    persistence = getattr(service, "persistence", None)
    if persistence is None:
        return
    project = persistence.get_project(user_id, project_id)
    conversation = persistence.get_conversation(user_id, session_id)
    if str(conversation.get("project_id") or "") != str(project.get("id") or ""):
        raise ValueError("session_id does not belong to the requested project.")


@router.post("/saved-context-notes")
def create_saved_context_note(
    payload: SavedContextNoteCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    body = _payload(payload)
    _ensure_existing_session(
        service,
        user_id=current_user["id"],
        project_id=body["project_id"],
        session_id=body["session_id"],
    )
    return {"record": service.create_saved_context_note(current_user["id"], body)}


@router.get("/saved-context-notes")
def list_saved_context_notes(
    project_id: str | None = None,
    session_id: str | None = None,
    status: str = "active",
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_saved_context_notes(
        current_user["id"],
        project_id=project_id,
        session_id=session_id,
        status=status,
    )


@router.patch("/saved-context-notes/{note_id}")
def update_saved_context_note(
    note_id: str,
    payload: SavedContextNoteUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return {
        "record": service.update_saved_context_note(
            current_user["id"],
            note_id,
            _payload(payload),
        )
    }


@router.delete("/saved-context-notes/{note_id}")
def delete_saved_context_note(
    note_id: str,
    reason: str = Query(default="user_forget"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.delete_saved_context_note(
        current_user["id"],
        note_id,
        reason=reason,
    )


@router.post("/remember")
def remember_explicit_memory(
    payload: ExplicitRememberRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.remember_explicit_memory(current_user["id"], _payload(payload))


@router.post("/forget")
def forget_explicit_memory(
    payload: ExplicitForgetRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.forget_explicit_memory(current_user["id"], _payload(payload))


@router.post("/durable-memories")
def create_durable_memory(
    payload: DurableMemoryCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return {"record": service.create_durable_memory(current_user["id"], _payload(payload))}


@router.get("/durable-memories")
def list_durable_memories(
    project_id: str | None = None,
    scope: str | None = None,
    status: str = "active",
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_durable_memories(
        current_user["id"],
        project_id=project_id,
        scope=scope,
        status=status,
    )


@router.patch("/durable-memories/{memory_id}")
def update_durable_memory(
    memory_id: str,
    payload: DurableMemoryUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return {
        "record": service.update_durable_memory(
            current_user["id"],
            memory_id,
            _payload(payload),
        )
    }


@router.delete("/durable-memories/{memory_id}")
def delete_durable_memory(
    memory_id: str,
    reason: str = Query(default="user_forget"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.delete_durable_memory(
        current_user["id"],
        memory_id,
        reason=reason,
    )


@router.post("/summaries")
def create_summary(
    payload: SummaryCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return {"record": service.create_summary(current_user["id"], _payload(payload))}


@router.get("/summaries")
def list_summaries(
    project_id: str | None = None,
    session_id: str | None = None,
    scope: str | None = None,
    status: str = "active",
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_summaries(
        current_user["id"],
        project_id=project_id,
        session_id=session_id,
        scope=scope,
        status=status,
    )


@router.post("/compact")
def compact_memory(
    payload: CompactRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.compact(current_user["id"], _payload(payload))


@router.delete("/summaries/{summary_id}")
def delete_summary(
    summary_id: str,
    reason: str = Query(default="user_forget"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.delete_summary(current_user["id"], summary_id, reason=reason)


@router.post("/assembly-traces")
def create_assembly_trace(
    payload: AssemblyTraceCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return {"record": service.record_assembly_trace(current_user["id"], _payload(payload))}


@router.get("/assembly-traces")
def list_assembly_traces(
    project_id: str | None = None,
    session_id: str | None = None,
    turn_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_assembly_traces(
        current_user["id"],
        project_id=project_id,
        session_id=session_id,
        turn_id=turn_id,
    )


@router.get("/assembly-traces/{turn_id}")
def list_assembly_traces_for_turn(
    turn_id: str,
    project_id: str | None = None,
    session_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_assembly_traces(
        current_user["id"],
        project_id=project_id,
        session_id=session_id,
        turn_id=turn_id,
    )


@router.get("/tombstones")
def list_tombstones(
    project_id: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_tombstones(current_user["id"], project_id=project_id)


@router.post("/candidates")
def create_candidate(
    payload: CandidateCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return {"record": service.create_candidate(current_user["id"], _payload(payload))}


@router.get("/candidates")
def list_candidates(
    project_id: str | None = None,
    status: str | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.list_candidates(
        current_user["id"],
        project_id=project_id,
        status=status,
    )


@router.post("/candidates/extract")
def extract_candidates(
    payload: ExtractCandidatesRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.extract_candidates(current_user["id"], _payload(payload))


@router.post("/candidates/{candidate_id}/accept")
def accept_candidate(
    candidate_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.accept_candidate(current_user["id"], candidate_id)


@router.post("/candidates/{candidate_id}/reject")
def reject_candidate(
    candidate_id: str,
    payload: CandidateRejectRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.reject_candidate(
        current_user["id"],
        candidate_id,
        reason=payload.reason,
    )


@router.post("/resolve")
def resolve_memory(
    payload: ResolveRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    service: MemoryServicePort = Depends(get_memory_service),
) -> Dict[str, Any]:
    return service.resolve(current_user["id"], _payload(payload))
