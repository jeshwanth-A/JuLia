"""Usage tracking must not write a deleted memory back as active."""
from __future__ import annotations

import uuid

from harness.fora.backend.services.memory_service import MemoryService, MemoryStore
from harness.fora.backend.services.persistence_service import (
    PersistenceService,
    clear_local_persistence_state,
)


def _service(tmp_path, monkeypatch):
    monkeypatch.setenv("JULIA_PERSISTENCE_MODE", "memory")
    monkeypatch.setenv("JULIA_PERSISTENCE_STATE_FILE", str(tmp_path / "state.json"))
    clear_local_persistence_state()
    user_id = f"usage-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Usage race", "chair", {}, {})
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
            "content": "Always run the usage tests.",
            "normalized_subject": "usage tests",
            "source": {"kind": "explicit_user_remember", "user_id": user_id},
            "status": "active",
        },
    )


def test_usage_after_normal_read_counts_the_use(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    memory = _remember(service, user_id, project_id)
    updated = service._record_durable_usage(user_id, [memory["id"]])
    assert updated[memory["id"]]["use_count"] == 1
    stored = service.store.read_durable_memory(user_id, memory["id"])
    assert stored["use_count"] == 1 and stored["status"] == "active"


def test_delete_between_read_and_write_is_not_undone(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    memory = _remember(service, user_id, project_id)

    real_ensure = service._ensure_project
    fired = {"done": False}

    def ensure_then_delete(uid, pid):
        # Runs after usage read the memory and before it writes: the user
        # forgets the memory in that gap.
        if not fired["done"]:
            fired["done"] = True
            service.delete_durable_memory(uid, memory["id"])
        return real_ensure(uid, pid)

    monkeypatch.setattr(service, "_ensure_project", ensure_then_delete)

    updated = service._record_durable_usage(user_id, [memory["id"]])

    assert fired["done"]
    assert updated == {}
    stored = service.store.read_durable_memory(user_id, memory["id"])
    assert stored["status"] == "deleted"
    assert not stored.get("use_count")
