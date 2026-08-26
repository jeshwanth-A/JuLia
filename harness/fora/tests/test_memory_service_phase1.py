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
def _memory_phase1_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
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


def _auth_headers(prefix: str) -> tuple[dict[str, str], str]:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex[:10]}@example.com",
            "password": "password123",
            "name": "Phase 1 Memory User",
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
                    "id": f"assistant-{uuid.uuid4().hex[:8]}",
                    "role": "assistant",
                    "content": "Initial answer",
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    return str(response.json()["conversation"]["id"])


def test_phase1_memory_service_persists_and_resolves_scoped_records(tmp_path) -> None:
    user_id = f"phase1-memory-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project_a = persistence.create_project(user_id, "Memory A", "chair", {}, {})
    project_b = persistence.create_project(user_id, "Memory B", "chair", {}, {})
    session_a = persistence.create_conversation(
        user_id,
        project_a["id"],
        messages=[{"id": "assistant-a", "role": "assistant", "content": "A"}],
    )
    session_b = persistence.create_conversation(
        user_id,
        project_b["id"],
        messages=[{"id": "assistant-b", "role": "assistant", "content": "B"}],
    )

    store_root = tmp_path / "memory"
    service = MemoryService(
        store=MemoryStore(root=store_root),
        persistence=persistence,
    )

    note_a = service.create_saved_context_note(
        user_id,
        {
            "project_id": project_a["id"],
            "session_id": session_a["id"],
            "assistant_message_id": "assistant-a",
            "content": "Keep the launch checklist near this answer.",
        },
    )
    service.create_saved_context_note(
        user_id,
        {
            "project_id": project_b["id"],
            "session_id": session_b["id"],
            "assistant_message_id": "assistant-b",
            "content": "This is project B only.",
        },
    )
    memory_a = service.create_durable_memory(
        user_id,
        {
            "project_id": project_a["id"],
            "scope": "project",
            "kind": "project_rule",
            "content": "Project A must run memory tests before merge.",
            "confidence": 0.9,
        },
    )
    memory_b = service.create_durable_memory(
        user_id,
        {
            "project_id": project_b["id"],
            "scope": "project",
            "kind": "project_fact",
            "content": "Project B uses a separate memory fixture.",
        },
    )
    memory_all = service.create_durable_memory(
        user_id,
        {
            "scope": "all_projects",
            "kind": "user_preference",
            "content": "Use direct, terse implementation notes.",
        },
    )
    secret_memory = service.create_durable_memory(
        user_id,
        {
            "project_id": project_a["id"],
            "scope": "project",
            "kind": "project_fact",
            "content": "This classified memory should not be injected.",
            "privacy": {
                "sensitivity": "secret",
                "injection_eligibility": "eligible",
            },
        },
    )
    summary = service.create_summary(
        user_id,
        {
            "project_id": project_a["id"],
            "session_id": session_a["id"],
            "scope": "session",
            "summary_kind": "compaction",
            "covered_note_ids": [note_a["id"]],
            "content": {
                "user_goal": "Implement Forge memory Phase 1",
                "saved_context_notes": [note_a["content"]],
            },
        },
    )

    current_session = service.resolve(
        user_id,
        {
            "project_id": project_a["id"],
            "session_id": session_a["id"],
            "selected_memory_scope": "current_session",
            "turn_id": "turn-session",
        },
    )
    assert [row["id"] for row in current_session["saved_context_notes"]] == [
        note_a["id"]
    ]
    assert current_session["durable_memories"] == []
    assert [row["id"] for row in current_session["summaries"]] == [summary["id"]]

    current_project = service.resolve(
        user_id,
        {
            "project_id": project_a["id"],
            "session_id": session_a["id"],
            "selected_memory_scope": "project",
            "turn_id": "turn-project",
        },
    )
    assert [row["id"] for row in current_project["durable_memories"]] == [
        memory_a["id"]
    ]

    all_projects = service.resolve(
        user_id,
        {
            "project_id": project_a["id"],
            "session_id": session_a["id"],
            "selected_memory_scope": "workspace",
            "turn_id": "turn-all",
        },
    )
    included_memory_ids = {
        row["id"] for row in all_projects["durable_memories"]
    }
    assert {memory_a["id"], memory_b["id"], memory_all["id"]} <= included_memory_ids
    assert secret_memory["id"] not in included_memory_ids
    assert secret_memory["id"] in {
        row["id"] for row in all_projects["memory_trace"]["excluded_candidates"]
    }
    assert [row["id"] for row in all_projects["saved_context_notes"]] == [note_a["id"]]

    deleted = service.delete_durable_memory(
        user_id,
        memory_a["id"],
        reason="incorrect",
    )
    assert deleted["tombstone"]["memory_id"] == memory_a["id"]

    reloaded = MemoryService(
        store=MemoryStore(root=store_root),
        persistence=PersistenceService(),
    )
    deleted_memories = reloaded.list_durable_memories(user_id, status="deleted")
    assert [row["id"] for row in deleted_memories["records"]] == [memory_a["id"]]
    tombstones = reloaded.list_tombstones(user_id, project_id=project_a["id"])
    assert [row["memory_id"] for row in tombstones["records"]] == [memory_a["id"]]


