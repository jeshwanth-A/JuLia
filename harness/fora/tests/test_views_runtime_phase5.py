from __future__ import annotations

import pytest

from system import CapabilityEnvelope
from views import View, ViewManager, ViewRegistry, ViewType


def test_phase5_runtime_layout_exports_registry() -> None:
    manager = ViewManager()
    registry = manager.get_view_registry()
    assert isinstance(registry, ViewRegistry)


def test_register_view_api_updates_runtime_and_registry() -> None:
    manager = ViewManager()
    definition = manager.register_view(
        View(name="Quarter", view_type=ViewType.PERSPECTIVE),
        actor="user",
    )

    assert definition.name == "Quarter"
    assert "Quarter" in manager.get_view_names()
    assert "Quarter" in manager.get_view_registry().list_names()


def test_reset_apis_restore_views() -> None:
    manager = ViewManager()

    front = manager.get_view("Front")
    assert front is not None
    front.camera.position = (1.0, 2.0, 3.0)

    assert manager.reset_view("Front", actor="user") is True
    restored_front = manager.get_view("Front")
    assert restored_front is not None
    assert tuple(restored_front.camera.position) == (0, -1000, 250)

    manager.set_active_view("Top", actor="agent")
    top = manager.get_view("Top")
    assert top is not None
    top.camera.position = (7.0, 8.0, 9.0)

    assert manager.reset_to_base(actor="agent") is True
    top_after = manager.get_view("Top")
    assert top_after is not None
    assert tuple(top_after.camera.position) == (500, 500, 500)


def test_view_customization_respects_capability_envelope() -> None:
    manager = ViewManager(
        capability_envelope=CapabilityEnvelope(can_manage_visions=False)
    )

    with pytest.raises(PermissionError, match="can_manage_visions"):
        manager.register_view(View(name="Blocked"), actor="user")


def test_view_customization_respects_actor_policy() -> None:
    manager = ViewManager()
    manager.set_customization_policy(allow_agent_customization=False)

    with pytest.raises(PermissionError, match="Agent view customization is disabled"):
        manager.set_active_view("Top", actor="agent")

    assert manager.set_active_view("Top", actor="user") is True


def test_view_state_distinguishes_persistent_and_transient_state() -> None:
    manager = ViewManager()
    active = manager.get_active_view()
    assert active is not None

    active.layout.split_ratio = 0.4
    active.sidebar.active_tab = "settings"
    active.panels["context"].visible = False
    active.transient.selection_ids = ["edge-1"]
    active.transient.is_resizing = True

    snapshot = manager.capture_active_view_state(include_transient=True)

    assert snapshot["persistent_state"]["layout"]["split_ratio"] == 0.4
    assert snapshot["persistent_state"]["sidebar"]["active_tab"] == "settings"
    assert snapshot["persistent_state"]["panels"]["context"]["visible"] is False
    assert "transient" not in snapshot["persistent_state"]
    assert snapshot["transient_state"]["selection_ids"] == ["edge-1"]
    assert snapshot["persistence_scope"]["persistent"] == [
        "camera",
        "visible_parts",
        "layout",
        "panels",
        "sidebar",
        "viewport",
        "render",
    ]
