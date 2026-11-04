"""Two writers appending to one conversation must both land.

`append_conversation_messages` read the conversation, merged in memory and
wrote the whole list back, so the writer that finished second erased the
first writer's messages (lost update). The reader below is slowed down to
make that interleaving certain instead of rare.
"""

from __future__ import annotations

import threading
import time

import pytest

from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)
from harness.fora.backend.services.stores.sqlite_store import (
    clear_sqlite_persistence_state,
)

WRITERS = 8


def _append_concurrently(service: PersistenceService, user_id: str, conversation_id: str) -> None:
    barrier = threading.Barrier(WRITERS)
    errors: list[BaseException] = []

    def writer(index: int) -> None:
        try:
            barrier.wait(timeout=10)
            service.append_conversation_messages(
                user_id,
                conversation_id,
                [{"role": "user", "content": f"q{index}"}, {"role": "assistant", "content": f"a{index}"}],
            )
        except BaseException as exc:  # noqa: BLE001 - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(WRITERS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not errors, errors


def _assert_all_landed(service: PersistenceService, user_id: str, conversation_id: str, *, lead: int = 0) -> None:
    messages = service.get_conversation(user_id, conversation_id)["messages"][lead:]
    ordered = [str(m.get("content")) for m in messages]
    expected = sorted([f"q{i}" for i in range(WRITERS)] + [f"a{i}" for i in range(WRITERS)])
    assert sorted(ordered) == expected
    # each writer's pair stays adjacent and in order
    for i in range(WRITERS):
        at = ordered.index(f"q{i}")
        assert ordered[at + 1] == f"a{i}"


def _slow_reads(monkeypatch: pytest.MonkeyPatch, service: PersistenceService) -> None:
    for store in service._resolve_stores():
        original = getattr(store, "get_conversation", None)
        if original is None:
            continue

        def slow(user_id, conversation_id, _orig=original):
            row = _orig(user_id, conversation_id)
            time.sleep(0.05)  # a write lands between this read and the caller's write
            return row

        monkeypatch.setattr(store, "get_conversation", slow)


def test_memory_store_concurrent_appends_are_all_kept(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    try:
        service = PersistenceService()
        project = service.create_project("u-concurrent", "P", "chair", {}, {})
        conversation = service.create_conversation(
            "u-concurrent", project["id"], messages=[{"role": "assistant", "content": "start"}]
        )
        _slow_reads(monkeypatch, service)
        _append_concurrently(service, "u-concurrent", conversation["id"])
        _assert_all_landed(service, "u-concurrent", conversation["id"], lead=1)
    finally:
        clear_local_persistence_state()


def test_sqlite_store_concurrent_appends_are_all_kept(monkeypatch, tmp_path) -> None:
    db_path = tmp_path / "forge.db"
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "sqlite")
    monkeypatch.setenv("JULIA_SQLITE_DB_PATH", str(db_path))
    clear_sqlite_persistence_state(db_path)
    try:
        service = PersistenceService()
        project = service.create_project("u-concurrent", "P", "chair", {}, {})
        conversation = service.create_conversation("u-concurrent", project["id"], messages=[])
        _append_concurrently(service, "u-concurrent", conversation["id"])
        _assert_all_landed(service, "u-concurrent", conversation["id"])
    finally:
        clear_sqlite_persistence_state(db_path)
