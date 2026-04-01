"""Inventory page contract v1 — typed page of resource enumeration.

Replaces the unsafe count-plus-truncated-items pattern with explicit
pagination metadata so no consumer can mistake a partial page for the
full set.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from system.contracts.observation_record_v1 import Completeness


SCHEMA_NAME = "inventory_page_v1"


@dataclass(frozen=True)
class InventoryPage:
    """Typed page of resource enumeration."""

    resource_type: str
    page_items: List[Dict[str, Any]] = field(default_factory=list)
    total_count: int = 0
    page_number: int = 1
    page_size: int = 50
    has_more: bool = False
    completeness: Completeness = Completeness.COMPLETE
    observation_id: Optional[str] = None

    def __post_init__(self) -> None:
        # Safety invariant: if marked COMPLETE, items must equal total_count
        if (
            self.completeness is Completeness.COMPLETE
            and len(self.page_items) != self.total_count
        ):
            raise ValueError(
                f"InventoryPage marked COMPLETE but len(page_items)="
                f"{len(self.page_items)} != total_count={self.total_count}"
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "resource_type": self.resource_type,
            "page_items": list(self.page_items),
            "total_count": self.total_count,
            "page_number": self.page_number,
            "page_size": self.page_size,
            "has_more": self.has_more,
            "completeness": self.completeness.value,
            "observation_id": self.observation_id,
        }


__all__ = ["SCHEMA_NAME", "InventoryPage"]
