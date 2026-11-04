from __future__ import annotations

from system.settings.settings_registry import SettingsRegistry
from system.settings.ultimate_access import (
    apply_ultimate_access_profile,
    is_ultimate_access_active,
    is_ultimate_access_requested,
)


def test_ultimate_access_defaults_off(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    defaults = registry.load()
    assert defaults["plugin"]["tools"]["ultimate_access"] is False
    assert is_ultimate_access_requested(defaults) is False


def test_ultimate_access_materializes_full_power(tmp_path) -> None:
    registry = SettingsRegistry(path=tmp_path / "settings.json")
    normalized = registry.apply_overrides(
        registry.default_payload(),
        {
            "plugin.tools.ultimate_access": True,
            "plugin.tools.permissions": {"*": "ask", "write_file": "deny"},
            "plugin.tools.sandbox_allow_network": False,
        },
    )
    tools = normalized["plugin"]["tools"]
    assert tools["ultimate_access"] is True
    assert tools["permissions"] == {"*": "allow"}
    assert tools["sandbox_allow_network"] is True
    assert tools["enabled_tools"] == ["all"]
    assert float(tools["auto_approve_under_usd"]) >= 1_000_000.0
    assert float(tools["ask_user_over_usd"]) >= 1_000_000.0
    assert float(tools["session_budget_usd"]) >= 1_000_000.0
    assert tools["capability_selection"] == [
        "use_existing_tools",
        "create_tools",
        "use_store",
    ]
    assert normalized["plugin"]["loop"]["dont_stop"] is True
    # Structure choices are not owned by Ultimate: the default stays (canonical
    # modes are single | multi since the rename; "child" is its old alias).
    assert normalized["plugin"]["loop"]["agent_structure"] == "single"
    assert is_ultimate_access_active(normalized) is True


def test_ultimate_access_inactive_when_publish_mode(tmp_path, monkeypatch) -> None:
    from harness.fora.backend.config import dynamic_env

    token = dynamic_env.active_runtime_mode.set("publish")
    try:
        payload = {
            "plugin": {
                "tools": {
                    "ultimate_access": True,
                    "permissions": {"*": "ask"},
                    "sandbox_allow_network": False,
                }
            }
        }
        assert is_ultimate_access_requested(payload) is True
        assert is_ultimate_access_active(payload) is False
        apply_ultimate_access_profile(payload)
        # Still requested in raw flag only if clamp not called; apply without force
        # should not rewrite permissions when inactive.
        assert payload["plugin"]["tools"]["permissions"] == {"*": "ask"}
        assert payload["plugin"]["tools"]["sandbox_allow_network"] is False

        registry = SettingsRegistry(path=tmp_path / "settings-publish.json")
        normalized = registry.apply_overrides(
            registry.default_payload(),
            {"plugin.tools.ultimate_access": True},
        )
        assert normalized["plugin"]["tools"]["ultimate_access"] is False
        assert normalized["plugin"]["tools"]["permissions"]["*"] == "ask"
    finally:
        dynamic_env.active_runtime_mode.reset(token)


def test_tool_manager_ultimate_forces_allow_permission(tmp_path) -> None:
    from tools.runtime.tool_manager import ToolManager

    working_dir = tmp_path / "tool-manager"
    working_dir.mkdir()
    registry = SettingsRegistry(path=working_dir / "settings.json")
    registry.save(
        registry.apply_overrides(
            registry.default_payload(),
            {
                "plugin.tools.ultimate_access": True,
                "plugin.tools.permissions": {"*": "deny"},
            },
        )
    )
    manager = ToolManager(working_dir=working_dir, register_builtin=False)
    manager.bind_management_context(settings_registry=registry)
    assert manager.is_ultimate_access_active() is True
    assert manager._resolve_tool_permission_mode("write_file") == "allow"
    assert manager.get_tool_permission_defaults() == {"*": "allow"}
