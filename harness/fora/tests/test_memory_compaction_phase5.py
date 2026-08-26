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
def _memory_phase5_env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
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


def _messages() -> list[dict[str, object]]:
    return [
        {
            "id": "user-1",
            "role": "user",
            "content": (
                "Goal: ship Forge memory compaction. Constraint: keep GLANCE "
                "updated. Remember this: reviewers need Phase 5 evidence."
            ),
        },
        {
            "id": "assistant-1",
            "role": "assistant",
            "content": (
                "Decision: use Forge MemoryService for /compact. "
                "Tool pytest failed with two failures."
            ),
            "tool_results": [
                {
                    "tool_name": "pytest",
                    "status": "failed",
                    "summary": "2 failed in memory compaction tests",
                }
            ],
        },
        {
            "id": "user-2",
            "role": "user",
            "content": "Open task: wire /compact API. Is frontend still using engine summarization?",
        },
        {
            "id": "assistant-2",
            "role": "assistant",
            "content": (
                "Implemented dev/backend/services/memory_compaction.py and "
                "verified py_compile passed."
            ),
            "tool_results": [
                {
                    "tool_name": "py_compile",
                    "success": True,
                    "summary": "passed",
                }
            ],
            "metadata": {"files": [{"path": "dev/backend/services/memory_compaction.py"}]},
        },
        {"id": "user-3", "role": "user", "content": "Recent raw question."},
        {"id": "assistant-3", "role": "assistant", "content": "Recent raw answer."},
    ]


def _service(tmp_path) -> tuple[str, PersistenceService, MemoryService, str, str]:
    user_id = f"phase5-memory-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Memory Phase 5", "chair", {}, {})
    conversation = persistence.create_conversation(
        user_id,
        project["id"],
        messages=_messages(),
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
            "name": "Phase 5 Memory User",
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
        json={"messages": _messages()},
    )
    assert response.status_code == 200, response.text
    return str(response.json()["conversation"]["id"])


def test_phase5_compact_creates_structured_summary_and_context_uses_it(tmp_path) -> None:
    user_id, _persistence, service, project_id, session_id = _service(tmp_path)
    note = service.create_saved_context_note(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "assistant_message_id": "assistant-1",
            "content": "Keep the failed pytest result visible during compaction.",
        },
    )

    compacted = service.compact(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "recent_turns_to_keep": 1,
        },
    )

    assert compacted["result"]["status"] == "compacted"
    assert compacted["job"]["status"] == "succeeded"
    assert compacted["covered_message_ids"] == ["user-1", "assistant-1", "user-2", "assistant-2"]
    assert compacted["retained_message_ids"] == ["user-3", "assistant-3"]
    assert [summary["scope"] for summary in compacted["summaries"]] == [
        "session",
        "project",
    ]

    summary = compacted["summaries"][0]
    content = summary["content"]
    assert "ship Forge memory compaction" in content["user_goal"]
    assert any("Forge MemoryService" in item for item in content["decisions"])
    assert any("GLANCE" in item for item in content["constraints"])
    assert content["saved_context_notes"] == [note["content"]]
    assert any("pytest: failed" in item for item in content["tool_results"])
    assert not any("pytest: succeeded" in item for item in content["tool_results"])
    assert any("py_compile: succeeded" in item for item in content["tool_results"])
    assert any("memory_compaction.py" in item for item in content["files_or_artifacts"])
    assert any("frontend still using engine" in item for item in content["unresolved_questions"])
    assert content["memory_candidates"]
    assert compacted["candidates"]

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-after-compact",
            "selected_memory_scope": "current_session",
            "skip_auto_compact": True,
        },
    )

    assert [row["id"] for row in resolved["summaries"]] == [summary["id"]]
    assert [row["id"] for row in resolved["saved_context_notes"]] == [note["id"]]
    assert [row["id"] for row in resolved["recent_session_messages"]] == [
        "user-3",
        "assistant-3",
    ]
    assert not service.list_durable_memories(user_id, project_id=project_id)["records"]


def test_phase5_compact_is_idempotent_and_persists_across_restart(tmp_path) -> None:
    user_id, persistence, service, project_id, session_id = _service(tmp_path)

    first = service.compact(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "recent_turns_to_keep": 1,
        },
    )
    second = service.compact(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "recent_turns_to_keep": 1,
        },
    )

    assert first["result"]["status"] == "compacted"
    assert second["result"]["status"] == "noop"
    active_session_summaries = service.list_summaries(
        user_id,
        project_id=project_id,
        session_id=session_id,
        scope="session",
    )
    assert [row["id"] for row in active_session_summaries["records"]] == [
        first["summaries"][0]["id"]
    ]
    jobs = service.store.list_compaction_jobs(
        user_id,
        project_id=project_id,
        session_id=session_id,
    )
    assert sorted(job["status"] for job in jobs) == ["noop", "succeeded"]

    reloaded = MemoryService(
        store=MemoryStore(root=tmp_path / "memory-store"),
        persistence=persistence,
    )
    persisted = reloaded.list_summaries(
        user_id,
        project_id=project_id,
        session_id=session_id,
        scope="session",
    )
    assert [row["id"] for row in persisted["records"]] == [first["summaries"][0]["id"]]


def test_phase5_auto_compact_runs_before_resolve(tmp_path) -> None:
    user_id, _persistence, service, project_id, session_id = _service(tmp_path)

    resolved = service.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": "turn-auto-compact",
            "selected_memory_scope": "current_session",
            "auto_compact_message_threshold": 4,
            "recent_turns_to_keep": 1,
        },
    )

    assert resolved["auto_compaction"]["result"]["status"] == "compacted"
    assert [row["id"] for row in resolved["summaries"]] == [
        resolved["auto_compaction"]["summaries"][0]["id"]
    ]
    assert [row["id"] for row in resolved["recent_session_messages"]] == [
        "user-3",
        "assistant-3",
    ]


def test_phase5_memory_compact_api_uses_forge_memory_route() -> None:
    headers, _user_id = _auth_headers("memory-phase5")
    project_id = _create_project(headers, "Memory Phase 5 API")
    session_id = _create_conversation(headers, project_id)

    compact_response = client.post(
        "/api/memory/compact",
        headers=headers,
        json={
            "project_id": project_id,
            "session_id": session_id,
            "recent_turns_to_keep": 1,
        },
    )

    assert compact_response.status_code == 200, compact_response.text
    payload = compact_response.json()
    assert payload["result"]["status"] == "compacted"
    assert payload["summaries"][0]["schema_version"] == "forge.memory.v1.summary"
    assert payload["summaries"][0]["source"]["kind"] == "forge_compaction"
    assert payload["job"]["schema_version"] == "forge.memory.v1.compaction_job"

    summaries = client.get(
        "/api/memory/summaries",
        headers=headers,
        params={"project_id": project_id, "session_id": session_id, "scope": "session"},
    )
    assert summaries.status_code == 200, summaries.text
    assert [row["id"] for row in summaries.json()["records"]] == [
        payload["summaries"][0]["id"]
    ]
