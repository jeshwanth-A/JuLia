from __future__ import annotations

import logging

import pytest

from tools.runtime.tool_manager import ParamSchema, ToolDefinition, ToolManager


def test_execute_rejects_missing_required_param(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="required_tool",
            description="Requires one parameter",
            parameters={"value": ParamSchema(type="string", required=True)},
            handler=lambda args: args,
        )
    )

    with pytest.raises(ValueError, match="Missing required parameter"):
        manager.execute("required_tool", {})


def test_execute_enforces_min_max_bounds(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="bounded_tool",
            description="Bounded integer input",
            parameters={
                "count": ParamSchema(type="integer", required=True, minimum=1, maximum=5)
            },
            handler=lambda args: args,
        )
    )

    with pytest.raises(ValueError, match="below minimum"):
        manager.execute("bounded_tool", {"count": 0})
    with pytest.raises(ValueError, match="exceeds maximum"):
        manager.execute("bounded_tool", {"count": 8})


def test_execute_coerces_types(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="coerce_tool",
            description="Coerce args by schema",
            parameters={
                "flag": ParamSchema(type="boolean", required=True),
                "count": ParamSchema(type="integer", required=True),
                "ratio": ParamSchema(type="number", required=True),
            },
            handler=lambda args: args,
        )
    )

    result = manager.execute(
        "coerce_tool",
        {"flag": "true", "count": "3", "ratio": "2.5"},
    )
    assert result["flag"] is True
    assert result["count"] == 3
    assert abs(result["ratio"] - 2.5) < 1e-9


def test_execute_validates_enum_values(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="enum_tool",
            description="Enum constrained value",
            parameters={
                "mode": ParamSchema(type="string", enum=["a", "b"], required=True)
            },
            handler=lambda args: args,
        )
    )

    with pytest.raises(ValueError, match="Invalid value"):
        manager.execute("enum_tool", {"mode": "c"})


def test_unknown_params_pass_through_with_warning(tmp_path, caplog: pytest.LogCaptureFixture) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)
    manager.register(
        ToolDefinition(
            name="passthrough_tool",
            description="Pass through unknown values",
            parameters={"name": ParamSchema(type="string", required=True)},
            handler=lambda args: args,
        )
    )

    with caplog.at_level(logging.WARNING):
        result = manager.execute("passthrough_tool", {"name": "demo", "extra": "ok"})

    assert result["name"] == "demo"
    assert result["extra"] == "ok"
    assert "unknown parameter" in caplog.text.lower()
