"""Turn state contract v1 — authoritative per-turn record.

Every turn in the JuLia orchestration kernel produces exactly one
``TurnState`` record.  This is persisted by the turn state store and
is the canonical truth for what happened during a turn.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .visibility import VisibilityTier


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


SCHEMA_NAME = "turn_state_v1"


class TurnStatus(str, enum.Enum):
    ACTIVE = "active"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class TurnState:
    """Authoritative per-turn record owned by the JuLia kernel."""

    turn_id: str
    session_id: str
    status: TurnStatus = TurnStatus.ACTIVE
    started_at: str = field(default_factory=_utc_now)
    finished_at: Optional[str] = None
    intent_frame: Dict[str, Any] = field(default_factory=dict)
    observation_refs: List[str] = field(default_factory=list)
    proposal_ref: Optional[str] = None
    execution_scope_ref: Optional[str] = None
    visibility: VisibilityTier = VisibilityTier.BRAIN_VISIBLE

    def __post_init__(self) -> None:
        object.__setattr__(self, "intent_frame", dict(self.intent_frame))
        object.__setattr__(self, "observation_refs", list(self.observation_refs))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "turn_id": self.turn_id,
            "session_id": self.session_id,
            "status": self.status.value,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "intent_frame": dict(self.intent_frame),
            "observation_refs": list(self.observation_refs),
            "proposal_ref": self.proposal_ref,
            "execution_scope_ref": self.execution_scope_ref,
            "visibility": self.visibility.value,
        }


__all__ = ["SCHEMA_NAME", "TurnState", "TurnStatus"]
