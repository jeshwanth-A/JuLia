"""Shared inventory contracts and compatibility helpers for Phase 3.

This module centralizes the resource mapping used by:

- safe ``list_*_v2`` inventory enumeration tools
- ``summarize_*`` aggregate tools
- legacy ``list_*`` compatibility wrappers with explicit partial markers
- kernel inventory/discourse services that need to interpret inventory results
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional

from system.contracts.inventory_aggregate_v1 import InventoryAggregate
from system.contracts.inventory_page_v1 import InventoryPage
from system.contracts.observation_record_v1 import Completeness


LEGACY_DEPRECATION_TEMPLATE = (
    "{tool_name} may return a truncated subset; "
    "use {v2_tool_name} or {summary_tool_name} for explicit completeness semantics"
)


@dataclass(frozen=True)
class InventoryResourceSpec:
    resource_type: str
    legacy_tool_name: str
    v2_tool_name: str
    summary_tool_name: str
    item_key: str
    label: str
    singular_label: str
    default_group_field: str


RESOURCE_SPECS: Dict[str, InventoryResourceSpec] = {
    "tools": InventoryResourceSpec(
        resource_type="tools",
        legacy_tool_name="list_tools",
        v2_tool_name="list_tools_v2",
        summary_tool_name="summarize_tools",
        item_key="tools",
        label="tools",
        singular_label="tool",
        default_group_field="category",
    ),
    "agents": InventoryResourceSpec(
        resource_type="agents",
        legacy_tool_name="list_agents",
        v2_tool_name="list_agents_v2",
        summary_tool_name="summarize_agents",
        item_key="agents",
        label="agents",
        singular_label="agent",
        default_group_field="adapter",
    ),
    "projects": InventoryResourceSpec(
        resource_type="projects",
        legacy_tool_name="list_projects",
        v2_tool_name="list_projects_v2",
        summary_tool_name="summarize_projects",
        item_key="projects",
        label="projects",
        singular_label="project",
        default_group_field="workspace_type",
    ),
    "files": InventoryResourceSpec(
        resource_type="files",
        legacy_tool_name="list_files",
        v2_tool_name="list_files_v2",
        summary_tool_name="summarize_files",
        item_key="files",
        label="files",
        singular_label="file",
        default_group_field="role",
    ),
    "items": InventoryResourceSpec(
        resource_type="items",
        legacy_tool_name="list_items",
        v2_tool_name="list_items_v2",
        summary_tool_name="summarize_items",
        item_key="items",
        label="items",
        singular_label="item",
        default_group_field="kind",
    ),
    "visions": InventoryResourceSpec(
        resource_type="visions",
        legacy_tool_name="list_visions",
        v2_tool_name="list_visions_v2",
        summary_tool_name="summarize_visions",
        item_key="visions",
        label="visions",
        singular_label="vision",
        default_group_field="kind",
    ),
}


TOOL_NAME_TO_RESOURCE_TYPE: Dict[str, str] = {}
for _resource_type, _spec in RESOURCE_SPECS.items():
    TOOL_NAME_TO_RESOURCE_TYPE[_spec.legacy_tool_name] = _resource_type
    TOOL_NAME_TO_RESOURCE_TYPE[_spec.v2_tool_name] = _resource_type
    TOOL_NAME_TO_RESOURCE_TYPE[_spec.summary_tool_name] = _resource_type


@dataclass(frozen=True)
class InventorySnapshot:
    resource_type: str
    items: List[Dict[str, Any]]
    total_count: int
    completeness: Completeness
    cursor: Optional[str] = None
    observation_id: Optional[str] = None
    source_tool_name: Optional[str] = None


def get_inventory_spec(resource_type: str) -> InventoryResourceSpec:
    token = str(resource_type or "").strip().lower()
    if token not in RESOURCE_SPECS:
        raise KeyError(f"Unknown inventory resource type: {resource_type}")
    return RESOURCE_SPECS[token]


def resource_type_from_tool_name(tool_name: str) -> Optional[str]:
    token = str(tool_name or "").strip()
    return TOOL_NAME_TO_RESOURCE_TYPE.get(token)


def humanize_group_field(group_field: str) -> str:
    token = str(group_field or "").strip()
    if not token:
        return "group"
    return token.replace("_", " ")


def _next_cursor_for_page(page: InventoryPage) -> Optional[str]:
    if not page.has_more:
        return None
    start_index = max(0, (int(page.page_number) - 1) * int(page.page_size))
    return str(start_index + len(page.page_items))


def page_to_v2_payload(
    page: InventoryPage,
    *,
    cursor: Optional[str] = None,
    extras: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    payload = page.to_dict()
    if cursor:
        payload["cursor"] = str(cursor)
    next_cursor = _next_cursor_for_page(page)
    if next_cursor is not None:
        payload["next_cursor"] = next_cursor
    if extras:
        payload.update(dict(extras))
    return payload


def legacy_payload_from_page(
    spec: InventoryResourceSpec,
    page: InventoryPage,
    *,
    cursor: Optional[str] = None,
    extras: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "count": int(page.total_count),
        spec.item_key: list(page.page_items),
        "returned_count": len(page.page_items),
        "has_more": bool(page.has_more),
        "completeness": page.completeness.value,
        "_deprecated": LEGACY_DEPRECATION_TEMPLATE.format(
            tool_name=spec.legacy_tool_name,
            v2_tool_name=spec.v2_tool_name,
            summary_tool_name=spec.summary_tool_name,
        ),
        "_inventory_page": page.to_dict(),
    }
    if cursor:
        payload["cursor"] = str(cursor)
    next_cursor = _next_cursor_for_page(page)
    if next_cursor is not None:
        payload["next_cursor"] = next_cursor
    if extras:
        payload.update(dict(extras))
    return payload


def count_aggregate(
    resource_type: str,
    *,
    total_count: int,
    observation_id: Optional[str] = None,
) -> InventoryAggregate:
    return InventoryAggregate(
        resource_type=resource_type,
        group_field="total",
        groups={"total": int(total_count)},
        total_count=int(total_count),
        observation_id=observation_id,
    )


def aggregate_from_items(
    resource_type: str,
    items: List[Dict[str, Any]],
    *,
    group_field: str,
    observation_id: Optional[str] = None,
) -> InventoryAggregate:
    buckets: Dict[str, int] = {}
    for item in items:
        if not isinstance(item, Mapping):
            key = "unknown"
        else:
            token = str(item.get(group_field, "") or "").strip()
            key = token or "unknown"
        buckets[key] = buckets.get(key, 0) + 1
    return InventoryAggregate(
        resource_type=resource_type,
        group_field=str(group_field or "").strip() or "unknown",
        groups=buckets,
        total_count=len(items),
        observation_id=observation_id,
    )


def snapshot_from_result(
    result: Mapping[str, Any],
    *,
    tool_name: str = "",
) -> Optional[InventorySnapshot]:
    if not isinstance(result, Mapping):
        return None

    schema = str(result.get("schema", "") or "").strip()
    resource_type = str(result.get("resource_type", "") or "").strip()
    if not resource_type:
        resource_type = str(resource_type_from_tool_name(tool_name) or "").strip()
    if not resource_type:
        return None

    spec = get_inventory_spec(resource_type)

    if schema == "inventory_page_v1":
        items = [
            dict(item)
            for item in list(result.get("page_items") or [])
            if isinstance(item, Mapping)
        ]
        total_count = int(result.get("total_count", len(items)) or len(items))
        completeness_token = str(
            result.get("completeness", Completeness.COMPLETE.value) or ""
        ).strip()
        try:
            completeness = Completeness(
                completeness_token or Completeness.COMPLETE.value
            )
        except ValueError:
            completeness = Completeness.COMPLETE
        return InventorySnapshot(
            resource_type=resource_type,
            items=items,
            total_count=total_count,
            completeness=completeness,
            cursor=str(result.get("next_cursor") or result.get("cursor") or "").strip()
            or None,
            observation_id=str(result.get("observation_id", "")).strip() or None,
            source_tool_name=str(tool_name or "").strip() or None,
        )

    items = [
        dict(item)
        for item in list(result.get(spec.item_key) or [])
        if isinstance(item, Mapping)
    ]
    raw_total = result.get("total_count", result.get("count", len(items)))
    try:
        total_count = int(raw_total if raw_total is not None else len(items))
    except Exception:
        total_count = len(items)
    completeness_token = str(result.get("completeness", "") or "").strip().lower()
    cursor = (
        str(result.get("next_cursor") or result.get("cursor") or "").strip() or None
    )
    has_more = bool(result.get("has_more", False))
    if completeness_token:
        try:
            completeness = Completeness(completeness_token)
        except ValueError:
            completeness = Completeness.COMPLETE
    elif cursor or has_more:
        completeness = Completeness.PAGINATED
    elif total_count > len(items):
        completeness = Completeness.PARTIAL
    else:
        completeness = Completeness.COMPLETE
    observation_id = None
    nested_page = result.get("_inventory_page")
    if isinstance(nested_page, Mapping):
        observation_id = str(nested_page.get("observation_id", "")).strip() or None
    return InventorySnapshot(
        resource_type=resource_type,
        items=items,
        total_count=total_count,
        completeness=completeness,
        cursor=cursor,
        observation_id=observation_id,
        source_tool_name=str(tool_name or "").strip() or None,
    )


__all__ = [
    "InventoryResourceSpec",
    "InventorySnapshot",
    "LEGACY_DEPRECATION_TEMPLATE",
    "RESOURCE_SPECS",
    "TOOL_NAME_TO_RESOURCE_TYPE",
    "aggregate_from_items",
    "count_aggregate",
    "get_inventory_spec",
    "humanize_group_field",
    "legacy_payload_from_page",
    "page_to_v2_payload",
    "resource_type_from_tool_name",
    "snapshot_from_result",
]
