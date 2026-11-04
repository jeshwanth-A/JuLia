"""A corrupt memory file must never be silently overwritten by the next write."""
from __future__ import annotations

import json

from harness.fora.backend.services.memory_service import MemoryStore


def _memory(memory_id: str) -> dict:
    return {
        "id": memory_id,
        "user_id": "u1",
        "project_id": "p1",
        "scope": "project",
        "content": f"content of {memory_id}",
    }


def test_write_after_corrupt_file_keeps_old_file_aside(tmp_path):
    store = MemoryStore(root=tmp_path / "mem")
    store.write_durable_memory(_memory("mem_a"))
    store.write_durable_memory(_memory("mem_b"))
    path = store._durable_path(_memory("x"))
    good = path.read_text(encoding="utf-8")
    assert {"mem_a", "mem_b"} <= set(json.loads(good))

    path.write_text('{"mem_a": {"id": "mem_a", "trunc', encoding="utf-8")
    corrupt_bytes = path.read_text(encoding="utf-8")

    store.write_durable_memory(_memory("mem_c"))

    # The new write succeeded on a fresh map...
    assert set(json.loads(path.read_text(encoding="utf-8"))) == {"mem_c"}
    # ...and the unreadable file was kept, not erased.
    aside = list(path.parent.glob("durable_memories.json.corrupt-*"))
    assert len(aside) == 1
    assert aside[0].read_text(encoding="utf-8") == corrupt_bytes


def test_write_after_non_object_file_keeps_it_aside(tmp_path):
    store = MemoryStore(root=tmp_path / "mem")
    store.write_durable_memory(_memory("mem_a"))
    path = store._durable_path(_memory("x"))
    path.write_text("[1, 2, 3]", encoding="utf-8")
    store.write_durable_memory(_memory("mem_b"))
    assert len(list(path.parent.glob("durable_memories.json.corrupt-*"))) == 1


def test_healthy_file_is_not_quarantined(tmp_path):
    store = MemoryStore(root=tmp_path / "mem")
    store.write_durable_memory(_memory("mem_a"))
    store.write_durable_memory(_memory("mem_b"))
    path = store._durable_path(_memory("x"))
    assert set(json.loads(path.read_text(encoding="utf-8"))) == {"mem_a", "mem_b"}
    assert not list(path.parent.glob("*.corrupt-*"))
