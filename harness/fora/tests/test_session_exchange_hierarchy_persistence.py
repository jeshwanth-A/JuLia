"""Session exchange must persist hierarchy/god/parent/child details across restarts."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from harness.fora.backend.services.agent_service import AgentService
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.backend.services.project_service import ProjectService
from harness.fora.backend.services.stores.sqlite_store import close_sqlite_connections


USER_ID = "persist-user"
PROJECT_ID = "project-hierarchy-persist"
SESSION_ID = "session-hierarchy-persist"


@pytest.fixture()
def sqlite_service(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> PersistenceService:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    clear_local_persistence_state()
    close_sqlite_connections()
    service = PersistenceService()
    service.create_project(USER_ID, "Hierarchy Persist", "chair", {}, {})
    # Ensure a stable project id for the test.
    projects = service.list_projects(USER_ID)
    assert projects
    # Re-create under fixed id via ensure conversation path later.
    return service


def test_assistant_message_for_persistence_keeps_hierarchy_fields() -> None:
    payload = {
        "turn_id": "turn.abc",
        "public_text": "done",
        "hierarchy_run_id": "hr_1",
        "hierarchy_mode": "god",
        "hierarchy_run": {
            "schema": "hierarchy_run_v1",
            "run_id": "hr_1",
            "mode": "god",
            "root_id": "n_god",
            "nodes": [
                {
                    "node_id": "n_god",
                    "role": "god",
                    "heading": "God",
                    "charter": "coordinate",
                    "model_token": "test/god",
                    "status": "done",
                },
                {
                    "node_id": "n_parent",
                    "role": "parent",
                    "heading": "Parent",
                    "charter": "delegate",
                    "model_token": "test/parent",
                    "status": "done",
                    "boss_id": "n_god",
                },
                {
                    "node_id": "n_child",
                    "role": "child",
                    "heading": "Child",
                    "charter": "inspect",
                    "model_token": "test/child",
                    "status": "done",
                    "boss_id": "n_parent",
                },
            ],
        },
        "tokens": {"input": 11, "output": 7},
        "model_used": "test/god",
    }
    message = AgentService._assistant_message_for_persistence(
        turn_id="turn.abc",
        response_text="done",
        payload=payload,
    )
    assert message["content"] == "done"
    assert message["text"] == "done"
    assert message["hierarchy_run_id"] == "hr_1"
    assert message["hierarchy_mode"] == "god"
    assert message["hierarchy_run"]["run_id"] == "hr_1"
    assert len(message["hierarchy_run"]["nodes"]) == 3
    assert any(
        isinstance(item, dict) and item.get("run_id") == "hr_1"
        for item in message["annotations"]
    )
    assert message["tokens"]["input"] == 11


def test_session_exchange_hierarchy_survives_sqlite_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "hierarchy-persist.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    clear_local_persistence_state()
    close_sqlite_connections()

    persistence = PersistenceService()
    project = persistence.create_project(
        USER_ID, "Hierarchy Persist", "chair", {}, {}
    )
    project_id = project["id"]

    hierarchy_run = {
        "schema": "hierarchy_run_v1",
        "run_id": "hr_persist_1",
        "user_id": USER_ID,
        "project_id": project_id,
        "session_id": SESSION_ID,
        "turn_id": "turn.persist1",
        "mode": "god",
        "hierarchy_mode": "god",
        "status": "complete",
        "objective": "test hierarchy persistence",
        "root_id": "n_god",
        "nodes": [
            {
                "node_id": "n_god",
                "role": "god",
                "boss_id": None,
                "heading": "God",
                "charter": "root",
                "model_token": "test/god",
                "status": "done",
                "summary": "root summary",
            },
            {
                "node_id": "n_parent",
                "role": "parent",
                "boss_id": "n_god",
                "heading": "Coordinator",
                "charter": "create children",
                "model_token": "test/parent",
                "status": "done",
                "summary": "parent summary",
            },
            {
                "node_id": "n_child",
                "role": "child",
                "boss_id": "n_parent",
                "heading": "Worker",
                "charter": "do work",
                "model_token": "test/child",
                "status": "done",
                "summary": "child summary",
            },
        ],
        "messages": [],
        "public_text": "hierarchy finished",
    }
    persistence.upsert_multi_agent_run(USER_ID, hierarchy_run)

    class _Runtime:
        def __init__(self, store: PersistenceService) -> None:
            self.memory_service = type("MS", (), {"persistence": store})()

    service = AgentService()
    service._persist_session_exchange_for_memory(
        runtime=_Runtime(persistence),
        text="run hierarchy",
        context={
            "user_id": USER_ID,
            "project_id": project_id,
            "session_id": SESSION_ID,
            "persist_session_exchange": True,
        },
        payload={
            "turn_id": "turn.persist1",
            "public_text": "hierarchy finished",
            "hierarchy_run_id": "hr_persist_1",
            "hierarchy_mode": "god",
            "hierarchy_run": hierarchy_run,
            "tokens": {"input": 3, "output": 5},
            "model_used": "test/god",
        },
    )

    close_sqlite_connections()
    reloaded = PersistenceService()
    conversation = reloaded.get_conversation(USER_ID, SESSION_ID)
    roles = [message.get("role") for message in conversation["messages"]]
    assert roles == ["user", "assistant"]
    assistant = conversation["messages"][1]
    assert assistant["content"] == "hierarchy finished"
    assert assistant["text"] == "hierarchy finished"
    assert assistant["hierarchy_run_id"] == "hr_persist_1"
    assert assistant["hierarchy_run"]["run_id"] == "hr_persist_1"
    nodes = assistant["hierarchy_run"]["nodes"]
    assert {node["role"] for node in nodes} == {"god", "parent", "child"}
    assert any(
        isinstance(item, dict) and item.get("run_id") == "hr_persist_1"
        for item in assistant.get("annotations") or []
    )

    # Project service enrichment also restores hierarchy for older sparse rows.
    reloaded.append_conversation_messages(
        USER_ID,
        SESSION_ID,
        [
            {
                "id": "turn.old.assistant",
                "role": "assistant",
                "content": "old sparse assistant",
                "turn_id": "turn.persist1",
            }
        ],
    )
    projects = ProjectService()
    enriched = projects.get_conversation(USER_ID, project_id, SESSION_ID)
    sparse = next(
        message
        for message in enriched["messages"]
        if message.get("id") == "turn.old.assistant"
    )
    assert sparse.get("hierarchy_run", {}).get("run_id") == "hr_persist_1"
    assert any(
        isinstance(item, dict) and item.get("run_id") == "hr_persist_1"
        for item in sparse.get("annotations") or []
    )


def test_letter_mode_query_persists_session_exchange(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "letter-persist.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    clear_local_persistence_state()
    close_sqlite_connections()

    persistence = PersistenceService()
    project = persistence.create_project(
        USER_ID, "Letter Persist Project", "chair", {}, {}
    )
    project_id = project["id"]

    monkeypatch.setenv("FORA_AGENT_URL", "http://127.0.0.1:7201")
    monkeypatch.setenv("FORA_INLINE_AGENT", "0")

    service = AgentService()
    mock_payload = {
        "public_text": "letter reply",
        "response": "letter reply",
        "turn_id": "turn.letter1",
        "status": "complete",
        "via": "agent",
        "public_steps": [],
        "steps": [],
    }
    monkeypatch.setattr(service, "_query_via_agent", lambda *args, **kwargs: mock_payload)

    result = service.query(
        "hello letter",
        context={
            "user_id": USER_ID,
            "project_id": project_id,
            "session_id": SESSION_ID,
            "persist_session_exchange": True,
        },
    )
    assert result["public_text"] == "letter reply"

    conversation = persistence.get_conversation(USER_ID, SESSION_ID)
    messages = conversation.get("messages") or []
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "hello letter"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "letter reply"

