"""Final Forge runtime-axis contract helpers.

These helpers normalize the Phase 5 public axes while preserving one-way
compatibility for stale local state and older API callers.
"""

from __future__ import annotations

from typing import Any, Iterable


# Product modes: single / multi. Legacy caste tokens accepted via aliases.
AGENT_STRUCTURE_MODES = {
    "single",
    "multi",
    "child",
    "parent",
    "god",
    "single_agent",
    "multi_agent",
    "super_multi_agent",
}
DEFAULT_AGENT_STRUCTURE = "single"
CANONICAL_AGENT_STRUCTURE_MODES = {"single", "multi"}

CAPABILITY_SELECTION_VALUES = {
    "use_existing_tools",
    "create_tools",
    "use_store",
}
DEFAULT_CAPABILITY_SELECTION = ("use_existing_tools", "create_tools")

CONTINUATION_MODES = {
    "reply_once",
    "checkpoint",
    "until_blocked",
    "objective_complete",
    "nonstop",
}
DEFAULT_CONTINUATION_MODE = "reply_once"

CONTROL_POLICIES = {"forge_chooses", "i_choose"}
DEFAULT_CONTROL_POLICY = "forge_chooses"

ACTION_TRUTH_STATES = {
    "planned",     # what the model intends to do
    "attempted",   # what was started
    "changed",     # what was actually modified
    "verified",    # what was confirmed correct
    "failed",      # what failed and why
    "blocked",     # what cannot proceed
    "next",        # what is planned next
}

NONSTOP_STATUSES = {
    "active",            # currently iterating
    "paused",            # user paused
    "blocked",           # waiting on approval, user input, provider, or scope
    "recovering",        # reconstructing persisted state after failure
    "stopped",           # user stopped
    "completed",         # objective reached
    "failed",            # unrecoverable error
    "budget_exhausted",  # budget limit hit
}

RUN_GRAPH_STATUSES = {
    "pending",       # not yet started
    "active",        # currently executing
    "synthesizing",  # combining child outputs
    "complete",      # finished successfully
    "failed",        # failed
    "blocked",       # cannot proceed
}


def normalize_agent_structure_mode(value: Any) -> str:
    """Normalize to single | multi (canonical product modes)."""
    token = str(value or "").strip().lower()
    aliases = {
        "agent": "single",
        "single_agent": "single",
        "child_agent": "single",
        "child": "single",
        "advanced_multi_agent": "multi",
        "multi_agent": "multi",
        "parent_agent": "multi",
        "parent": "multi",
        "super_multi_agent": "multi",
        "super_agent": "multi",
        "god_agent": "multi",
        "god": "multi",
    }
    token = aliases.get(token, token)
    if token in CANONICAL_AGENT_STRUCTURE_MODES:
        return token
    return DEFAULT_AGENT_STRUCTURE


def agent_structure_to_legacy(value: Any) -> str:
    """Map canonical mode back to older taskation tokens when needed."""
    token = normalize_agent_structure_mode(value)
    return "multi_agent" if token == "multi" else "single_agent"


def normalize_control_policy(value: Any) -> str:
    token = str(value or "").strip().lower()
    aliases = {
        "agent_choose": "forge_chooses",
        "forge_choose": "forge_chooses",
        "user_choose": "i_choose",
    }
    token = aliases.get(token, token)
    return token if token in CONTROL_POLICIES else DEFAULT_CONTROL_POLICY


def control_policy_to_query_mode(value: Any) -> str:
    return "user_choose" if normalize_control_policy(value) == "i_choose" else "forge_choose"


def normalize_continuation_mode(value: Any) -> str:
    token = str(value or "").strip().lower()
    aliases = {
        "continue_to_checkpoint": "checkpoint",
        "continue_until_blocked": "until_blocked",
        "continue_until_objective_complete": "objective_complete",
    }
    token = aliases.get(token, token)
    return token if token in CONTINUATION_MODES else DEFAULT_CONTINUATION_MODE


def _iter_capability_tokens(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        return [item.strip() for item in stripped.replace(",", " ").split()]
    if isinstance(value, (list, tuple, set)):
        return [str(item or "").strip() for item in value]
    return []


def capability_selection_from_execution_mode(value: Any) -> list[str]:
    token = str(value or "").strip().lower()
    if token == "ai_tool_live_creation":
        token = "dynamic_both"
    if token == "local_files":
        return ["use_existing_tools"]
    if token in {"dynamic_both", "local_live"}:
        return ["use_existing_tools", "create_tools"]
    if token in {"store", "package", "packages", "store_tools"}:
        return ["use_store"]
    return list(DEFAULT_CAPABILITY_SELECTION)


def normalize_capability_selection(
    value: Any,
    *,
    legacy_execution_mode: Any = None,
) -> list[str]:
    if value is None:
        return capability_selection_from_execution_mode(legacy_execution_mode)

    if isinstance(value, str) and value.strip().lower() in {
        "local_files",
        "dynamic_both",
        "ai_tool_live_creation",
        "local_live",
        "store",
        "package",
        "packages",
        "store_tools",
    }:
        return capability_selection_from_execution_mode(value)

    raw_tokens = list(_iter_capability_tokens(value))
    if not raw_tokens:
        return []

    rows: list[str] = []
    seen: set[str] = set()
    for item in raw_tokens:
        token = item.lower()
        if token not in CAPABILITY_SELECTION_VALUES or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows if rows else list(DEFAULT_CAPABILITY_SELECTION)


def capability_selection_to_execution_mode(value: Any) -> str:
    selection = set(normalize_capability_selection(value))
    return "dynamic_both" if "create_tools" in selection else "local_files"


__all__ = [
    "ACTION_TRUTH_STATES",
    "AGENT_STRUCTURE_MODES",
    "CANONICAL_AGENT_STRUCTURE_MODES",
    "CAPABILITY_SELECTION_VALUES",
    "CONTINUATION_MODES",
    "CONTROL_POLICIES",
    "DEFAULT_AGENT_STRUCTURE",
    "DEFAULT_CAPABILITY_SELECTION",
    "DEFAULT_CONTINUATION_MODE",
    "DEFAULT_CONTROL_POLICY",
    "NONSTOP_STATUSES",
    "RUN_GRAPH_STATUSES",
    "agent_structure_to_legacy",
    "capability_selection_from_execution_mode",
    "capability_selection_to_execution_mode",
    "control_policy_to_query_mode",
    "normalize_agent_structure_mode",
    "normalize_capability_selection",
    "normalize_continuation_mode",
    "normalize_control_policy",
]
