"""Dev vs Publish SQLite path isolation."""

from __future__ import annotations

from pathlib import Path

from harness.fora.backend.config.dynamic_env import (
    _mode_sqlite_db_path,
    active_runtime_mode,
    get_current_overrides,
)
from harness.fora.backend.services.stores.sqlite_store import (
    SQLITE_DEV_DB_NAME,
    SQLITE_PUBLISH_DB_NAME,
    sqlite_db_name_for_env,
    sqlite_default_db_path,
)


def test_sqlite_db_name_for_env_splits_dev_and_publish() -> None:
    assert sqlite_db_name_for_env("dev") == SQLITE_DEV_DB_NAME
    assert sqlite_db_name_for_env("desktop") == SQLITE_PUBLISH_DB_NAME
    assert sqlite_db_name_for_env("") == SQLITE_DEV_DB_NAME


def test_sqlite_default_db_path_respects_override(monkeypatch, tmp_path: Path) -> None:
    custom = tmp_path / "custom.db"
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(custom))
    monkeypatch.setenv("JULIA_ENV", "desktop")
    assert sqlite_default_db_path() == custom.resolve()


def test_sqlite_default_db_path_mode_defaults(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("JULIA_SQLITE_DB_PATH", raising=False)
    data = tmp_path / "data"
    monkeypatch.setattr(
        "harness.fora.backend.services.stores.sqlite_store.sqlite_data_dir",
        lambda: data.resolve(),
    )

    monkeypatch.setenv("JULIA_ENV", "dev")
    assert sqlite_default_db_path().name == SQLITE_DEV_DB_NAME

    monkeypatch.setenv("JULIA_ENV", "desktop")
    assert sqlite_default_db_path().name == SQLITE_PUBLISH_DB_NAME


def test_fora_for_fora_dev_db_is_isolated(monkeypatch) -> None:
    monkeypatch.setenv("JULIA_FORA_FOR_FORA", "1")
    path = _mode_sqlite_db_path("dev")
    assert path.endswith("forge-foraoffora.db")
    assert not path.endswith("forge-dev.db")


def test_dynamic_mode_overrides_pin_separate_db_paths() -> None:
    dev_token = active_runtime_mode.set("dev")
    try:
        dev_overrides = get_current_overrides()
        assert dev_overrides is not None
        assert dev_overrides["JULIA_SQLITE_DB_PATH"].endswith(SQLITE_DEV_DB_NAME)
        assert dev_overrides["JULIA_SQLITE_DB_PATH"] == _mode_sqlite_db_path("dev")
    finally:
        active_runtime_mode.reset(dev_token)

    publish_token = active_runtime_mode.set("publish")
    try:
        publish_overrides = get_current_overrides()
        assert publish_overrides is not None
        assert publish_overrides["JULIA_SQLITE_DB_PATH"].endswith(SQLITE_PUBLISH_DB_NAME)
        assert publish_overrides["JULIA_SQLITE_DB_PATH"] == _mode_sqlite_db_path(
            "publish"
        )
        assert (
            publish_overrides["JULIA_SQLITE_DB_PATH"]
            != _mode_sqlite_db_path("dev")
        )
    finally:
        active_runtime_mode.reset(publish_token)


def test_persistence_service_switches_sqlite_path_with_runtime_mode(
    monkeypatch, tmp_path: Path
) -> None:
    """Singleton-style PersistenceService must not pin the first mode's DB."""
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_ENV", "dev")
    monkeypatch.delenv("JULIA_SQLITE_DB_PATH", raising=False)

    dev_db = tmp_path / "forge-dev.db"
    pub_db = tmp_path / "forge-publish.db"
    monkeypatch.setattr(
        "harness.fora.backend.config.dynamic_env._MODE_SQLITE_DB_PATHS",
        {"dev": str(dev_db.resolve()), "publish": str(pub_db.resolve())},
    )
    # Also pin default path helper when no mode header (physical process).
    monkeypatch.setattr(
        "harness.fora.backend.services.stores.sqlite_store.sqlite_data_dir",
        lambda: tmp_path.resolve(),
    )

    from harness.fora.backend.services.persistence_service import (
        PersistenceService,
        clear_sqlite_primary_registry,
    )
    from harness.fora.backend.services.stores.sqlite_store import close_sqlite_connections

    clear_sqlite_primary_registry()
    close_sqlite_connections()

    service = PersistenceService()
    assert service.mode == "sqlite"

    # Seed a locked JuLia only in the *dev* DB under local-owner (legacy leak shape).
    dev_token = active_runtime_mode.set("dev")
    try:
        service.create_project(
            user_id="local-owner",
            name="JuLia",
            model_type="chair",
            parameters={},
            state={"locked": True, "creator_home": True},
        )
        dev_projects = service.list_projects("local-owner")
        assert any(p.get("name") == "JuLia" for p in dev_projects)
    finally:
        active_runtime_mode.reset(dev_token)

    # Publish mode must open the empty publish DB — not the dev leak.
    publish_token = active_runtime_mode.set("publish")
    try:
        pub_projects = service.list_projects("local-owner")
        assert pub_projects == [] or not any(
            p.get("name") == "JuLia" for p in pub_projects
        )
        # Fresh publish DB: zero projects for local-owner after mode switch.
        assert service.list_projects("local-owner") == []
    finally:
        active_runtime_mode.reset(publish_token)

    clear_sqlite_primary_registry()
    close_sqlite_connections()
