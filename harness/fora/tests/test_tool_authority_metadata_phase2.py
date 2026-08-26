from __future__ import annotations

from collections import Counter

from tools.runtime.tool_authority import (
    AUTHORITY_FIELD_NAMES,
    FORGE_BUILTIN_AUTHORITY_BY_ID,
    unclassified_builtin_tool_ids,
)
from tools.runtime.tool_manager import ToolManager


EXPECTED_BUILTIN_AUTHORITY_COUNTS = {
    "locked_base": 10,
    "forge_domain": 36,
    "gated_risky": 23,
    "compatibility_hidden": 8,
    "deprecated_remove": 1,
}


def _by_id(rows: list[dict]) -> dict[str, dict]:
    return {str(row.get("id") or row.get("name")): row for row in rows}


def _assert_authority_fields(row: dict) -> None:
    for field in AUTHORITY_FIELD_NAMES:
        assert field in row, f"{row.get('id') or row.get('name')} missing {field}"


def test_phase2_catalog_exposes_authority_metadata_for_all_builtins(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    rows = manager.list_tools(include_disabled=True)
    row_by_id = _by_id(rows)
    tool_ids = sorted(row_by_id)

    assert len(rows) == 78
    assert set(tool_ids) == set(FORGE_BUILTIN_AUTHORITY_BY_ID)
    assert unclassified_builtin_tool_ids(tool_ids) == []
    assert Counter(row["authority_class"] for row in rows) == EXPECTED_BUILTIN_AUTHORITY_COUNTS

    for row in rows:
        _assert_authority_fields(row)

    assert row_by_id["read_file"]["authority_class"] == "locked_base"
    assert row_by_id["read_file"]["ui_visibility"] == "visible"
    assert row_by_id["generate_image"]["authority_class"] == "forge_domain"
    assert row_by_id["generate_image"]["prompt_visibility"] == "visible"
    assert row_by_id["run_script"]["authority_class"] == "gated_risky"
    assert row_by_id["run_script"]["risk_level"] == "high"
    assert row_by_id["list_files"]["authority_class"] == "compatibility_hidden"
    assert row_by_id["list_files"]["ui_visibility"] == "hidden"
    assert row_by_id["list_files"]["replacement_target"] == "list_files_v2"
    assert row_by_id["register_vision_tool"]["authority_class"] == "deprecated_remove"
    assert row_by_id["register_vision_tool"]["deprecation_target"] == "remove_after_reference_checks"


def test_phase2_agent_schemas_and_capability_matrix_carry_authority_metadata(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    schemas = manager.get_tool_schemas(include_hidden=True)
    schema_by_name = _by_id(schemas)
    assert schema_by_name["write_file"]["authority_class"] == "locked_base"
    assert schema_by_name["list_tools"]["authority_class"] == "compatibility_hidden"
    for row in schemas:
        _assert_authority_fields(row)

    matrix = manager.get_capability_matrix(surface="phase2_tool_authority")
    exposure = matrix["tool_exposure"]
    assert exposure["authority_class_counts"] == EXPECTED_BUILTIN_AUTHORITY_COUNTS
    available_by_id = _by_id(exposure["available_tools"])
    assert available_by_id["delete_tool"]["authority_class"] == "gated_risky"
    assert available_by_id["delete_tool"]["prompt_visibility"] == "gated"
    assert available_by_id["memory_store"]["replacement_target"] == "/api/memory/*"
    for row in exposure["available_tools"]:
        _assert_authority_fields(row)


def test_phase2_dynamic_tools_are_marked_as_project_package_metadata(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, project_id="project-alpha", register_builtin=False)

    created = manager.create_tool(
        {
            "name": "project_macro",
            "description": "Project-scoped helper.",
            "handler_code": "",
            "project_id": "project-alpha",
        },
        audit_actor="test",
    )["tool"]

    assert created["authority_class"] == "project_package"
    assert created["ui_visibility"] == "scoped"
    assert created["prompt_visibility"] == "scoped"
    assert created["risk_level"] == "declared"
    assert created["source_owner"] == "project"
    assert created["project_id"] == "project-alpha"
