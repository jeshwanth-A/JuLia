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
def _memory_phase6_env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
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


def _service(tmp_path) -> tuple[str, PersistenceService, MemoryService, str, str]:
    user_id = f"phase6-memory-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Memory Phase 6", "chair", {}, {})
    conversation = persistence.create_conversation(
        user_id,
        project["id"],
        messages=[
            {"id": "user-1", "role": "user", "content": "Start Phase 6 memory."},
            {
                "id": "assistant-1",
                "role": "assistant",
                "content": "Phase 6 answer.",
            },
        ],
    )
    service = MemoryService(
        store=MemoryStore(root=tmp_path / "memory-store"),
        persistence=persistence,
    )
    return user_id, persistence, service, project["id"], conversation["id"]


def _auth_headers(prefix: str) -> tuple[dict[str, str], str]:
    response = client.post(
        "/api/auth/signup",
        json={
            "email": f"{prefix}-{uuid.uuid4().hex[:10]}@example.com",
            "password": "password123",
            "name": "Phase 6 Memory User",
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
        json={"messages": [{"id": "assistant-api", "role": "assistant", "content": "API"}]},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["conversation"]["id"])


def test_phase6_extraction_is_conservative_and_privacy_safe(tmp_path) -> None:
    user_id, _persistence, service, project_id, session_id = _service(tmp_path)

    extracted = service.extract_candidates(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "messages": [
                {
                    "id": "mood",
                    "role": "user",
                    "content": "I feel frustrated today.",
                },
                {
                    "id": "temporary",
                    "role": "user",
                    "content": "For this answer only, be terse.",
                },
                {
                    "id": "correction",
                    "role": "user",
                    "content": "Correction: production domain is forgefora.com, not staging.",
                },
                {
                    "id": "remember",
                    "role": "user",
                    "content": "remember this: Phase 6 memory extraction must update GLANCE.md.",
                },
                {
                    "id": "secret",
                    "role": "user",
                    "content": (
                        "remember this: api_key=sk_test_1234567890abcdef1234567890"
                    ),
                },
                {
                    "id": "failed-tool",
                    "role": "assistant",
                    "content": "Tool failed while writing output/phase6.txt.",
                    "tool_results": [
                        {
                            "tool_name": "write_file",
                            "success": False,
                            "summary": "failed artifact output/phase6.txt",
                            "path": "output/phase6.txt",
                        }
                    ],
                },
            ],
            "trigger": "phase6_test",
        },
    )

    candidates = extracted["candidates"]
    memories = extracted["memories"]
    assert extracted["result"]["auto_saved_count"] == 2
    assert {memory["kind"] for memory in memories} == {"correction", "project_fact"}
    assert all("frustrated" not in row["content"] for row in candidates)
    assert all("For this answer only" not in row["content"] for row in candidates)
    assert all("failed artifact" not in row["content"] for row in candidates)

    secret_candidates = [
        row
        for row in candidates
        if row["metadata"].get("rejection_reason") == "sensitive"
    ]
    assert len(secret_candidates) == 1
    assert secret_candidates[0]["status"] == "rejected"
    assert "sk_test" not in secret_candidates[0]["content"]

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-phase6-extraction",
            "current_user_message": "Continue Phase 6 memory extraction.",
            "selected_memory_scope": "current_project",
        },
    )
    resolved_ids = {row["id"] for row in resolved["durable_memories"]}
    assert {memory["id"] for memory in memories} <= resolved_ids
    assert all(memory["use_count"] == 1 for memory in resolved["durable_memories"])
    assert all(memory["last_used_at"] for memory in resolved["durable_memories"])


def test_phase6_extracts_explicit_user_name_as_identity_memory(tmp_path) -> None:
    user_id, _persistence, service, project_id, session_id = _service(tmp_path)

    extracted = service.extract_candidates(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "messages": [
                {
                    "id": "name",
                    "role": "user",
                    "content": "My name is Jeshwanth.",
                }
            ],
            "trigger": "identity_test",
        },
    )

    assert extracted["result"]["auto_saved_count"] == 1
    memory = extracted["memories"][0]
    assert memory["scope"] == "all_projects"
    assert memory["kind"] == "user_preference"
    assert memory["normalized_subject"] == "user.identity.name"
    assert memory["content"] == "User's name is Jeshwanth."


def test_phase6_extracts_i_am_name_without_mood_false_positive(tmp_path) -> None:
    user_id, _persistence, service, project_id, session_id = _service(tmp_path)

    extracted = service.extract_candidates(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "messages": [
                {
                    "id": "mood",
                    "role": "user",
                    "content": "I am well too forge",
                },
                {
                    "id": "name",
                    "role": "user",
                    "content": "I don't know tell me I am Jeshwanth",
                },
            ],
            "trigger": "identity_i_am_test",
        },
    )

    assert extracted["result"]["auto_saved_count"] == 1
    assert [memory["content"] for memory in extracted["memories"]] == [
        "User's name is Jeshwanth."
    ]


