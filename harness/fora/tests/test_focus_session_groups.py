from __future__ import annotations

from pathlib import Path

import pytest

from harness.fora.backend.services.focus_service import FocusService
from harness.fora.backend.services.memory_service import MemoryService, MemoryStore
from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.stores.sqlite_store import clear_sqlite_persistence_state


@pytest.fixture
def sqlite_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("JULIA_MEMORY_STATE_ROOT", str(tmp_path / "memory"))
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


def _project(user_id: str = "user-1") -> tuple[PersistenceService, FocusService, str, str]:
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Focus Project", "chair", {}, {})
    return persistence, FocusService(), user_id, project["id"]


def test_focus_context_follows_the_session_not_a_project_flag(sqlite_db: Path) -> None:
    persistence, service, user_id, project_id = _project()
    auth = service.create_focus(user_id, project_id, "Auth", "Stay on login.")
    billing = service.create_focus(user_id, project_id, "Billing", "Stay on invoices.")
    first = persistence.create_conversation(user_id, project_id, messages=[])
    second = persistence.create_conversation(user_id, project_id, messages=[])

    service.assign_session(user_id, project_id, auth["id"], first["id"])
    service.assign_session(user_id, project_id, billing["id"], second["id"])
    service.activate_focus(user_id, project_id, billing["id"])

    first_context = service.get_focus_context(user_id, project_id, session_id=first["id"])
    second_context = service.get_focus_context(user_id, project_id, session_id=second["id"])
    loose_context = service.get_focus_context(user_id, project_id)

    assert first_context is not None
    assert first_context["focus_id"] == auth["id"]
    assert first_context["focus_name"] == "Auth"
    assert first["id"] in first_context["session_ids"]
    assert second_context is not None
    assert second_context["focus_id"] == billing["id"]
    assert loose_context is None


def test_auto_update_rewrites_the_session_focus_only(sqlite_db: Path) -> None:
    persistence, service, user_id, project_id = _project()
    auth = service.create_focus(user_id, project_id, "Auth", "Old auth note.")
    billing = service.create_focus(user_id, project_id, "Billing", "Old billing note.")
    session = persistence.create_conversation(user_id, project_id, messages=[])
    service.assign_session(user_id, project_id, auth["id"], session["id"])
    service.activate_focus(user_id, project_id, billing["id"])

    result = service.maybe_update_instructions(
        user_id,
        project_id,
        session_id=session["id"],
        focus_instructions="New auth note.",
    )

    assert result["updated"] == ["focus"]
    assert service.get_focus(user_id, project_id, auth["id"])["instructions"] == "New auth note."
    assert service.get_focus(user_id, project_id, billing["id"])["instructions"] == "Old billing note."


def test_auto_update_writes_project_goals_alongside_instructions(sqlite_db: Path) -> None:
    persistence, service, user_id, project_id = _project()
    service.set_auto_update_instructions(user_id, project_id, True)

    result = service.maybe_update_instructions(
        user_id,
        project_id,
        project_instructions="Build the letter kit first.",
        project_goals="Ship the goals pipe end to end.",
    )

    assert "project" in result["updated"]
    assert "project_goals" in result["updated"]
    state = persistence.get_project(user_id, project_id).get("state") or {}
    assert state["project_goals"] == "Ship the goals pipe end to end."
    assert state["project_instructions"] == "Build the letter kit first."


def test_project_goals_skip_when_auto_update_off(sqlite_db: Path) -> None:
    persistence, service, user_id, project_id = _project()
    service.set_auto_update_instructions(user_id, project_id, False)

    result = service.maybe_update_instructions(
        user_id,
        project_id,
        project_goals="Try to shrink the mission.",
    )

    assert "project_goals" not in result["updated"]
    state = persistence.get_project(user_id, project_id).get("state") or {}
    assert "project_goals" not in state


def test_work_state_updates_even_when_auto_update_off(sqlite_db: Path) -> None:
    persistence, service, user_id, project_id = _project()
    service.set_auto_update_instructions(user_id, project_id, False)

    result = service.maybe_update_instructions(
        user_id,
        project_id,
        work_state="Left off mid-slice: goals write path green, read path next.",
    )

    assert "work_state" in result["updated"]
    state = persistence.get_project(user_id, project_id).get("state") or {}
    assert (
        state["work_state"]
        == "Left off mid-slice: goals write path green, read path next."
    )


def test_work_state_skipped_when_not_provided(sqlite_db: Path) -> None:
    persistence, service, user_id, project_id = _project()

    result = service.maybe_update_instructions(user_id, project_id)

    assert result["updated"] == []
    state = persistence.get_project(user_id, project_id).get("state") or {}
    assert "work_state" not in state


def test_focus_memory_scope_includes_sibling_session_summaries(
    sqlite_db: Path, tmp_path: Path
) -> None:
    persistence, service, user_id, project_id = _project()
    focus = service.create_focus(user_id, project_id, "Auth", "Stay on login.")
    current = persistence.create_conversation(
        user_id,
        project_id,
        messages=[{"id": "user-now", "role": "user", "content": "Continue the login work."}],
    )
    sibling = persistence.create_conversation(
        user_id,
        project_id,
        messages=[{"id": "user-old", "role": "user", "content": "Earlier login notes."}],
    )
    outsider = persistence.create_conversation(
        user_id,
        project_id,
        messages=[{"id": "user-other", "role": "user", "content": "Unrelated billing."}],
    )
    service.assign_session(user_id, project_id, focus["id"], current["id"])
    service.assign_session(user_id, project_id, focus["id"], sibling["id"])

    memory = MemoryService(
        store=MemoryStore(root=tmp_path / "memory-store"),
        persistence=persistence,
    )
    sibling_summary = memory.create_summary(
        user_id,
        {
            "project_id": project_id,
            "session_id": sibling["id"],
            "scope": "session",
            "summary_kind": "compaction",
            "content": {"user_goal": "Finish the login form.", "decisions": ["Use email first."]},
        },
    )
    outsider_summary = memory.create_summary(
        user_id,
        {
            "project_id": project_id,
            "session_id": outsider["id"],
            "scope": "session",
            "summary_kind": "compaction",
            "content": {"user_goal": "Rewrite invoices."},
        },
    )

    focus_bundle = memory.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": current["id"],
            "current_user_message": "Continue the login work.",
            "selected_memory_scope": "focus",
        },
    )
    conversation_bundle = memory.resolve(
        user_id,
        {
            "project_id": project_id,
            "session_id": current["id"],
            "current_user_message": "Continue the login work.",
            "selected_memory_scope": "conversation",
        },
    )

    focus_ids = {row["id"] for row in focus_bundle["summaries"]}
    conversation_ids = {row["id"] for row in conversation_bundle["summaries"]}
    assert sibling_summary["id"] in focus_ids
    assert outsider_summary["id"] not in focus_ids
    assert sibling_summary["id"] not in conversation_ids
    assert focus_bundle["selected_memory_scope"] == "current_focus"
    assert sibling_summary.get("focus_id") == focus["id"]
