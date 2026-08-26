"""Typed inventory intent normalization for Phase 3."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, Optional


_RESOURCE_PATTERNS: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = (
    (
        "visions",
        (
            re.compile(r"\bvisions?\b", re.IGNORECASE),
            re.compile(r"\bassets?\b", re.IGNORECASE),
        ),
    ),
    (
        "files",
        (
            re.compile(r"\bfiles?\b", re.IGNORECASE),
            re.compile(r"\bdocuments?\b", re.IGNORECASE),
        ),
    ),
    (
        "tools",
        (
            re.compile(r"\btools?\b", re.IGNORECASE),
            re.compile(r"\btooling\b", re.IGNORECASE),
        ),
    ),
    (
        "agents",
        (
            re.compile(r"\bagents?\b", re.IGNORECASE),
        ),
    ),
    (
        "projects",
        (
            re.compile(r"\bprojects?\b", re.IGNORECASE),
        ),
    ),
    (
        "items",
        (
            re.compile(r"\bitems?\b", re.IGNORECASE),
        ),
    ),
)


@dataclass(frozen=True)
class InventoryIntent:
    raw_query: str
    normalized_query: str
    operation: str
    resource_type: Optional[str] = None
    group_field: Optional[str] = None
    referent_required: bool = False
    wording_tags: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, object]:
        return {
            "raw_query": self.raw_query,
            "normalized_query": self.normalized_query,
            "operation": self.operation,
            "resource_type": self.resource_type,
            "group_field": self.group_field,
            "referent_required": self.referent_required,
            "wording_tags": list(self.wording_tags),
        }


@dataclass(frozen=True)
class InventoryBatchIntent:
    raw_query: str
    normalized_query: str
    resource_types: tuple[str, ...]
    want_count: bool = False
    want_group: bool = False
    want_list: bool = False
    group_field: Optional[str] = None
    wording_tags: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, object]:
        return {
            "raw_query": self.raw_query,
            "normalized_query": self.normalized_query,
            "resource_types": list(self.resource_types),
            "want_count": self.want_count,
            "want_group": self.want_group,
            "want_list": self.want_list,
            "group_field": self.group_field,
            "wording_tags": list(self.wording_tags),
        }


class IntentNormalizer:
    """Normalize wording variants into typed inventory intents."""

    def normalize(self, query: str) -> Optional[InventoryIntent]:
        raw_query = str(query or "")
        normalized_query = " ".join(raw_query.split())
        if not normalized_query:
            return None

        lowered = normalized_query.lower()
        resource_type = self._detect_resource_type(normalized_query)
        referent_required = resource_type is None and self._looks_like_followup(lowered)

        operation = self._detect_operation(lowered)
        if operation is None:
            return None

        group_field = None
        wording_tags: list[str] = []
        if operation == "group":
            group_field = self._detect_group_field(lowered)
            wording_tags.append(f"group:{group_field}")
        if self._looks_like_count_query(lowered):
            wording_tags.append("count-language")
        if referent_required:
            wording_tags.append("followup")
        if resource_type:
            wording_tags.append(f"resource:{resource_type}")
        return InventoryIntent(
            raw_query=raw_query,
            normalized_query=normalized_query,
            operation=operation,
            resource_type=resource_type,
            group_field=group_field,
            referent_required=referent_required,
            wording_tags=tuple(wording_tags),
        )

    def normalize_inventory_intent(self, query: str) -> Optional[InventoryIntent]:
        return self.normalize(query)

    def normalize_inventory_batch(self, query: str) -> Optional[InventoryBatchIntent]:
        raw_query = str(query or "")
        normalized_query = " ".join(raw_query.split())
        if not normalized_query:
            return None

        lowered = normalized_query.lower()
        resource_types = self._detect_resource_types(normalized_query)
        if len(resource_types) < 2:
            return None

        want_group = self._looks_like_group_query(lowered)
        want_count = self._looks_like_count_query(lowered)
        want_list = self._looks_like_list_query(lowered) and not (want_count or want_group)
        if not (want_count or want_group or want_list):
            return None

        wording_tags = [f"resource:{token}" for token in resource_types]
        if want_count:
            wording_tags.append("count-language")
        if want_group:
            wording_tags.append(f"group:{self._detect_group_field(lowered)}")
        if want_list:
            wording_tags.append("list-language")

        return InventoryBatchIntent(
            raw_query=raw_query,
            normalized_query=normalized_query,
            resource_types=resource_types,
            want_count=want_count,
            want_group=want_group,
            want_list=want_list,
            group_field=self._detect_group_field(lowered) if want_group else None,
            wording_tags=tuple(wording_tags),
        )

    def _detect_resource_type(self, query: str) -> Optional[str]:
        resource_types = self._detect_resource_types(query)
        if not resource_types:
            return None
        return resource_types[0]

    def _detect_resource_types(self, query: str) -> tuple[str, ...]:
        matches: list[tuple[int, str]] = []
        seen: set[str] = set()
        for resource_type, patterns in _RESOURCE_PATTERNS:
            best_index: Optional[int] = None
            for pattern in patterns:
                match = pattern.search(query)
                if match is None:
                    continue
                if best_index is None or match.start() < best_index:
                    best_index = match.start()
            if best_index is None or resource_type in seen:
                continue
            seen.add(resource_type)
            matches.append((best_index, resource_type))
        matches.sort(key=lambda item: item[0])
        return tuple(resource_type for _, resource_type in matches)

    def _detect_operation(self, lowered: str) -> Optional[str]:
        if self._looks_like_group_query(lowered):
            return "group"
        if self._looks_like_count_query(lowered):
            return "count"
        if self._looks_like_list_query(lowered):
            return "list"
        return None

    def _looks_like_group_query(self, lowered: str) -> bool:
        return any(
            token in lowered
            for token in (
                "categorise",
                "categorize",
                "categories",
                "per category",
                "per each",
                "how many per",
                "group ",
                "grouped ",
                "breakdown",
                "which categories",
                "what categories",
                "interaction type",
                "tool type",
                "types are there",
                "type are there",
            )
        )

    def _looks_like_count_query(self, lowered: str) -> bool:
        return (
            "how many" in lowered
            or "count " in lowered
            or lowered.startswith("count")
            or "number of" in lowered
        )

    def _looks_like_list_query(self, lowered: str) -> bool:
        return (
            lowered.startswith("list ")
            or lowered.startswith("show ")
            or lowered.startswith("what ")
            or lowered.startswith("which ")
            or "list all" in lowered
        )

    def _detect_group_field(self, lowered: str) -> str:
        if "interaction" in lowered:
            return "interaction_type"
        if re.search(r"\btool\s+types?\b", lowered):
            return "tool_type"
        if "tool_type" in lowered:
            return "tool_type"
        return "category"

    def _looks_like_followup(self, lowered: str) -> bool:
        return bool(
            re.search(r"\b(them|those|these|it)\b", lowered)
            or "per each" in lowered
            or "how many per" in lowered
            or lowered.startswith("categorise")
            or lowered.startswith("categorize")
            or lowered.startswith("group ")
        )


__all__ = ["InventoryBatchIntent", "InventoryIntent", "IntentNormalizer"]
