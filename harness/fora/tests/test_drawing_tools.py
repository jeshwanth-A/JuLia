from __future__ import annotations

from harness.fora.backend.services.drawings_service import DrawingsService
from tools.runtime.drawing_tools import register_drawing_tools


class _Manager:
    def __init__(self) -> None:
        self.tools = {}
        self.project_id = "proj-a"
        self._bound_access_scope = "project"

    def register(self, tool) -> None:
        self.tools[tool.name] = tool


def test_drawing_tools_crud_and_draw(monkeypatch, tmp_path) -> None:
    service = DrawingsService(tmp_path)
    monkeypatch.setattr("tools.runtime.drawing_tools._service", lambda: service)
    manager = _Manager()
    register_drawing_tools(manager)

    created = manager.tools["create_drawing"].handler(
        {"name": "Map", "scope": "project", "project_id": "proj-a"}
    )
    drawing_id = created["id"]
    assert created["scope"] == "project"

    listed = manager.tools["list_drawings"].handler({})
    assert listed["count"] == 1

    drawn = manager.tools["draw_on_drawing"].handler(
        {
            "drawing_id": drawing_id,
            "shapes": [{"type": "rectangle", "x": 10, "y": 10, "w": 40, "h": 20, "color": "#fff"}],
        }
    )
    assert drawn["added"] == 1
    assert drawn["shapes"][0]["type"] == "rectangle"

    got = manager.tools["get_drawing"].handler({"drawing_id": f"draw:{drawing_id}"})
    assert got["id"] == drawing_id
    assert len(got["shapes"]) == 1

    deleted = manager.tools["delete_drawing"].handler({"drawing_id": drawing_id})
    assert deleted["deleted"] is True
    assert manager.tools["list_drawings"].handler({})["count"] == 0


def test_drawing_tools_block_workspace_create_under_project_access(monkeypatch, tmp_path) -> None:
    service = DrawingsService(tmp_path)
    monkeypatch.setattr("tools.runtime.drawing_tools._service", lambda: service)
    manager = _Manager()
    register_drawing_tools(manager)

    try:
        manager.tools["create_drawing"].handler({"name": "WS", "scope": "workspace"})
        raise AssertionError("expected access error")
    except Exception as exc:
        assert "workspace" in str(exc).lower()
