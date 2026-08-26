from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app
from harness.fora.backend.services.container import clear_service_container
from harness.fora.backend.services.memory_service import MemoryService, MemoryStore
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


client = TestClient(app)


@pytest.fixture(autouse=True)
def _memory_phase3_env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    client.cookies.clear()
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
    clear_service_container()
    clear_local_persistence_state()
    yield
    clear_service_container()
    clear_local_persistence_state()


def _service(tmp_path) -> tuple[str, MemoryService, str, str]:
    user_id = f"phase3-memory-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Memory Phase 3", "chair", {}, {})
    conversation = persistence.create_conversation(
        user_id,
        project["id"],
        messages=[
            {"id": "user-1", "role": "user", "content": "Plan manual memory."},
            {
                "id": "assistant-1",
                "role": "assistant",
                "content": "Manual memory answer.",
            },
        ],
    )
    service = MemoryService(
        store=MemoryStore(root=tmp_path / "memory-store"),
        persistence=persistence,
    )
    return user_id, service, project["id"], conversation["id"]


def _auth_headers(prefix: str) -> tuple[dict[str, str], str]:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex[:10]}@example.com",
            "password": "password123",
            "name": "Phase 3 Memory User",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    token = str(payload.get("access_token") or "").strip()
    user_id = str((payload.get("user") or {}).get("id") or "").strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post("/api/projects", headers=headers, json={"name": name})
    assert response.status_code == 200, response.text
    return str(response.json()["project"]["id"])


def _create_conversation(headers: dict[str, str], project_id: str) -> str:
    response = client.post(
        f"/api/projects/{project_id}/conversations",
        headers=headers,
        json={
            "messages": [
                {
                    "id": "assistant-api",
                    "role": "assistant",
                    "content": "API manual memory answer.",
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    return str(response.json()["conversation"]["id"])


def test_phase3_saved_context_notes_are_not_fake_messages_and_delete_cleanly(
    tmp_path,
) -> None:
    user_id, service, project_id, session_id = _service(tmp_path)
    note = service.create_saved_context_note(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "assistant_message_id": "assistant-1",
            "content": "Keep this note attached to the assistant answer.",
        },
    )

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-note-active",
            "selected_memory_scope": "current_session",
        },
    )

    assert [row["id"] for row in resolved["saved_context_notes"]] == [note["id"]]
    recent_ids = {row["id"] for row in resolved["recent_session_messages"]}
    assert note["id"] not in recent_ids
    assert recent_ids == {"user-1", "assistant-1"}

    deleted = service.delete_saved_context_note(user_id, note["id"])
    assert deleted["tombstone"]["note_id"] == note["id"]

    after_delete = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-note-deleted",
            "selected_memory_scope": "current_session",
        },
    )
    assert after_delete["saved_context_notes"] == []
    assert {
        "id": note["id"],
        "record_type": "saved_context_note",
        "reason": "deleted",
    } in after_delete["memory_trace"]["excluded_candidates"]


def test_phase3_explicit_remember_and_forget_enforce_tombstones(tmp_path) -> None:
    user_id, service, project_id, session_id = _service(tmp_path)
    remembered = service.remember_explicit_memory(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "message_id": "assistant-1",
            "kind": "project_rule",
            "normalized_subject": "manual memory tests",
            "content": "Run the Phase 3 memory tests before shipping.",
            "confidence": 0.2,
        },
    )
    memory = remembered["memory"]

    assert remembered["result"]["status"] == "remembered"
    assert remembered["result"]["message"] == "Saved to this project memory."
    assert memory["source"]["kind"] == "explicit_user_remember"
    assert memory["source"]["message_id"] == "assistant-1"
    assert memory["confidence"] >= 0.85

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-memory-active",
            "selected_memory_scope": "current_project",
        },
    )
    assert [row["id"] for row in resolved["durable_memories"]] == [memory["id"]]

    forgotten = service.forget_explicit_memory(
        user_id,
        {"memory_id": memory["id"], "reason": "incorrect"},
    )
    assert forgotten["result"]["status"] == "forgotten"
    assert forgotten["result"]["reason"] == "incorrect"
    assert forgotten["tombstones"][0]["memory_id"] == memory["id"]

    after_forget = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-memory-forgotten",
            "selected_memory_scope": "current_project",
        },
    )
    assert after_forget["durable_memories"] == []
    assert {
        "id": memory["id"],
        "record_type": "durable_memory",
        "reason": "deleted",
    } in after_forget["memory_trace"]["excluded_candidates"]

    candidate = service.create_candidate(
        user_id,
        {
            "project_id": project_id,
            "content": memory["content"],
            "kind": "project_rule",
            "source_refs": memory["source_refs"],
            "should_auto_save": True,
        },
    )
    assert candidate["status"] == "rejected"
    assert candidate["metadata"]["rejection_reason"] == "tombstoned_source"
    with pytest.raises(ValueError, match="Rejected memory candidate"):
        service.accept_candidate(user_id, candidate["id"])

    with pytest.raises(ValueError, match="previously forgotten"):
        service.create_durable_memory(
            user_id,
            {
                "project_id": project_id,
                "scope": "project",
                "kind": "project_rule",
                "content": memory["content"],
                "source_refs": memory["source_refs"],
            },
        )


def test_phase3_memory_api_exposes_manual_remember_and_forget_results() -> None:
    headers, _user_id = _auth_headers("memory-phase3")
    project_id = _create_project(headers, "Memory Phase 3 API")
    session_id = _create_conversation(headers, project_id)

    remember_response = client.post(
        "/api/memory/remember",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "message_id": "assistant-api",
            "kind": "decision",
            "content": "The API remember path must keep provenance.",
            "confidence": 0.1,
        },
    )
    assert remember_response.status_code == 200, remember_response.text
    remembered = remember_response.json()
    memory = remembered["memory"]
    assert remembered["result"]["status"] == "remembered"
    assert memory["source"]["kind"] == "explicit_user_remember"
    assert memory["confidence"] >= 0.85

    resolve_response = client.post(
        "/api/memory/resolve",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-api-remember",
            "selected_memory_scope": "current_project",
        },
    )
    assert resolve_response.status_code == 200, resolve_response.text
    assert [row["id"] for row in resolve_response.json()["durable_memories"]] == [
        memory["id"]
    ]

    forget_response = client.post(
        "/api/memory/forget",
        headers=headers,
        json={"memory_id": memory["id"], "reason": "user_forget"},
    )
    assert forget_response.status_code == 200, forget_response.text
    assert forget_response.json()["result"]["status"] == "forgotten"

    blocked_response = client.post(
        "/api/memory/durable-memories",
        headers=headers,
        json={
            "project_id": project_id,
            "scope": "project",
            "kind": "decision",
            "content": memory["content"],
            "source_refs": memory["source_refs"],
        },
    )
    assert blocked_response.status_code == 400
    assert "previously forgotten" in blocked_response.text