def test_phase1_memory_api_enforces_project_and_session_ownership() -> None:
    owner_headers, _owner_id = _auth_headers("memory-owner")
    intruder_headers, _intruder_id = _auth_headers("memory-intruder")
    project_id = _create_project(owner_headers, "Memory API Project")
    session_id = _create_conversation(owner_headers, project_id)

    note_response = client.post(
        "/api/memory/saved-context-notes",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "assistant_message_id": "assistant-api",
            "content": "Attach this saved note to the assistant response.",
        },
    )
    assert note_response.status_code == 200, note_response.text
    note = note_response.json()["record"]
    assert note["schema_version"] == "forge.memory.v1.saved_context_note"

    pending_session_notes = client.get(
        (
            "/api/memory/saved-context-notes"
            f"?project_id={project_id}&session_id=ses_pending_first_send"
        ),
        headers=owner_headers,
    )
    assert pending_session_notes.status_code == 200, pending_session_notes.text
    assert pending_session_notes.json() == {"count": 0, "records": []}

    missing_session_write = client.post(
        "/api/memory/saved-context-notes",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "session_id": "ses_pending_first_send",
            "assistant_message_id": "assistant-pending",
            "content": "Writes still require a persisted project session.",
        },
    )
    assert missing_session_write.status_code == 404

    intruder_note = client.post(
        "/api/memory/saved-context-notes",
        headers=intruder_headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "assistant_message_id": "assistant-api",
            "content": "Cross-user write should fail.",
        },
    )
    assert intruder_note.status_code == 404

    memory_response = client.post(
        "/api/memory/durable-memories",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "scope": "project",
            "kind": "project_rule",
            "content": "Use the Phase 1 memory API for durable records.",
        },
    )
    assert memory_response.status_code == 200, memory_response.text
    memory = memory_response.json()["record"]

    all_project_response = client.post(
        "/api/memory/durable-memories",
        headers=owner_headers,
        json={
            "scope": "all_projects",
            "kind": "user_preference",
            "content": "Keep memory changes scoped and inspectable.",
        },
    )
    assert all_project_response.status_code == 200, all_project_response.text
    all_project_memory = all_project_response.json()["record"]

    summary_response = client.post(
        "/api/memory/summaries",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "scope": "session",
            "summary_kind": "compaction",
            "content": {
                "user_goal": "Verify memory API",
                "saved_context_notes": [note["content"]],
            },
            "covered_note_ids": [note["id"]],
        },
    )
    assert summary_response.status_code == 200, summary_response.text
    summary = summary_response.json()["record"]

    resolve_response = client.post(
        "/api/memory/resolve",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-api",
            "selected_memory_scope": "current_project",
        },
    )
    assert resolve_response.status_code == 200, resolve_response.text
    resolved = resolve_response.json()
    assert resolved["selected_memory_scope"] == "current_project"
    assert [row["id"] for row in resolved["saved_context_notes"]] == [note["id"]]
    assert [row["id"] for row in resolved["summaries"]] == [summary["id"]]
    assert [row["id"] for row in resolved["durable_memories"]] == [memory["id"]]
    assert resolved["memory_trace"]["included_note_ids"] == [note["id"]]

    traces_response = client.get(
        "/api/memory/assembly-traces",
        headers=owner_headers,
        params={"project_id": project_id, "session_id": session_id},
    )
    assert traces_response.status_code == 200, traces_response.text
    traces = traces_response.json()["records"]
    assert [row["turn_id"] for row in traces] == ["turn-api"]

    all_projects_response = client.post(
        "/api/memory/resolve",
        headers=owner_headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-api-all",
            "selected_memory_scope": "all_projects",
        },
    )
    assert all_projects_response.status_code == 200, all_projects_response.text
    all_memory_ids = {
        row["id"] for row in all_projects_response.json()["durable_memories"]
    }
    assert {memory["id"], all_project_memory["id"]} <= all_memory_ids

    delete_response = client.delete(
        f"/api/memory/durable-memories/{memory['id']}?reason=incorrect",
        headers=owner_headers,
    )
    assert delete_response.status_code == 200, delete_response.text
    assert delete_response.json()["tombstone"]["reason"] == "incorrect"

    tombstones = client.get(
        "/api/memory/tombstones",
        headers=owner_headers,
        params={"project_id": project_id},
    )
    assert tombstones.status_code == 200, tombstones.text
    assert [row["memory_id"] for row in tombstones.json()["records"]] == [memory["id"]]


