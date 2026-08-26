"""Builtin tools for CRUD + shape drawing on persisted Fora drawings."""

from __future__ import annotations

from typing import Any, Dict, Mapping

from harness.fora.backend.services.drawings_service import (
    DrawingAccessError,
    DrawingNotFoundError,
    DrawingsService,
    infer_scope,
    normalize_shapes,
    parse_mention_token,
)
from tools.contracts import ParamSchema, ToolDefinition


def _text(value: Any) -> str:
    return str(value or "").strip()


def _optional(value: Any) -> str | None:
    token = _text(value)
    return token or None


def _service() -> DrawingsService:
    return DrawingsService()


def _drawing_id(args: Mapping[str, Any]) -> str:
    token = parse_mention_token(args.get("drawing_id") or args.get("id")) or _text(
        args.get("drawing_id") or args.get("id")
    )
    if not token:
        raise ValueError("Missing required parameter: drawing_id")
    return token


_DRAWING_SHAPE_ITEM_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "description": "One vector shape on the drawing canvas.",
    "properties": {
        "type": {
            "type": "string",
            "enum": ["rectangle", "circle", "line", "arrow", "pen", "eraser"],
        },
        "x": {"type": "number"},
        "y": {"type": "number"},
        "w": {"type": "number"},
        "h": {"type": "number"},
        "cx": {"type": "number"},
        "cy": {"type": "number"},
        "rx": {"type": "number"},
        "ry": {"type": "number"},
        "x1": {"type": "number"},
        "y1": {"type": "number"},
        "x2": {"type": "number"},
        "y2": {"type": "number"},
        "points": {
            "type": "array",
            "items": {
                "type": "array",
                "items": {"type": "number"},
            },
        },
        "color": {"type": "string"},
        "stroke_width": {"type": "integer"},
    },
    "required": ["type"],
}


def _access(args: Mapping[str, Any], manager: Any) -> tuple[str, str | None]:
    access_scope = _optional(args.get("access_scope")) or _optional(
        getattr(manager, "_bound_access_scope", None)
    ) or "project"
    project_id = _optional(args.get("project_id")) or _optional(getattr(manager, "project_id", None))
    return access_scope, project_id


