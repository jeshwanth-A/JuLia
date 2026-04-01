"""Follow-up referent resolution backed by the observation ledger."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from system.contracts.observation_record_v1 import Completeness, ObservationRecord
from system.kernel.intent_normalizer import InventoryIntent
from tools.runtime.inventory_tools_v2 import InventorySnapshot, snapshot_from_result


@dataclass(frozen=True)
class ResolvedInventoryReferent:
    resource_type: str
    observation_id: Optional[str]
    observation: Optional[ObservationRecord]
    snapshot: Optional[InventorySnapshot]
    freshness: str = "recent"


class DiscourseResolver:
    """Resolve follow-up inventory references using recent observations."""

    def __init__(self, turn_kernel) -> None:
        self.turn_kernel = turn_kernel

    def resolve(
        self,
        intent: InventoryIntent,
        *,
        session_id: str,
        max_observations: int = 10,
    ) -> Optional[ResolvedInventoryReferent]:
        session_token = str(session_id or "").strip()
        if not session_token:
            return None

        candidates = self._recent_observations(session_token, limit=max_observations)
        if not candidates:
            return None

        target_resource = intent.resource_type
        if target_resource:
            for record in candidates:
                snapshot = snapshot_from_result(record.raw_output, tool_name=record.tool_name)
                if snapshot is None:
                    continue
                if snapshot.resource_type != target_resource:
                    continue
                return ResolvedInventoryReferent(
                    resource_type=target_resource,
                    observation_id=record.observation_id,
                    observation=record,
                    snapshot=snapshot,
                )

        if not intent.referent_required:
            return None

        for record in candidates:
            snapshot = snapshot_from_result(record.raw_output, tool_name=record.tool_name)
            if snapshot is None:
                continue
            return ResolvedInventoryReferent(
                resource_type=snapshot.resource_type,
                observation_id=record.observation_id,
                observation=record,
                snapshot=snapshot,
            )
        return None

    def resolve_inventory_referent(
        self,
        intent: InventoryIntent,
        *,
        session_id: str,
        max_observations: int = 10,
    ) -> Optional[ResolvedInventoryReferent]:
        return self.resolve(
            intent,
            session_id=session_id,
            max_observations=max_observations,
        )

    def best_full_snapshot(
        self,
        intent: InventoryIntent,
        *,
        session_id: str,
        max_observations: int = 10,
    ) -> Optional[ResolvedInventoryReferent]:
        session_token = str(session_id or "").strip()
        if not session_token:
            return None
        target_resource = intent.resource_type
        if target_resource is None:
            resolved = self.resolve(intent, session_id=session_token, max_observations=max_observations)
            if resolved is None:
                return None
            target_resource = resolved.resource_type

        fallback: Optional[ResolvedInventoryReferent] = None
        for record in self._recent_observations(session_token, limit=max_observations):
            snapshot = snapshot_from_result(record.raw_output, tool_name=record.tool_name)
            if snapshot is None or snapshot.resource_type != target_resource:
                continue
            resolved = ResolvedInventoryReferent(
                resource_type=target_resource,
                observation_id=record.observation_id,
                observation=record,
                snapshot=snapshot,
            )
            if snapshot.completeness == Completeness.COMPLETE:
                return resolved
            if fallback is None:
                fallback = resolved
        return fallback

    def _recent_observations(
        self,
        session_id: str,
        *,
        limit: int,
    ) -> List[ObservationRecord]:
        if hasattr(self.turn_kernel, "list_session_observations"):
            return list(
                self.turn_kernel.list_session_observations(
                    session_id,
                    limit=limit,
                )
            )
        store = getattr(self.turn_kernel, "observation_store", None)
        if store is None or not hasattr(store, "list_for_session"):
            return []
        return list(store.list_for_session(session_id, limit=limit))


__all__ = ["DiscourseResolver", "ResolvedInventoryReferent"]
