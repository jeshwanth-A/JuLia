from __future__ import annotations

from pathlib import Path

from harness.fora.backend.services.drawings_service import (
    DrawingAccessError,
    DrawingsService,
    format_drawings_catalog,
    infer_scope,
    mention_token,
    normalize_shape,
    parse_mention_token,
    render_drawing_png,
)


def test_infer_scope_uses_most_specific_filter() -> None:
    assert infer_scope() == "workspace"
    assert infer_scope(project_id="p1") == "project"
    assert infer_scope(project_id="p1", focus_id="f1") == "focus"
    assert infer_scope(project_id="p1", session_id="s1") == "session"


def test_mention_token_roundtrip() -> None:
    assert mention_token("drw_abc") == "draw:drw_abc"
    assert parse_mention_token("@draw:drw_abc") == "drw_abc"
    assert parse_mention_token("draw:drw_abc") == "drw_abc"
    assert parse_mention_token("drw_abc") == "drw_abc"
    assert parse_mention_token("notes.md") is None


def test_normalize_shape_aliases() -> None:
    rect = normalize_shape({"type": "square", "x": 10, "y": 20, "w": -40, "h": 30, "color": "red"})
    assert rect is not None
    assert rect["type"] == "rectangle"
    assert rect["x"] == -30
    assert rect["w"] == 40
    assert rect["color"] == "#ef4444"

    circle = normalize_shape({"type": "ellipse", "x": 0, "y": 0, "w": 20, "h": 10})
    assert circle is not None
    assert circle["type"] == "circle"
    assert circle["cx"] == 10
    assert circle["ry"] == 5


def test_render_drawing_png_is_valid_png() -> None:
    payload = render_drawing_png(
        shapes=[
            {"type": "rectangle", "x": 10, "y": 10, "w": 80, "h": 40, "color": "#ef4444", "stroke_width": 3},
            {"type": "circle", "cx": 200, "cy": 120, "rx": 30, "ry": 30, "color": "#3b82f6", "stroke_width": 2},
            {"type": "arrow", "x1": 20, "y1": 200, "x2": 180, "y2": 240, "color": "#22c55e", "stroke_width": 3},
        ]
    )
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(payload) > 200


def test_drawings_crud_and_filters(tmp_path: Path) -> None:
    service = DrawingsService(tmp_path)

    workspace = service.create_drawing({"name": "Scratch"})
    project = service.create_drawing({"name": "Arch", "scope": "project", "project_id": "proj-a"})
    focus = service.create_drawing(
        {"name": "Focus board", "scope": "focus", "project_id": "proj-a", "focus_id": "focus-1"}
    )
    session = service.create_drawing(
        {
            "name": "This turn",
            "scope": "session",
            "project_id": "proj-a",
            "focus_id": "focus-1",
            "session_id": "ses-1",
        }
    )
    other = service.create_drawing(
        {"name": "Other project", "scope": "project", "project_id": "proj-b"}
    )

    all_ids = {item.id for item in service.list_drawings()}
    assert all_ids == {workspace.id, project.id, focus.id, session.id, other.id}

    project_ids = {item.id for item in service.list_drawings(project_id="proj-a")}
    assert project_ids == {project.id, focus.id, session.id}

    focus_ids = {
        item.id
        for item in service.list_drawings(
            focus_id="focus-1",
            focus_session_ids=["ses-1"],
        )
    }
    assert focus_ids == {focus.id, session.id}

    session_ids = {item.id for item in service.list_drawings(session_id="ses-1")}
    assert session_ids == {session.id}

    drawn = service.draw_on_drawing(
        session.id,
        [{"type": "line", "x1": 0, "y1": 0, "x2": 40, "y2": 40, "color": "#ffffff"}],
    )
    assert len(drawn.shapes) == 1
    preview = service.preview_png(session.id)
    assert preview.startswith(b"\x89PNG")

    renamed = service.update_drawing(session.id, {"name": "Session map"})
    assert renamed.name == "Session map"

    deleted = service.delete_drawing(workspace.id)
    assert deleted["deleted"] is True
    leftover = {item.id for item in service.list_drawings()}
    assert workspace.id not in leftover


def test_project_access_hides_other_projects_and_workspace(tmp_path: Path) -> None:
    service = DrawingsService(tmp_path)
    service.create_drawing({"name": "WS"})
    keep = service.create_drawing({"name": "A", "scope": "project", "project_id": "proj-a"})
    service.create_drawing({"name": "B", "scope": "project", "project_id": "proj-b"})

    visible = service.list_drawings(access_scope="project", access_project_id="proj-a")
    assert [item.id for item in visible] == [keep.id]

    service.assert_write(keep, access_scope="project", access_project_id="proj-a")
    try:
        service.assert_create(
            scope="workspace",
            project_id=None,
            access_scope="project",
            access_project_id="proj-a",
        )
        raise AssertionError("expected access error")
    except DrawingAccessError:
        pass


def test_catalog_marks_current_session_and_attached(tmp_path: Path) -> None:
    service = DrawingsService(tmp_path)
    session = service.create_drawing(
        {"name": "Now", "scope": "session", "project_id": "p", "session_id": "ses-9"}
    )
    note = format_drawings_catalog(
        [session.to_dict()],
        current_session_id="ses-9",
        attached_ids=[mention_token(session.id)],
    )
    assert "this-session" in note
    assert "attached" in note
    assert mention_token(session.id) in note
    assert "draw_on_drawing" in note
