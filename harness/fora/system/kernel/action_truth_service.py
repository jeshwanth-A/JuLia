"""Kernel-owned action truth service.

This service is the single entry point for building, persisting, and
querying action truth records.  It sits between the turn orchestrator
(which owns the raw steps) and the response envelope (which carries
the final truth to the frontend).

Persistence is handled through the turn kernel's intent frame — the
action truth record is stored as part of the turn outcome, scoped to
the project + session.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Dict, List

from system.contracts.action_truth_v1 import (
    ActionTruthEntry,
    ActionTruthRecord,
    build_action_truth_from_steps,
    merge_action_truth_records,
)
from system.contracts.forge_irb_v2 import (
    normalize_forge_irb_block,
    normalize_forge_irb_action,
    normalize_forge_irb_resource,
)


def _optional_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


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


def _resource_status(*values: Any, fallback: str = "available") -> str:
    for value in values:
        token = _optional_text(value).lower()
        if token:
            return token
    return fallback


def _tool_payload_resource(tool: Mapping[str, Any], *, source_action: str = "") -> Dict[str, Any] | None:
    tool_id = (
        _optional_text(tool.get("id"))
        or _optional_text(tool.get("name"))
        or _optional_text(tool.get("tool_id"))
    )
    if not tool_id:
        return None
    metadata = _mapping_to_dict(tool.get("metadata"))
    test_status = _optional_text(tool.get("test_status")) or _optional_text(metadata.get("test_status"))
    install_status = _optional_text(tool.get("install_status")) or _optional_text(metadata.get("install_status"))
    package_id = _optional_text(tool.get("package_id")) or _optional_text(metadata.get("package_id"))
    source = _optional_text(tool.get("source")) or _optional_text(metadata.get("source"))
    tags = _dedupe_strings([
        "store" if package_id or source == "store_package" else "",
        "generated" if bool(tool.get("is_dynamic")) or source in {"dynamic", "project"} else "",
        test_status,
        install_status,
    ])
    return normalize_forge_irb_resource({
        "resource_id": f"tool.{tool_id}",
        "kind": "tool",
        "label": tool_id,
        "subtitle": package_id or _optional_text(tool.get("category")) or source,
        "description": _optional_text(tool.get("description")),
        "status": _resource_status(test_status, install_status, fallback="available"),
        "tags": tags,
        "open": {"tool_id": tool_id},
        "tool": {
            "tool_id": tool_id,
            "name": tool_id,
            "test_status": test_status,
            "install_status": install_status,
            "package_id": package_id,
            "source": source,
        },
        "metadata": {
            "source_action": source_action,
            "test_status": test_status,
            "install_status": install_status,
            "package_id": package_id,
            "source": source,
        },
    })


def _store_package_resource(package: Mapping[str, Any]) -> Dict[str, Any] | None:
    package_id = _optional_text(package.get("package_id")) or _optional_text(package.get("id"))
    if not package_id:
        return None
    return normalize_forge_irb_resource({
        "resource_id": f"tool.store.{package_id}",
        "kind": "tool",
        "label": _optional_text(package.get("name")) or package_id,
        "subtitle": package_id,
        "description": _optional_text(package.get("description")),
        "status": "available",
        "tags": _dedupe_strings(["store", package.get("cost"), package.get("category")]),
        "open": {"tool_id": package_id},
        "tool": {
            "tool_id": package_id,
            "name": _optional_text(package.get("name")) or package_id,
            "package_id": package_id,
            "source": "store_suggestion",
        },
        "metadata": {
            "package_id": package_id,
            "source": "store_search",
            "cost": _optional_text(package.get("cost")),
            "category": _optional_text(package.get("category")),
        },
    })


class ActionTruthService:
    """Builds and manages action truth for turns."""

    def build_from_steps(
        self,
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
        """Build an ActionTruthRecord from raw agent steps."""
        return build_action_truth_from_steps(
            raw_steps,
            observation_records,
            turn_id=turn_id,
            session_id=session_id,
            project_id=project_id,
            status=status,
            planned_description=planned_description,
            next_description=next_description,
        )

    def merge(
        self,
        *records: ActionTruthRecord | Dict[str, Any] | None,
    ) -> ActionTruthRecord:
        """Merge multiple action truth records into a combined record."""
        return merge_action_truth_records(*records)

    def build_serious_mission_record(
        self,
        serious_mission: Mapping[str, Any] | None,
        *,
        turn_id: str = "",
        session_id: str = "",
        project_id: str = "",
    ) -> ActionTruthRecord | None:
        """Build action truth entries for serious-mission decisions."""
        payload = _mapping_to_dict(serious_mission)
        if not bool(payload.get("is_serious")):
            return None

        objective = _optional_text(payload.get("objective")) or "serious mission"
        status = _optional_text(payload.get("status")) or "active"
        first_safe_step = _optional_text(payload.get("first_safe_step"))
        blocked_reason = _optional_text(payload.get("blocked_reason"))
        domain = _optional_text(payload.get("domain"))

        entries: List[ActionTruthEntry] = [
            ActionTruthEntry(
                state="planned",
                description=(
                    "Classified as serious mission: "
                    f"{objective}"
                ),
                metadata={
                    "source": "serious_mission",
                    "domain": domain,
                    "status": status,
                    "signals": list(payload.get("signals") or []),
                },
            )
        ]
        if bool(payload.get("requires_capability_check")):
            entries.append(
                ActionTruthEntry(
                    state="attempted",
                    description=(
                        "Requested a capability availability check for "
                        f"{_optional_text(payload.get('capability_need'))}."
                    ),
                    metadata={
                        "source": "serious_mission",
                        "capability_need": _optional_text(
                            payload.get("capability_need")
                        ),
                    },
                )
            )
        if blocked_reason:
            entries.append(
                ActionTruthEntry(
                    state="blocked" if status == "needs_input" else "next",
                    description=blocked_reason,
                    metadata={"source": "serious_mission", "status": status},
                )
            )
        if first_safe_step:
            entries.append(
                ActionTruthEntry(
                    state="next",
                    description=first_safe_step,
                    metadata={"source": "serious_mission", "status": status},
                )
            )

        return ActionTruthRecord(
            turn_id=turn_id,
            session_id=session_id,
            project_id=project_id,
            states=entries,
            summary="Serious mission handling is active.",
            detail="\n".join(
                f"[{entry.state.upper()}] {entry.description}" for entry in entries
            ),
        )

    # ------------------------------------------------------------------
    # IRB block/action builders for response controls
    # ------------------------------------------------------------------

    def build_action_truth_block(
        self,
        truth: ActionTruthRecord,
    ) -> Dict[str, Any]:
        """Build an IRB 'action_truth' block from an ActionTruthRecord."""
        return normalize_forge_irb_block({
            "block_id": f"action_truth.{truth.turn_id or 'current'}",
            "block_type": "action_truth",
            "label": "What happened",
            "description": truth.summary,
            "metadata": {
                "detail": truth.detail,
                "states": [entry.to_dict() for entry in truth.states],
                "turn_id": truth.turn_id,
            },
        })

    def build_continuation_block(
        self,
        *,
        continuation_mode: str = "reply_once",
        control_policy: str = "forge_chooses",
        is_nonstop_active: bool = False,
        nonstop_run_id: str = "",
    ) -> Dict[str, Any]:
        """Build an IRB 'continuation' block with pause/stop/continue affordances."""
        return normalize_forge_irb_block({
            "block_id": "continuation.controls",
            "block_type": "continuation",
            "label": "Continuation",
            "metadata": {
                "continuation_mode": continuation_mode,
                "control_policy": control_policy,
                "is_nonstop_active": is_nonstop_active,
                "nonstop_run_id": nonstop_run_id or None,
            },
        })

    def build_serious_mission_block(
        self,
        serious_mission: Mapping[str, Any] | None,
    ) -> Dict[str, Any]:
        """Build a text IRB block for serious-mission state."""
        payload = _mapping_to_dict(serious_mission)
        objective = _optional_text(payload.get("objective")) or "Serious mission"
        status = _optional_text(payload.get("status")) or "active"
        domain = _optional_text(payload.get("domain")) or "general"
        blocked_reason = _optional_text(payload.get("blocked_reason"))
        first_safe_step = _optional_text(payload.get("first_safe_step"))
        if blocked_reason:
            description = blocked_reason
            tone = "warning"
        else:
            description = first_safe_step or "Forge selected a serious-mission path."
            tone = "info"
        return normalize_forge_irb_block({
            "block_id": "serious_mission.state",
            "block_type": "text",
            "label": "Serious mission",
            "description": description,
            "text": description,
            "tone": tone,
            "metadata": {
                "variant": "serious_mission",
                "objective": objective,
                "status": status,
                "domain": domain,
                "serious_mission": payload,
            },
        })

    def build_serious_mission_actions(
        self,
        serious_mission: Mapping[str, Any] | None,
    ) -> List[Dict[str, Any]]:
        """Build response-control actions for a serious mission."""
        payload = _mapping_to_dict(serious_mission)
        if not bool(payload.get("is_serious")):
            return []
        status = _optional_text(payload.get("status"))
        raw_controls = payload.get("suggested_controls")
        controls = set(_dedupe_strings([raw_controls] if isinstance(raw_controls, str) else list(raw_controls or [])))
        actions: List[Dict[str, Any]] = []
        if status == "needs_user_choice" or "choose_first_safe_step" in controls:
            actions.append(normalize_forge_irb_action({
                "action_id": "action.serious.choose_first_step",
                "action_type": "continue",
                "label": "Choose first step",
                "primary": True,
                "state_patch": {
                    "configuration": {"next_move": "choose_first_safe_step"},
                },
                "metadata": {"source": "serious_mission"},
            }))
        elif status != "needs_input":
            actions.append(normalize_forge_irb_action({
                "action_id": "action.serious.continue_mission",
                "action_type": "continue",
                "label": "Continue mission",
                "primary": True,
                "state_patch": {
                    "configuration": {"next_move": "continue_mission"},
                },
                "metadata": {"source": "serious_mission"},
            }))
        actions.append(normalize_forge_irb_action({
            "action_id": "action.serious.refine_objective",
            "action_type": "configure",
            "label": "Refine objective",
            "state_patch": {
                "configuration": {"next_move": "refine_objective"},
            },
            "metadata": {"source": "serious_mission"},
        }))
        return actions

    def build_resource_block(
        self,
        *,
        file_refs: Sequence[str] = (),
        tool_ids: Sequence[str] = (),
        program_refs: Sequence[str] = (),
        option_keys: Sequence[str] = (),
    ) -> Dict[str, Any]:
        """Build an IRB 'resource' block with file/tool/program/option chips."""
        resource_ids: List[str] = []
        resource_ids.extend(_dedupe_strings(file_refs))
        resource_ids.extend(_dedupe_strings(tool_ids))
        resource_ids.extend(_dedupe_strings(program_refs))
        resource_ids.extend(_dedupe_strings(option_keys))
        return normalize_forge_irb_block({
            "block_id": "resources.turn",
            "block_type": "resource",
            "label": "Resources",
            "resource_ids": resource_ids,
            "display": "chips",
            "allowed_kinds": ["file", "tool", "runnable_file", "option"],
        })

    def build_resources_from_steps(
        self,
        raw_steps: Any,
    ) -> List[Dict[str, Any]]:
        """Extract resource records from raw steps for the IRB resources list."""
        resources: List[Dict[str, Any]] = []
        file_refs_seen: set[str] = set()
        tool_ids_seen: set[str] = set()
        resource_ids_seen: set[str] = set()
        resource_index_by_id: Dict[str, int] = {}

        def _append_resource(resource: Dict[str, Any] | None) -> None:
            if not resource:
                return
            rid = _optional_text(resource.get("resource_id"))
            if not rid:
                return
            if rid in resource_ids_seen:
                index = resource_index_by_id.get(rid)
                if index is None or index >= len(resources):
                    return
                current_status = _optional_text(
                    resources[index].get("status")
                ).lower()
                next_status = _optional_text(resource.get("status")).lower()
                if next_status and next_status not in {"available", "used"} and current_status in {"", "available", "used", "untested"}:
                    resources[index] = resource
                elif resource.get("open") and not resources[index].get("open"):
                    resources[index] = {
                        **resources[index],
                        **resource,
                        "status": resources[index].get("status") or resource.get("status"),
                    }
                return
            resource_ids_seen.add(rid)
            resource_index_by_id[rid] = len(resources)
            resources.append(resource)

        steps = list(raw_steps) if isinstance(raw_steps, (list, tuple)) else []
        for step in steps:
            if not isinstance(step, Mapping):
                continue

            # Collect tool ids
            tool_calls = step.get("tool_calls")
            if isinstance(tool_calls, list):
                for call in tool_calls:
                    if not isinstance(call, Mapping):
                        continue
                    tool_name = _optional_text(call.get("name"))
                    if tool_name and tool_name not in tool_ids_seen:
                        tool_ids_seen.add(tool_name)
                        _append_resource(normalize_forge_irb_resource({
                            "resource_id": f"tool.{tool_name}",
                            "kind": "tool",
                            "label": tool_name,
                            "status": "used",
                            "tool": {"tool_name": tool_name},
                        }))

            # Collect file refs from observations
            observations = step.get("observations")
            if not isinstance(observations, list):
                continue
            for observation in observations:
                if not isinstance(observation, Mapping):
                    continue
                result = observation.get("result")
                if not isinstance(result, Mapping):
                    continue
                tool_name = _optional_text(observation.get("tool_name"))
                file_ref = _optional_text(result.get("file_id")) or _optional_text(result.get("path"))
                if file_ref and file_ref not in file_refs_seen:
                    file_refs_seen.add(file_ref)
                    _append_resource(normalize_forge_irb_resource({
                        "resource_id": f"file.{file_ref}",
                        "kind": "file",
                        "label": file_ref.rsplit("/", 1)[-1] if "/" in file_ref else file_ref,
                        "subtitle": file_ref,
                        "status": "available",
                        "file": {"path": file_ref},
                    }))
                tool_payload = result.get("tool")
                if isinstance(tool_payload, Mapping):
                    _append_resource(_tool_payload_resource(
                        tool_payload,
                        source_action=tool_name,
                    ))
                elif _optional_text(result.get("tool_id")):
                    _append_resource(_tool_payload_resource(
                        {
                            "tool_id": result.get("tool_id"),
                            "test_status": result.get("status"),
                            "install_status": result.get("install_status"),
                        },
                        source_action=tool_name,
                    ))
                for item in list(result.get("registered_tools") or []):
                    if isinstance(item, Mapping):
                        _append_resource(_tool_payload_resource(
                            item,
                            source_action=tool_name or "install_store_package",
                        ))
                if tool_name == "search_store":
                    for item in list(result.get("results") or [])[:6]:
                        if isinstance(item, Mapping):
                            _append_resource(_store_package_resource(item))

        return resources

    # ------------------------------------------------------------------
    # IRB action builders
    # ------------------------------------------------------------------

    def build_recovery_actions(
        self,
        *,
        has_error: bool = False,
        has_tools: bool = False,
    ) -> List[Dict[str, Any]]:
        """Build recovery action set for failed or recoverable turns."""
        actions: List[Dict[str, Any]] = []

        if has_error:
            actions.append(normalize_forge_irb_action({
                "action_id": "action.retry",
                "action_type": "retry",
                "label": "Retry",
                "primary": True,
            }))
            actions.append(normalize_forge_irb_action({
                "action_id": "action.retry_as_text",
                "action_type": "retry",
                "label": "Retry as text",
                "metadata": {"tool_mode": False},
            }))
            if has_tools:
                actions.append(normalize_forge_irb_action({
                    "action_id": "action.retry_with_tools",
                    "action_type": "retry",
                    "label": "Retry with tools",
                    "metadata": {"tool_mode": True},
                }))
            actions.append(normalize_forge_irb_action({
                "action_id": "action.switch_model",
                "action_type": "switch_agent_mode",
                "label": "Switch model",
            }))

        return actions

    def build_approval_actions(
        self,
        *,
        pending_tool_ids: Sequence[str] = (),
    ) -> List[Dict[str, Any]]:
        """Build approval action set for tools needing approval."""
        if not pending_tool_ids:
            return []

        actions: List[Dict[str, Any]] = []
        actions.append(normalize_forge_irb_action({
            "action_id": "action.approve_tools",
            "action_type": "approve_tools",
            "label": "Approve",
            "primary": True,
        }))
        actions.append(normalize_forge_irb_action({
            "action_id": "action.deny_tools",
            "action_type": "deny_tools",
            "label": "Deny",
        }))
        actions.append(normalize_forge_irb_action({
            "action_id": "action.approve_once",
            "action_type": "approve_tools",
            "label": "Approve once",
            "metadata": {"scope": "once"},
        }))
        actions.append(normalize_forge_irb_action({
            "action_id": "action.approve_boundary",
            "action_type": "approve_tools",
            "label": "Approve for this boundary",
            "metadata": {"scope": "boundary"},
        }))
        return actions

    def build_continuation_actions(
        self,
        *,
        continuation_mode: str = "reply_once",
        is_nonstop_active: bool = False,
        is_complete: bool = False,
        nonstop_run_id: str = "",
    ) -> List[Dict[str, Any]]:
        """Build continuation action set."""
        actions: List[Dict[str, Any]] = []
        nonstop_metadata = (
            {"nonstop_run_id": nonstop_run_id} if nonstop_run_id else {}
        )

        if not is_complete:
            actions.append(normalize_forge_irb_action({
                "action_id": "action.continue",
                "action_type": "continue",
                "label": "Continue",
                "primary": True,
                "state_patch": {},
            }))

        if is_nonstop_active:
            actions.append(normalize_forge_irb_action({
                "action_id": "action.pause",
                "action_type": "pause",
                "label": "Pause",
                "state_patch": {},
                "metadata": nonstop_metadata,
            }))
            actions.append(normalize_forge_irb_action({
                "action_id": "action.stop",
                "action_type": "stop",
                "label": "Stop",
                "state_patch": {},
                "metadata": nonstop_metadata,
            }))
        else:
            if continuation_mode != "reply_once":
                actions.append(normalize_forge_irb_action({
                    "action_id": "action.pause",
                    "action_type": "pause",
                    "label": "Pause",
                    "state_patch": {},
                    "metadata": nonstop_metadata,
                }))
                actions.append(normalize_forge_irb_action({
                    "action_id": "action.stop",
                    "action_type": "stop",
                    "label": "Stop",
                    "state_patch": {},
                    "metadata": nonstop_metadata,
                }))
            if continuation_mode != "nonstop":
                actions.append(normalize_forge_irb_action({
                    "action_id": "action.start_nonstop",
                    "action_type": "start_nonstop",
                    "label": "Start Nonstop",
                    "state_patch": {},
                    "metadata": nonstop_metadata,
                }))

        return actions

    def build_standard_actions(
        self,
    ) -> List[Dict[str, Any]]:
        """Build the standard apply/continue action pair."""
        return [
            normalize_forge_irb_action({
                "action_id": "action.apply_state",
                "action_type": "apply_state",
                "label": "Apply",
            }),
            normalize_forge_irb_action({
                "action_id": "action.submit_and_continue",
                "action_type": "submit_and_continue",
                "label": "Continue",
                "primary": True,
            }),
        ]

    # ------------------------------------------------------------------
    # Phase 12: Capability resolution builders
    # ------------------------------------------------------------------

    def build_capability_resolution_block(
        self,
        resolution: Any,
    ) -> Dict[str, Any]:
        """Build an IRB block for a capability resolution decision.

        ``resolution`` should be a ``CapabilityResolution`` instance or
        a dict with the same shape.
        """
        if hasattr(resolution, "to_dict"):
            payload = resolution.to_dict()
        elif isinstance(resolution, Mapping):
            payload = dict(resolution)
        else:
            payload = {}

        status = _optional_text(payload.get("status"))
        capability = _optional_text(payload.get("capability_needed"))
        resolution_path = _optional_text(payload.get("resolution_path"))
        blocked_reason = _optional_text(payload.get("blocked_reason"))

        if status == "found":
            label = "Capability available"
            matched = ", ".join(_dedupe_strings(list(payload.get("matched_tool_ids") or [])))
            description = (
                f"Located tool(s) for '{capability}': {matched}."
                if matched
                else f"Capability '{capability}' resolved via {resolution_path}."
            )
        elif status == "suggest_create":
            label = "Capability not found"
            description = (
                f"No existing tool provides '{capability}'. "
                f"Forge can create a project tool to fulfill this capability."
            )
        elif status == "suggest_store":
            label = "Capability not found"
            description = (
                f"No existing tool provides '{capability}'. "
                f"A store package may provide this capability."
            )
        elif status == "blocked":
            label = "Capability blocked"
            description = blocked_reason or (
                f"Missing required capability: '{capability}'."
            )
        else:
            label = "Capability check"
            description = f"Capability evaluation: {status}."

        return normalize_forge_irb_block({
            "block_id": f"capability_resolution.{status or 'check'}",
            "block_type": "capability_resolution",
            "label": label,
            "description": description,
            "metadata": payload,
        })

    def build_capability_suggestion_actions(
        self,
        resolution: Any,
        control_policy: str = "forge_chooses",
    ) -> List[Dict[str, Any]]:
        """Build IRB actions for capability suggestions.

        Produces actions like "Create tool", "Search store", or
        "Adjust Permitted Capabilities" depending on the resolution.
        """
        if hasattr(resolution, "to_dict"):
            payload = resolution.to_dict()
        elif isinstance(resolution, Mapping):
            payload = dict(resolution)
        else:
            payload = {}

        status = _optional_text(payload.get("status"))
        capability = _optional_text(payload.get("capability_needed"))
        actions: List[Dict[str, Any]] = []

        if status == "suggest_create":
            actions.append(normalize_forge_irb_action({
                "action_id": "action.create_capability_tool",
                "action_type": "create_tool",
                "label": f"Create tool for '{capability}'",
                "primary": True,
                "metadata": {
                    "capability": capability,
                    "source": "capability_resolver",
                },
            }))
        elif status == "suggest_store":
            actions.append(normalize_forge_irb_action({
                "action_id": "action.search_store_capability",
                "action_type": "search_store",
                "label": f"Search store for '{capability}'",
                "metadata": {
                    "capability": capability,
                    "source": "capability_resolver",
                },
            }))
        elif status == "blocked":
            actions.append(normalize_forge_irb_action({
                "action_id": "action.adjust_capabilities",
                "action_type": "adjust_capabilities",
                "label": "Adjust Permitted Capabilities",
                "primary": True,
                "metadata": {
                    "capability": capability,
                    "source": "capability_resolver",
                },
            }))

        return actions

    def build_capability_suggestion_resources(
        self,
        resolution: Any,
    ) -> List[Dict[str, Any]]:
        """Build IRB resources (tool/option chips) for capability suggestions."""
        if hasattr(resolution, "to_dict"):
            payload = resolution.to_dict()
        elif isinstance(resolution, Mapping):
            payload = dict(resolution)
        else:
            payload = {}

        status = _optional_text(payload.get("status"))
        capability = _optional_text(payload.get("capability_needed"))
        matched_tool_ids = list(payload.get("matched_tool_ids") or [])
        resources: List[Dict[str, Any]] = []

        if status == "found" and matched_tool_ids:
            for tool_id in matched_tool_ids:
                resources.append(normalize_forge_irb_resource({
                    "resource_id": f"tool.{tool_id}",
                    "kind": "tool",
                    "label": tool_id,
                    "status": "available",
                    "subtitle": f"Resolved via {_optional_text(payload.get('resolution_path'))}",
                    "tool": {"tool_name": tool_id},
                }))
        elif status == "suggest_create":
            resources.append(normalize_forge_irb_resource({
                "resource_id": f"option.create_{capability}",
                "kind": "option",
                "label": f"Create '{capability}' tool",
                "status": "suggested",
                "subtitle": "Dynamic project tool",
            }))
        elif status == "suggest_store":
            resources.append(normalize_forge_irb_resource({
                "resource_id": f"option.store_{capability}",
                "kind": "option",
                "label": f"Find '{capability}' in store",
                "status": "suggested",
                "subtitle": "Package store",
            }))

        return resources


__all__ = [
    "ActionTruthService",
]
