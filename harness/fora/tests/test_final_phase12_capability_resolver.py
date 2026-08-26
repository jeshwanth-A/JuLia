from __future__ import annotations

from system.kernel.action_truth_service import ActionTruthService
from system.kernel.capability_resolver import (
    RESOLUTION_BLOCKED,
    RESOLUTION_FOUND,
    RESOLUTION_PATH_EXISTING,
    RESOLUTION_PATH_GENERATE,
    RESOLUTION_PATH_NONE,
    RESOLUTION_PATH_PROJECT,
    RESOLUTION_PATH_SKIPPED,
    RESOLUTION_PATH_STORE,
    RESOLUTION_SKIPPED,
    RESOLUTION_SUGGEST_CREATE,
    RESOLUTION_SUGGEST_STORE,
    CapabilityAvailabilityResolver,
)
from system.kernel.turn_intent_resolver import TurnClass, TurnIntent


class FakeToolManager:
    def __init__(self, schemas: list[dict[str, object]]) -> None:
        self.schemas = schemas

    def get_tool_schemas(self, include_hidden: bool = False) -> list[dict[str, object]]:
        return [dict(schema) for schema in self.schemas]


def _intent(tool_name: str = "read_file", *, primary_class: str = TurnClass.OPERATIONAL) -> TurnIntent:
    route_candidates = ({"tool_names": [tool_name]},) if tool_name else ()
    return TurnIntent(
        raw_query=f"use {tool_name}",
        normalized_query=f"use {tool_name}",
        primary_class=primary_class,
        action_summary=tool_name,
        route_candidates=route_candidates,
    )


def _resolve(
    *,
    tool_name: str,
    capability_selection: list[str],
    schemas: list[dict[str, object]] | None = None,
    action_class: str = "tool_use",
):
    resolver = CapabilityAvailabilityResolver()
    return resolver.resolve(
        turn_intent=_intent(tool_name),
        capability_selection=capability_selection,
        control_policy="forge_chooses",
        tool_manager=FakeToolManager(schemas or []),
        capability_snapshot={},
        route_candidates=[{"tool_names": [tool_name]}],
        action_class=action_class,
    )


def test_resolver_uses_deterministic_capability_lookup_order() -> None:
    schemas = [
        {"name": "read_file", "scope_class": "system"},
        {"name": "project_summarizer", "scope_class": "project"},
        {"name": "store_linter", "scope_class": "package"},
    ]

    existing = _resolve(
        tool_name="read_file",
        capability_selection=["use_existing_tools", "create_tools"],
        schemas=schemas,
    )
    assert existing.status == RESOLUTION_FOUND
    assert existing.resolution_path == RESOLUTION_PATH_EXISTING
    assert existing.matched_tool_ids == ["read_file"]

    project = _resolve(
        tool_name="project_summarizer",
        capability_selection=["use_existing_tools", "create_tools"],
        schemas=schemas,
    )
    assert project.status == RESOLUTION_FOUND
    assert project.resolution_path == RESOLUTION_PATH_PROJECT
    assert project.matched_tool_scope == "project"

    store = _resolve(
        tool_name="store_linter",
        capability_selection=["use_store"],
        schemas=schemas,
    )
    assert store.status == RESOLUTION_FOUND
    assert store.resolution_path == RESOLUTION_PATH_STORE
    assert store.matched_tool_scope == "package"

    generated = _resolve(
        tool_name="missing_deploy",
        capability_selection=["create_tools"],
        schemas=schemas,
    )
    assert generated.status == RESOLUTION_SUGGEST_CREATE
    assert generated.resolution_path == RESOLUTION_PATH_GENERATE
    assert generated.suggestions[0]["type"] == "create_project_tool"

    store_suggestion = _resolve(
        tool_name="missing_store_tool",
        capability_selection=["use_store"],
        schemas=schemas,
    )
    assert store_suggestion.status == RESOLUTION_SUGGEST_STORE
    assert store_suggestion.resolution_path == RESOLUTION_PATH_STORE
    assert store_suggestion.suggestions[0]["type"] == "install_store_package"

    blocked = _resolve(
        tool_name="missing_everywhere",
        capability_selection=[],
        schemas=schemas,
    )
    assert blocked.status == RESOLUTION_BLOCKED
    assert blocked.resolution_path == RESOLUTION_PATH_NONE
    assert "Adjust Permitted Capabilities" in blocked.blocked_reason


