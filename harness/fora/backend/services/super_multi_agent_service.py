"""God-mode hierarchy. Old Super Multi Agent BS deleted — thin wrapper only."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Dict

from harness.fora.backend.services.hierarchy_agent_service import HierarchyAgentService
from harness.fora.backend.services.persistence_service import PersistenceService

ChildQueryRunner = Callable[[str, Dict[str, Any]], Dict[str, Any]]


class SuperMultiAgentRunService:
    """God mode: root may create parents (and act lower); CRUD blueprints."""

    def __init__(self, *, persistence: PersistenceService | None = None) -> None:
        self.persistence = persistence or PersistenceService()
        self._hierarchy = HierarchyAgentService(persistence=self.persistence)

    def list(self, user_id: str, **kwargs: Any) -> Dict[str, Any]:
        return self._hierarchy.list(user_id, **kwargs)

    def get(self, user_id: str, run_id: str) -> Dict[str, Any]:
        return self._hierarchy.get(user_id, run_id)

    def run(
        self,
        *,
        user_id: str,
        objective: str,
        parent_context: Mapping[str, Any],
        turn_id: str,
        child_query_runner: ChildQueryRunner,
        owner_planner: Any = None,
        owner_synthesizer: Any = None,
    ) -> Dict[str, Any]:
        del owner_planner, owner_synthesizer
        context = dict(parent_context or {})
        payload = self._hierarchy.run(
            user_id=user_id,
            objective=objective,
            parent_context=context,
            turn_id=turn_id,
            child_query_runner=child_query_runner,
            mode="god",
        )
        run = payload.get("hierarchy_run") or {}
        payload["super_multi_agent_run_id"] = payload.get("hierarchy_run_id")
        payload["super_multi_agent_run_graph"] = run
        payload["super_multi_agent_status"] = run.get("status") or payload.get("status")
        return payload

    def pause_graph(self, user_id: str, run_id: str, **_kwargs: Any) -> Dict[str, Any]:
        return self._hierarchy.stop(user_id, run_id)

    def stop_graph(self, user_id: str, run_id: str, **_kwargs: Any) -> Dict[str, Any]:
        return self._hierarchy.stop(user_id, run_id)

    def recover_graph(self, user_id: str, run_id: str, **_kwargs: Any) -> Dict[str, Any]:
        return self._hierarchy.get(user_id, run_id)

    def retry_command(
        self, user_id: str, run_id: str, command_id: str = "", **_kwargs: Any
    ) -> Dict[str, Any]:
        del command_id
        return self._hierarchy.get(user_id, run_id)
