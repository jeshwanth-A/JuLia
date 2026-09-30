"""Authority metadata for Forge tool catalog records.

This module mirrors the Phase 1 tool-authority contract. Runtime callers use
it to expose stable metadata without changing the existing ToolDefinition
compatibility surface.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Mapping

from system.contracts.runtime_axes_v1 import normalize_capability_selection


KERNEL_BOUNDARY_DECISIONS = frozenset(
    {
        "keep_hidden_unused",
        "wrap_behind_forge_domain",
        "replace_forge_low_level_implementation",
        "defer",
    }
)

LOCKED_BASE_TOOLS = frozenset(
    {
        "format_adapter",
        "generate_test_code",
        "list_dir",
        "read_file",
        "search_code",
        "register_file",
        "run_test",
        "search_replace",
        "search_tests",
        "write_file",
    }
)

FORGE_DOMAIN_TOOLS = frozenset(
    {
        "apply_saved_view",
        "capture_viewport",
        "create_drawing",
        "create_item",
        "get_item",
        "create_run",
        "start_run",
        "get_run_status",
        "create_vision",
        "draw_on_drawing",
        "get_drawing",
        "export_model",
        "favorite_vision",
        "generate_image",
        "generate_model",
        "get_model_info",
        "get_view_state",
        "get_vision",
        "list_agents_v2",
        "list_drawings",
        "list_files_v2",
        "list_items_v2",
        "list_projects_v2",
        "list_runs",
        "list_saved_views",
        "list_tools_v2",
        "list_visions_v2",
        "promote_item",
        "promote_to_vision",
        "save_view",
        "search_store",
        "set_parameter",
        "set_routing",
        "suggest_parameter_fix",
        "summarize_agents",
        "summarize_files",
        "summarize_items",
        "summarize_projects",
        "summarize_tools",
        "summarize_visions",
        "update_drawing",
        "update_file",
        "update_item",
        "update_run",
        "update_view_state",
        "update_vision",
        "update_vision_metadata",
    }
)

GATED_RISKY_TOOLS = frozenset(
    {
        "delete_agent",
        "delete_drawing",
        "delete_file",
        "delete_item",
        "delete_run",
        "delete_saved_view",
        "delete_tool",
        "delete_vision",
        "disable_agent",
        "disable_plugin",
        "enable_plugin",
        "fetch_reference",
        "install_package",
        "install_store_package",
        "read_url",
        "register_tool",
        "run_custom_test",
        "run_script",
        "spawn_agent",
        "test_tool",
        "toggle_tool",
        "uninstall_plugin",
        "update_setting",
        "update_tool",
        "web_search",
    }
)

DYNAMIC_BUILDER_TOOL_NAMES = frozenset(
    {
        "register_tool",
        "update_tool",
        "delete_tool",
        "test_tool",
    }
)

STORE_CAPABILITY_TOOL_NAMES = frozenset(
    {
        "search_store",
        "install_store_package",
    }
)

COMPATIBILITY_HIDDEN_TOOLS = frozenset(
    {
        "list_agents",
        "list_files",
        "list_items",
        "list_projects",
        "list_tools",
        "list_visions",
        "memory_store",
        "suggest_param_fix",
    }
)

DEPRECATED_REMOVE_TOOLS = frozenset({"register_vision_tool"})

OPENCODE_KERNEL_PRIMITIVES = frozenset(
    {
        "invalid",
        "question",
        "bash",
        "read",
        "glob",
        "grep",
        "edit",
        "write",
        "task",
        "webfetch",
        "todowrite",
        "websearch",
        "codesearch",
        "skill",
        "apply_patch",
        "lsp",
        "batch",
        "plan_exit",
    }
)

KERNEL_PRIMITIVE_FORGE_OWNER_BY_ID: Dict[str, str] = {
    "question": "forge_irb_v2",
    "bash": "run_script",
    "read": "read_file",
    "glob": "list_files_v2",
    "grep": "search_code",
    "edit": "search_replace",
    "write": "write_file",
    "task": "spawn_agent",
    "webfetch": "read_url",
    "todowrite": "work_items",
    "websearch": "web_search",
    "codesearch": "list_files_v2",
    "skill": "package_lifecycle",
    "apply_patch": "/api/runtime/files/{file_id}/content",
    "plan_exit": "forge_irb_v2",
}

FORGE_BUILTIN_AUTHORITY_BY_ID: Dict[str, str] = {
    **{name: "locked_base" for name in LOCKED_BASE_TOOLS},
    **{name: "forge_domain" for name in FORGE_DOMAIN_TOOLS},
    **{name: "gated_risky" for name in GATED_RISKY_TOOLS},
    **{name: "compatibility_hidden" for name in COMPATIBILITY_HIDDEN_TOOLS},
    **{name: "deprecated_remove" for name in DEPRECATED_REMOVE_TOOLS},
}

RESERVED_PROJECT_TOOL_NAMES = frozenset(
    {
        *FORGE_BUILTIN_AUTHORITY_BY_ID,
        *OPENCODE_KERNEL_PRIMITIVES,
    }
)

REPLACEMENT_TARGET_BY_ID: Dict[str, str] = {
    **KERNEL_PRIMITIVE_FORGE_OWNER_BY_ID,
    "list_agents": "list_agents_v2",
    "list_files": "list_files_v2",
    "list_items": "list_items_v2",
    "list_projects": "list_projects_v2",
    "list_tools": "list_tools_v2",
    "list_visions": "list_visions_v2",
    "memory_store": "/api/memory/*",
    "suggest_param_fix": "suggest_parameter_fix",
    "register_vision_tool": "register_tool",
}

AUTHORITY_FIELD_NAMES = (
    "authority_class",
    "ui_visibility",
    "prompt_visibility",
    "risk_level",
    "replacement_target",
    "deprecation_target",
    "source_owner",
)

AUTHORITY_UI_VISIBILITY = {
    "locked_base": "visible",
    "forge_domain": "visible",
    "gated_risky": "gated",
    "project_package": "scoped",
    "compatibility_hidden": "hidden",
    "deprecated_remove": "hidden",
    "kernel_primitive": "hidden",
}

AUTHORITY_PROMPT_VISIBILITY = {
    "locked_base": "visible",
    "forge_domain": "visible",
    "gated_risky": "gated",
    "project_package": "scoped",
    "compatibility_hidden": "hidden",
    "deprecated_remove": "hidden",
    "kernel_primitive": "hidden",
}

AUTHORITY_RISK_LEVEL = {
    "locked_base": "low",
    "forge_domain": "routine",
    "gated_risky": "high",
    "project_package": "declared",
    "compatibility_hidden": "compatibility",
    "deprecated_remove": "deprecated",
    "kernel_primitive": "internal",
}

MODEL_PROMPT_VISIBLE_CLASSES = frozenset(
    {
        "locked_base",
        "forge_domain",
        "gated_risky",
        "project_package",
    }
)

MODEL_PROMPT_VISIBLE_STATES = frozenset({"visible", "gated", "scoped"})


def normalize_tool_exposure_capabilities(
    capability_selection: Any = None,
    *,
    execution_mode: Any = None,
) -> frozenset[str]:
    """Normalize final capability axes for model/tool exposure decisions."""

    return frozenset(
        normalize_capability_selection(
            capability_selection,
            legacy_execution_mode=execution_mode,
        )
    )


def is_tool_allowed_by_capability_selection(
    tool_payload: Mapping[str, Any],
    capability_selection: Any = None,
    *,
    execution_mode: Any = None,
    explicit_dynamic_tool_intent: bool = False,
) -> bool:
    """Return whether a visible tool belongs to the selected final capabilities."""

    selection = normalize_tool_exposure_capabilities(
        capability_selection,
        execution_mode=execution_mode,
    )
    tool_id = str(
        tool_payload.get("id") or tool_payload.get("name") or ""
    ).strip()
    category = str(tool_payload.get("category") or "").strip().lower()
    source = str(tool_payload.get("source") or "").strip().lower()
    scope_class = str(tool_payload.get("scope_class") or "").strip().lower()
    authority_class = str(tool_payload.get("authority_class") or "").strip().lower()
    package_id = str(tool_payload.get("package_id") or "").strip()
    is_dynamic = bool(tool_payload.get("is_dynamic"))

    if tool_id in DYNAMIC_BUILDER_TOOL_NAMES:
        return "create_tools" in selection or bool(explicit_dynamic_tool_intent)

    is_store_surface = (
        tool_id in STORE_CAPABILITY_TOOL_NAMES
        or category == "store"
        or source == "store_package"
        or scope_class == "package"
        or bool(package_id)
    )
    if is_store_surface:
        return "use_store" in selection

    is_project_capability = (
        authority_class == "project_package"
        or scope_class in {"project", "project_package"}
        or is_dynamic
    )
    if is_project_capability:
        return bool(selection.intersection({"use_existing_tools", "create_tools"}))

    return "use_existing_tools" in selection


@dataclass(frozen=True)
class KernelPrimitiveBoundary:
    primitive_id: str
    behavior_area: str
    decision: str
    forge_owner: str
    product_path: str
    bridge_status: str
    notes: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "primitive_id": self.primitive_id,
            "behavior_area": self.behavior_area,
            "decision": self.decision,
            "forge_owner": self.forge_owner,
            "product_path": self.product_path,
            "bridge_status": self.bridge_status,
            "notes": self.notes,
        }


OPENCODE_KERNEL_BOUNDARY_BY_ID: Dict[str, KernelPrimitiveBoundary] = {
    "invalid": KernelPrimitiveBoundary(
        primitive_id="invalid",
        behavior_area="tool_error",
        decision="keep_hidden_unused",
        forge_owner="Forge tool validation",
        product_path="Forge runtime validation",
        bridge_status="hidden_unused",
        notes="Engine-only invalid-tool repair marker; not a Forge product tool.",
    ),
    "question": KernelPrimitiveBoundary(
        primitive_id="question",
        behavior_area="clarification",
        decision="wrap_behind_forge_domain",
        forge_owner="forge_irb_v2",
        product_path="/api/agent/irb/actions",
        bridge_status="forge_owned",
        notes="User choice and clarification stay in Forge IRB, not raw engine question prompts.",
    ),
    "bash": KernelPrimitiveBoundary(
        primitive_id="bash",
        behavior_area="shell",
        decision="defer",
        forge_owner="run_script",
        product_path="/api/agent/tool -> run_script",
        bridge_status="candidate_after_scope_audit",
        notes="Shell execution remains Forge-sandboxed until a bridge preserves confirmation, scope, and audit.",
    ),
    "read": KernelPrimitiveBoundary(
        primitive_id="read",
        behavior_area="file_read",
        decision="defer",
        forge_owner="read_file",
        product_path="/api/agent/tool -> read_file",
        bridge_status="candidate_after_persistence_audit",
        notes="File reads must preserve workspace/project bounds and runtime-file semantics.",
    ),
    "glob": KernelPrimitiveBoundary(
        primitive_id="glob",
        behavior_area="file_search",
        decision="defer",
        forge_owner="list_files_v2",
        product_path="/api/tools and /api/runtime/files",
        bridge_status="candidate_after_record_mapping",
        notes="Path matching can later power Forge file search after record ownership is preserved.",
    ),
    "grep": KernelPrimitiveBoundary(
        primitive_id="grep",
        behavior_area="file_search",
        decision="defer",
        forge_owner="search_code",
        product_path="/api/agent/tool -> search_code",
        bridge_status="candidate_after_record_mapping",
        notes="Content search is a Fora disk tool (search_code), not inventory list_files_v2.",
    ),
    "edit": KernelPrimitiveBoundary(
        primitive_id="edit",
        behavior_area="file_edit",
        decision="defer",
        forge_owner="search_replace",
        product_path="/api/agent/tool -> search_replace",
        bridge_status="candidate_after_patch_audit",
        notes="Hunk edits go through search_replace so the whole file is not rewritten.",
    ),
    "write": KernelPrimitiveBoundary(
        primitive_id="write",
        behavior_area="file_write",
        decision="defer",
        forge_owner="write_file",
        product_path="/api/agent/tool -> write_file",
        bridge_status="candidate_after_persistence_audit",
        notes="Writes must keep durable file registration and output-truth metadata.",
    ),
    "task": KernelPrimitiveBoundary(
        primitive_id="task",
        behavior_area="agent_task",
        decision="keep_hidden_unused",
        forge_owner="spawn_agent",
        product_path="/api/agent/tool -> spawn_agent",
        bridge_status="hidden_unused",
        notes="Forge tasking/delegation owns product semantics; raw engine task is not exposed.",
    ),
    "webfetch": KernelPrimitiveBoundary(
        primitive_id="webfetch",
        behavior_area="web_fetch",
        decision="defer",
        forge_owner="read_url",
        product_path="/api/agent/tool -> read_url",
        bridge_status="candidate_after_policy_audit",
        notes="URL reads stay behind Forge URL validation, confirmation posture, and audit.",
    ),
    "todowrite": KernelPrimitiveBoundary(
        primitive_id="todowrite",
        behavior_area="work_tracking",
        decision="keep_hidden_unused",
        forge_owner="work_items",
        product_path="/api/runtime/work-items",
        bridge_status="hidden_unused",
        notes="Forge work items and IRB state own durable task tracking.",
    ),
    "websearch": KernelPrimitiveBoundary(
        primitive_id="websearch",
        behavior_area="web_search",
        decision="defer",
        forge_owner="web_search",
        product_path="/api/agent/tool -> web_search",
        bridge_status="candidate_after_policy_audit",
        notes="Search remains Forge-gated until provider, cost, and source policy are preserved.",
    ),
    "codesearch": KernelPrimitiveBoundary(
        primitive_id="codesearch",
        behavior_area="code_search",
        decision="defer",
        forge_owner="list_files_v2",
        product_path="/api/tools and /api/runtime/files",
        bridge_status="candidate_after_record_mapping",
        notes="Code search needs a Forge wrapper that returns scoped runtime file records.",
    ),
    "skill": KernelPrimitiveBoundary(
        primitive_id="skill",
        behavior_area="skill_loading",
        decision="keep_hidden_unused",
        forge_owner="package_lifecycle",
        product_path="/api/packages and /api/plugins",
        bridge_status="hidden_unused",
        notes="Forge packages/plugins own installable capability lifecycle.",
    ),
    "apply_patch": KernelPrimitiveBoundary(
        primitive_id="apply_patch",
        behavior_area="file_patch",
        decision="defer",
        forge_owner="/api/runtime/files/{file_id}/content",
        product_path="/api/runtime/files/{file_id}/content",
        bridge_status="candidate_after_patch_audit",
        notes="Patch application must preserve file records, confirmations, and audit trail.",
    ),
    "lsp": KernelPrimitiveBoundary(
        primitive_id="lsp",
        behavior_area="language_server",
        decision="defer",
        forge_owner="defer",
        product_path="none",
        bridge_status="experimental_flag_only",
        notes="Experimental engine LSP remains outside the Forge product path.",
    ),
    "batch": KernelPrimitiveBoundary(
        primitive_id="batch",
        behavior_area="batch_execution",
        decision="defer",
        forge_owner="defer",
        product_path="none",
        bridge_status="experimental_flag_only",
        notes="Batch execution needs separate Forge orchestration and confirmation design.",
    ),
    "plan_exit": KernelPrimitiveBoundary(
        primitive_id="plan_exit",
        behavior_area="planning_control",
        decision="keep_hidden_unused",
        forge_owner="forge_irb_v2",
        product_path="/api/agent/irb/actions",
        bridge_status="hidden_unused",
        notes="Forge IRB owns continuation and plan-exit style control.",
    ),
}


@dataclass(frozen=True)
class ToolAuthorityMetadata:
    authority_class: str
    ui_visibility: str
    prompt_visibility: str
    risk_level: str
    replacement_target: str | None
    deprecation_target: str | None
    source_owner: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "authority_class": self.authority_class,
            "ui_visibility": self.ui_visibility,
            "prompt_visibility": self.prompt_visibility,
            "risk_level": self.risk_level,
            "replacement_target": self.replacement_target,
            "deprecation_target": self.deprecation_target,
            "source_owner": self.source_owner,
        }


def _source_owner_for(
    authority_class: str,
    *,
    source: str,
    scope_class: str,
    package_id: str | None,
) -> str:
    if authority_class == "kernel_primitive":
        return "opencode_kernel"
    if authority_class == "project_package":
        if package_id or scope_class == "package" or source == "store_package":
            return "package"
        return "project"
    return "forge"


def resolve_tool_authority_metadata(
    tool: Any,
    *,
    scope_class: str | None = None,
    package_id: str | None = None,
) -> ToolAuthorityMetadata:
    name = str(getattr(tool, "name", "") or "").strip()
    normalized_scope = str(scope_class or "").strip().lower()
    source = str(getattr(tool, "source", "builtin") or "builtin").strip().lower()
    is_dynamic = bool(getattr(tool, "is_dynamic", False))

    if name in OPENCODE_KERNEL_PRIMITIVES:
        authority_class = "kernel_primitive"
    elif package_id or normalized_scope == "package" or is_dynamic:
        authority_class = "project_package"
    else:
        authority_class = FORGE_BUILTIN_AUTHORITY_BY_ID.get(name, "forge_domain")

    replacement_target = REPLACEMENT_TARGET_BY_ID.get(name)
    deprecation_target = (
        "remove_after_reference_checks"
        if authority_class == "deprecated_remove"
        else None
    )
    return ToolAuthorityMetadata(
        authority_class=authority_class,
        ui_visibility=AUTHORITY_UI_VISIBILITY[authority_class],
        prompt_visibility=AUTHORITY_PROMPT_VISIBILITY[authority_class],
        risk_level=AUTHORITY_RISK_LEVEL[authority_class],
        replacement_target=replacement_target,
        deprecation_target=deprecation_target,
        source_owner=_source_owner_for(
            authority_class,
            source=source,
            scope_class=normalized_scope,
            package_id=package_id,
        ),
    )


def authority_counts(rows: Iterable[Mapping[str, Any]]) -> Dict[str, int]:
    counter: Counter[str] = Counter()
    for row in rows:
        token = str(row.get("authority_class", "") or "").strip()
        if token:
            counter[token] += 1
    return dict(sorted(counter.items()))


def is_model_prompt_visible_tool(row: Mapping[str, Any]) -> bool:
    """Return whether a tool row may be included in normal model-facing catalogs."""

    authority_class = str(row.get("authority_class", "") or "").strip()
    prompt_visibility = str(row.get("prompt_visibility", "") or "").strip()
    if not authority_class and not prompt_visibility:
        return True
    if authority_class and authority_class not in MODEL_PROMPT_VISIBLE_CLASSES:
        return False
    if prompt_visibility and prompt_visibility not in MODEL_PROMPT_VISIBLE_STATES:
        return False
    return True


def is_reserved_project_tool_name(tool_id: str) -> bool:
    token = str(tool_id or "").strip().lower()
    return token in RESERVED_PROJECT_TOOL_NAMES


def is_opencode_kernel_primitive_name(tool_id: str) -> bool:
    token = str(tool_id or "").strip().lower()
    return token in OPENCODE_KERNEL_PRIMITIVES


def kernel_primitive_boundary(tool_id: str) -> KernelPrimitiveBoundary | None:
    token = str(tool_id or "").strip().lower()
    return OPENCODE_KERNEL_BOUNDARY_BY_ID.get(token)


def kernel_primitive_boundaries() -> list[Dict[str, str]]:
    return [
        OPENCODE_KERNEL_BOUNDARY_BY_ID[name].to_dict()
        for name in sorted(OPENCODE_KERNEL_BOUNDARY_BY_ID)
    ]


def unclassified_builtin_tool_ids(tool_ids: Iterable[str]) -> list[str]:
    return sorted(
        {
            str(tool_id).strip()
            for tool_id in tool_ids
            if str(tool_id).strip()
            and str(tool_id).strip() not in FORGE_BUILTIN_AUTHORITY_BY_ID
        }
    )
