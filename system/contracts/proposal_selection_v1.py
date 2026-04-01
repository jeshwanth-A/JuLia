"""Proposal selection contract v1 — selection state machine.

Models the lifecycle of tool/agent proposals:
DISCOVER → PROPOSE → USER_LOCKED → EXECUTING → COMPLETE.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


SCHEMA_NAME = "proposal_selection_v1"


class ProposalState(str, enum.Enum):
    DISCOVER = "discover"
    PROPOSE = "propose"
    USER_LOCKED = "user_locked"
    EXECUTING = "executing"
    COMPLETE = "complete"


@dataclass(frozen=True)
class ProposalSelection:
    """Selection state machine for tool/agent proposals."""

    proposal_id: str
    turn_id: str
    state: ProposalState = ProposalState.DISCOVER
    proposed_tool_ids: List[str] = field(default_factory=list)
    proposed_agent_ids: List[str] = field(default_factory=list)
    approved_tool_ids: List[str] = field(default_factory=list)
    approved_agent_ids: List[str] = field(default_factory=list)
    locked_at: Optional[str] = None
    approved_by: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "proposal_id": self.proposal_id,
            "turn_id": self.turn_id,
            "state": self.state.value,
            "proposed_tool_ids": list(self.proposed_tool_ids),
            "proposed_agent_ids": list(self.proposed_agent_ids),
            "approved_tool_ids": list(self.approved_tool_ids),
            "approved_agent_ids": list(self.approved_agent_ids),
            "locked_at": self.locked_at,
            "approved_by": self.approved_by,
        }


__all__ = ["SCHEMA_NAME", "ProposalSelection", "ProposalState"]
