"""Kernel-owned Capability Availability Resolver.

Phase 12 implementation of the deterministic resolver contract defined in
``extra/docs/forge-capability-availability-resolver.md``.

The resolver evaluates capability needs against the current tool inventory
and capability selection axes, following a strict lookup order:

    1. Existing system tools
    2. Project-scoped (dynamic) tools
    3. Store / package tools
    4. Generated tool option

It then applies the active control policy (Forge Chooses / I Choose) to
determine whether to proceed, surface choices, or halt.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Dict, List

from system.contracts.action_truth_v1 import (
    ActionTruthEntry,
    capability_truth_entry,
)
from system.contracts.forge_irb_v2 import (
    normalize_forge_irb_action,
    normalize_forge_irb_block,
    normalize_forge_irb_resource,
)
from system.kernel.turn_intent_resolver import TurnClass, TurnIntent


def _optional_text(value: Any) -> str:
    return str(value or "").strip()


def _mapping_to_dict(value: Any) -> Dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    return {}


# ---------------------------------------------------------------------------
# Resolution status constants
# ---------------------------------------------------------------------------

RESOLUTION_FOUND = "found"
RESOLUTION_SUGGEST_CREATE = "suggest_create"
RESOLUTION_SUGGEST_STORE = "suggest_store"
RESOLUTION_BLOCKED = "blocked"
RESOLUTION_SKIPPED = "skipped"

RESOLUTION_PATH_EXISTING = "existing_tool"
RESOLUTION_PATH_PROJECT = "project_tool"
RESOLUTION_PATH_STORE = "store_tool"
RESOLUTION_PATH_GENERATE = "generate"
RESOLUTION_PATH_NONE = "none"
RESOLUTION_PATH_SKIPPED = "skipped"

# Turn classes that don't require capability resolution
_NON_ACTIONABLE_TURN_CLASSES = {
    TurnClass.META,
    "meta",
    "greeting",
}

# Tool scope classes
_SCOPE_SYSTEM = "system"
_SCOPE_PROJECT = "project"
_SCOPE_PACKAGE = "package"


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CapabilityResolution:
    """Result of the deterministic capability lookup."""

    status: str = RESOLUTION_SKIPPED
    resolution_path: str = RESOLUTION_PATH_SKIPPED
    matched_tool_ids: List[str] = field(default_factory=list)
    matched_tool_scope: str = ""
    suggestions: List[Dict[str, Any]] = field(default_factory=list)
    truth_entries: List[ActionTruthEntry] = field(default_factory=list)
    blocked_reason: str = ""
    capability_needed: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "resolution_path": self.resolution_path,
            "matched_tool_ids": list(self.matched_tool_ids),
            "matched_tool_scope": self.matched_tool_scope,
            "suggestions": [dict(s) for s in self.suggestions],
            "truth_entries": [e.to_dict() for e in self.truth_entries],
            "blocked_reason": self.blocked_reason,
            "capability_needed": self.capability_needed,
        }


@dataclass(frozen=True)
class CapabilityAction:
    """Control-policy–applied action directive for the orchestrator."""

    proceed: bool = True
    halt_reason: str = ""
    surface_choices: bool = False
    irb_blocks: List[Dict[str, Any]] = field(default_factory=list)
    irb_actions: List[Dict[str, Any]] = field(default_factory=list)
    irb_resources: List[Dict[str, Any]] = field(default_factory=list)
    agent_context_patch: Dict[str, Any] = field(default_factory=dict)
    truth_entries: List[ActionTruthEntry] = field(default_factory=list)
    resolution: CapabilityResolution = field(
        default_factory=CapabilityResolution,
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "proceed": self.proceed,
            "halt_reason": self.halt_reason,
            "surface_choices": self.surface_choices,
            "irb_blocks": [dict(b) for b in self.irb_blocks],
            "irb_actions": [dict(a) for a in self.irb_actions],
            "irb_resources": [dict(r) for r in self.irb_resources],
            "agent_context_patch": dict(self.agent_context_patch),
            "truth_entries": [e.to_dict() for e in self.truth_entries],
            "resolution": self.resolution.to_dict(),
        }


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------

class CapabilityAvailabilityResolver:
    """Deterministic capability availability resolver.

    Traverses the lookup order defined by the Phase 11 contract:
    Existing Tools → Project Tools → Store/Package → Generated Tool Option.
    """

    def resolve(
        self,
        *,
        turn_intent: TurnIntent,
        capability_selection: Sequence[str],
        control_policy: str,
        tool_manager: Any,
        capability_snapshot: Dict[str, Any],
        route_candidates: Sequence[Dict[str, Any]],
        action_class: str,
    ) -> CapabilityResolution:
        """Evaluate capability availability for the current turn intent.

        Returns a CapabilityResolution describing whether the needed
        capability exists, where it was found, and what truth entries
        to record.
        """
        # Skip resolution for non-actionable turns
        primary_class = _optional_text(
            getattr(turn_intent, "primary_class", "")
        )
        if primary_class in _NON_ACTIONABLE_TURN_CLASSES:
            return CapabilityResolution(
                status=RESOLUTION_SKIPPED,
                resolution_path=RESOLUTION_PATH_SKIPPED,
            )

        # Skip if action class doesn't need tools
        if action_class in {
            "chat_only",
            "continuation_only_state_patch",
        }:
            return CapabilityResolution(
                status=RESOLUTION_SKIPPED,
                resolution_path=RESOLUTION_PATH_SKIPPED,
            )

        # Infer what capability is needed from route candidates and intent
        capability_needed = self._infer_capability_need(
            turn_intent=turn_intent,
            route_candidates=route_candidates,
        )
        if not capability_needed:
            # If we can't infer a specific capability, the turn can proceed
            # with whatever tools are available — no resolution needed.
            return CapabilityResolution(
                status=RESOLUTION_SKIPPED,
                resolution_path=RESOLUTION_PATH_SKIPPED,
            )

        # Record the "planned" truth entry
        planned_entry = capability_truth_entry(
            state="planned",
            capability=capability_needed,
            resolution_path="evaluating",
            detail=f"Evaluating capability requirements for task: {capability_needed}",
        )

        selection_set = set(capability_selection)
        use_existing = "use_existing_tools" in selection_set
        create_tools = "create_tools" in selection_set
        use_store = "use_store" in selection_set

        # Gather tool inventory from the capability snapshot
        tool_schemas = self._get_tool_schemas_safe(tool_manager)

        # Step 1: Check existing system tools
        if use_existing:
            system_matches = self._find_matching_tools(
                tool_schemas=tool_schemas,
                route_candidates=route_candidates,
                turn_intent=turn_intent,
                scope_filter=_SCOPE_SYSTEM,
            )
            if system_matches:
                found_entry = capability_truth_entry(
                    state="attempted",
                    capability=capability_needed,
                    resolution_path=RESOLUTION_PATH_EXISTING,
                    tool_id=system_matches[0],
                    detail=f"Located existing tool: {system_matches[0]}",
                )
                return CapabilityResolution(
                    status=RESOLUTION_FOUND,
                    resolution_path=RESOLUTION_PATH_EXISTING,
                    matched_tool_ids=system_matches,
                    matched_tool_scope=_SCOPE_SYSTEM,
                    capability_needed=capability_needed,
                    truth_entries=[planned_entry, found_entry],
                )

        # Step 2: Check project-scoped tools
        if use_existing:
            project_matches = self._find_matching_tools(
                tool_schemas=tool_schemas,
                route_candidates=route_candidates,
                turn_intent=turn_intent,
                scope_filter=_SCOPE_PROJECT,
            )
            if project_matches:
                found_entry = capability_truth_entry(
                    state="attempted",
                    capability=capability_needed,
                    resolution_path=RESOLUTION_PATH_PROJECT,
                    tool_id=project_matches[0],
                    detail=f"Located project tool: {project_matches[0]}",
                )
                return CapabilityResolution(
                    status=RESOLUTION_FOUND,
                    resolution_path=RESOLUTION_PATH_PROJECT,
                    matched_tool_ids=project_matches,
                    matched_tool_scope=_SCOPE_PROJECT,
                    capability_needed=capability_needed,
                    truth_entries=[planned_entry, found_entry],
                )

        # Step 3: Check store/package tools
        if use_store:
            package_matches = self._find_matching_tools(
                tool_schemas=tool_schemas,
                route_candidates=route_candidates,
                turn_intent=turn_intent,
                scope_filter=_SCOPE_PACKAGE,
            )
            if package_matches:
                found_entry = capability_truth_entry(
                    state="attempted",
                    capability=capability_needed,
                    resolution_path=RESOLUTION_PATH_STORE,
                    tool_id=package_matches[0],
                    detail=f"Located store tool: {package_matches[0]}",
                )
                return CapabilityResolution(
                    status=RESOLUTION_FOUND,
                    resolution_path=RESOLUTION_PATH_STORE,
                    matched_tool_ids=package_matches,
                    matched_tool_scope=_SCOPE_PACKAGE,
                    capability_needed=capability_needed,
                    truth_entries=[planned_entry, found_entry],
                )
            # Store is enabled but no existing package tool matches — suggest
            suggest_entry = capability_truth_entry(
                state="next",
                capability=capability_needed,
                resolution_path=RESOLUTION_PATH_STORE,
                detail=(
                    "Capability not found in current tools. "
                    "Store is enabled — a matching package may be available."
                ),
            )
            return CapabilityResolution(
                status=RESOLUTION_SUGGEST_STORE,
                resolution_path=RESOLUTION_PATH_STORE,
                capability_needed=capability_needed,
                suggestions=[{
                    "type": "install_store_package",
                    "capability": capability_needed,
                    "description": (
                        f"A store package may provide the '{capability_needed}' "
                        f"capability. Search the store to find and install it."
                    ),
                }],
                truth_entries=[planned_entry, suggest_entry],
            )

        # Step 4: Generated tool option
        if create_tools:
            suggest_entry = capability_truth_entry(
                state="next",
                capability=capability_needed,
                resolution_path=RESOLUTION_PATH_GENERATE,
                detail=(
                    f"Capability missing. Tool creation is allowed — "
                    f"Forge can generate a project tool for '{capability_needed}'."
                ),
            )
            return CapabilityResolution(
                status=RESOLUTION_SUGGEST_CREATE,
                resolution_path=RESOLUTION_PATH_GENERATE,
                capability_needed=capability_needed,
                suggestions=[{
                    "type": "create_project_tool",
                    "capability": capability_needed,
                    "description": (
                        f"No existing tool provides '{capability_needed}'. "
                        f"Forge can generate a project tool to fulfill this capability."
                    ),
                }],
                truth_entries=[planned_entry, suggest_entry],
            )

        # Step 5: Blocked — all scopes exhausted
        blocked_reason = (
            f"Missing required capability: '{capability_needed}'. "
            f"No enabled capability mode can resolve this. "
            f"Adjust Permitted Capabilities to proceed."
        )
        blocked_entry = capability_truth_entry(
            state="blocked",
            capability=capability_needed,
            resolution_path=RESOLUTION_PATH_NONE,
            detail=blocked_reason,
        )
        return CapabilityResolution(
            status=RESOLUTION_BLOCKED,
            resolution_path=RESOLUTION_PATH_NONE,
            capability_needed=capability_needed,
            blocked_reason=blocked_reason,
            truth_entries=[planned_entry, blocked_entry],
        )

    def apply_control_policy(
        self,
        *,
        resolution: CapabilityResolution,
        control_policy: str,
    ) -> CapabilityAction:
        """Apply the active control policy to a resolution result.

        Returns a CapabilityAction that tells the orchestrator whether
        to proceed with dispatch, surface choices, or halt.
        """
        if resolution.status == RESOLUTION_SKIPPED:
            return CapabilityAction(
                proceed=True,
                resolution=resolution,
            )

        if resolution.status == RESOLUTION_FOUND:
            return self._action_for_found(resolution, control_policy)
        if resolution.status == RESOLUTION_SUGGEST_CREATE:
            return self._action_for_suggest_create(resolution, control_policy)
        if resolution.status == RESOLUTION_SUGGEST_STORE:
            return self._action_for_suggest_store(resolution, control_policy)
        if resolution.status == RESOLUTION_BLOCKED:
            return self._action_for_blocked(resolution)

        # Fallback: proceed if status is unknown
        return CapabilityAction(proceed=True, resolution=resolution)

    # ------------------------------------------------------------------
    # Internal: capability inference
    # ------------------------------------------------------------------

    def _infer_capability_need(
        self,
        *,
        turn_intent: TurnIntent,
        route_candidates: Sequence[Dict[str, Any]],
    ) -> str:
        """Infer the needed capability label from the turn intent.

        Uses route candidate tool names and intent signals to produce a
        human-readable capability label.  Returns empty string if no
        specific capability can be inferred (general chat/creative turns).
        """
        # If route candidates have tool names, use the first one
        for candidate in route_candidates:
            tool_names = list(candidate.get("tool_names") or [])
            if tool_names:
                return str(tool_names[0]).strip()

        # Also check route candidates on the intent itself
        intent_routes = getattr(turn_intent, "route_candidates", ())
        for candidate in intent_routes:
            if isinstance(candidate, Mapping):
                tool_names = list(candidate.get("tool_names") or [])
            elif hasattr(candidate, "tool_names"):
                tool_names = list(getattr(candidate, "tool_names", []) or [])
            else:
                continue
            if tool_names:
                return str(tool_names[0]).strip()

        # Check intent signals for an actionable turn class
        primary_class = _optional_text(
            getattr(turn_intent, "primary_class", "")
        )
        if primary_class in {"operational", "creative", "destructive", "external"}:
            # Use action_summary as a fallback label
            action_summary = _optional_text(
                getattr(turn_intent, "action_summary", "")
            )
            return action_summary or primary_class

        return ""

    # ------------------------------------------------------------------
    # Internal: tool matching
    # ------------------------------------------------------------------

    def _get_tool_schemas_safe(
        self,
        tool_manager: Any,
    ) -> List[Dict[str, Any]]:
        """Safely retrieve tool schemas from the tool manager."""
        getter = getattr(tool_manager, "get_tool_schemas", None)
        if not callable(getter):
            return []
        try:
            schemas = getter(include_hidden=True)
            return [
                dict(item)
                for item in (schemas or [])
                if isinstance(item, Mapping)
            ]
        except Exception:
            return []

    def _find_matching_tools(
        self,
        *,
        tool_schemas: List[Dict[str, Any]],
        route_candidates: Sequence[Dict[str, Any]],
        turn_intent: TurnIntent,
        scope_filter: str,
    ) -> List[str]:
        """Find tools matching the intent within a given scope class."""
        # Collect candidate tool names from route candidates
        wanted: set[str] = set()
        for candidate in route_candidates:
            for tool_name in list(candidate.get("tool_names") or []):
                token = _optional_text(tool_name)
                if token:
                    wanted.add(token)

        # Also gather from the intent's own route_candidates
        intent_routes = getattr(turn_intent, "route_candidates", ())
        for candidate in intent_routes:
            if isinstance(candidate, Mapping):
                for tool_name in list(candidate.get("tool_names") or []):
                    token = _optional_text(tool_name)
                    if token:
                        wanted.add(token)

        if not wanted:
            return []

        matches: List[str] = []
        for schema in tool_schemas:
            tool_name = _optional_text(schema.get("name") or schema.get("id"))
            scope_class = _optional_text(schema.get("scope_class"))

            # Filter by scope
            if scope_filter and scope_class != scope_filter:
                continue

            if tool_name in wanted:
                matches.append(tool_name)

        return matches

    # ------------------------------------------------------------------
    # Internal: control policy application
    # ------------------------------------------------------------------

    def _action_for_found(
        self,
        resolution: CapabilityResolution,
        control_policy: str,
    ) -> CapabilityAction:
        """Found capability → proceed (Forge Chooses) or surface (I Choose)."""
        if control_policy == "i_choose":
            # Surface the found tool for user approval.
            primary_tool_id = resolution.matched_tool_ids[0] if resolution.matched_tool_ids else ""
            irb_resources = [
                normalize_forge_irb_resource({
                    "resource_id": f"tool.{tool_id}",
                    "kind": "tool",
                    "label": tool_id,
                    "status": "available",
                    "subtitle": (
                        f"Capability resolved via {resolution.resolution_path}"
                    ),
                    "tool": {"tool_name": tool_id},
                })
                for tool_id in resolution.matched_tool_ids
            ]
            use_action = normalize_forge_irb_action({
                "action_id": "action.use_capability_tool",
                "action_type": "use_tool",
                "label": (
                    f"Use {primary_tool_id}"
                    if primary_tool_id
                    else "Use selected tool"
                ),
                "primary": True,
                "resource_id": f"tool.{primary_tool_id}" if primary_tool_id else None,
                "state_patch": {},
                "metadata": {
                    "capability": resolution.capability_needed,
                    "source": "capability_resolver",
                    "tool_id": primary_tool_id,
                },
            })
            irb_block = normalize_forge_irb_block({
                "block_id": "capability_resolution.found",
                "block_type": "capability_resolution",
                "label": "Capability available",
                "description": (
                    f"Found tool(s) for '{resolution.capability_needed}': "
                    f"{', '.join(resolution.matched_tool_ids)}."
                ),
                "metadata": {
                    "status": resolution.status,
                    "resolution_path": resolution.resolution_path,
                    "matched_tool_ids": list(resolution.matched_tool_ids),
                },
            })
            next_entry = capability_truth_entry(
                state="next",
                capability=resolution.capability_needed,
                resolution_path=resolution.resolution_path,
                tool_id=primary_tool_id,
                detail=(
                    "Capability is available. I Choose is active, so Forge is "
                    "waiting for approval before using the tool."
                ),
            )
            return CapabilityAction(
                proceed=False,
                halt_reason=(
                    f"Capability '{resolution.capability_needed}' is available. "
                    "Choose the tool before Forge continues."
                ),
                surface_choices=True,
                irb_blocks=[irb_block],
                irb_actions=[use_action],
                irb_resources=irb_resources,
                resolution=resolution,
                truth_entries=[*resolution.truth_entries, next_entry],
            )

        # Forge Chooses: proceed with dispatch
        return CapabilityAction(
            proceed=True,
            resolution=resolution,
            truth_entries=list(resolution.truth_entries),
            agent_context_patch={
                "capability_resolution": resolution.to_dict(),
            },
        )

    def _action_for_suggest_create(
        self,
        resolution: CapabilityResolution,
        control_policy: str,
    ) -> CapabilityAction:
        """Suggest tool creation → auto-create (Forge Chooses) or surface (I Choose)."""
        create_action = normalize_forge_irb_action({
            "action_id": "action.create_capability_tool",
            "action_type": "create_tool",
            "label": f"Create tool for '{resolution.capability_needed}'",
            "primary": True,
            "state_patch": {},
            "metadata": {
                "capability": resolution.capability_needed,
                "source": "capability_resolver",
            },
        })
        create_block = normalize_forge_irb_block({
            "block_id": "capability_resolution.suggest_create",
            "block_type": "capability_resolution",
            "label": "Capability not found",
            "description": (
                f"No existing tool provides '{resolution.capability_needed}'. "
                f"Forge can create a project tool to fulfill this capability."
            ),
            "metadata": {
                "status": resolution.status,
                "resolution_path": resolution.resolution_path,
                "suggestions": [dict(s) for s in resolution.suggestions],
            },
        })
        option_resource = normalize_forge_irb_resource({
            "resource_id": f"option.create_{resolution.capability_needed}",
            "kind": "option",
            "label": f"Create '{resolution.capability_needed}' tool",
            "status": "suggested",
            "subtitle": "Dynamic project tool",
        })

        if control_policy == "i_choose":
            # Surface creation suggestion, wait for user
            return CapabilityAction(
                proceed=False,
                halt_reason=(
                    f"Capability '{resolution.capability_needed}' is not available. "
                    f"Tool creation suggested — awaiting your choice."
                ),
                surface_choices=True,
                irb_blocks=[create_block],
                irb_actions=[create_action],
                irb_resources=[option_resource],
                resolution=resolution,
                truth_entries=list(resolution.truth_entries),
            )

        # Forge Chooses: proceed — let the agent create the tool as part of its
        # execution. Inject the creation hint into agent context so the agent
        # knows it should create a tool rather than writing a generic plan.
        return CapabilityAction(
            proceed=True,
            irb_blocks=[create_block],
            irb_resources=[option_resource],
            resolution=resolution,
            truth_entries=list(resolution.truth_entries),
            agent_context_patch={
                "capability_resolution": resolution.to_dict(),
                "capability_creation_hint": {
                    "should_create_tool": True,
                    "capability": resolution.capability_needed,
                    "description": (
                        f"Create a project tool to provide the "
                        f"'{resolution.capability_needed}' capability, "
                        f"then use it to fulfill the user's request."
                    ),
                },
            },
        )

    def _action_for_suggest_store(
        self,
        resolution: CapabilityResolution,
        control_policy: str,
    ) -> CapabilityAction:
        """Suggest store install → surface in both policies."""
        store_action = normalize_forge_irb_action({
            "action_id": "action.search_store_capability",
            "action_type": "search_store",
            "label": f"Search store for '{resolution.capability_needed}'",
            "state_patch": {},
            "metadata": {
                "capability": resolution.capability_needed,
                "source": "capability_resolver",
            },
        })
        store_block = normalize_forge_irb_block({
            "block_id": "capability_resolution.suggest_store",
            "block_type": "capability_resolution",
            "label": "Capability not found",
            "description": (
                f"No existing tool provides '{resolution.capability_needed}'. "
                f"A store package may provide this capability."
            ),
            "metadata": {
                "status": resolution.status,
                "resolution_path": resolution.resolution_path,
                "suggestions": [dict(s) for s in resolution.suggestions],
            },
        })
        option_resource = normalize_forge_irb_resource({
            "resource_id": f"option.store_{resolution.capability_needed}",
            "kind": "option",
            "label": f"Find '{resolution.capability_needed}' in store",
            "status": "suggested",
            "subtitle": "Package store",
        })

        # Both policies surface the store suggestion
        return CapabilityAction(
            proceed=False,
            halt_reason=(
                f"Capability '{resolution.capability_needed}' is not available. "
                f"A matching store package may exist."
            ),
            surface_choices=True,
            irb_blocks=[store_block],
            irb_actions=[store_action],
            irb_resources=[option_resource],
            resolution=resolution,
            truth_entries=list(resolution.truth_entries),
        )

    def _action_for_blocked(
        self,
        resolution: CapabilityResolution,
    ) -> CapabilityAction:
        """Blocked → halt and surface blocked truth."""
        blocked_block = normalize_forge_irb_block({
            "block_id": "capability_resolution.blocked",
            "block_type": "capability_resolution",
            "label": "Capability blocked",
            "description": resolution.blocked_reason,
            "metadata": {
                "status": resolution.status,
                "resolution_path": resolution.resolution_path,
                "capability": resolution.capability_needed,
            },
        })
        adjust_action = normalize_forge_irb_action({
            "action_id": "action.adjust_capabilities",
            "action_type": "adjust_capabilities",
            "label": "Adjust Permitted Capabilities",
            "primary": True,
            "state_patch": {},
            "metadata": {
                "capability": resolution.capability_needed,
                "source": "capability_resolver",
            },
        })

        return CapabilityAction(
            proceed=False,
            halt_reason=resolution.blocked_reason,
            surface_choices=True,
            irb_blocks=[blocked_block],
            irb_actions=[adjust_action],
            resolution=resolution,
            truth_entries=list(resolution.truth_entries),
        )


__all__ = [
    "CapabilityAction",
    "CapabilityAvailabilityResolver",
    "CapabilityResolution",
    "RESOLUTION_BLOCKED",
    "RESOLUTION_FOUND",
    "RESOLUTION_PATH_EXISTING",
    "RESOLUTION_PATH_GENERATE",
    "RESOLUTION_PATH_NONE",
    "RESOLUTION_PATH_PROJECT",
    "RESOLUTION_PATH_SKIPPED",
    "RESOLUTION_PATH_STORE",
    "RESOLUTION_SKIPPED",
    "RESOLUTION_SUGGEST_CREATE",
    "RESOLUTION_SUGGEST_STORE",
]
