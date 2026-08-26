from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.stores.sqlite_store import (
    DesktopFeatureDisabled,
    clear_sqlite_persistence_state,
    close_sqlite_connections,
)


@pytest.fixture
def sqlite_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    clear_sqlite_persistence_state(db_path)
    yield db_path
    clear_sqlite_persistence_state(db_path)


def test_sqlite_mode_applies_migrations_and_ensures_local_owner(
    sqlite_db: Path,
) -> None:
    service = PersistenceService()

    assert service.mode == "sqlite"
    assert service.using_supabase is False
    assert sqlite_db.exists()

    owner = service.get_account_identity("local-owner")
    assert owner["email"] == "owner@forge.local"
    assert "admin" in owner["roles"]

    plan = service.get_account_plan("local-owner")
    assert plan["plan_tier"] == "desktop"

    close_sqlite_connections()
    with sqlite3.connect(sqlite_db) as connection:
        migration_count = connection.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0]
        user_version = connection.execute("PRAGMA user_version").fetchone()[0]
    assert migration_count == 1
    assert user_version == 1


def test_auto_mode_defaults_to_sqlite_without_supabase(
    monkeypatch: pytest.MonkeyPatch,
    sqlite_db: Path,
) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "auto")

    service = PersistenceService()

    assert service.mode == "sqlite"
    project = service.create_project("auto-user", "Auto SQLite", "chair", {}, {})
    assert service.get_project("auto-user", project["id"])["name"] == "Auto SQLite"


def test_sqlite_workspace_records_survive_connection_restart(sqlite_db: Path) -> None:
    service = PersistenceService()

    project = service.create_project(
        "user-1",
        "SQLite Project",
        "chair",
        {"width": 42},
        {"view": {"zoom": 1.25}},
    )
    conversation = service.create_conversation(
        "user-1",
        project["id"],
        [{"role": "user", "content": "hello"}],
        "first summary",
    )
    service.append_conversation_messages(
        "user-1",
        conversation["id"],
        [{"role": "assistant", "content": "stored"}],
        summary="updated summary",
    )
    service.set_user_settings("user-1", {"theme": "dark"})
    service.set_user_profile("user-1", {"voice": {"tone": "direct"}})
    service.set_project_profile("user-1", project["id"], {"notes": ["local"]})
    service.create_scoped_memory_record(
        "user-1",
        {
            "scope": "conversation",
            "project_id": project["id"],
            "session_id": conversation["id"],
            "text": "SQLite remembers this.",
        },
    )
    run = service.upsert_multi_agent_run(
        "user-1",
        {
            "project_id": project["id"],
            "session_id": conversation["id"],
            "status": "running",
            "graph": {"nodes": []},
        },
    )

    close_sqlite_connections()
    reloaded = PersistenceService()

    projects = reloaded.list_projects("user-1")
    assert projects[0]["id"] == project["id"]
    assert projects[0]["parameters"] == {"width": 42}

    persisted_conversation = reloaded.get_conversation("user-1", conversation["id"])
    assert persisted_conversation["summary"] == "updated summary"
    assert [message["content"] for message in persisted_conversation["messages"]] == [
        "hello",
        "stored",
    ]
    assert reloaded.get_user_settings("user-1") == {"theme": "dark"}
    assert reloaded.get_user_profile("user-1") == {"voice": {"tone": "direct"}}
    assert reloaded.get_project_profile("user-1", project["id"]) == {
        "notes": ["local"]
    }
    assert (
        reloaded.list_scoped_memory_records(
            "user-1",
            scope="conversation",
            project_id=project["id"],
            session_id=conversation["id"],
        )[0]["text"]
        == "SQLite remembers this."
    )
    assert reloaded.get_multi_agent_run("user-1", run["run_id"])["status"] == "running"


def test_sqlite_runtime_record_crud_and_managed_file_guard(sqlite_db: Path) -> None:
    service = PersistenceService()
    project = service.create_project("runtime-user", "Runtime", "chair", {}, {})

    file_record = service.upsert_file(
        project["id"],
        {"name": "note.txt", "content": "hello sqlite", "tags": ["note"]},
    )
    tool_record = service.upsert_tool(
        project["id"],
        {"name": "demo_tool", "schema": {"type": "object"}, "enabled": True},
    )
    execution_record = service.append_execution_record(
        {
            "project_id": project["id"],
            "session_id": "session-1",
            "tool_id": tool_record["tool_id"],
            "tool_name": "demo_tool",
            "status": "succeeded",
            "input": {"value": 1},
            "output": {"ok": True},
        }
    )
    work_item = service.upsert_work_item(
        project["id"],
        {
            "title": "Check runtime storage",
            "kind": "note",
            "status": "open",
            "related_file_ids": [file_record["file_id"]],
            "related_tool_ids": [tool_record["tool_id"]],
        },
    )

    assert service.get_file(project["id"], file_record["file_id"])["content_text"] == "hello sqlite"
    assert service.list_files(project["id"])[0]["tags"] == ["note"]
    assert service.get_tool(project["id"], tool_record["tool_id"])["schema"] == {
        "type": "object"
    }
    assert service.list_execution_records(project_id=project["id"])[0]["output"] == {
        "ok": True
    }
    assert service.get_work_item(project["id"], work_item["work_item_id"])[
        "related_file_ids"
    ] == [file_record["file_id"]]

    with pytest.raises(ValueError, match="content_path must stay"):
        service.upsert_file(
            project["id"],
            {"name": "escape.bin", "content_path": str(sqlite_db.parent.parent / "x.bin")},
        )

    assert service.delete_execution_record(execution_record["id"])["deleted"] is True
    assert service.delete_work_item(project["id"], work_item["work_item_id"])[
        "deleted"
    ] is True
    assert service.delete_tool(project["id"], tool_record["tool_id"])["deleted"] is True
    assert service.delete_file(project["id"], file_record["file_id"])["deleted"] is True


def test_sqlite_migration_checksum_mismatch_fails_fast(sqlite_db: Path) -> None:
    PersistenceService()
    close_sqlite_connections()
    with sqlite3.connect(sqlite_db) as connection:
        connection.execute(
            "UPDATE schema_migrations SET checksum = 'tampered' WHERE version = 1"
        )

    with pytest.raises(RuntimeError, match="checksum mismatch"):
        PersistenceService()


def test_sqlite_desktop_mode_blocks_cloud_only_persistence_methods(
    monkeypatch: pytest.MonkeyPatch,
    sqlite_db: Path,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "desktop")
    service = PersistenceService()

    with pytest.raises(DesktopFeatureDisabled):
        service.list_plugin_marketplace()

    close_sqlite_connections()
    with sqlite3.connect(sqlite_db) as connection:
        feature = connection.execute(
            "SELECT feature FROM desktop_disabled_feature_events ORDER BY created_at DESC LIMIT 1"
        ).fetchone()[0]
    assert feature == "list_plugin_marketplace"
