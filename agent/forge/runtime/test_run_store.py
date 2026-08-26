from pathlib import Path
from agent.forge.runtime.run_store import RunStore, default_runtime_root, _sanitize_runtime_id


def test_memory_only_store_when_root_is_none():
    store = RunStore()
    assert store.root is None
    created = store.create("rt_mem_1", mode="child")
    assert created["runtime_id"] == "rt_mem_1"

    live = store.live("rt_mem_1")
    assert live is not None
    live["nodes"] = [{"id": "U0"}, {"id": "C0"}]
    live["mail"] = [{"from": "U0", "to": "C0", "text": "hello"}]
    live["waiting_id"] = "C0"

    snap = store.snapshot("rt_mem_1")
    assert len(snap["nodes"]) == 2
    assert len(snap["mail"]) == 1
    assert snap["waiting_id"] == "C0"

    store2 = RunStore()
    assert store2.get("rt_mem_1") is None
    assert store2.live("rt_mem_1") is None


def test_disk_store_persists_and_restores_across_instances(tmp_path: Path):
    store1 = RunStore(root=tmp_path)
    assert store1.root == tmp_path.resolve()

    store1.create("run-alpha", mode="god")
    live1 = store1.live("run-alpha")
    assert live1 is not None
    live1["nodes"] = [{"id": "U0"}, {"id": "G0"}]
    live1["mail"] = [{"from": "U0", "to": "G0", "text": "plan"}]
    live1["waiting_id"] = "G0"

    # snapshot triggers persist
    snap1 = store1.snapshot("run-alpha")
    assert snap1["waiting_id"] == "G0"

    # append_event immediately persists
    store1.append_event("run-alpha", {"event": "test_event", "val": 42})

    # Drop store1, construct a brand new RunStore pointing at same root
    store2 = RunStore(root=tmp_path)
    loaded_get = store2.get("run-alpha")
    assert loaded_get is not None
    assert loaded_get["mode"] == "god"
    assert len(loaded_get["nodes"]) == 2
    assert len(loaded_get["mail"]) == 1
    assert loaded_get["waiting_id"] == "G0"
    assert len(loaded_get["events"]) == 1
    assert loaded_get["events"][0]["val"] == 42

    loaded_live = store2.live("run-alpha")
    assert loaded_live is not None
    assert loaded_live["waiting_id"] == "G0"

    snap2 = store2.snapshot("run-alpha")
    assert snap2["mode"] == "god"
    assert snap2["nodes"] == [{"id": "U0"}, {"id": "G0"}]
    assert snap2["mail"] == [{"from": "U0", "to": "G0", "text": "plan"}]
    assert snap2["waiting_id"] == "G0"


def test_save_explicit_persists_in_place_mutation(tmp_path: Path):
    store1 = RunStore(root=tmp_path)
    store1.create("run-beta")
    live = store1.live("run-beta")
    assert live is not None
    live["waiting_id"] = "C0"
    live["custom_field"] = "preserved"
    store1.save("run-beta")

    store2 = RunStore(root=tmp_path)
    loaded = store2.get("run-beta")
    assert loaded is not None
    assert loaded["waiting_id"] == "C0"
    assert loaded["custom_field"] == "preserved"


def test_unknown_or_corrupt_id_returns_none(tmp_path: Path):
    store = RunStore(root=tmp_path)
    assert store.get("non-existent") is None
    assert store.live("non-existent") is None
    assert store.get("") is None
    assert store.live("") is None

    # Corrupt file
    corrupt_file = tmp_path / "corrupt_run.json"
    corrupt_file.write_text("invalid json content {", encoding="utf-8")

    assert store.get("corrupt_run") is None
    assert store.live("corrupt_run") is None


def test_sanitization_prevents_path_traversal(tmp_path: Path):
    store = RunStore(root=tmp_path)
    assert _sanitize_runtime_id("../../../etc/passwd") == "_________etc_passwd"
    assert _sanitize_runtime_id("") == ""
    assert _sanitize_runtime_id("..") == ""
    assert _sanitize_runtime_id(".") == ""


def test_default_runtime_root(monkeypatch):
    monkeypatch.delenv("FORGE_RUNTIME_DIR", raising=False)
    monkeypatch.delenv("FORGE_RUN_STORE_DIR", raising=False)
    default_dir = default_runtime_root()
    assert str(default_dir).endswith(str(Path(".forge") / "agent" / "runtimes"))

    monkeypatch.setenv("FORGE_RUNTIME_DIR", "/custom/forge/runtimes")
    assert default_runtime_root() == Path("/custom/forge/runtimes").resolve()
