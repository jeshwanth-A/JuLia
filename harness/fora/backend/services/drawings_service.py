"""Local folder store for Fora drawings.

Each drawing lives under user persist:

    user/profiles/local/drawings/{drawing_id}/
      drawing.json
      preview.png

Scope is workspace | project | focus | session. Filters are AND of
project / focus / session, where a missing filter means All.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
import os
import re
import shutil
import struct
import uuid
import zlib
from pathlib import Path
from typing import Any, Iterable, Mapping

from system.kernel.paths import USER_DRAWINGS_ROOT, ensure_canonical_roots


DRAWING_SCOPES = ("workspace", "project", "focus", "session")
SHAPE_TYPES = ("rectangle", "circle", "line", "arrow", "pen", "eraser")
DEFAULT_WIDTH = 860
DEFAULT_HEIGHT = 460
DEFAULT_BACKGROUND = "#0b0b0b"
DEFAULT_COLOR = "#ffffff"
DEFAULT_STROKE = 3
MENTION_PREFIX = "draw:"

_HEX_COLOR = {
    "white": "#ffffff",
    "gray": "#9ca3af",
    "grey": "#9ca3af",
    "red": "#ef4444",
    "orange": "#f97316",
    "yellow": "#eab308",
    "green": "#22c55e",
    "cyan": "#06b6d4",
    "blue": "#3b82f6",
    "purple": "#a855f7",
    "pink": "#ec4899",
    "black": "#111111",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any) -> str:
    return str(value or "").strip()


def _optional_text(value: Any) -> str | None:
    token = _text(value)
    return token or None


def _clamp_int(value: Any, default: int, *, minimum: int = 1, maximum: int = 4096) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(minimum, min(maximum, parsed))


def _num(value: Any, default: float = 0.0) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if math.isfinite(parsed) else default


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _new_id(prefix: str, size: int = 12) -> str:
    return f"{prefix}{uuid.uuid4().hex[:size]}"


def mention_token(drawing_id: str) -> str:
    token = _text(drawing_id)
    if token.startswith(MENTION_PREFIX):
        return token
    return f"{MENTION_PREFIX}{token}"


def parse_mention_token(value: Any) -> str | None:
    token = _text(value).lstrip("@").strip().strip('"')
    if token.startswith(MENTION_PREFIX):
        drawing_id = token[len(MENTION_PREFIX) :].strip()
        return drawing_id or None
    if token.startswith("drw_"):
        return token
    return None


_MENTION_PATTERN = re.compile(r"@" + re.escape(MENTION_PREFIX) + r"\S+|\bdrw_[A-Za-z0-9_-]+")


def text_mentions_drawing(text: Any) -> bool:
    """True when a query names a drawing (`@draw:<id>` or a bare `drw_` id)."""
    return bool(_MENTION_PATTERN.search(_text(text)))


def infer_scope(
    *,
    project_id: str | None = None,
    focus_id: str | None = None,
    session_id: str | None = None,
) -> str:
    if session_id:
        return "session"
    if focus_id:
        return "focus"
    if project_id:
        return "project"
    return "workspace"


def normalize_scope(value: Any, *, fallback: str = "workspace") -> str:
    token = _text(value).lower()
    return token if token in DRAWING_SCOPES else fallback


def _parse_color(value: Any, default: str = DEFAULT_COLOR) -> str:
    token = _text(value).lower()
    if not token:
        return default
    if token in _HEX_COLOR:
        return _HEX_COLOR[token]
    if re.fullmatch(r"#[0-9a-f]{6}", token):
        return token
    if re.fullmatch(r"#[0-9a-f]{3}", token):
        return "#" + "".join(ch * 2 for ch in token[1:])
    return default


def _hex_to_rgba(value: str) -> tuple[int, int, int, int]:
    color = _parse_color(value)
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16), 255


def _point_pair(value: Any) -> tuple[float, float] | None:
    if isinstance(value, Mapping):
        raw_x, raw_y = value.get("x"), value.get("y")
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        raw_x, raw_y = value[0], value[1]
    else:
        return None
    x, y = _num(raw_x, math.nan), _num(raw_y, math.nan)
    if math.isnan(x) or math.isnan(y):
        return None
    return x, y


def normalize_shape(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    kind = _text(raw.get("type") or raw.get("kind")).lower()
    if kind in {"rect", "square"}:
        kind = "rectangle"
    elif kind in {"ellipse", "oval"}:
        kind = "circle"
    if kind not in SHAPE_TYPES:
        return None
    shape: dict[str, Any] = {
        "id": _text(raw.get("id")) or _new_id("shp_", 10),
        "type": kind,
        "color": _parse_color(raw.get("color") or raw.get("stroke") or raw.get("stroke_color")),
        "stroke_width": _clamp_int(
            raw.get("stroke_width") or raw.get("width") or raw.get("strokeWidth"),
            DEFAULT_STROKE,
            minimum=1,
            maximum=64,
        ),
    }
    if kind == "rectangle":
        x = _num(raw.get("x", 0) or 0)
        y = _num(raw.get("y", 0) or 0)
        w = _num(raw.get("w", raw.get("width", 0)) or 0)
        h = _num(raw.get("h", raw.get("height", 0)) or 0)
        if w < 0:
            x += w
            w = abs(w)
        if h < 0:
            y += h
            h = abs(h)
        shape.update({"x": x, "y": y, "w": max(w, 1.0), "h": max(h, 1.0)})
        return shape
    if kind == "circle":
        if raw.get("cx") is not None or raw.get("cy") is not None:
            cx = _num(raw.get("cx", 0) or 0)
            cy = _num(raw.get("cy", 0) or 0)
            rx = _num(raw.get("rx", raw.get("r", raw.get("radius", 0))) or 0)
            ry = _num(raw.get("ry", raw.get("r", raw.get("radius", rx))) or 0)
        else:
            x = _num(raw.get("x", 0) or 0)
            y = _num(raw.get("y", 0) or 0)
            w = _num(raw.get("w", raw.get("width", 0)) or 0)
            h = _num(raw.get("h", raw.get("height", 0)) or 0)
            cx = x + w / 2
            cy = y + h / 2
            rx = abs(w) / 2
            ry = abs(h) / 2
        shape.update({"cx": cx, "cy": cy, "rx": max(rx, 0.5), "ry": max(ry, 0.5)})
        return shape
    if kind in {"line", "arrow"}:
        shape.update(
            {
                "x1": _num(raw.get("x1", 0) or 0),
                "y1": _num(raw.get("y1", 0) or 0),
                "x2": _num(raw.get("x2", 0) or 0),
                "y2": _num(raw.get("y2", 0) or 0),
            }
        )
        return shape
    points: list[list[float]] = []
    raw_points = raw.get("points")
    if isinstance(raw_points, list):
        for item in raw_points:
            pair = _point_pair(item)
            if pair is not None:
                points.append([pair[0], pair[1]])
    shape["points"] = points
    return shape


def normalize_shapes(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    shapes: list[dict[str, Any]] = []
    for item in raw:
        shape = normalize_shape(item)
        if shape is not None:
            shapes.append(shape)
    return shapes


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def encode_rgba_png(width: int, height: int, pixels: bytearray) -> bytes:
    raw = bytearray()
    stride = width * 4
    for row in range(height):
        raw.append(0)
        start = row * stride
        raw.extend(pixels[start : start + stride])
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _png_chunk(b"IEND", b"")
    )


class _Raster:
    def __init__(self, width: int, height: int, background: str) -> None:
        self.width = max(1, width)
        self.height = max(1, height)
        self.background = _hex_to_rgba(background)
        self.pixels = bytearray(self.background * self.width * self.height)

    def _index(self, x: int, y: int) -> int | None:
        if x < 0 or y < 0 or x >= self.width or y >= self.height:
            return None
        return (y * self.width + x) * 4

    def set_pixel(self, x: int, y: int, color: tuple[int, int, int, int]) -> None:
        index = self._index(int(x), int(y))
        if index is None:
            return
        self.pixels[index : index + 4] = bytes(color)

    def fill_disk(self, cx: float, cy: float, radius: float, color: tuple[int, int, int, int]) -> None:
        r = max(0.5, radius)
        r2 = r * r
        min_x = max(0, int(cx - r - 1))
        max_x = min(self.width - 1, int(cx + r + 1))
        min_y = max(0, int(cy - r - 1))
        max_y = min(self.height - 1, int(cy + r + 1))
        for y in range(min_y, max_y + 1):
            for x in range(min_x, max_x + 1):
                if (x - cx) * (x - cx) + (y - cy) * (y - cy) <= r2:
                    self.set_pixel(x, y, color)

    def stroke_line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        width: float,
        color: tuple[int, int, int, int],
    ) -> None:
        radius = max(0.5, width / 2)
        dx = x1 - x0
        dy = y1 - y0
        distance = math.hypot(dx, dy)
        steps = max(1, int(distance) + 1)
        for index in range(steps + 1):
            t = index / steps
            self.fill_disk(x0 + dx * t, y0 + dy * t, radius, color)

    def stroke_rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        width: float,
        color: tuple[int, int, int, int],
    ) -> None:
        self.stroke_line(x, y, x + w, y, width, color)
        self.stroke_line(x + w, y, x + w, y + h, width, color)
        self.stroke_line(x + w, y + h, x, y + h, width, color)
        self.stroke_line(x, y + h, x, y, width, color)

    def stroke_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        width: float,
        color: tuple[int, int, int, int],
    ) -> None:
        radius = max(0.5, width / 2)
        steps = max(24, int(2 * math.pi * max(rx, ry)))
        prev_x = cx + rx
        prev_y = cy
        for index in range(1, steps + 1):
            angle = (2 * math.pi * index) / steps
            x = cx + rx * math.cos(angle)
            y = cy + ry * math.sin(angle)
            self.stroke_line(prev_x, prev_y, x, y, width, color)
            prev_x, prev_y = x, y
        # keep the stroke readable on tiny ellipses
        if max(rx, ry) <= radius:
            self.fill_disk(cx, cy, radius, color)

    def fill_triangle(
        self,
        ax: float,
        ay: float,
        bx: float,
        by: float,
        cx: float,
        cy: float,
        color: tuple[int, int, int, int],
    ) -> None:
        min_x = max(0, int(min(ax, bx, cx)))
        max_x = min(self.width - 1, int(max(ax, bx, cx)))
        min_y = max(0, int(min(ay, by, cy)))
        max_y = min(self.height - 1, int(max(ay, by, cy)))
        denom = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(denom) < 1e-6:
            self.stroke_line(ax, ay, bx, by, 2, color)
            return
        for y in range(min_y, max_y + 1):
            for x in range(min_x, max_x + 1):
                w1 = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / denom
                w2 = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / denom
                w3 = 1 - w1 - w2
                if w1 >= 0 and w2 >= 0 and w3 >= 0:
                    self.set_pixel(x, y, color)

    def stroke_polyline(
        self,
        points: list[list[float]],
        width: float,
        color: tuple[int, int, int, int],
    ) -> None:
        if not points:
            return
        if len(points) == 1:
            self.fill_disk(points[0][0], points[0][1], max(0.5, width / 2), color)
            return
        for index in range(1, len(points)):
            x0, y0 = points[index - 1]
            x1, y1 = points[index]
            self.stroke_line(x0, y0, x1, y1, width, color)

    def draw_arrow(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        width: float,
        color: tuple[int, int, int, int],
    ) -> None:
        self.stroke_line(x1, y1, x2, y2, width, color)
        angle = math.atan2(y2 - y1, x2 - x1)
        head = max(14.0, width * 3.5)
        left_x = x2 - head * math.cos(angle - math.pi / 6)
        left_y = y2 - head * math.sin(angle - math.pi / 6)
        right_x = x2 - head * math.cos(angle + math.pi / 6)
        right_y = y2 - head * math.sin(angle + math.pi / 6)
        self.fill_triangle(x2, y2, left_x, left_y, right_x, right_y, color)

    def paint_shape(self, shape: Mapping[str, Any]) -> None:
        kind = _text(shape.get("type"))
        color = _hex_to_rgba(str(shape.get("color") or DEFAULT_COLOR))
        width = float(shape.get("stroke_width") or DEFAULT_STROKE)
        if kind == "eraser":
            color = self.background
            width = max(width * 4, 16)
        if kind == "rectangle":
            self.stroke_rect(
                float(shape.get("x") or 0),
                float(shape.get("y") or 0),
                float(shape.get("w") or 0),
                float(shape.get("h") or 0),
                width,
                color,
            )
            return
        if kind == "circle":
            self.stroke_ellipse(
                float(shape.get("cx") or 0),
                float(shape.get("cy") or 0),
                float(shape.get("rx") or 0),
                float(shape.get("ry") or 0),
                width,
                color,
            )
            return
        if kind == "line":
            self.stroke_line(
                float(shape.get("x1") or 0),
                float(shape.get("y1") or 0),
                float(shape.get("x2") or 0),
                float(shape.get("y2") or 0),
                width,
                color,
            )
            return
        if kind == "arrow":
            self.draw_arrow(
                float(shape.get("x1") or 0),
                float(shape.get("y1") or 0),
                float(shape.get("x2") or 0),
                float(shape.get("y2") or 0),
                width,
                color,
            )
            return
        if kind in {"pen", "eraser"}:
            points = [
                [float(pair[0]), float(pair[1])]
                for pair in list(shape.get("points") or [])
                if isinstance(pair, (list, tuple)) and len(pair) >= 2
            ]
            self.stroke_polyline(points, width, color)

    def to_png(self) -> bytes:
        return encode_rgba_png(self.width, self.height, self.pixels)


def render_drawing_png(
    *,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    background: str = DEFAULT_BACKGROUND,
    shapes: Iterable[Mapping[str, Any]] | None = None,
) -> bytes:
    canvas = _Raster(width, height, background)
    for shape in shapes or []:
        if isinstance(shape, Mapping):
            canvas.paint_shape(shape)
    return canvas.to_png()


class DrawingAccessError(PermissionError):
    """Raised when access_scope forbids the drawing action."""


class DrawingNotFoundError(KeyError):
    """Raised when a drawing id is missing."""


@dataclass
class DrawingRecord:
    id: str
    name: str
    scope: str = "workspace"
    project_id: str | None = None
    focus_id: str | None = None
    session_id: str | None = None
    pinned: bool = False
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    background: str = DEFAULT_BACKGROUND
    shapes: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "scope": self.scope,
            "project_id": self.project_id,
            "focus_id": self.focus_id,
            "session_id": self.session_id,
            "pinned": self.pinned,
            "width": self.width,
            "height": self.height,
            "background": self.background,
            "shapes": list(self.shapes),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "mention": mention_token(self.id),
            "preview_available": True,
        }

    def matches_filter(
        self,
        *,
        project_id: str | None = None,
        focus_id: str | None = None,
        session_id: str | None = None,
        focus_session_ids: set[str] | None = None,
    ) -> bool:
        if session_id:
            return self.session_id == session_id
        if focus_id:
            if self.focus_id == focus_id:
                return True
            if self.session_id and focus_session_ids and self.session_id in focus_session_ids:
                return True
            return False
        if project_id:
            return self.project_id == project_id
        return True


def drawing_from_dict(raw: Mapping[str, Any]) -> DrawingRecord:
    project_id = _optional_text(raw.get("project_id"))
    focus_id = _optional_text(raw.get("focus_id"))
    session_id = _optional_text(raw.get("session_id"))
    scope = normalize_scope(raw.get("scope"), fallback=infer_scope(
        project_id=project_id,
        focus_id=focus_id,
        session_id=session_id,
    ))
    if scope == "workspace":
        project_id = None
        focus_id = None
        session_id = None
    elif scope == "project":
        focus_id = None
        session_id = None
    elif scope == "focus":
        session_id = None
    now = _utc_now()
    return DrawingRecord(
        id=_text(raw.get("id")) or _new_id("drw_"),
        name=_text(raw.get("name")) or "Tab 1",
        scope=scope,
        project_id=project_id,
        focus_id=focus_id,
        session_id=session_id,
        pinned=bool(raw.get("pinned")),
        width=_clamp_int(raw.get("width"), DEFAULT_WIDTH, minimum=64, maximum=2048),
        height=_clamp_int(raw.get("height"), DEFAULT_HEIGHT, minimum=64, maximum=2048),
        background=_parse_color(raw.get("background"), DEFAULT_BACKGROUND),
        shapes=normalize_shapes(raw.get("shapes")),
        created_at=_text(raw.get("created_at")) or now,
        updated_at=_text(raw.get("updated_at")) or now,
    )


def format_drawings_catalog(
    drawings: Iterable[Mapping[str, Any]],
    *,
    current_session_id: str | None = None,
    attached_ids: Iterable[str] | None = None,
    limit: int = 24,
) -> str:
    rows = [dict(item) for item in drawings if isinstance(item, Mapping)]
    if not rows and not attached_ids:
        return ""
    attached = {parse_mention_token(item) or _text(item) for item in (attached_ids or [])}
    attached.discard("")
    session_token = _optional_text(current_session_id)
    lines = [
        "Fora drawings (local folders; persist until X delete).",
        "Tools: list_drawings, get_drawing, create_drawing, update_drawing, delete_drawing, draw_on_drawing.",
        "Mention with @draw:<id>. Canvas is 860x460. Shapes: rectangle, circle, line, arrow, pen, eraser.",
    ]
    if session_token:
        lines.append(f"Current session: {session_token}")
    shown = 0
    for row in rows:
        drawing_id = _text(row.get("id"))
        if not drawing_id:
            continue
        scope = _text(row.get("scope")) or "workspace"
        name = _text(row.get("name")) or drawing_id
        marker = []
        if session_token and row.get("session_id") == session_token:
            marker.append("this-session")
        if drawing_id in attached or mention_token(drawing_id) in attached:
            marker.append("attached")
        suffix = f" [{' '.join(marker)}]" if marker else ""
        loc = []
        if row.get("project_id"):
            loc.append(f"project={row['project_id']}")
        if row.get("focus_id"):
            loc.append(f"focus={row['focus_id']}")
        if row.get("session_id"):
            loc.append(f"session={row['session_id']}")
        loc_text = f" {' '.join(loc)}" if loc else ""
        lines.append(f"- [{scope}] {name}  id={drawing_id}  @{mention_token(drawing_id)}{loc_text}{suffix}")
        shown += 1
        if shown >= limit:
            extra = len(rows) - shown
            if extra > 0:
                lines.append(f"- … {extra} more (use list_drawings)")
            break
    return "\n".join(lines)


class DrawingsService:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root is not None else USER_DRAWINGS_ROOT
        self.root.mkdir(parents=True, exist_ok=True)

    def _dir(self, drawing_id: str) -> Path:
        if not drawing_id or drawing_id in {".", ".."} or "/" in drawing_id or "\\" in drawing_id:
            raise DrawingNotFoundError(drawing_id)
        folder = self.root / drawing_id
        if folder.resolve().parent != self.root.resolve():
            raise DrawingNotFoundError(drawing_id)
        return folder

    def _json_path(self, drawing_id: str) -> Path:
        return self._dir(drawing_id) / "drawing.json"

    def _preview_path(self, drawing_id: str) -> Path:
        return self._dir(drawing_id) / "preview.png"

    def _write(self, record: DrawingRecord) -> DrawingRecord:
        folder = self._dir(record.id)
        folder.mkdir(parents=True, exist_ok=True)
        record.updated_at = _utc_now()
        if not record.created_at:
            record.created_at = record.updated_at
        payload = record.to_dict()
        png = render_drawing_png(
            width=record.width,
            height=record.height,
            background=record.background,
            shapes=record.shapes,
        )
        _atomic_write_bytes(
            self._json_path(record.id),
            json.dumps(payload, indent=2).encode("utf-8"),
        )
        _atomic_write_bytes(self._preview_path(record.id), png)
        return record

    def _load(self, drawing_id: str) -> DrawingRecord:
        path = self._json_path(drawing_id)
        if not path.is_file():
            raise DrawingNotFoundError(drawing_id)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DrawingNotFoundError(drawing_id) from exc
        if not isinstance(raw, dict):
            raise DrawingNotFoundError(drawing_id)
        record = drawing_from_dict({**raw, "id": drawing_id})
        return record

    def list_drawings(
        self,
        *,
        project_id: str | None = None,
        focus_id: str | None = None,
        session_id: str | None = None,
        focus_session_ids: Iterable[str] | None = None,
        access_scope: str | None = None,
        access_project_id: str | None = None,
    ) -> list[DrawingRecord]:
        if self.root == USER_DRAWINGS_ROOT:
            ensure_canonical_roots()
        self.root.mkdir(parents=True, exist_ok=True)
        focus_set = {token for token in (_text(item) for item in (focus_session_ids or [])) if token}
        rows: list[DrawingRecord] = []
        for child in sorted(self.root.iterdir(), key=lambda path: path.name):
            if not child.is_dir() or not (child / "drawing.json").is_file():
                continue
            try:
                record = self._load(child.name)
            except DrawingNotFoundError:
                continue
            if not record.matches_filter(
                project_id=_optional_text(project_id),
                focus_id=_optional_text(focus_id),
                session_id=_optional_text(session_id),
                focus_session_ids=focus_set or None,
            ):
                continue
            if not self.can_read(
                record,
                access_scope=access_scope,
                access_project_id=access_project_id,
            ):
                continue
            rows.append(record)
        rows.sort(key=lambda item: (item.updated_at, item.name, item.id), reverse=True)
        return rows

    def get_drawing(self, drawing_id: str) -> DrawingRecord:
        token = parse_mention_token(drawing_id) or _text(drawing_id)
        if not token:
            raise DrawingNotFoundError(drawing_id)
        return self._load(token)

    def preview_png(self, drawing_id: str) -> bytes:
        record = self.get_drawing(drawing_id)
        path = self._preview_path(record.id)
        if path.is_file():
            return path.read_bytes()
        return render_drawing_png(
            width=record.width,
            height=record.height,
            background=record.background,
            shapes=record.shapes,
        )

    def create_drawing(self, payload: Mapping[str, Any] | None = None) -> DrawingRecord:
        data = dict(payload or {})
        project_id = _optional_text(data.get("project_id"))
        focus_id = _optional_text(data.get("focus_id"))
        session_id = _optional_text(data.get("session_id"))
        requested_scope = _optional_text(data.get("scope"))
        scope = normalize_scope(
            requested_scope,
            fallback=infer_scope(project_id=project_id, focus_id=focus_id, session_id=session_id),
        )
        if scope == "session" and not session_id:
            raise ValueError("session drawings require session_id")
        if scope == "focus" and not focus_id:
            raise ValueError("focus drawings require focus_id")
        if scope == "project" and not project_id:
            raise ValueError("project drawings require project_id")
        record = drawing_from_dict(
            {
                "id": _new_id("drw_"),
                "name": _text(data.get("name")) or "Tab 1",
                "scope": scope,
                "project_id": project_id,
                "focus_id": focus_id,
                "session_id": session_id,
                "pinned": bool(data.get("pinned")),
                "width": data.get("width", DEFAULT_WIDTH),
                "height": data.get("height", DEFAULT_HEIGHT),
                "background": data.get("background", DEFAULT_BACKGROUND),
                "shapes": data.get("shapes") or [],
            }
        )
        return self._write(record)

    def update_drawing(self, drawing_id: str, payload: Mapping[str, Any] | None = None) -> DrawingRecord:
        record = self.get_drawing(drawing_id)
        data = dict(payload or {})
        if "name" in data:
            name = _text(data.get("name"))
            if name:
                record.name = name
        if "pinned" in data:
            record.pinned = bool(data.get("pinned"))
        if "shapes" in data:
            record.shapes = normalize_shapes(data.get("shapes"))
        if "background" in data:
            record.background = _parse_color(data.get("background"), record.background)
        if "width" in data:
            record.width = _clamp_int(data.get("width"), record.width, minimum=64, maximum=2048)
        if "height" in data:
            record.height = _clamp_int(data.get("height"), record.height, minimum=64, maximum=2048)
        if any(key in data for key in ("scope", "project_id", "focus_id", "session_id")):
            project_id = _optional_text(data.get("project_id")) if "project_id" in data else record.project_id
            focus_id = _optional_text(data.get("focus_id")) if "focus_id" in data else record.focus_id
            session_id = _optional_text(data.get("session_id")) if "session_id" in data else record.session_id
            scope = normalize_scope(
                data.get("scope") if "scope" in data else record.scope,
                fallback=infer_scope(project_id=project_id, focus_id=focus_id, session_id=session_id),
            )
            if scope == "session" and not session_id:
                raise ValueError("session drawings require session_id")
            if scope == "focus" and not focus_id:
                raise ValueError("focus drawings require focus_id")
            if scope == "project" and not project_id:
                raise ValueError("project drawings require project_id")
            record.scope = scope
            record.project_id = None if scope == "workspace" else project_id
            record.focus_id = None if scope in {"workspace", "project"} else focus_id
            record.session_id = session_id if scope == "session" else None
        return self._write(record)

    def delete_drawing(self, drawing_id: str) -> dict[str, Any]:
        record = self.get_drawing(drawing_id)
        folder = self._dir(record.id)
        if folder.is_dir():
            shutil.rmtree(folder)
        return {"id": record.id, "deleted": True}

    def draw_on_drawing(
        self,
        drawing_id: str,
        shapes: Any,
        *,
        replace: bool = False,
        clear: bool = False,
    ) -> DrawingRecord:
        record = self.get_drawing(drawing_id)
        incoming = normalize_shapes(shapes)
        if clear:
            record.shapes = incoming
        elif replace:
            record.shapes = incoming
        else:
            record.shapes.extend(incoming)
        return self._write(record)

    def can_read(
        self,
        record: DrawingRecord,
        *,
        access_scope: str | None,
        access_project_id: str | None,
    ) -> bool:
        if access_scope is None and access_project_id is None:
            return True
        scope = _text(access_scope).lower() or "project"
        if scope == "workspace":
            return True
        project_id = _optional_text(access_project_id)
        if not project_id:
            return False
        return record.project_id == project_id

    def can_write(
        self,
        record: DrawingRecord,
        *,
        access_scope: str | None,
        access_project_id: str | None,
    ) -> bool:
        return self.can_read(
            record,
            access_scope=access_scope,
            access_project_id=access_project_id,
        )

    def assert_write(
        self,
        record: DrawingRecord,
        *,
        access_scope: str | None,
        access_project_id: str | None,
    ) -> None:
        if not self.can_write(
            record,
            access_scope=access_scope,
            access_project_id=access_project_id,
        ):
            raise DrawingAccessError(
                "Drawing is outside the current access scope. "
                "Use workspace access for workspace drawings, or stay inside the current project."
            )

    def assert_create(
        self,
        *,
        scope: str,
        project_id: str | None,
        access_scope: str | None,
        access_project_id: str | None,
    ) -> None:
        gate = _text(access_scope).lower() or "project"
        if gate == "workspace":
            return
        current = _optional_text(access_project_id)
        if scope == "workspace":
            raise DrawingAccessError("Project access cannot create workspace drawings.")
        if not current or project_id != current:
            raise DrawingAccessError("Project access can only create drawings in the current project.")


__all__ = [
    "DEFAULT_BACKGROUND",
    "DEFAULT_HEIGHT",
    "DEFAULT_WIDTH",
    "DRAWING_SCOPES",
    "DrawingAccessError",
    "DrawingNotFoundError",
    "DrawingRecord",
    "DrawingsService",
    "format_drawings_catalog",
    "text_mentions_drawing",
    "infer_scope",
    "mention_token",
    "normalize_shape",
    "normalize_shapes",
    "parse_mention_token",
    "render_drawing_png",
]
