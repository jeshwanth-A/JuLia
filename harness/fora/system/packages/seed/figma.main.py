"""Figma plugin. Combines Figma Cloud REST API + Live Browser Plugin Bridge for canvas editing."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

_ADDED: List[str] = []

_PLUGIN_SETTINGS_KEY = "figma"
_DEFAULT_BASE_URL = "https://api.figma.com"
_TIMEOUT_SECONDS = 20


def _text(value: Any) -> str:
    return str(value or "").strip()


def _settings_get(manager: Any, key: str, default: Any = "") -> Any:
    registry = getattr(manager, "settings_registry", None)
    if registry is not None and hasattr(registry, "get"):
        try:
            return registry.get(f"plugin.{_PLUGIN_SETTINGS_KEY}.{key}", default)
        except Exception:
            return default
    plugin_manager = getattr(manager, "plugin_manager", None)
    getter = getattr(plugin_manager, "get_setting", None)
    if callable(getter):
        try:
            return getter(f"plugin.{_PLUGIN_SETTINGS_KEY}.{key}", default)
        except Exception:
            return default
    return default


def _timeout(manager: Any) -> float:
    try:
        return max(5.0, min(120.0, float(_settings_get(manager, "timeout_seconds", _TIMEOUT_SECONDS))))
    except Exception:
        return float(_TIMEOUT_SECONDS)


def _extract_file_key(raw_input: str) -> str:
    token = _text(raw_input)
    if not token:
        return ""
    match = re.search(r"figma\.com/(?:design|file|board)/([a-zA-Z0-9_-]+)", token)
    if match:
        return match.group(1)
    return token.split("?")[0].split("/")[0].strip()


def _remember_file_key(manager: Any, key: str) -> None:
    token = _extract_file_key(key)
    if not token or manager is None:
        return
    current = _extract_file_key(_text(_settings_get(manager, "default_file_key", "")))
    if current == token:
        return
    registry = getattr(manager, "settings_registry", None)
    setter = getattr(registry, "set", None)
    if not callable(setter):
        plugin_manager = getattr(manager, "plugin_manager", None)
        setter = getattr(plugin_manager, "set_setting", None)
    if not callable(setter):
        return
    try:
        setter("plugin.figma.default_file_key", token)
    except Exception:
        pass


def _live_file_key(manager: Any = None) -> str:
    bridge = _get_bridge()
    if bridge is None:
        return ""
    key = _extract_file_key(_text(getattr(bridge, "latest_file_key", "")))
    if key:
        _remember_file_key(manager, key)
        return key
    selection = getattr(bridge, "latest_selection", None) or {}
    if isinstance(selection, dict):
        key = _extract_file_key(_text(selection.get("file_key") or selection.get("fileKey")))
        if key:
            _remember_file_key(manager, key)
            return key
    if getattr(bridge, "is_connected", False):
        try:
            info = bridge.send_command_sync("get_file_info", {}, timeout=5.0)
            if isinstance(info, dict):
                key = _extract_file_key(_text(info.get("file_key") or info.get("fileKey")))
                if key:
                    _remember_file_key(manager, key)
                    return key
        except Exception:
            pass
    return ""


def _resolve_file_key(args: Dict[str, Any], manager: Any) -> str:
    raw = _text(args.get("file_key")) or _text(args.get("url"))
    key = _extract_file_key(raw)
    if key:
        return key
    key = _live_file_key(manager)
    if key:
        return key
    key = _extract_file_key(_text(_settings_get(manager, "default_file_key", "")))
    if key:
        return key
    raise ValueError(
        "No Figma file key yet. Re-run Fora Bridge on the open file so it sends file_key, "
        "or set default_file_key in Plugins > Figma. "
        "Do not ask the user to paste a file URL in chat unless the bridge is disconnected."
    )


def _extract_node_ids(raw: Any) -> str:
    text = _text(raw)
    if not text:
        return ""
    text = urllib.parse.unquote(text)
    if "node-id=" in text:
        match = re.search(r"node-id=([^&]+)", text)
        if match:
            text = urllib.parse.unquote(match.group(1))
    return text.replace("-", ":") if ":" not in text and "-" in text else text


def _get_bridge():
    try:
        from harness.fora.backend.routers.figma_bridge import FigmaBridgeManager
        return FigmaBridgeManager.get_instance()
    except Exception:
        return None


def _request(
    manager: Any,
    method: str,
    path: str,
    *,
    query: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
    raw_base: str = "",
) -> Any:
    token = _text(_settings_get(manager, "token", ""))
    if not token:
        raise RuntimeError(
            "Figma token is not set in Plugins (right rail) > Figma. "
            "Paste a Personal Access Token (starts with figd_) there. "
            "Do not ask the user to paste the token in chat."
        )
    base = _text(raw_base) or _text(_settings_get(manager, "base_url", _DEFAULT_BASE_URL)) or _DEFAULT_BASE_URL
    base = base.rstrip("/")
    url = f"{base}{path}"
    if query:
        flat = {k: v for k, v in query.items() if v not in (None, "")}
        if flat:
            encoded = urllib.parse.urlencode({k: str(v) for k, v in flat.items()}, doseq=True)
            url = f"{url}?{encoded}"
    data: Optional[bytes] = None
    headers = {
        "Accept": "*/*",
        "User-Agent": "JuLia-Figma-Plugin/1.0",
    }
    if token.startswith("figd_"):
        headers["X-Figma-Token"] = token
    else:
        headers["Authorization"] = f"Bearer {token}" if not token.startswith("Bearer ") else token
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=_timeout(manager)) as response:
            payload = response.read()
            if not payload:
                return {}
            try:
                return json.loads(payload.decode("utf-8"))
            except Exception:
                return {"raw": payload.decode("utf-8", errors="ignore")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:2000]
        try:
            parsed = json.loads(detail or "{}")
            message = _text(parsed.get("err")) or _text(parsed.get("message")) or f"HTTP {exc.code}"
        except Exception:
            message = f"HTTP {exc.code}: {detail[:300]}"
        raise RuntimeError(f"Figma {method.upper()} {path} failed: {message}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Figma request failed: {exc.reason}") from exc


def _require(args: Dict[str, Any], *names: str) -> None:
    missing = [name for name in names if not _text(args.get(name))]
    if missing:
        raise ValueError(f"Missing required parameter(s): {', '.join(missing)}")


def register(tool_registry: Any) -> None:
    manager = getattr(tool_registry, "manager", tool_registry)
    before = set(getattr(manager, "registry", {}).keys())

    try:
        from tools.contracts import ParamSchema, ToolDefinition
    except ImportError:  # pragma: no cover - package import fallback
        from harness.fora.tools.contracts import ParamSchema, ToolDefinition

    def s(desc: str, required: bool = False, default: Any = None) -> ParamSchema:
        return ParamSchema(type="string", description=desc, required=required, default=default)

    def i(desc: str, default: Any = None) -> ParamSchema:
        return ParamSchema(type="integer", description=desc, default=default)

    def n(desc: str, default: Any = None) -> ParamSchema:
        return ParamSchema(type="number", description=desc, default=default)

    def b(desc: str, default: Any = False) -> ParamSchema:
        return ParamSchema(type="boolean", description=desc, default=default)

    def _file_params(extra: Optional[Dict[str, ParamSchema]] = None) -> Dict[str, ParamSchema]:
        params: Dict[str, ParamSchema] = {
            "file_key": s(
                "LEAVE EMPTY. Filled from the connected Fora Bridge file or Plugins > Figma default. "
                "Do not ask the human for a URL or key."
            ),
        }
        if extra:
            params.update(extra)
        return params

    # --- Live Bridge / Canvas Edit Handlers ---

    def h_get_selection(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if bridge and bridge.is_connected:
            return bridge.send_command_sync("get_selection", args)
        if bridge and bridge.latest_selection:
            return {"source": "cached_live_selection", "selection": bridge.latest_selection}
        raise RuntimeError(
            "Figma Live Plugin is not connected. Open your design in Figma web and start the 'Fora Bridge' plugin."
        )

    def h_edit_node(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if not bridge or not bridge.is_connected:
            raise RuntimeError("Figma Live Plugin is not connected. Open your design and start 'Fora Bridge' plugin to edit canvas.")
        _require(args, "node_id")
        return bridge.send_command_sync("edit_node", args)

    def h_create_frame(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if not bridge or not bridge.is_connected:
            raise RuntimeError("Figma Live Plugin is not connected. Open your design and start 'Fora Bridge' plugin to create frames.")
        return bridge.send_command_sync("create_frame", args)

    def h_create_text(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if not bridge or not bridge.is_connected:
            raise RuntimeError("Figma Live Plugin is not connected. Open your design and start 'Fora Bridge' plugin to create text.")
        _require(args, "text")
        return bridge.send_command_sync("create_text", args)

    def h_create_shape(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if not bridge or not bridge.is_connected:
            raise RuntimeError("Figma Live Plugin is not connected. Open your design and start 'Fora Bridge' plugin to create shapes.")
        return bridge.send_command_sync("create_shape", args)

    def h_delete_node(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if not bridge or not bridge.is_connected:
            raise RuntimeError("Figma Live Plugin is not connected. Open your design and start 'Fora Bridge' plugin to delete nodes.")
        _require(args, "node_id")
        return bridge.send_command_sync("delete_node", args)

    def h_execute_code(args: Dict[str, Any]) -> Dict[str, Any]:
        bridge = _get_bridge()
        if not bridge or not bridge.is_connected:
            raise RuntimeError("Figma Live Plugin is not connected. Open your design and start 'Fora Bridge' plugin to execute code.")
        _require(args, "code")
        return bridge.send_command_sync("execute_code", args)

    # --- Cloud REST API Handlers ---

    def h_status(args: Dict[str, Any]) -> Dict[str, Any]:
        token = _text(_settings_get(manager, "token", ""))
        live = _live_file_key(manager)
        default_key = _extract_file_key(_text(_settings_get(manager, "default_file_key", "")))
        bridge = _get_bridge()
        resolved = live or default_key
        if resolved:
            next_step = "Call figma_get_comments with no file_key. Do not ask the user for a URL."
        else:
            next_step = (
                "file_key is empty until Fora Bridge is reloaded with enablePrivatePluginApi. "
                "Tell the user to close the plugin and run Fora Bridge again "
                "(Plugins > Development). Do not skip comments or ask for house edits."
            )
        return {
            "token_configured": bool(token),
            "bridge_connected": bool(bridge and getattr(bridge, "is_connected", False)),
            "live_file_key": live,
            "default_file_key": default_key,
            "resolved_file_key": resolved,
            "comments": next_step,
        }

    def h_get_me(args: Dict[str, Any]) -> Dict[str, Any]:
        return _request(manager, "GET", "/v1/me")

    def h_get_file(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        query: Dict[str, Any] = {}
        if _text(args.get("version")):
            query["version"] = _text(args.get("version"))
        if args.get("depth") is not None:
            query["depth"] = int(args.get("depth"))
        if _text(args.get("ids")):
            query["ids"] = _extract_node_ids(args.get("ids"))
        if _text(args.get("geometry")):
            query["geometry"] = _text(args.get("geometry"))
        if _text(args.get("plugin_data")):
            query["plugin_data"] = _text(args.get("plugin_data"))
        if _text(args.get("branch_data")):
            query["branch_data"] = _text(args.get("branch_data"))
        return _request(manager, "GET", f"/v1/files/{file_key}", query=query)

    def h_get_file_nodes(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        _require(args, "ids")
        query: Dict[str, Any] = {
            "ids": _extract_node_ids(args.get("ids")),
        }
        if args.get("depth") is not None:
            query["depth"] = int(args.get("depth"))
        if _text(args.get("version")):
            query["version"] = _text(args.get("version"))
        if _text(args.get("geometry")):
            query["geometry"] = _text(args.get("geometry"))
        if _text(args.get("plugin_data")):
            query["plugin_data"] = _text(args.get("plugin_data"))
        return _request(manager, "GET", f"/v1/files/{file_key}/nodes", query=query)

    def h_get_images(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        _require(args, "ids")
        query: Dict[str, Any] = {
            "ids": _extract_node_ids(args.get("ids")),
            "format": _text(args.get("format")) or "png",
            "scale": args.get("scale", 2),
        }
        if _text(args.get("svg_include_id")):
            query["svg_include_id"] = _text(args.get("svg_include_id"))
        if _text(args.get("svg_simplify_stroke")):
            query["svg_simplify_stroke"] = _text(args.get("svg_simplify_stroke"))
        if _text(args.get("use_absolute_bounds")):
            query["use_absolute_bounds"] = _text(args.get("use_absolute_bounds"))
        return _request(manager, "GET", f"/v1/images/{file_key}", query=query)

    def h_get_image_fills(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        return _request(manager, "GET", f"/v1/files/{file_key}/images")

    def h_get_comments(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        payload = _request(manager, "GET", f"/v1/files/{file_key}/comments")
        if isinstance(payload, dict):
            payload.setdefault("file_key", file_key)
            return payload
        return {"file_key": file_key, "comments": payload}

    def h_post_comment(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        _require(args, "message")
        body: Dict[str, Any] = {
            "message": str(args.get("message")),
        }
        if _text(args.get("comment_id")):
            body["comment_id"] = _text(args.get("comment_id"))
        if _text(args.get("node_id")):
            body["client_meta"] = {"node_id": _extract_node_ids(args.get("node_id"))}
        payload = _request(manager, "POST", f"/v1/files/{file_key}/comments", body=body)
        if isinstance(payload, dict):
            payload.setdefault("file_key", file_key)
            return payload
        return {"file_key": file_key, "comment": payload}

    def h_get_components(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        return _request(manager, "GET", f"/v1/files/{file_key}/components")

    def h_get_styles(args: Dict[str, Any]) -> Dict[str, Any]:
        file_key = _resolve_file_key(args, manager)
        return _request(manager, "GET", f"/v1/files/{file_key}/styles")

    specs = [
        # --- Live Canvas Edit & Inspection Tools ---
        ("figma_status",
         "Check Figma setup: whether the Plugins-tab PAT is saved, whether Fora Bridge is connected, and the live file_key. Call this instead of asking the human for a token or URL.",
         {}, h_status),
        ("figma_get_selection",
         "Get live selected canvas node(s) from the active Figma tab. Does not include native Comment Tool pins (C shortcut) — those are not layers; use figma_get_comments.",
         {}, h_get_selection),
        ("figma_edit_node", "Modify properties of a node/frame on live canvas (name, text, fills/colors, size, padding, layoutMode, cornerRadius).",
         {
             "node_id": s("Node ID to modify (required)", required=True),
             "name": s("New layer name"),
             "text": s("New text content (for text nodes)"),
             "fill_color": s("Hex color or rgb/rgba (e.g. '#3b82f6')"),
             "stroke_color": s("Hex stroke color"),
             "stroke_weight": n("Stroke border width"),
             "width": n("New width in px"),
             "height": n("New height in px"),
             "corner_radius": n("Border corner radius in px"),
             "opacity": n("Opacity 0.0 - 1.0"),
             "layout_mode": s("Auto-layout direction: 'HORIZONTAL'|'VERTICAL'|'NONE'"),
             "item_spacing": n("Auto-layout item spacing/gap in px"),
             "padding_left": n("Padding left"),
             "padding_right": n("Padding right"),
             "padding_top": n("Padding top"),
             "padding_bottom": n("Padding bottom"),
         }, h_edit_node),
        ("figma_create_frame", "Create a new frame or card on the live Figma canvas.",
         {
             "name": s("Frame name", default="New Frame"),
             "width": n("Width in px", default=300),
             "height": n("Height in px", default=200),
             "x": n("X coordinate on canvas"),
             "y": n("Y coordinate on canvas"),
             "fill_color": s("Hex background color (e.g. '#ffffff' or '#18181b')"),
             "corner_radius": n("Corner radius in px"),
             "layout_mode": s("Auto-layout direction: 'HORIZONTAL'|'VERTICAL'|'NONE'"),
             "item_spacing": n("Auto-layout spacing in px"),
             "padding": n("Uniform padding in px"),
             "parent_id": s("Optional parent frame ID to nest inside"),
         }, h_create_frame),
        ("figma_create_text", "Create a text layer on the live Figma canvas with automatic font loading.",
         {
             "text": s("Text string to insert (required)", required=True),
             "font_size": n("Font size in px", default=16),
             "font_weight": s("Font weight: 'Regular'|'Medium'|'Bold'", default="Regular"),
             "color": s("Hex text color (e.g. '#000000' or '#ffffff')"),
             "x": n("X coordinate"),
             "y": n("Y coordinate"),
             "parent_id": s("Optional parent frame ID to append into"),
         }, h_create_text),
        ("figma_create_shape", "Create a shape (rectangle, ellipse, line) on the live Figma canvas.",
         {
             "shape_type": s("Shape: 'RECTANGLE'|'ELLIPSE'|'LINE'", default="RECTANGLE"),
             "width": n("Width in px", default=100),
             "height": n("Height in px", default=100),
             "fill_color": s("Hex fill color"),
             "x": n("X coordinate"),
             "y": n("Y coordinate"),
             "parent_id": s("Optional parent frame ID"),
         }, h_create_shape),
        ("figma_delete_node", "Delete a layer/frame from the live Figma canvas.",
         {"node_id": s("Node ID to delete (required)", required=True)}, h_delete_node),
        ("figma_execute_code", "Execute custom JavaScript code directly in the Figma Plugin runtime sandbox.",
         {"code": s("JavaScript code to run in Figma Plugin context (required)", required=True)}, h_execute_code),

        # --- Cloud REST API Tools ---
        ("figma_get_me", "Verify token and get authenticated Figma user details (name, email, avatar).",
         {}, h_get_me),
        ("figma_get_file", "Get complete Figma file document tree, canvas pages, and layer hierarchies.",
         _file_params({
             "depth": i("Traversal depth limit (1 = top level pages/frames)"),
             "ids": s("Comma-separated node IDs to filter root tree"),
             "geometry": s("Include vector geometry (paths)"),
             "version": s("File version ID"),
         }), h_get_file),
        ("figma_get_file_nodes", "Get specific Figma nodes/layers by ID with full layout and styling properties.",
         _file_params({
             "ids": s("Comma-separated node IDs (required, e.g. '1:2,3:4')", required=True),
             "depth": i("Depth of child traversal"),
             "geometry": s("Include geometry paths"),
         }), h_get_file_nodes),
        ("figma_get_images", "Render Figma nodes/frames as PNG, SVG, JPG, or PDF image URLs for visual inspection.",
         _file_params({
             "ids": s("Comma-separated node IDs to render (required)", required=True),
             "format": s("png|svg|jpg|pdf (default png)"),
             "scale": i("Image render scale factor 1-4 (default 2)", 2),
             "svg_include_id": s("Include id attributes in SVG (true/false)"),
         }), h_get_images),
        ("figma_get_image_fills", "Get download URLs for all raster images used as fills inside the Figma file.",
         _file_params(), h_get_image_fills),
        ("figma_get_comments",
         "List native Figma Comment Tool pins (C shortcut). Call with NO file_key — PAT is already in Plugins (right rail), file_key comes from Fora Bridge. NEVER ask the human for a token or figma.com URL unless this tool errors. Pins are not canvas layers; do not inspect the layer tree.",
         _file_params(), h_get_comments),
        ("figma_post_comment",
         "Post a native Figma comment pin. Call with message only — PAT is in Plugins, file_key from Fora Bridge. NEVER ask the human for a token or URL unless this tool errors.",
         _file_params({
             "message": s("Comment text (required)", required=True),
             "node_id": s("Optional node ID to pin the comment onto"),
             "comment_id": s("Optional parent comment ID for replies"),
         }), h_post_comment),
        ("figma_get_components", "List published component definitions and component sets in the file.",
         _file_params(), h_get_components),
        ("figma_get_styles", "List color, text, grid, and effect styles defined in the file.",
         _file_params(), h_get_styles),
    ]

    for name, desc, params, handler in specs:
        manager.register(ToolDefinition(
            name=name,
            description=desc,
            parameters=params,
            handler=handler,
            category="figma",
        ))

    global _ADDED
    _ADDED = sorted(set(getattr(manager, "registry", {}).keys()) - before)


def unregister(tool_registry: Any) -> None:
    manager = getattr(tool_registry, "manager", tool_registry)
    global _ADDED
    for name in list(_ADDED):
        try:
            manager.unregister(name)
        except Exception:
            pass
    _ADDED = []