def test_resolver_skips_non_actionable_turns_and_chat_only_actions() -> None:
    meta_resolution = CapabilityAvailabilityResolver().resolve(
        turn_intent=_intent("read_file", primary_class=TurnClass.META),
        capability_selection=["use_existing_tools"],
        control_policy="forge_chooses",
        tool_manager=FakeToolManager([{"name": "read_file", "scope_class": "system"}]),
        capability_snapshot={},
        route_candidates=[{"tool_names": ["read_file"]}],
        action_class="tool_use",
    )
    assert meta_resolution.status == RESOLUTION_SKIPPED
    assert meta_resolution.resolution_path == RESOLUTION_PATH_SKIPPED

    chat_resolution = _resolve(
        tool_name="read_file",
        capability_selection=["use_existing_tools"],
        schemas=[{"name": "read_file", "scope_class": "system"}],
        action_class="chat_only",
    )
    assert chat_resolution.status == RESOLUTION_SKIPPED
    assert chat_resolution.resolution_path == RESOLUTION_PATH_SKIPPED


def test_control_policy_waits_for_i_choose_and_injects_forge_chooses_hint() -> None:
    resolver = CapabilityAvailabilityResolver()
    create_resolution = _resolve(
        tool_name="missing_deploy",
        capability_selection=["create_tools"],
    )

    i_choose_create = resolver.apply_control_policy(
        resolution=create_resolution,
        control_policy="i_choose",
    )
    assert i_choose_create.proceed is False
    assert i_choose_create.surface_choices is True
    assert i_choose_create.irb_blocks[0]["block_type"] == "capability_resolution"
    assert i_choose_create.irb_actions[0]["action_type"] == "create_tool"
    assert i_choose_create.irb_resources[0]["status"] == "suggested"

    forge_chooses_create = resolver.apply_control_policy(
        resolution=create_resolution,
        control_policy="forge_chooses",
    )
    assert forge_chooses_create.proceed is True
    assert forge_chooses_create.agent_context_patch["capability_creation_hint"][
        "should_create_tool"
    ] is True

    found_resolution = _resolve(
        tool_name="read_file",
        capability_selection=["use_existing_tools"],
        schemas=[{"name": "read_file", "scope_class": "system"}],
    )
    i_choose_found = resolver.apply_control_policy(
        resolution=found_resolution,
        control_policy="i_choose",
    )
    assert i_choose_found.proceed is False
    assert i_choose_found.surface_choices is True
    assert i_choose_found.irb_actions[0]["action_type"] == "use_tool"
    assert i_choose_found.irb_resources[0]["resource_id"] == "tool.read_file"
    assert i_choose_found.truth_entries[-1].state == "next"


def test_action_truth_builders_surface_capability_resolution_controls() -> None:
    service = ActionTruthService()
    resolution = _resolve(
        tool_name="missing_deploy",
        capability_selection=["create_tools"],
    )

    block = service.build_capability_resolution_block(resolution)
    assert block["block_type"] == "capability_resolution"
    assert block["label"] == "Capability not found"
    assert block["metadata"]["status"] == RESOLUTION_SUGGEST_CREATE

    actions = service.build_capability_suggestion_actions(resolution)
    assert actions[0]["action_type"] == "create_tool"
    assert actions[0]["primary"] is True

    resources = service.build_capability_suggestion_resources(resolution)
    assert resources[0]["kind"] == "option"
    assert resources[0]["status"] == "suggested"
