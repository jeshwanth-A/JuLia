"""Action truth contract v1 — structured turn-level truth records.

Every meaningful turn exposes what was planned, attempted, changed,
verified, failed, blocked, and what comes next.  The calm summary is
shown by default; the technical detail is available via a dropdown.

Schema: ``action_truth_v1``
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


SCHEMA_NAME = "action_truth_v1"

ACTION_TRUTH_STATES = {
    "planned",     # what the model intends to do
    "attempted",   # what was started
    "changed",     # what was actually modified
    "verified",    # what was confirmed correct
    "failed",      # what failed and why
    "blocked",     # what cannot proceed
    "next",        # what is planned next
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _optional_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


# ---------------------------------------------------------------------------
# ActionTruthEntry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ActionTruthEntry:
    """A single action truth observation."""

    state: str
    description: str
    tool_id: Optional[str] = None
    file_ref: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "description": self.description,
            "tool_id": self.tool_id,
            "file_ref": self.file_ref,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ActionTruthEntry":
        source = dict(payload or {})
        state = _optional_text(source.get("state")) or "attempted"
        if state not in ACTION_TRUTH_STATES:
            state = "attempted"
        return cls(
            state=state,
            description=str(source.get("description", "") or ""),
            tool_id=_optional_text(source.get("tool_id")) or None,
            file_ref=_optional_text(source.get("file_ref")) or None,
            metadata=_mapping_to_dict(source.get("metadata")),
        )


def normalize_action_truth_entry(value: Any) -> Dict[str, Any]:
    """Normalize an arbitrary value into a frozen action truth entry shape."""
    if value is None:
        return {}
    payload = value.to_dict() if hasattr(value, "to_dict") else _mapping_to_dict(value)
    if not payload:
        return {}
    return ActionTruthEntry.from_dict(payload).to_dict()


# ---------------------------------------------------------------------------
# ActionTruthRecord
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ActionTruthRecord:
    """Full action truth record for a turn."""

    turn_id: str
    session_id: str = ""
    project_id: str = ""
    timestamp: str = ""
    states: List[ActionTruthEntry] = field(default_factory=list)
    summary: str = ""
    detail: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.timestamp:
            object.__setattr__(self, "timestamp", _utc_now())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_NAME,
            "turn_id": self.turn_id,
            "session_id": self.session_id,
            "project_id": self.project_id,
            "timestamp": self.timestamp or _utc_now(),
            "states": [entry.to_dict() for entry in self.states],
            "summary": self.summary,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ActionTruthRecord":
        source = dict(payload or {})
        raw_states = list(source.get("states") or [])
        entries: List[ActionTruthEntry] = []
        for item in raw_states:
            if isinstance(item, Mapping):
                entries.append(ActionTruthEntry.from_dict(item))
        return cls(
            turn_id=_optional_text(source.get("turn_id")),
            session_id=_optional_text(source.get("session_id")),
            project_id=_optional_text(source.get("project_id")),
            timestamp=_optional_text(source.get("timestamp")) or _utc_now(),
            states=entries,
            summary=str(source.get("summary", "") or ""),
            detail=str(source.get("detail", "") or "") or None,
        )


def normalize_action_truth_record(value: Any) -> Dict[str, Any]:
    """Normalize an arbitrary value into a frozen action truth record shape."""
    if value is None:
        return {}
    payload = value.to_dict() if hasattr(value, "to_dict") else _mapping_to_dict(value)
    if not payload:
        return {}
    return ActionTruthRecord.from_dict(payload).to_dict()


# ---------------------------------------------------------------------------
# Builder helpers — derive truth from raw agent steps
# ---------------------------------------------------------------------------

_MUTATING_TOOL_PREFIXES = (
    "create_", "update_", "delete_", "save_", "apply_",
    "write_", "set_", "modify_", "patch_", "remove_",
    "register_", "install_", "uninstall_", "deploy_", "run_", "execute_",
)

_READ_ONLY_TOOL_PREFIXES = (
    "get_", "list_", "read_", "search_", "describe_",
    "show_", "inspect_", "query_", "fetch_",
)

_VERIFICATION_TOOL_PREFIXES = (
    "test_", "verify_", "validate_", "check_", "assert_",
)


def _classify_tool_action(tool_name: str) -> str:
    """Classify a tool name into an action truth state."""
    lowered = str(tool_name or "").strip().lower()
    if any(lowered.startswith(prefix) for prefix in _VERIFICATION_TOOL_PREFIXES):
        return "verified"
    if any(lowered.startswith(prefix) for prefix in _MUTATING_TOOL_PREFIXES):
        return "changed"
    if any(lowered.startswith(prefix) for prefix in _READ_ONLY_TOOL_PREFIXES):
        return "attempted"
    return "attempted"


def build_action_truth_from_steps(
    raw_steps: Any,
    observation_records: Any = None,
    *,
    turn_id: str = "",
    session_id: str = "",
    project_id: str = "",
    status: str = "complete",
    planned_description: str = "",
    next_description: str = "",
) -> ActionTruthRecord:
    """Build an ActionTruthRecord by analyzing raw agent steps and observations.

    This derives truth entries from tool calls and their results:
    - Successful mutating tools → ``changed``
    - Successful read tools → ``attempted`` (inspected)
    - Successful verification tools → ``verified``
    - Failed tools → ``failed``
    - Blocked turns → ``blocked``
    """
    entries: List[ActionTruthEntry] = []

    # If there was a planned intent, record it
    if planned_description:
        entries.append(ActionTruthEntry(
            state="planned",
            description=planned_description,
        ))

    # Walk through steps and extract truth
    steps = list(raw_steps) if isinstance(raw_steps, (list, tuple)) else []
    if isinstance(observation_records, (list, tuple)):
        extra_observations = [item for item in observation_records if isinstance(item, Mapping)]
        if extra_observations:
            steps.append({"observations": extra_observations})
    tool_names_seen: List[str] = []
    file_refs_seen: List[str] = []
    changed_count = 0
    failed_count = 0

    for step in steps:
        if not isinstance(step, Mapping):
            continue

        # Process tool calls
        tool_calls = step.get("tool_calls")
        if isinstance(tool_calls, list):
            for call in tool_calls:
                if not isinstance(call, Mapping):
                    continue
                tool_name = str(call.get("name", "") or "").strip()
                if tool_name:
                    tool_names_seen.append(tool_name)

        # Process observations
        observations = step.get("observations")
        if not isinstance(observations, list):
            continue

        for observation in observations:
            if not isinstance(observation, Mapping):
                continue

            tool_name = str(observation.get("tool_name", "") or "").strip()
            raw_success = observation.get("success", True)
            success = raw_success if isinstance(raw_success, bool) else str(raw_success).strip().lower() not in ("false", "0", "no", "off", "")
            error = str(observation.get("error", "") or "").strip()
            result = observation.get("result")
            result_dict = dict(result) if isinstance(result, Mapping) else {}

            # Extract file refs from results
            file_ref = _optional_text(result_dict.get("file_id")) or None
            file_path = _optional_text(result_dict.get("path")) or None
            if file_path and not file_ref:
                file_ref = file_path
            if file_ref:
                file_refs_seen.append(file_ref)

            if not success or error:
                failed_count += 1
                entries.append(ActionTruthEntry(
                    state="failed",
                    description=f"{tool_name}: {error}" if error else f"{tool_name} failed",
                    tool_id=tool_name or None,
                    file_ref=file_ref,
                    metadata={"error": error} if error else {},
                ))
            else:
                action_state = _classify_tool_action(tool_name)
                if action_state == "changed":
                    changed_count += 1

                # Build a calm description
                description = tool_name
                if action_state == "changed" and file_ref:
                    description = f"{tool_name} → {file_ref}"
                elif action_state == "verified":
                    description = f"{tool_name} passed"

                entries.append(ActionTruthEntry(
                    state=action_state,
                    description=description,
                    tool_id=tool_name or None,
                    file_ref=file_ref,
                ))

    # If the turn is blocked, add a blocked entry
    if status in ("blocked", "failed"):
        if not any(e.state == "blocked" for e in entries):
            entries.append(ActionTruthEntry(
                state="blocked" if status == "blocked" else "failed",
                description=f"Turn {status}",
            ))

    # If there's a next description, record it
    if next_description:
        entries.append(ActionTruthEntry(
            state="next",
            description=next_description,
        ))

    # Build calm summary
    summary = build_calm_summary(entries, tool_names_seen, changed_count, failed_count)

    # Build technical detail
    detail = build_technical_detail(entries, tool_names_seen, file_refs_seen)

    return ActionTruthRecord(
        turn_id=turn_id,
        session_id=session_id,
        project_id=project_id,
        states=entries,
        summary=summary,
        detail=detail,
    )


def build_calm_summary(
    entries: Sequence[ActionTruthEntry],
    tool_names: Sequence[str],
    changed_count: int,
    failed_count: int,
) -> str:
    """Build a calm, human-readable one-line summary of action truth."""
    if not entries:
        return "Responded with text."

    parts: List[str] = []
    unique_tools = list(dict.fromkeys(tool_names))

    if changed_count > 0:
        if changed_count == 1:
            parts.append("Made 1 change")
        else:
            parts.append(f"Made {changed_count} changes")

    verified = [e for e in entries if e.state == "verified"]
    if verified:
        parts.append(f"verified {len(verified)}")

    if failed_count > 0:
        parts.append(f"{failed_count} failed")

    attempted = [e for e in entries if e.state == "attempted"]
    if attempted and not changed_count and not failed_count:
        parts.append(f"Inspected {len(attempted)} resource{'s' if len(attempted) > 1 else ''}")

    blocked = [e for e in entries if e.state == "blocked"]
    if blocked:
        parts.append("blocked")

    if not parts:
        if unique_tools:
            if len(unique_tools) == 1:
                parts.append(f"Used {unique_tools[0]}")
            else:
                parts.append(f"Used {len(unique_tools)} tools")
        else:
            parts.append("Responded")

    summary = ", ".join(parts) + "."

    # Add tool list if short enough
    if unique_tools and len(unique_tools) <= 3:
        tool_list = ", ".join(unique_tools)
        if len(summary) + len(tool_list) < 120:
            summary = summary.rstrip(".") + f" using {tool_list}."

    return summary


def build_technical_detail(
    entries: Sequence[ActionTruthEntry],
    tool_names: Sequence[str],
    file_refs: Sequence[str],
) -> str:
    """Build a technical detail string for the expandable dropdown."""
    if not entries:
        return ""

    lines: List[str] = []

    for entry in entries:
        state_label = entry.state.upper()
        line = f"[{state_label}] {entry.description}"
        if entry.tool_id and entry.tool_id not in entry.description:
            line += f" (tool: {entry.tool_id})"
        if entry.file_ref and entry.file_ref not in entry.description:
            line += f" (file: {entry.file_ref})"
        lines.append(line)

    unique_tools = list(dict.fromkeys(tool_names))
    if unique_tools:
        lines.append(f"\nTools used: {', '.join(unique_tools)}")

    unique_files = list(dict.fromkeys(file_refs))
    if unique_files:
        lines.append(f"Files touched: {', '.join(unique_files)}")

    return "\n".join(lines)


def merge_action_truth_records(
    *records: ActionTruthRecord | Dict[str, Any] | None,
) -> ActionTruthRecord:
    """Merge multiple action truth records into one combined record."""
    all_entries: List[ActionTruthEntry] = []
    turn_id = ""
    session_id = ""
    project_id = ""

    for record in records:
        if record is None:
            continue
        if isinstance(record, Mapping):
            record = ActionTruthRecord.from_dict(record)
        if not isinstance(record, ActionTruthRecord):
            continue
        if not turn_id:
            turn_id = record.turn_id
        if not session_id:
            session_id = record.session_id
        if not project_id:
            project_id = record.project_id
        all_entries.extend(record.states)

    tool_names = [e.tool_id for e in all_entries if e.tool_id]
    file_refs = [e.file_ref for e in all_entries if e.file_ref]
    changed_count = sum(1 for e in all_entries if e.state == "changed")
    failed_count = sum(1 for e in all_entries if e.state == "failed")

    return ActionTruthRecord(
        turn_id=turn_id,
        session_id=session_id,
        project_id=project_id,
        states=all_entries,
        summary=build_calm_summary(all_entries, tool_names, changed_count, failed_count),
        detail=build_technical_detail(all_entries, tool_names, file_refs),
    )


def capability_truth_entry(
    *,
    state: str,
    capability: str,
    resolution_path: str,
    tool_id: str = "",
    detail: str = "",
) -> ActionTruthEntry:
    """Create a truth entry for a capability availability decision.

    Maps directly to the Phase 11 contract resolver output table:
    - ``planned``  — evaluating capability requirements
    - ``attempted`` — located existing tool or generating project tool
    - ``verified``  — tool generated and passed testing
    - ``blocked``  — missing required capability
    - ``next``     — awaiting capability selection from user
    """
    if state not in ACTION_TRUTH_STATES:
        state = "planned"
    description = detail or f"Capability '{capability}' — resolution: {resolution_path}."
    return ActionTruthEntry(
        state=state,
        description=description,
        tool_id=tool_id or None,
        metadata={
            "source": "capability_resolver",
            "capability": capability,
            "resolution_path": resolution_path,
        },
    )


__all__ = [
    "ACTION_TRUTH_STATES",
    "ActionTruthEntry",
    "ActionTruthRecord",
    "SCHEMA_NAME",
    "build_action_truth_from_steps",
    "build_calm_summary",
    "build_technical_detail",
    "capability_truth_entry",
    "merge_action_truth_records",
    "normalize_action_truth_entry",
    "normalize_action_truth_record",
]