def test_phase6_retrieval_ranking_and_injection_controls(tmp_path) -> None:
    user_id, _persistence, service, project_id, session_id = _service(tmp_path)
    pinned = service.create_durable_memory(
        user_id,
        {
            "project_id": project_id,
            "scope": "project",
            "kind": "project_rule",
            "content": "Pinned invariant: always keep GLANCE.md truthful.",
            "pinned": True,
            "importance": 0.1,
            "confidence": 0.6,
        },
    )
    normal = service.create_durable_memory(
        user_id,
        {
            "project_id": project_id,
            "scope": "project",
            "kind": "project_fact",
            "content": "Run pytest memory extraction before merge.",
            "tags": ["pytest", "memory", "extraction"],
            "importance": 0.7,
            "confidence": 0.9,
        },
    )
    deprioritized = service.create_durable_memory(
        user_id,
        {
            "project_id": project_id,
            "scope": "project",
            "kind": "project_fact",
            "content": "Run pytest memory extraction only as a fallback note.",
            "tags": ["pytest", "memory", "extraction"],
            "deprioritized": True,
            "importance": 0.95,
            "confidence": 0.95,
        },
    )
    disabled = service.create_durable_memory(
        user_id,
        {
            "project_id": project_id,
            "scope": "project",
            "kind": "project_fact",
            "content": "Disabled memory extraction note must stay out.",
            "injection_disabled": True,
        },
    )
    deleted = service.create_durable_memory(
        user_id,
        {
            "project_id": project_id,
            "scope": "project",
            "kind": "project_fact",
            "content": "Deleted memory extraction note must stay tombstoned.",
        },
    )
    service.delete_durable_memory(user_id, deleted["id"], reason="incorrect")

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-phase6-ranking",
            "current_user_message": "Should I run pytest memory extraction before merge?",
            "selected_memory_scope": "current_project",
        },
    )

    included_ids = [row["id"] for row in resolved["durable_memories"]]
    assert included_ids[0] == pinned["id"]
    assert included_ids.index(normal["id"]) < included_ids.index(deprioritized["id"])
    assert disabled["id"] not in included_ids
    assert deleted["id"] not in included_ids
    excluded = resolved["memory_trace"]["excluded_candidates"]
    assert {
        "id": disabled["id"],
        "record_type": "durable_memory",
        "reason": "permission_denied",
    } in excluded
    assert {
        "id": deleted["id"],
        "record_type": "durable_memory",
        "reason": "deleted",
    } in excluded
    assert {row["use_count"] for row in resolved["durable_memories"]} == {1}
    assert all(row["last_used_at"] for row in resolved["durable_memories"])


def test_phase6_all_projects_reads_durable_memory_only(tmp_path) -> None:
    user_id, persistence, service, project_id, session_id = _service(tmp_path)
    other_project = persistence.create_project(
        user_id,
        "Other Memory Phase 6",
        "chair",
        {},
        {},
    )
    other_conversation = persistence.create_conversation(
        user_id,
        other_project["id"],
        messages=[
            {
                "id": "assistant-other",
                "role": "assistant",
                "content": "Other answer.",
            }
        ],
    )
    note = service.create_saved_context_note(
        user_id,
        {
            "project_id": other_project["id"],
            "session_id": other_conversation["id"],
            "assistant_message_id": "assistant-other",
            "content": "Other project's saved note must not cross into All Projects.",
        },
    )
    all_project = service.create_durable_memory(
        user_id,
        {
            "scope": "all_projects",
            "kind": "user_preference",
            "content": "Prefer concise memory implementation summaries.",
        },
    )
    other_memory = service.create_durable_memory(
        user_id,
        {
            "project_id": other_project["id"],
            "scope": "project",
            "kind": "project_fact",
            "content": "Other project durable memory is allowed in All Projects.",
        },
    )

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-phase6-all-projects",
            "selected_memory_scope": "all_projects",
        },
    )

    assert note["id"] not in {row["id"] for row in resolved["saved_context_notes"]}
    assert {all_project["id"], other_memory["id"]} <= {
        row["id"] for row in resolved["durable_memories"]
    }


def test_phase6_extract_candidates_api_route() -> None:
    headers, _user_id = _auth_headers("memory-phase6")
    project_id = _create_project(headers, "Memory Phase 6 API")
    session_id = _create_conversation(headers, project_id)

    response = client.post(
        "/api/memory/candidates/extract",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "current_user_message": (
                "remember this: API extraction path creates reviewable memory."
            ),
            "turn_id": "turn-api-extract",
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["result"]["auto_saved_count"] == 1
    assert payload["memories"][0]["source"]["kind"] == "automatic_extraction"
