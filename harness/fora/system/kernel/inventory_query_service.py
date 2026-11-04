"""Kernel-owned inventory routing, exact enumeration, and follow-up reuse."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any, Dict, Mapping, Optional

from system.contracts.observation_record_v1 import Completeness
from system.kernel.discourse_resolver import DiscourseResolver
from system.kernel.intent_normalizer import (
    IntentNormalizer,
    InventoryBatchIntent,
    InventoryIntent,
)
from tools.runtime.inventory_tools_v2 import (
    InventorySnapshot,
    aggregate_from_items,
    get_inventory_spec,
    humanize_group_field,
    legacy_payload_from_page,
    page_to_v2_payload,
    snapshot_from_result,
)


logger = logging.getLogger(__name__)

_UNSET: Any = object()


@dataclass(frozen=True)
class InventoryQueryResult:
    intent: InventoryIntent
    resource_type: str
    tool_name: str
    tool_arguments: Dict[str, Any]
    result_payload: Dict[str, Any]
    response_text: str
    source: str = "fresh"
    source_observation_id: Optional[str] = None
    cache_key: Optional[str] = None


@dataclass(frozen=True)
class InventoryBatchQueryResult:
    intent: InventoryBatchIntent
    results: list[InventoryQueryResult]
    response_text: str


class InventoryQueryService:
    """Answer inventory queries through exact kernel-owned semantics."""

    def __init__(
        self,
        *,
        tool_manager: Any,
        turn_kernel: Any | None = None,
        intent_normalizer: IntentNormalizer | None = None,
        discourse_resolver: DiscourseResolver | None = None,
    ) -> None:
        self.tool_manager = tool_manager
        self.turn_kernel = turn_kernel
        self.intent_normalizer = intent_normalizer or IntentNormalizer()
        self.discourse_resolver = discourse_resolver or (
            DiscourseResolver(turn_kernel) if turn_kernel is not None else None
        )

    def bind_runtime(
        self,
        *,
        tool_manager: Any | None = None,
        turn_kernel: Any = _UNSET,
    ) -> None:
        if tool_manager is not None:
            self.tool_manager = tool_manager
        if turn_kernel is not _UNSET:
            self.turn_kernel = turn_kernel
            self.discourse_resolver = (
                DiscourseResolver(turn_kernel) if turn_kernel is not None else None
            )

    def handle_query(
        self,
        query: str,
        *,
        session_id: str = "",
        turn_id: str = "",
        user_id: str = "",
        project_id: str = "",
    ) -> Optional[InventoryQueryResult]:
        del turn_id
        intent = self.intent_normalizer.normalize_inventory_intent(query)
        if intent is None:
            return None

        resolved = self._resolve_referent(intent, session_id=session_id)
        resource_type = intent.resource_type or getattr(resolved, "resource_type", None)
        if not resource_type:
            return None

        if intent.operation == "group":
            return self._build_group_result(
                intent=intent,
                resource_type=resource_type,
                resolved=resolved,
                session_id=session_id,
                user_id=user_id,
                project_id=project_id,
            )
        if intent.operation == "count":
            return self._build_count_result(
                intent=intent,
                resource_type=resource_type,
                resolved=resolved,
                session_id=session_id,
                user_id=user_id,
                project_id=project_id,
            )
        if intent.operation == "list":
            return self._build_list_result(
                intent=intent,
                resource_type=resource_type,
                resolved=resolved,
                session_id=session_id,
                user_id=user_id,
                project_id=project_id,
            )
        return None

    def handle_batch_query(
        self,
        query: str,
        *,
        session_id: str = "",
        turn_id: str = "",
        user_id: str = "",
        project_id: str = "",
    ) -> Optional[InventoryBatchQueryResult]:
        del turn_id
        intent = self.intent_normalizer.normalize_inventory_batch(query)
        if intent is None:
            return None

        results: list[InventoryQueryResult] = []
        for resource_type in intent.resource_types:
            operation = "group" if intent.want_group else ("count" if intent.want_count else "list")
            single_intent = InventoryIntent(
                raw_query=intent.raw_query,
                normalized_query=intent.normalized_query,
                operation=operation,
                resource_type=resource_type,
                group_field=intent.group_field,
                referent_required=False,
                wording_tags=tuple(intent.wording_tags),
            )
            if operation == "group":
                result = self._build_group_result(
                    intent=single_intent,
                    resource_type=resource_type,
                    resolved=None,
                    session_id=session_id,
                    user_id=user_id,
                    project_id=project_id,
                )
            elif operation == "count":
                result = self._build_count_result(
                    intent=single_intent,
                    resource_type=resource_type,
                    resolved=None,
                    session_id=session_id,
                    user_id=user_id,
                    project_id=project_id,
                )
            else:
                result = self._build_list_result(
                    intent=single_intent,
                    resource_type=resource_type,
                    resolved=None,
                    session_id=session_id,
                    user_id=user_id,
                    project_id=project_id,
                )
            if result is not None:
                results.append(result)

        if not results:
            return None
        return InventoryBatchQueryResult(
            intent=intent,
            results=results,
            response_text=self._format_batch_response(query, results),
        )

    def try_handle(
        self,
        query: str,
        *,
        session_id: str = "",
        turn_id: str = "",
        user_id: str = "",
        project_id: str = "",
    ) -> Optional[InventoryQueryResult]:
        return self.handle_query(
            query,
            session_id=session_id,
            turn_id=turn_id,
            user_id=user_id,
            project_id=project_id,
        )

    def _resolve_referent(self, intent: InventoryIntent, *, session_id: str) -> Any:
        if self.discourse_resolver is None or not str(session_id or "").strip():
            return None
        return self.discourse_resolver.best_full_snapshot(
            intent,
            session_id=str(session_id or "").strip(),
        )

    def _build_group_result(
        self,
        *,
        intent: InventoryIntent,
        resource_type: str,
        resolved: Any,
        session_id: str,
        user_id: str,
        project_id: str,
    ) -> Optional[InventoryQueryResult]:
        resource_token = str(resource_type or "").strip()
        if not resource_token:
            return None
        spec = get_inventory_spec(resource_token)
        group_field = self._group_field_for_resource(resource_token, intent.group_field)

        if (
            resolved is not None
            and getattr(resolved, "snapshot", None) is not None
            and resolved.snapshot.completeness == Completeness.COMPLETE
            and resolved.snapshot.resource_type == resource_token
        ):
            aggregate = aggregate_from_items(
                resource_token,
                resolved.snapshot.items,
                group_field=group_field,
                observation_id=resolved.observation_id,
            )
            return InventoryQueryResult(
                intent=intent,
                resource_type=resource_token,
                tool_name=spec.summary_tool_name,
                tool_arguments={
                    "group_by": group_field,
                    "source_observation_id": resolved.observation_id,
                },
                result_payload=aggregate.to_dict(),
                response_text=self._format_group_response(aggregate.to_dict()),
                source="observation",
                source_observation_id=resolved.observation_id,
            )

        snapshot, source, source_observation_id = self._resolve_snapshot(
            resource_type=resource_token,
            session_id=session_id,
            resolved=resolved,
            user_id=user_id,
            project_id=project_id,
            legacy_args=self._legacy_fallback_args(
                resource_token,
                user_id=user_id,
                project_id=project_id,
            ),
        )
        if snapshot.completeness != Completeness.COMPLETE:
            return InventoryQueryResult(
                intent=intent,
                resource_type=resource_token,
                tool_name=spec.legacy_tool_name,
                tool_arguments=self._legacy_fallback_args(
                    resource_token,
                    user_id=user_id,
                    project_id=project_id,
                ),
                result_payload=legacy_payload_from_page(spec, self._snapshot_to_page(snapshot)),
                response_text=self._format_partial_group_response(resource_token, group_field, snapshot),
                source=source,
                source_observation_id=source_observation_id,
                cache_key=spec.legacy_tool_name,
            )

        aggregate = aggregate_from_items(
            resource_token,
            snapshot.items,
            group_field=group_field,
            observation_id=source_observation_id,
        )
        return InventoryQueryResult(
            intent=intent,
            resource_type=resource_token,
            tool_name=spec.summary_tool_name,
            tool_arguments=self._summary_args(
                resource_token,
                group_field=group_field,
                user_id=user_id,
            ),
            result_payload=aggregate.to_dict(),
            response_text=self._format_group_response(aggregate.to_dict()),
            source=source,
            source_observation_id=source_observation_id,
        )

    def _build_count_result(
        self,
        *,
        intent: InventoryIntent,
        resource_type: str,
        resolved: Any,
        session_id: str,
        user_id: str,
        project_id: str,
    ) -> InventoryQueryResult:
        spec = get_inventory_spec(resource_type)
        snapshot, source, source_observation_id = self._resolve_snapshot(
            resource_type=resource_type,
            session_id=session_id,
            resolved=resolved,
            user_id=user_id,
            project_id=project_id,
            legacy_args=self._legacy_count_args(
                resource_type,
                user_id=user_id,
                project_id=project_id,
            ),
        )
        page = self._snapshot_to_page(snapshot)
        payload = page_to_v2_payload(page)
        return InventoryQueryResult(
            intent=intent,
            resource_type=resource_type,
            tool_name=spec.v2_tool_name,
            tool_arguments=self._v2_args_from_snapshot(
                snapshot,
                user_id=user_id,
                project_id=project_id,
            ),
            result_payload=payload,
            response_text=self._format_count_response(
                resource_type=resource_type,
                total_count=snapshot.total_count,
            ),
            source=source,
            source_observation_id=source_observation_id,
        )

    def _build_list_result(
        self,
        *,
        intent: InventoryIntent,
        resource_type: str,
        resolved: Any,
        session_id: str,
        user_id: str,
        project_id: str,
    ) -> InventoryQueryResult:
        spec = get_inventory_spec(resource_type)
        snapshot, source, source_observation_id = self._resolve_snapshot(
            resource_type=resource_type,
            session_id=session_id,
            resolved=resolved,
            user_id=user_id,
            project_id=project_id,
            legacy_args=self._legacy_fallback_args(
                resource_type,
                user_id=user_id,
                project_id=project_id,
            ),
        )
        page = self._snapshot_to_page(snapshot)
        payload = page_to_v2_payload(page)
        return InventoryQueryResult(
            intent=intent,
            resource_type=resource_type,
            tool_name=spec.v2_tool_name,
            tool_arguments=self._v2_args_from_snapshot(
                snapshot,
                user_id=user_id,
                project_id=project_id,
            ),
            result_payload=payload,
            response_text=self._format_list_response(resource_type, snapshot),
            source=source,
            source_observation_id=source_observation_id,
        )

    def _resolve_snapshot(
        self,
        *,
        resource_type: str,
        session_id: str,
        resolved: Any,
        legacy_args: Optional[Dict[str, Any]] = None,
        user_id: str = "",
        project_id: str = "",
    ) -> tuple[InventorySnapshot, str, Optional[str]]:
        if (
            resolved is not None
            and getattr(resolved, "snapshot", None) is not None
            and resolved.snapshot.resource_type == resource_type
            and resolved.snapshot.completeness == Completeness.COMPLETE
        ):
            return resolved.snapshot, "observation", resolved.observation_id

        fresh = self._load_current_snapshot(
            resource_type,
            legacy_args=legacy_args,
            user_id=user_id,
            project_id=project_id,
        )
        if fresh is not None:
            return fresh, "fresh", None

        if resolved is not None and getattr(resolved, "snapshot", None) is not None:
            return resolved.snapshot, "observation", resolved.observation_id

        return (
            InventorySnapshot(
                resource_type=resource_type,
                items=[],
                total_count=0,
                completeness=Completeness.PARTIAL,
            ),
            "fresh",
            None,
        )

    def _load_current_snapshot(
        self,
        resource_type: str,
        *,
        legacy_args: Optional[Dict[str, Any]] = None,
        user_id: str = "",
        project_id: str = "",
    ) -> Optional[InventorySnapshot]:
        exact = self._load_exact_snapshot(
            resource_type,
            user_id=user_id,
            project_id=project_id,
        )
        if exact is not None and exact.total_count > 0:
            return exact

        fallback = self._load_legacy_snapshot(resource_type, args=legacy_args)
        if fallback is not None and (exact is None or exact.total_count == 0):
            return fallback
        return exact

    def _load_exact_snapshot(
        self,
        resource_type: str,
        *,
        user_id: str = "",
        project_id: str = "",
    ) -> Optional[InventorySnapshot]:
        getter = getattr(self.tool_manager, "get_inventory_records", None)
        if not callable(getter):
            return None
        try:
            items, _extras = getter(
                resource_type,
                **self._exact_source_args(
                    resource_type,
                    user_id=user_id,
                    project_id=project_id,
                ),
            )
        except Exception as exc:
            logger.warning("exact inventory load failed resource=%s: %s", resource_type, exc)
            return None
        rows = [dict(item) for item in list(items or []) if isinstance(item, Mapping)]
        return InventorySnapshot(
            resource_type=resource_type,
            items=rows,
            total_count=len(rows),
            completeness=Completeness.COMPLETE,
            source_tool_name=get_inventory_spec(resource_type).v2_tool_name,
        )

    def _load_legacy_snapshot(
        self,
        resource_type: str,
        *,
        args: Optional[Dict[str, Any]] = None,
    ) -> Optional[InventorySnapshot]:
        spec = get_inventory_spec(resource_type)
        executor = getattr(self.tool_manager, "execute", None)
        if not callable(executor):
            return None
        if not isinstance(args, dict) and resource_type == "projects":
            return None
        try:
            payload = executor(
                spec.legacy_tool_name,
                dict(args) if isinstance(args, dict) else self._legacy_fallback_args(resource_type),
            )
        except Exception as exc:
            logger.warning("legacy inventory load failed resource=%s: %s", resource_type, exc)
            return None
        if not isinstance(payload, Mapping):
            return None
        return snapshot_from_result(payload, tool_name=spec.legacy_tool_name)

    def _v2_args_from_snapshot(
        self,
        snapshot: InventorySnapshot,
        *,
        user_id: str = "",
        project_id: str = "",
    ) -> Dict[str, Any]:
        args: Dict[str, Any] = {
            "page_size": max(1, len(snapshot.items) or snapshot.total_count or 50),
        }
        if snapshot.cursor:
            args["cursor"] = snapshot.cursor
        if snapshot.resource_type == "tools":
            args["include_disabled"] = True
        if snapshot.resource_type == "projects" and user_id:
            args["user_id"] = user_id
        if snapshot.resource_type == "projects" and project_id:
            args.setdefault("project_id", project_id)
        return args

    def _snapshot_to_page(self, snapshot: InventorySnapshot):
        from system.contracts.inventory_page_v1 import InventoryPage

        has_more = snapshot.completeness == Completeness.PAGINATED
        page_size = max(len(snapshot.items), 1) if snapshot.total_count else 50
        return InventoryPage(
            resource_type=snapshot.resource_type,
            page_items=list(snapshot.items),
            total_count=int(snapshot.total_count),
            page_number=1,
            page_size=page_size,
            has_more=has_more,
            completeness=snapshot.completeness,
            observation_id=snapshot.observation_id,
        )

    def _exact_source_args(
        self,
        resource_type: str,
        *,
        user_id: str = "",
        project_id: str = "",
    ) -> Dict[str, Any]:
        if resource_type == "tools":
            return {"include_disabled": True}
        if resource_type == "projects":
            return {"user_id": user_id, "include_archived": False, "project_id": project_id}
        return {}

    def _legacy_fallback_args(
        self,
        resource_type: str,
        *,
        user_id: str = "",
        project_id: str = "",
    ) -> Dict[str, Any]:
        if resource_type == "tools":
            return {"include_disabled": True, "limit": 100}
        if resource_type in {"files", "items", "visions"}:
            return {"limit": 100}
        if resource_type == "projects":
            return {
                "user_id": user_id,
                "include_archived": False,
                "limit": 100,
                "project_id": project_id,
            }
        return {}

    def _legacy_count_args(
        self,
        resource_type: str,
        *,
        user_id: str = "",
        project_id: str = "",
    ) -> Dict[str, Any]:
        if resource_type == "tools":
            return {}
        return self._legacy_fallback_args(
            resource_type,
            user_id=user_id,
            project_id=project_id,
        )

    def _summary_args(
        self,
        resource_type: str,
        *,
        group_field: str,
        user_id: str = "",
    ) -> Dict[str, Any]:
        args: Dict[str, Any] = {"group_by": group_field}
        if resource_type == "tools":
            args["include_disabled"] = True
        if resource_type == "projects" and user_id:
            args["user_id"] = user_id
        return args

    def _group_field_for_resource(
        self,
        resource_type: str,
        requested_group_field: Optional[str],
    ) -> str:
        spec = get_inventory_spec(resource_type)
        requested = str(requested_group_field or "").strip()
        if not requested:
            return str(spec.default_group_field or "category")
        if resource_type != "tools" and requested in {"category", "tool_type", "interaction_type"}:
            return str(spec.default_group_field or "category")
        return requested

    def _format_count_response(self, *, resource_type: str, total_count: int) -> str:
        spec = get_inventory_spec(resource_type)
        if total_count == 1:
            return f"There is 1 {spec.singular_label}."
        return f"There are {total_count} {spec.label}."

    def _format_list_response(self, resource_type: str, snapshot: InventorySnapshot) -> str:
        spec = get_inventory_spec(resource_type)
        names = self._item_names(snapshot.items)
        if snapshot.total_count <= 0:
            return f"I did not find any {spec.label}."
        if snapshot.completeness != Completeness.COMPLETE and snapshot.total_count > len(snapshot.items):
            preview = ", ".join(names[:8]) if names else ""
            if preview:
                return (
                    f"I found {snapshot.total_count} {spec.label}, "
                    f"but this snapshot only includes {len(snapshot.items)}: {preview}."
                )
            return (
                f"I found {snapshot.total_count} {spec.label}, "
                f"but this snapshot only includes {len(snapshot.items)} entries."
            )
        if names:
            preview = ", ".join(names[:8])
            if len(names) > 8:
                preview += ", ..."
            return f"I found {snapshot.total_count} {spec.label}: {preview}."
        if snapshot.total_count == 1:
            return f"I found 1 {spec.singular_label}."
        return f"I found {snapshot.total_count} {spec.label}."

    def _format_group_response(self, payload: Mapping[str, Any]) -> str:
        total_count = int(payload.get("total_count", 0) or 0)
        resource_type = str(payload.get("resource_type", "") or "").strip()
        group_field = str(payload.get("group_field", "") or "").strip()
        spec = get_inventory_spec(resource_type)
        groups = payload.get("groups")
        rows = dict(groups) if isinstance(groups, Mapping) else {}
        if total_count <= 0:
            return f"There are 0 {spec.label}."
        ordered = ", ".join(
            f"{name} ({amount})"
            for name, amount in sorted(rows.items(), key=lambda item: (-int(item[1]), str(item[0])))
        )
        if not ordered:
            if total_count == 1:
                return f"There is 1 {spec.singular_label}."
            return f"There are {total_count} {spec.label}."
        if total_count == 1:
            return f"There is 1 {spec.singular_label}. By {humanize_group_field(group_field)}: {ordered}."
        return f"There are {total_count} {spec.label}. By {humanize_group_field(group_field)}: {ordered}."

    def _format_partial_group_response(
        self,
        resource_type: str,
        group_field: str,
        snapshot: InventorySnapshot,
    ) -> str:
        spec = get_inventory_spec(resource_type)
        return (
            f"I found {snapshot.total_count} {spec.label}, but the current snapshot only "
            f"includes {len(snapshot.items)} entries, so I cannot give an exact "
            f"{humanize_group_field(group_field)} breakdown from that partial set."
        )

    def _format_batch_response(
        self,
        query: str,
        results: list[InventoryQueryResult],
    ) -> str:
        lowered = str(query or "").lower()
        intro = (
            "Here is a cute little inventory snapshot:"
            if "cute" in lowered
            else "Current workspace inventory:"
        )
        lines = [intro]
        for result in results:
            spec = get_inventory_spec(result.resource_type)
            payload = result.result_payload if isinstance(result.result_payload, Mapping) else {}
            total_count = int(
                payload.get("total_count", payload.get("count", payload.get("returned_count", 0))) or 0
            )
            line = f"- {spec.label.title()}: {total_count}"
            groups = payload.get("groups")
            rows = dict(groups) if isinstance(groups, Mapping) else {}
            if rows:
                group_field = str(payload.get("group_field", spec.default_group_field) or spec.default_group_field)
                ordered = ", ".join(
                    f"{name} ({amount})"
                    for name, amount in sorted(rows.items(), key=lambda item: (-int(item[1]), str(item[0])))
                )
                if ordered:
                    line += f" | by {humanize_group_field(group_field)}: {ordered}"
            lines.append(line)
        return "\n".join(lines)

    def _item_names(self, items: list[Mapping[str, Any]]) -> list[str]:
        names: list[str] = []
        for item in items:
            token = next(
                (
                    item.get(key)
                    for key in (
                        "name",
                        "id",
                        "title",
                        "vision_id",
                        "file_id",
                        "view_id",
                        "agent_id",
                        "item_id",
                    )
                    if item.get(key) not in (None, "")
                ),
                None,
            )
            if token is not None:
                names.append(str(token))
        return names


__all__ = ["InventoryBatchQueryResult", "InventoryQueryResult", "InventoryQueryService"]