def test_phase9_legacy_agent_memory_routes_project_records_to_forge_memory() -> None:
    headers, _user_id = _auth_headers("phase9-memory-cutover")
    project_id = _create_project(headers, "Phase 9 Memory")
    session_id = _create_conversation(headers, project_id)

    created = client.post(
        "/api/agent/memory",
        headers=headers,
        json={
            "scope": "project",
            "project_id": project_id,
            "session_id": session_id,
            "text": "Phase 9 compatibility memory must resolve through Forge memory.",
            "metadata": {"kind": "constraint", "importance": 0.9},
        },
    )
    assert created.status_code == 200, created.text
    record = created.json()["record"]
    assert record["scope"] == "project"
    assert record["metadata"]["compatibility_source"] == "forge_durable_memory"

    listed = client.get(
        f"/api/agent/memory?scope=project&project_id={project_id}",
        headers=headers,
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["compatibility"]["source"] == "forge_memory_service"
    assert listed.json()["records"][0]["id"] == record["id"]

    resolved = client.post(
        "/api/memory/resolve",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-phase9-legacy-project",
            "current_user_message": "Use project memory.",
            "selected_memory_scope": "current_project",
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert any(
        memory["id"] == record["id"]
        for memory in resolved.json()["durable_memories"]
    )

    deleted = client.delete(f"/api/agent/memory/{record['id']}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted"] is True

    resolved_after_delete = client.post(
        "/api/memory/resolve",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-phase9-legacy-project-after-delete",
            "current_user_message": "Use project memory.",
            "selected_memory_scope": "current_project",
        },
    )
    assert resolved_after_delete.status_code == 200, resolved_after_delete.text
    assert not any(
        memory["id"] == record["id"]
        for memory in resolved_after_delete.json()["durable_memories"]
    )


def test_phase9_legacy_agent_memory_routes_conversation_records_to_saved_notes() -> None:
    headers, _user_id = _auth_headers("phase9-memory-note")
    project_id = _create_project(headers, "Phase 9 Notes")
    session_id = _create_conversation(headers, project_id)

    created = client.post(
        "/api/agent/memory",
        headers=headers,
        json={
            "scope": "conversation",
            "project_id": project_id,
            "session_id": session_id,
            "anchor_message_id": "assistant-phase9",
            "text": "Keep this as a saved context note.",
        },
    )
    assert created.status_code == 200, created.text
    record = created.json()["record"]
    assert record["scope"] == "conversation"
    assert record["anchor_message_id"] == "assistant-phase9"
    assert record["metadata"]["compatibility_source"] == "forge_saved_context_note"

    notes = client.get(
        (
            "/api/memory/saved-context-notes"
            f"?project_id={project_id}&session_id={session_id}"
        ),
        headers=headers,
    )
    assert notes.status_code == 200, notes.text
    assert notes.json()["records"][0]["id"] == record["id"]
    assert notes.json()["records"][0]["content"] == "Keep this as a saved context note."
