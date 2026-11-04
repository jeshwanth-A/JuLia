from harness.fora.session_runtime import load_session_runtime, save_session_runtime
from harness.fora.backend.routers import agent as agent_router


def test_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    save_session_runtime("p1", "s1", {"runtime_id": "rt_9", "runtime": {"nodes": [{"id": "U0"}]}})
    loaded = load_session_runtime("p1", "s1")
    assert loaded["runtime_id"] == "rt_9"
    assert loaded["runtime"]["nodes"][0]["id"] == "U0"


def test_skips_empty_ids(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    save_session_runtime("", "s1", {"runtime_id": "rt_x"})
    save_session_runtime("p1", "", {"runtime_id": "rt_x"})
    assert load_session_runtime("p1", "s1") == {}
    assert list(tmp_path.rglob("letter_runtime.json")) == []


def test_letter_runtime_route_returns_stored_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    save_session_runtime(
        "p1",
        "s1",
        {
            "runtime_id": "rt_9",
            "runtime": {
                "status": "done",
                "mode": "god",
                "nodes": [{"id": "U0"}, {"id": "n0", "boss_id": "U0"}],
            },
        },
    )
    class _Projects:
        def get_project(self, user_id, project_id):
            return {"id": project_id}

    payload = agent_router.get_letter_runtime(
        project_id="p1", session_id="s1", current_user={"id": "u1"}, project_service=_Projects()
    )
    assert payload["runtime_id"] == "rt_9"
    assert [node["id"] for node in payload["runtime"]["nodes"]] == ["U0", "n0"]
