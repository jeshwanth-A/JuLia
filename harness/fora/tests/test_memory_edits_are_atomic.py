"""Memory edits re-read the record under the store lock, so an edit made in
the gap between a service's read and its write is not overwritten."""
from __future__ import annotations

import threading
import uuid

import pytest

from harness.fora.backend.services.memory_service import MemoryService, MemoryStore
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


def _service(tmp_path, monkeypatch):
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    user_id = f"atomic-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Atomic edits", "chair", {}, {})
    service = MemoryService(
        store=MemoryStore(root=tmp_path / "store"), persistence=persistence
    )
    return user_id, project["id"], service


def _remember(service, user_id, project_id):
    return service.create_durable_memory(
        user_id,
        {
            "project_id": project_id,
            "scope": "project",
            "kind": "project_rule",
            "content": "Always run the atomic tests.",
            "source": {"kind": "explicit_user_remember", "user_id": user_id},
            "status": "active",
        },
    )


def _once_in_gap(service, monkeypatch, action):
    """Run `action` once, after the service read the record and before it writes."""
    real_ensure = service._ensure_project
    fired = {"n": 0}

    def ensure(uid, pid):
        if not fired["n"]:
            fired["n"] = 1
            action()
        return real_ensure(uid, pid)

    monkeypatch.setattr(service, "_ensure_project", ensure)
    return fired


def test_delete_keeps_a_usage_count_recorded_in_the_gap(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    memory = _remember(service, user_id, project_id)
    fired = _once_in_gap(
        service,
        monkeypatch,
        lambda: service.store.update_durable_memory(
            user_id, memory["id"], lambda m: m.update(use_count=5) or True
        ),
    )
    result = service.delete_durable_memory(user_id, memory["id"])
    assert fired["n"]
    stored = service.store.read_durable_memory(user_id, memory["id"])
    assert stored["status"] == "deleted"
    assert stored["use_count"] == 5
    assert result["memory"]["use_count"] == 5


def test_update_keeps_a_usage_count_recorded_in_the_gap(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    memory = _remember(service, user_id, project_id)
    fired = _once_in_gap(
        service,
        monkeypatch,
        lambda: service.store.update_durable_memory(
            user_id, memory["id"], lambda m: m.update(use_count=3) or True
        ),
    )
    service.update_durable_memory(user_id, memory["id"], {"tags": ["x"]})
    assert fired["n"]
    stored = service.store.read_durable_memory(user_id, memory["id"])
    assert stored["tags"] == ["x"]
    assert stored["use_count"] == 3


def test_update_does_not_resurrect_a_memory_deleted_in_the_gap(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    memory = _remember(service, user_id, project_id)
    _once_in_gap(
        service,
        monkeypatch,
        lambda: service.delete_durable_memory(user_id, memory["id"]),
    )
    with pytest.raises(KeyError):
        service.update_durable_memory(user_id, memory["id"], {"status": "active"})
    stored = service.store.read_durable_memory(user_id, memory["id"])
    assert stored["status"] == "deleted"


def test_concurrent_updates_all_land(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    memory = _remember(service, user_id, project_id)
    count = 12
    barrier = threading.Barrier(count)
    errors: list[BaseException] = []

    def bump():
        try:
            barrier.wait()
            service.store.update_durable_memory(
                user_id,
                memory["id"],
                lambda m: m.update(use_count=int(m.get("use_count") or 0) + 1) or True,
            )
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=bump) for _ in range(count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert service.store.read_durable_memory(user_id, memory["id"])["use_count"] == count


def test_note_update_does_not_resurrect_a_note_deleted_in_the_gap(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    session_id = "sess-" + uuid.uuid4().hex[:6]
    note = service.create_saved_context_note(
        user_id,
        {
            "project_id": project_id,
            "session_id": session_id,
            "assistant_message_id": "msg-1",
            "content": "A note.",
            "source": {"kind": "explicit_user_remember", "user_id": user_id},
        },
    )
    _once_in_gap(
        service,
        monkeypatch,
        lambda: service.delete_saved_context_note(user_id, note["id"]),
    )
    with pytest.raises(KeyError):
        service.update_saved_context_note(user_id, note["id"], {"content": "edited"})
    stored = service.store.read_saved_context_note(user_id, note["id"])
    assert stored["status"] == "deleted"
