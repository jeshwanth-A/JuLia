"""Parent-mode hierarchy. Old Multi Agent BS deleted — thin wrapper only."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Dict

from harness.fora.backend.services.hierarchy_agent_service import HierarchyAgentService
from harness.fora.backend.services.persistence_service import PersistenceService

ChildQueryRunner = Callable[[str, Dict[str, Any]], Dict[str, Any]]


class MultiAgentRunService:
    """Parent mode: one parent LLM, may create children, CRUD blueprints."""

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
        owner_allocator: Any = None,
        owner_synthesizer: Any = None,
    ) -> Dict[str, Any]:
        del owner_allocator, owner_synthesizer  # intelligence is the LLM, not these
        context = dict(parent_context or {})
        # If allocator returned specs historically, ignore — use context seeds only
        payload = self._hierarchy.run(
            user_id=user_id,
            objective=objective,
            parent_context=context,
            turn_id=turn_id,
            child_query_runner=child_query_runner,
            mode="parent",
        )
        # Keep multi_agent_* keys populated for chat annotations
        run = payload.get("hierarchy_run") or {}
        payload["multi_agent_run_id"] = payload.get("hierarchy_run_id")
        payload["multi_agent_run_graph"] = run
        payload["multi_agent_status"] = run.get("status") or payload.get("status")
        return payload

    def pause_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        raise NotImplementedError("Pausing hierarchy runs is not implemented.")

    def stop_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        return self._hierarchy.stop(user_id, run_id)

    def recover_graph(self, user_id: str, run_id: str) -> Dict[str, Any]:
        raise NotImplementedError("Recovering hierarchy runs is not implemented.")

    def retry_child(self, user_id: str, run_id: str, child_task_id: str) -> Dict[str, Any]:
        raise NotImplementedError("Retrying hierarchy child tasks is not implemented.")
