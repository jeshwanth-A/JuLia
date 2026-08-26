from __future__ import annotations

from typing import Any, Dict, List, Tuple

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from harness.fora.backend.routers import super_multi_agent as super_router


class FakeSuperMultiAgentService:
    def __init__(self) -> None:
        self.calls: List[Tuple[str, Tuple[Any, ...], Dict[str, Any]]] = []

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]:
        self.calls.append(("get", (user_id, run_id), {}))
        return {
            "run": {
                "schema": "super_multi_agent_run_graph_v1",
                "run_id": run_id,
                "status": "running",
            }
        }

    def pause_graph(
        self,
        user_id: str,
        run_id: str,
        *,
        actor_id: str,
        reason: str,
    ) -> Dict[str, Any]:
        self.calls.append(
            ("pause_graph", (user_id, run_id), {"actor_id": actor_id, "reason": reason})
        )
        return {"run": {"run_id": run_id, "status": "paused"}, "controls": []}

    def stop_graph(
        self,
        user_id: str,
        run_id: str,
        *,
        actor_id: str,
        reason: str,
    ) -> Dict[str, Any]:
        self.calls.append(
            ("stop_graph", (user_id, run_id), {"actor_id": actor_id, "reason": reason})
        )
        return {"run": {"run_id": run_id, "status": "stopped"}, "controls": []}

    def recover_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        self.calls.append(("recover_graph", (user_id, run_id), {}))
        return {"run": {"run_id": run_id, "status": "recovering"}, "controls": []}

    def retry_command(
        self,
        user_id: str,
        run_id: str,
        command_id: str,
    ) -> Dict[str, Any]:
        self.calls.append(("retry_command", (user_id, run_id, command_id), {}))
        return {
            "run": {"run_id": run_id, "status": "running"},
            "command": {"command_id": command_id, "status": "pending"},
        }


@pytest.fixture()
def super_client() -> tuple[TestClient, FakeSuperMultiAgentService]:
    app = FastAPI()
    app.include_router(super_router.router)
    service = FakeSuperMultiAgentService()
    app.dependency_overrides[super_router.get_current_user] = lambda: {
        "id": "user-phase25"
    }
    app.dependency_overrides[super_router.get_super_multi_agent_service] = (
        lambda: service
    )
    return TestClient(app), service


def test_phase25_super_multi_agent_routes_delegate_controls(
    super_client: tuple[TestClient, FakeSuperMultiAgentService],
) -> None:
    client, service = super_client

    response = client.get("/api/super-multi-agent/runs/smar-25")
    assert response.status_code == 200
    assert response.json()["run"]["schema"] == "super_multi_agent_run_graph_v1"

    response = client.post("/api/super-multi-agent/runs/smar-25/pause", json={})
    assert response.status_code == 200
    assert response.json()["run"]["status"] == "paused"

    response = client.post(
        "/api/super-multi-agent/runs/smar-25/stop",
        json={"reason": "Phase gate stopped this run."},
    )
    assert response.status_code == 200
    assert response.json()["run"]["status"] == "stopped"

    response = client.post("/api/super-multi-agent/runs/smar-25/recover", json={})
    assert response.status_code == 200
    assert response.json()["run"]["status"] == "recovering"

    response = client.post(
        "/api/super-multi-agent/runs/smar-25/commands/cmd-blocked/retry",
        json={},
    )
    assert response.status_code == 200
    assert response.json()["command"]["status"] == "pending"

    assert service.calls == [
        ("get", ("user-phase25", "smar-25"), {}),
        (
            "pause_graph",
            ("user-phase25", "smar-25"),
            {"actor_id": "user", "reason": "User paused the Super graph."},
        ),
        (
            "stop_graph",
            ("user-phase25", "smar-25"),
            {"actor_id": "user", "reason": "Phase gate stopped this run."},
        ),
        ("recover_graph", ("user-phase25", "smar-25"), {}),
        ("retry_command", ("user-phase25", "smar-25", "cmd-blocked"), {}),
    ]