def register_drawing_tools(manager: Any) -> None:
    service = _service()

    def handle_list(args: Dict[str, Any]) -> Dict[str, Any]:
        access_scope, access_project_id = _access(args, manager)
        drawings = service.list_drawings(
            project_id=_optional(args.get("project_id")),
            focus_id=_optional(args.get("focus_id")),
            session_id=_optional(args.get("session_id")),
            access_scope=access_scope,
            access_project_id=access_project_id,
        )
        return {
            "drawings": [item.to_dict() for item in drawings],
            "count": len(drawings),
            "access_scope": access_scope,
        }

    def handle_get(args: Dict[str, Any]) -> Dict[str, Any]:
        access_scope, access_project_id = _access(args, manager)
        try:
            record = service.get_drawing(_drawing_id(args))
        except DrawingNotFoundError as exc:
            raise KeyError(f"Unknown drawing '{exc}'") from exc
        if not service.can_read(
            record,
            access_scope=access_scope,
            access_project_id=access_project_id,
        ):
            raise DrawingAccessError("Drawing is outside the current access scope.")
        payload = record.to_dict()
        payload["canvas"] = {"width": record.width, "height": record.height, "background": record.background}
        return payload

    def handle_create(args: Dict[str, Any]) -> Dict[str, Any]:
        access_scope, access_project_id = _access(args, manager)
        project_id = _optional(args.get("project_id")) or access_project_id
        focus_id = _optional(args.get("focus_id"))
        session_id = _optional(args.get("session_id"))
        scope = _optional(args.get("scope")) or infer_scope(
            project_id=project_id,
            focus_id=focus_id,
            session_id=session_id,
        )
        service.assert_create(
            scope=scope,
            project_id=project_id,
            access_scope=access_scope,
            access_project_id=access_project_id,
        )
        record = service.create_drawing(
            {
                "name": _text(args.get("name")) or "Tab 1",
                "scope": scope,
                "project_id": project_id,
                "focus_id": focus_id,
                "session_id": session_id,
                "shapes": args.get("shapes") or [],
            }
        )
        return record.to_dict()

    def handle_update(args: Dict[str, Any]) -> Dict[str, Any]:
        access_scope, access_project_id = _access(args, manager)
        try:
            record = service.get_drawing(_drawing_id(args))
        except DrawingNotFoundError as exc:
            raise KeyError(f"Unknown drawing '{exc}'") from exc
        service.assert_write(
            record,
            access_scope=access_scope,
            access_project_id=access_project_id,
        )
        patch: Dict[str, Any] = {}
        for key in ("name", "pinned", "scope", "project_id", "focus_id", "session_id", "shapes"):
            if key in args:
                patch[key] = args.get(key)
        return service.update_drawing(record.id, patch).to_dict()

    def handle_delete(args: Dict[str, Any]) -> Dict[str, Any]:
        access_scope, access_project_id = _access(args, manager)
        try:
            record = service.get_drawing(_drawing_id(args))
        except DrawingNotFoundError as exc:
            raise KeyError(f"Unknown drawing '{exc}'") from exc
        service.assert_write(
            record,
            access_scope=access_scope,
            access_project_id=access_project_id,
        )
        return service.delete_drawing(record.id)

    def handle_draw(args: Dict[str, Any]) -> Dict[str, Any]:
        access_scope, access_project_id = _access(args, manager)
        try:
            record = service.get_drawing(_drawing_id(args))
        except DrawingNotFoundError as exc:
            raise KeyError(f"Unknown drawing '{exc}'") from exc
        service.assert_write(
            record,
            access_scope=access_scope,
            access_project_id=access_project_id,
        )
        incoming = args.get("shapes")
        if incoming is None and any(key in args for key in ("type", "kind", "x", "x1", "points")):
            incoming = [args]
        shapes = normalize_shapes(incoming)
        if not shapes and not bool(args.get("clear")):
            raise ValueError("draw_on_drawing needs shapes (rectangle, circle, line, arrow, pen, eraser).")
        updated = service.draw_on_drawing(
            record.id,
            shapes,
            replace=bool(args.get("replace")),
            clear=bool(args.get("clear")),
        )
        payload = updated.to_dict()
        payload["added"] = len(shapes)
        return payload

    manager.register(
        ToolDefinition(
            name="list_drawings",
            description=(
                "List persisted Fora drawings. Scope is workspace, project, focus, or session. "
                "Project access only sees drawings in the current project."
            ),
            parameters={
                "project_id": ParamSchema(type="string", description="Filter by project"),
                "focus_id": ParamSchema(type="string", description="Filter by focus"),
                "session_id": ParamSchema(type="string", description="Filter by session"),
            },
            handler=handle_list,
            category="drawings",
        )
    )
    manager.register(
        ToolDefinition(
            name="get_drawing",
            description="Read one drawing: name, scope, and vector shapes with coordinates.",
            parameters={
                "drawing_id": ParamSchema(
                    type="string",
                    description="Drawing id or draw:<id> mention",
                    required=True,
                ),
            },
            handler=handle_get,
            category="drawings",
        )
    )
    manager.register(
        ToolDefinition(
            name="create_drawing",
            description=(
                "Create a persisted drawing tab. Omit scope to infer from project_id / "
                "focus_id / session_id. Canvas is 860x460, origin top-left."
            ),
            parameters={
                "name": ParamSchema(type="string", description="Tab name"),
                "scope": ParamSchema(
                    type="string",
                    enum=["workspace", "project", "focus", "session"],
                    description="Owning level",
                ),
                "project_id": ParamSchema(type="string"),
                "focus_id": ParamSchema(type="string"),
                "session_id": ParamSchema(type="string"),
                "shapes": ParamSchema(
                    type="array",
                    description="Optional initial shapes",
                    items=_DRAWING_SHAPE_ITEM_SCHEMA,
                ),
            },
            handler=handle_create,
            category="drawings",
        )
    )
    manager.register(
        ToolDefinition(
            name="update_drawing",
            description="Rename, pin, move scope, or replace the shape list of a drawing.",
            parameters={
                "drawing_id": ParamSchema(type="string", required=True),
                "name": ParamSchema(type="string"),
                "pinned": ParamSchema(type="boolean"),
                "scope": ParamSchema(type="string", enum=["workspace", "project", "focus", "session"]),
                "project_id": ParamSchema(type="string"),
                "focus_id": ParamSchema(type="string"),
                "session_id": ParamSchema(type="string"),
                "shapes": ParamSchema(type="array", items=_DRAWING_SHAPE_ITEM_SCHEMA),
            },
            handler=handle_update,
            category="drawings",
        )
    )
    manager.register(
        ToolDefinition(
            name="delete_drawing",
            description="Delete a drawing folder. Same as the tab X. Pinned drawings can still be deleted by the agent.",
            parameters={
                "drawing_id": ParamSchema(type="string", required=True),
            },
            handler=handle_delete,
            category="drawings",
        )
    )
    manager.register(
        ToolDefinition(
            name="draw_on_drawing",
            description=(
                "Draw shapes onto a persisted drawing. Coordinates are pixels on an 860x460 canvas "
                "(origin top-left). Shape types: rectangle {x,y,w,h}, circle {cx,cy,rx,ry}, "
                "line/arrow {x1,y1,x2,y2}, pen/eraser {points:[[x,y],...]}. "
                "color is #rrggbb. stroke_width default 3. Use clear=true to wipe first."
            ),
            parameters={
                "drawing_id": ParamSchema(type="string", required=True),
                "shapes": ParamSchema(
                    type="array",
                    description="Shapes to add. Each needs type plus coordinates.",
                    items=_DRAWING_SHAPE_ITEM_SCHEMA,
                ),
                "replace": ParamSchema(
                    type="boolean",
                    description="Replace all shapes instead of appending",
                    default=False,
                ),
                "clear": ParamSchema(
                    type="boolean",
                    description="Clear the canvas before adding shapes",
                    default=False,
                ),
            },
            handler=handle_draw,
            category="drawings",
        )
    )
