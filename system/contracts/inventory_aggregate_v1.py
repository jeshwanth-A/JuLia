"""Inventory aggregate contract v1 — typed aggregate/grouping result.

Used for count-by-field queries like "tools per category" or
"how many per each".  Always operates on the full set so
``completeness`` is always ``COMPLETE``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from system.contracts.observation_record_v1 import Completeness


SCHEMA_NAME = "inventory_aggregate_v1"


@dataclass(frozen=True)
class InventoryAggregate:
    """Typed aggregate/grouping over a resource inventory."""

    resource_type: str
    group_field: str
    groups: Dict[str, int] = field(default_factory=dict)
    total_count: int = 0
    completeness: Completeness = Completeness.COMPLETE
    observation_id: Optional[str] = None

    def __post_init__(self) -> None:
        # Aggregate must always be complete — partial aggregates are meaningless
        if self.completeness is not Completeness.COMPLETE:
            raise ValueError(
                "InventoryAggregate must always have completeness=COMPLETE"
            )
        # Sum of groups must equal total_count
        group_sum = sum(self.groups.values())
        if group_sum != self.total_count:
            raise ValueError(
                f"InventoryAggregate group sum ({group_sum}) != "
                f"total_count ({self.total_count})"
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "resource_type": self.resource_type,
            "group_field": self.group_field,
            "groups": dict(self.groups),
            "total_count": self.total_count,
            "completeness": self.completeness.value,
            "observation_id": self.observation_id,
        }


__all__ = ["SCHEMA_NAME", "InventoryAggregate"]
