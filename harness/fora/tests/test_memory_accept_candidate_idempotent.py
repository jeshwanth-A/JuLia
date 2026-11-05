"""accept_candidate is idempotent: one candidate yields exactly one memory."""
from __future__ import annotations

import threading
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
    user_id = f"accept-user-{uuid.uuid4().hex[:8]}"
    persistence = PersistenceService()
    project = persistence.create_project(user_id, "Accept once", "chair", {}, {})
    service = MemoryService(
        store=MemoryStore(root=tmp_path / "store"), persistence=persistence
    )
    return user_id, project["id"], service


def _candidate(service, user_id, project_id):
    now = "2026-11-05T00:00:00+00:00"
    return service.store.write_candidate(
        {
            "id": f"cand-{uuid.uuid4().hex[:8]}",
            "user_id": user_id,
            "project_id": project_id,
            "proposed_scope": "project",
            "kind": "project_rule",
            "content": "Always double check before accepting twice.",
            "confidence": 0.9,
            "importance": 0.5,
            "status": "needs_review",
            "should_auto_save": False,
            "needs_user_review": True,
            "privacy": "normal",
            "source_refs": [],
            "tags": [],
            "metadata": {},
            "created_at": now,
            "updated_at": now,
        }
    )


def _memories(service, user_id, project_id):
    return service.store.list_durable_memories(user_id, project_id=project_id)


def test_accepting_twice_creates_one_memory(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    cand = _candidate(service, user_id, project_id)
    first = service.accept_candidate(user_id, cand["id"])
    second = service.accept_candidate(user_id, cand["id"])
    assert second["memory"]["id"] == first["memory"]["id"]
    assert len(_memories(service, user_id, project_id)) == 1


def test_accepting_from_two_threads_creates_one_memory(tmp_path, monkeypatch):
    user_id, project_id, service = _service(tmp_path, monkeypatch)
    cand = _candidate(service, user_id, project_id)

    # Widen the race: both threads read the candidate before either writes.
    real_create = service.create_durable_memory
    gate = threading.Barrier(2, timeout=0.5)

    def slow_create(*args, **kwargs):
        try:
            gate.wait()
        except threading.BrokenBarrierError:
            pass
        return real_create(*args, **kwargs)

    monkeypatch.setattr(service, "create_durable_memory", slow_create)

    results: list = []
    errors: list = []

    def click():
        try:
            results.append(service.accept_candidate(user_id, cand["id"]))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=click) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert not errors
    assert len(results) == 2
    assert len(_memories(service, user_id, project_id)) == 1
    assert results[0]["memory"]["id"] == results[1]["memory"]["id"]
