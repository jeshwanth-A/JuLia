from __future__ import annotations

from collections import Counter

import pytest

from tools.runtime.tool_authority import (
    COMPATIBILITY_HIDDEN_TOOLS,
    DEPRECATED_REMOVE_TOOLS,
    FORGE_BUILTIN_AUTHORITY_BY_ID,
    GATED_RISKY_TOOLS,
    LOCKED_BASE_TOOLS,
    OPENCODE_KERNEL_PRIMITIVES,
    REPLACEMENT_TARGET_BY_ID,
)
from tools.runtime.tool_manager import ToolManager


EXPECTED_RECONCILED_AUTHORITY_COUNTS = {
    "locked_base": 10,
    "forge_domain": 36,
    "gated_risky": 23,
    "compatibility_hidden": 8,
    "deprecated_remove": 1,
}


def _by_id(rows: list[dict]) -> dict[str, dict]:
    return {str(row.get("id") or row.get("name")): row for row in rows}


def test_phase3_builtin_catalog_is_fully_reconciled(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)

    rows = manager.list_tools(include_disabled=True)
    row_by_id = _by_id(rows)

    assert len(rows) == 78
    assert set(row_by_id) == set(FORGE_BUILTIN_AUTHORITY_BY_ID)
    assert Counter(row["authority_class"] for row in rows) == (
        EXPECTED_RECONCILED_AUTHORITY_COUNTS
    )
    assert "project_package" not in {row["authority_class"] for row in rows}

    for tool_name in LOCKED_BASE_TOOLS:
        row = row_by_id[tool_name]
        assert row["authority_class"] == "locked_base"
        assert row["ui_visibility"] == "visible"
        assert row["prompt_visibility"] == "visible"
        assert row["source_owner"] == "forge"

    for tool_name in GATED_RISKY_TOOLS:
        row = row_by_id[tool_name]
        assert row["authority_class"] == "gated_risky"
        assert row["ui_visibility"] == "gated"
        assert row["prompt_visibility"] == "gated"
        assert row["risk_level"] == "high"

    for tool_name in COMPATIBILITY_HIDDEN_TOOLS:
        row = row_by_id[tool_name]
        assert row["authority_class"] == "compatibility_hidden"
        assert row["ui_visibility"] == "hidden"
        assert row["prompt_visibility"] == "hidden"
        assert row["replacement_target"] == REPLACEMENT_TARGET_BY_ID[tool_name]

    for tool_name in DEPRECATED_REMOVE_TOOLS:
        row = row_by_id[tool_name]
        assert row["authority_class"] == "deprecated_remove"
        assert row["ui_visibility"] == "hidden"
        assert row["prompt_visibility"] == "hidden"
        assert row["deprecation_target"] == "remove_after_reference_checks"


def test_phase3_all_gated_risky_tools_require_confirmation_when_policy_asks(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)

    for tool_name in sorted(GATED_RISKY_TOOLS):
        tool = manager.get_tool_definition(tool_name)
        assert tool is not None
        assert manager._tool_permission_requires_confirmation(tool, {}) is True

    manager.settings_registry.set(
        "plugin.tools.permissions",
        {
            "*": "allow",
            "toggle_tool": "ask",
        },
    )

    with pytest.raises(RuntimeError, match="Permission confirmation required"):
        manager.execute("toggle_tool", {"tool_name": "read_file", "enabled": False})

    read_file = manager.get_tool_definition("read_file")
    assert read_file is not None
    assert read_file.enabled is True


@pytest.mark.parametrize(
    "reserved_name",
    [
        "read_file",
        "list_files",
        "register_vision_tool",
        "bash",
        "websearch",
        "Apply_Patch",
    ],
)
def test_phase3_project_tools_cannot_shadow_builtin_or_kernel_names(
    tmp_path,
    reserved_name: str,
) -> None:
    manager = ToolManager(
        working_dir=tmp_path,
        project_id="project-alpha",
        register_builtin=False,
    )

    with pytest.raises(ValueError, match="reserved by Forge or the OpenCode kernel"):
        manager.create_tool(
            {
                "name": reserved_name,
                "description": "Shadow attempt.",
                "handler_code": "",
            },
            audit_actor="test",
        )


def test_phase3_opencode_kernel_names_remain_reserved_and_out_of_builtin_catalog(
    tmp_path,
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    row_by_id = _by_id(manager.list_tools(include_disabled=True))

    assert set(OPENCODE_KERNEL_PRIMITIVES).isdisjoint(row_by_id)
    assert "kernel_primitive" not in {
        row["authority_class"] for row in row_by_id.values()
    }
