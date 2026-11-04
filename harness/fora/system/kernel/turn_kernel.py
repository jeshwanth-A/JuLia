"""Phase 2 turn lifecycle kernel and durable continuity helpers."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Sequence
from uuid import uuid4

from system.contracts.observation_record_v1 import Completeness, ObservationRecord
from system.contracts.turn_state_v1 import TurnState, TurnStatus
from system.storage.observation_store import ObservationStore
from system.storage.turn_state_store import TurnStateStore


def _normalize_session_id(session_id: Any) -> str:
    token = str(session_id or "").strip()
    return token or "session.anonymous"


def _dedupe_strings(values: Sequence[Any]) -> List[str]:
    seen: set[str] = set()
    rows: List[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# Observation records are an audit trail on disk, not the tool result itself.
# Unbounded copies stored a 60 MB `run_script` stdout per file and deep-copied
# it twice in memory on every call. Same text cap as the letter wire.
RECORD_TEXT_CAP = 64_000
RECORD_LIST_CAP = 2_000
_RECORD_DEPTH_CAP = 32


def bounded_record_copy(value: Any, *, _depth: int = 0) -> Any:
    """JSON-ish copy with long strings and lists cut, for persisted records."""
    if isinstance(value, str):
        if len(value) <= RECORD_TEXT_CAP:
            return value
        dropped = len(value) - RECORD_TEXT_CAP
        return value[:RECORD_TEXT_CAP] + f"\n… [{dropped} chars truncated in record]"
    if isinstance(value, (bytes, bytearray, memoryview)):
        return f"<{len(value)} bytes not stored>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if _depth >= _RECORD_DEPTH_CAP:
        return bounded_record_copy(str(value), _depth=_depth)
    if isinstance(value, Mapping):
        return {
            key: bounded_record_copy(item, _depth=_depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        items = [
            bounded_record_copy(item, _depth=_depth + 1)
            for item in list(value)[:RECORD_LIST_CAP]
        ]
        if len(value) > RECORD_LIST_CAP:
            items.append(f"… [{len(value) - RECORD_LIST_CAP} items truncated in record]")
        return items
    return deepcopy(value)


def _deep_merge(base: Mapping[str, Any], patch: Mapping[str, Any]) -> Dict[str, Any]:
    merged: Dict[str, Any] = deepcopy(dict(base))
    for raw_key, raw_value in patch.items():
        key = str(raw_key)
        if isinstance(merged.get(key), dict) and isinstance(raw_value, Mapping):
            merged[key] = _deep_merge(
                merged.get(key, {}),
                raw_value,
            )
            continue
        merged[key] = deepcopy(raw_value)
    return merged


class TurnKernel:
    """Platform-owned lifecycle authority for chat turns."""

    def __init__(
        self,
        *,
        turn_state_store: TurnStateStore | None = None,
        observation_store: ObservationStore | None = None,
    ) -> None:
        self.turn_state_store = turn_state_store or TurnStateStore()
        self.observation_store = observation_store or ObservationStore()

    def start_turn(
        self,
        *,
        session_id: str,
        turn_id: str | None = None,
        intent_frame: Mapping[str, Any] | None = None,
        proposal_ref: str | None = None,
        execution_scope_ref: str | None = None,
        continuity: bool = True,
    ) -> TurnState:
        """Open a turn. ``continuity=False`` skips reading earlier turns (a
        standalone record such as one direct tool call)."""
        session_token = _normalize_session_id(session_id)
        resolved_turn_id = str(turn_id or "").strip() or f"turn.{uuid4().hex[:12]}"
        existing = self.turn_state_store.get(session_token, resolved_turn_id)
        if existing is not None:
            return existing

        continuity = self.build_turn_continuity(session_token) if continuity else {}
        seed_intent = dict(intent_frame or {})
        if continuity:
            seed_intent = _deep_merge(
                seed_intent,
                {"turn_continuity": continuity},
            )
        record = TurnState(
            turn_id=resolved_turn_id,
            session_id=session_token,
            intent_frame=seed_intent,
            proposal_ref=str(proposal_ref or "").strip() or None,
            execution_scope_ref=str(execution_scope_ref or "").strip() or None,
        )
        return self.turn_state_store.save(record)

    def update_turn(
        self,
        turn_id: str,
        session_id: str,
        *,
        intent_frame_patch: Mapping[str, Any] | None = None,
        append_observation_refs: Sequence[str] | None = None,
        proposal_ref: str | None = None,
        execution_scope_ref: str | None = None,
        status: TurnStatus | str | None = None,
    ) -> TurnState:
        current = self._require_turn(session_id, turn_id)
        next_status = current.status
        if status is not None:
            next_status = (
                status if isinstance(status, TurnStatus) else TurnStatus(str(status))
            )
        next_intent = dict(current.intent_frame)
        if intent_frame_patch:
            next_intent = _deep_merge(next_intent, intent_frame_patch)
        next_observation_refs = list(current.observation_refs)
        if append_observation_refs:
            next_observation_refs = _dedupe_strings(
                [*next_observation_refs, *append_observation_refs]
            )
        next_record = replace(
            current,
            status=next_status,
            intent_frame=next_intent,
            observation_refs=next_observation_refs,
            proposal_ref=(
                str(proposal_ref).strip() or None
                if proposal_ref is not None
                else current.proposal_ref
            ),
            execution_scope_ref=(
                str(execution_scope_ref).strip() or None
                if execution_scope_ref is not None
                else current.execution_scope_ref
            ),
        )
        return self.turn_state_store.save(next_record)

    def finish_turn(
        self,
        turn_id: str,
        session_id: str,
        *,
        status: TurnStatus | str = TurnStatus.COMPLETE,
        intent_frame_patch: Mapping[str, Any] | None = None,
    ) -> TurnState:
        current = self._require_turn(session_id, turn_id)
        next_status = status if isinstance(status, TurnStatus) else TurnStatus(str(status))
        next_intent = dict(current.intent_frame)
        if intent_frame_patch:
            next_intent = _deep_merge(next_intent, intent_frame_patch)
        next_record = replace(
            current,
            status=next_status,
            finished_at=_utc_now(),
            intent_frame=next_intent,
        )
        return self.turn_state_store.save(next_record)

    def record_observation(
        self,
        *,
        session_id: str,
        turn_id: str,
        tool_name: str,
        input_summary: Mapping[str, Any] | None = None,
        output_summary: Mapping[str, Any] | None = None,
        raw_output: Mapping[str, Any] | None = None,
        completeness: Completeness = Completeness.COMPLETE,
        cursor: str | None = None,
        observation_id: str | None = None,
    ) -> ObservationRecord:
        session_token = _normalize_session_id(session_id)
        record = ObservationRecord(
            observation_id=(
                str(observation_id or "").strip()
                or f"obs.{uuid4().hex[:12]}"
            ),
            turn_id=str(turn_id or "").strip(),
            tool_name=str(tool_name or "").strip(),
            input_summary=bounded_record_copy(dict(input_summary or {})),
            output_summary=bounded_record_copy(dict(output_summary or {})),
            raw_output=bounded_record_copy(dict(raw_output or {})),
            completeness=completeness,
            cursor=str(cursor or "").strip() or None,
        )
        self.observation_store.save(record, session_id=session_token)
        self.update_turn(
            turn_id,
            session_token,
            append_observation_refs=[record.observation_id],
        )
        return record

    def record_step_observations(
        self,
        *,
        session_id: str,
        turn_id: str,
        raw_steps: Any,
    ) -> List[ObservationRecord]:
        records: List[ObservationRecord] = []
        if not isinstance(raw_steps, list):
            return records
        for step_index, raw_step in enumerate(raw_steps, start=1):
            if not isinstance(raw_step, Mapping):
                continue
            tool_calls = [
                dict(item) for item in list(raw_step.get("tool_calls") or []) if isinstance(item, Mapping)
            ]
            observations = [
                dict(item)
                for item in list(raw_step.get("observations") or [])
                if isinstance(item, Mapping)
            ]
            for observation_index, observation in enumerate(observations, start=1):
                tool_call = tool_calls[observation_index - 1] if observation_index - 1 < len(tool_calls) else {}
                tool_name = str(
                    observation.get("tool_name") or tool_call.get("name") or "respond"
                ).strip() or "respond"
                result = observation.get("result")
                success = bool(observation.get("success"))
                completeness, cursor = self._derive_completeness(result)
                record = self.record_observation(
                    session_id=session_id,
                    turn_id=turn_id,
                    tool_name=tool_name,
                    input_summary=self._normalize_input_summary(tool_call.get("arguments")),
                    output_summary=self._build_output_summary(
                        tool_name=tool_name,
                        result=result,
                        success=success,
                        error=observation.get("error"),
                    ),
                    raw_output=self._normalize_raw_output(
                        result=result,
                        success=success,
                        error=observation.get("error"),
                        step_index=step_index,
                        observation_index=observation_index,
                    ),
                    completeness=completeness,
                    cursor=cursor,
                )
                records.append(record)
        return records

    def build_turn_continuity(
        self,
        session_id: str,
        *,
        max_turns: int = 3,
        max_observations: int = 10,
    ) -> Dict[str, Any]:
        session_token = _normalize_session_id(session_id)
        recent_turns = self.turn_state_store.list_for_session(
            session_token,
            limit=max_turns,
        )
        if not recent_turns:
            return {}
        latest = recent_turns[0]
        latest_turn_outcome = (
            dict(latest.intent_frame.get("turn_outcome", {}))
            if isinstance(latest.intent_frame.get("turn_outcome"), Mapping)
            else {}
        )
        latest_response_interaction = (
            dict(
                latest_turn_outcome.get("irb")
                or latest_turn_outcome.get("response_interaction", {})
            )
            if isinstance(
                latest_turn_outcome.get("irb")
                or latest_turn_outcome.get("response_interaction"),
                Mapping,
            )
            else {}
        )
        recent_observations = self.observation_store.list_for_session(
            session_token,
            limit=max_observations,
        )
        return {
            "session_id": session_token,
            "latest_turn_id": latest.turn_id,
            "latest_status": latest.status.value,
            "latest_finished_at": latest.finished_at,
            "latest_proposal_ref": latest.proposal_ref,
            "latest_execution_scope_ref": latest.execution_scope_ref,
            "latest_work_item_id": latest_turn_outcome.get("work_item_id"),
            "latest_work_item_ref": latest_turn_outcome.get("work_item_ref"),
            "latest_response_interaction": latest_response_interaction,
            "latest_response_interaction_state": (
                dict(latest_response_interaction.get("state", {}))
                if isinstance(latest_response_interaction.get("state"), Mapping)
                else {}
            ),
            "recent_turn_ids": [record.turn_id for record in recent_turns],
            "recent_observation_refs": [record.observation_id for record in recent_observations],
        }

    def get_turn(self, session_id: str, turn_id: str) -> TurnState | None:
        return self.turn_state_store.get(_normalize_session_id(session_id), turn_id)

    def get_latest_turn(self, session_id: str) -> TurnState | None:
        return self.turn_state_store.get_latest(_normalize_session_id(session_id))

    def list_observations_for_turn(
        self,
        session_id: str,
        turn_id: str,
    ) -> List[ObservationRecord]:
        return self.observation_store.list_for_turn(
            _normalize_session_id(session_id),
            turn_id,
        )

    def list_session_observations(
        self,
        session_id: str,
        *,
        limit: int | None = None,
    ) -> List[ObservationRecord]:
        return self.observation_store.list_for_session(
            _normalize_session_id(session_id),
            limit=limit,
        )

    def get_observation(
        self,
        session_id: str,
        observation_id: str,
    ) -> ObservationRecord | None:
        return self.observation_store.find_by_observation_id(
            _normalize_session_id(session_id),
            observation_id,
        )

    def _require_turn(self, session_id: str, turn_id: str) -> TurnState:
        session_token = _normalize_session_id(session_id)
        record = self.turn_state_store.get(session_token, turn_id)
        if record is None:
            raise KeyError(f"Unknown turn '{turn_id}' for session '{session_token}'")
        return record

    def _normalize_input_summary(self, value: Any) -> Dict[str, Any]:
        if isinstance(value, Mapping):
            return bounded_record_copy(dict(value))
        return {}

    def _build_output_summary(
        self,
        *,
        tool_name: str,
        result: Any,
        success: bool,
        error: Any,
    ) -> Dict[str, Any]:
        summary: Dict[str, Any] = {
            "tool_name": str(tool_name or "").strip(),
            "success": bool(success),
        }
        if isinstance(result, Mapping):
            for key in (
                "schema",
                "resource_type",
                "group_field",
                "count",
                "total",
                "total_count",
                "file_id",
                "vision_id",
                "view_id",
                "item_id",
                "work_item_id",
                "action_id",
                "storage_ref",
                "output_type",
            ):
                token = result.get(key)
                if token is None:
                    continue
                summary[key] = token
            action_log = result.get("_action_log")
            if isinstance(action_log, Mapping):
                action_id = str(action_log.get("action_id", "")).strip()
                storage_ref = str(action_log.get("storage_ref", "")).strip()
                if action_id:
                    summary["action_id"] = action_id
                if storage_ref:
                    summary["action_log_ref"] = storage_ref
            truth = result.get("_truth")
            if isinstance(truth, Mapping):
                record_refs = _dedupe_strings(list(truth.get("record_refs") or []))
                if record_refs:
                    summary["record_refs"] = record_refs
                for key in ("storage_ref", "object_type", "output_type", "work_item_id"):
                    token = truth.get(key)
                    if token is not None and key not in summary:
                        summary[key] = token
        if not success:
            error_text = str(error or "").strip()
            if error_text:
                summary["error"] = error_text
        return summary

    def _normalize_raw_output(
        self,
        *,
        result: Any,
        success: bool,
        error: Any,
        step_index: int,
        observation_index: int,
    ) -> Dict[str, Any]:
        if isinstance(result, Mapping):
            payload = bounded_record_copy(dict(result))
        else:
            payload = {"value": bounded_record_copy(result)}
        payload["success"] = bool(success)
        payload["step_index"] = int(step_index)
        payload["observation_index"] = int(observation_index)
        error_text = str(error or "").strip()
        if error_text:
            payload["error"] = error_text
        return payload

    def _derive_completeness(self, result: Any) -> tuple[Completeness, str | None]:
        if not isinstance(result, Mapping):
            return Completeness.COMPLETE, None
        cursor = str(
            result.get("cursor") or result.get("next_cursor") or ""
        ).strip() or None
        has_more = bool(result.get("has_more", False))
        if cursor or has_more:
            return Completeness.PAGINATED, cursor

        total = None
        for key in ("total_count", "count", "total"):
            if key not in result:
                continue
            try:
                total = int(result.get(key))
            except Exception:
                total = None
            break
        if total is None:
            return Completeness.COMPLETE, None

        list_lengths = [
            len(value)
            for value in result.values()
            if isinstance(value, list)
        ]
        if list_lengths and total > max(list_lengths):
            return Completeness.PARTIAL, None
        return Completeness.COMPLETE, None


__all__ = ["RECORD_LIST_CAP", "RECORD_TEXT_CAP", "TurnKernel", "bounded_record_copy"]
