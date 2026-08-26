from __future__ import annotations

from pathlib import Path

import pytest

from harness.fora.backend.services import persistence_service


def test_persistence_allows_memory_mode_outside_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")

    service = persistence_service.PersistenceService()
    assert service.using_supabase is False


def test_persistence_rejects_missing_supabase_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "auto")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    with pytest.raises(RuntimeError, match="Supabase persistence is required"):
        persistence_service.PersistenceService()


def test_explicit_supabase_mode_requires_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "supabase")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    with pytest.raises(RuntimeError, match="JULIA_PERSISTENCE_MODE=supabase"):
        persistence_service.PersistenceService()


def test_persistence_rejects_public_only_supabase_key_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JULIA_ENV", "production")
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "auto")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)

    with pytest.raises(RuntimeError, match="Supabase persistence is required"):
        persistence_service.PersistenceService()


def test_plugin_marketplace_metadata_roundtrip_in_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")

    service = persistence_service.PersistenceService()
    row = service.upsert_plugin_marketplace_item(
        "sample-plugin",
        {
            "price_cents": 1500,
            "currency": "usd",
            "signature_sha256": "abc123",
            "compatibility": {"min_julia_version": "0.1.0"},
        },
    )
    assert row["plugin_id"] == "sample-plugin"
    assert row["price_cents"] == 1500

    items = service.list_plugin_marketplace()
    assert any(item["plugin_id"] == "sample-plugin" for item in items)


def test_local_fallback_persists_projects_and_conversations_to_disk(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def reset_local_state() -> None:
        setattr(persistence_service, "_LOCAL_STATE_PATH", None)
        setattr(persistence_service, "_LOCAL_STATE_LOADED", False)
        persistence_service._LOCAL_PROJECTS.clear()
        persistence_service._LOCAL_CONVERSATIONS.clear()
        persistence_service._LOCAL_SETTINGS.clear()
        persistence_service._LOCAL_USER_PROFILES.clear()
        persistence_service._LOCAL_PROJECT_PROFILES.clear()
        persistence_service._LOCAL_PERSONALIZATION_CORRECTIONS.clear()
        persistence_service._LOCAL_PERSONALIZATION_PROPOSALS.clear()
        persistence_service._LOCAL_PERSONALIZATION_EVENTS.clear()
        persistence_service._LOCAL_PLUGIN_MARKETPLACE.clear()

    state_file = tmp_path / "persistence_state.json"
    monkeypatch.delenv("JULIA_ENV", raising=False)
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(state_file))

    reset_local_state()

    service = persistence_service.PersistenceService()
    project = service.create_project(
        user_id="user-123",
        name="Reload Test",
        model_type="chair",
        parameters={"width": 42},
        state={"view": {"zoom": 1.25}},
    )
    conversation = service.create_conversation(
        user_id="user-123",
        project_id=project["id"],
        messages=[{"role": "user", "content": "hello"}],
        summary="test summary",
    )

    assert state_file.exists()

    reset_local_state()

    reloaded = persistence_service.PersistenceService()
    projects = reloaded.list_projects("user-123")
    conversations = reloaded.list_conversations("user-123", project["id"])

    assert len(projects) == 1
    assert projects[0]["id"] == project["id"]
    assert projects[0]["name"] == "Reload Test"
    assert projects[0]["parameters"] == {"width": 42}
    assert projects[0]["state"] == {"view": {"zoom": 1.25}}

    assert len(conversations) == 1
    assert conversations[0]["id"] == conversation["id"]
    assert conversations[0]["project_id"] == project["id"]
    assert conversations[0]["summary"] == "test summary"
    assert conversations[0]["messages"] == [{"role": "user", "content": "hello"}]
