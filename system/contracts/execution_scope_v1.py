"""Execution scope contract v1 — locked execution policy.

After a user approves a tool/agent proposal the kernel creates an
``ExecutionScope`` that the governed executor enforces at runtime.
Unapproved tool or agent calls are rejected when ``enforced`` is True.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


SCHEMA_NAME = "execution_scope_v1"


@dataclass(frozen=True)
class ExecutionScope:
    """Locked execution policy enforced at executor time."""

    scope_id: str
    turn_id: str
    allowed_tool_ids: List[str] = field(default_factory=list)
    allowed_agent_ids: List[str] = field(default_factory=list)
    denied_tool_ids: List[str] = field(default_factory=list)
    source_proposal_id: Optional[str] = None
    enforced: bool = True

    def is_tool_allowed(self, tool_id: str) -> bool:
        """Return True if *tool_id* is permitted under this scope."""
        if not self.enforced:
            return True
        if tool_id in self.denied_tool_ids:
            return False
        if self.allowed_tool_ids:
            return tool_id in self.allowed_tool_ids
        # No allow-list and not denied → allowed
        return True

    def is_agent_allowed(self, agent_id: str) -> bool:
        """Return True if *agent_id* is permitted under this scope."""
        if not self.enforced:
            return True
        if self.allowed_agent_ids:
            return agent_id in self.allowed_agent_ids
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "scope_id": self.scope_id,
            "turn_id": self.turn_id,
            "allowed_tool_ids": list(self.allowed_tool_ids),
            "allowed_agent_ids": list(self.allowed_agent_ids),
            "denied_tool_ids": list(self.denied_tool_ids),
            "source_proposal_id": self.source_proposal_id,
            "enforced": self.enforced,
        }


__all__ = ["SCHEMA_NAME", "ExecutionScope"]
