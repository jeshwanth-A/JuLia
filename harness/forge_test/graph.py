"""Tidy tree layout for runtime.nodes (edges from boss_id / parent)."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

DETAIL_KEYS = ("id", "role", "status", "heading", "summary", "charter", "artifacts")
PARENT_KEYS = ("boss_id", "parent", "parent_id", "parentId")
CARD_W = 196
CARD_H = 108
GAP_X = 22
GAP_Y = 52
PAD = 24


def parent_id_of(node: Mapping[str, Any]) -> str | None:
    for key in PARENT_KEYS:
        value = node.get(key)
        if value:
            token = str(value).strip()
            if token:
                return token
    return None


def _as_nodes(nodes: Iterable[Mapping[str, Any]] | None) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for item in nodes or []:
        if not isinstance(item, Mapping):
            continue
        node = dict(item)
        ident = str(node.get("id") or "").strip()
        if not ident:
            continue
        node["id"] = ident
        out.append(node)
    return out


def _depths(nodes: List[Dict[str, Any]]) -> Dict[str, int]:
    by_id = {node["id"]: node for node in nodes}
    memo: Dict[str, int] = {}

    def walk(ident: str, seen: set[str]) -> int:
        if ident in memo:
            return memo[ident]
        if ident in seen:
            return 0
        node = by_id.get(ident)
        if node is None:
            return 0
        parent = parent_id_of(node)
        if not parent or parent not in by_id:
            memo[ident] = 0
            return 0
        depth = walk(parent, seen | {ident}) + 1
        memo[ident] = depth
        return depth

    for node in nodes:
        walk(node["id"], set())
    return memo


def _kids(items: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    ids = {node["id"] for node in items}
    children: Dict[str, List[str]] = {node["id"]: [] for node in items}
    for node in items:
        parent = parent_id_of(node)
        if parent and parent in ids:
            children[parent].append(node["id"])
    return children


def _subtree_width(
    ident: str,
    children: Dict[str, List[str]],
    memo: Dict[str, int],
    visiting: set[str] | None = None,
) -> int:
    if ident in memo:
        return memo[ident]
    visiting = set() if visiting is None else visiting
    if ident in visiting:
        return CARD_W
    kids = children.get(ident) or []
    if not kids:
        memo[ident] = CARD_W
        return CARD_W
    visiting.add(ident)
    total = sum(_subtree_width(kid, children, memo, visiting) for kid in kids) + GAP_X * (len(kids) - 1)
    visiting.discard(ident)
    memo[ident] = max(CARD_W, total)
    return memo[ident]


def _place(
    ident: str,
    left: int,
    top: int,
    by_id: Dict[str, Dict[str, Any]],
    children: Dict[str, List[str]],
    widths: Dict[str, int],
    placed: List[Dict[str, Any]],
) -> None:
    node = by_id[ident]
    span = widths[ident]
    leftover = {
        key: value
        for key, value in node.items()
        if key not in DETAIL_KEYS and key not in PARENT_KEYS
    }
    title = str(node.get("heading") or "")
    if title == ident:
        title = ""
    placed.append(
        {
            "id": ident,
            "x": left + max(0, (span - CARD_W) // 2),
            "y": top,
            "w": CARD_W,
            "h": CARD_H,
            "role": node.get("role"),
            "status": node.get("status"),
            "heading": ident,
            "title": title,
            "summary": node.get("summary") or "",
            "charter": node.get("charter") or "",
            "artifacts": node.get("artifacts") if "artifacts" in node else None,
            "parent_id": parent_id_of(node),
            "fields": dict(node),
            "leftover": leftover,
        }
    )
    cursor = left
    for kid in children.get(ident) or []:
        kid_w = widths[kid]
        _place(kid, cursor, top + CARD_H + GAP_Y, by_id, children, widths, placed)
        cursor += kid_w + GAP_X


def layout_graph(
    nodes: Iterable[Mapping[str, Any]] | None,
    *,
    width: int = 960,
    height: int = 640,
    padding: int = PAD,
) -> Dict[str, Any]:
    """Place each parent centered above its children. Pane may be smaller; board scrolls."""
    items = _as_nodes(nodes)
    width = max(int(width), 160)
    height = max(int(height), 160)
    padding = max(int(padding), 8)
    edges: List[Dict[str, str]] = []
    ids = {node["id"] for node in items}
    for node in items:
        parent = parent_id_of(node)
        if parent and parent in ids:
            edges.append({"from": parent, "to": node["id"]})

    if not items:
        return {"nodes": [], "edges": [], "width": width, "height": height}

    by_id = {node["id"]: node for node in items}
    children = _kids(items)
    roots = [node["id"] for node in items if not parent_id_of(node) or parent_id_of(node) not in ids]
    widths: Dict[str, int] = {}
    for ident in by_id:
        _subtree_width(ident, children, widths)

    content_w = padding * 2
    if roots:
        content_w += sum(widths[ident] for ident in roots) + GAP_X * (len(roots) - 1)
    depth_of = _depths(items)
    row_count = max(depth_of.values()) + 1 if depth_of else 1
    content_h = padding * 2 + row_count * CARD_H + max(row_count - 1, 0) * GAP_Y

    board_w = max(width, content_w)
    board_h = max(height, content_h)
    origin_x = padding + max(0, (board_w - content_w) // 2)
    origin_y = padding + max(0, (board_h - content_h) // 2)

    placed: List[Dict[str, Any]] = []
    cursor = origin_x
    for ident in roots:
        span = widths[ident]
        _place(ident, cursor, origin_y, by_id, children, widths, placed)
        cursor += span + GAP_X

    return {
        "nodes": placed,
        "edges": edges,
        "width": board_w,
        "height": board_h,
    }


def hit_test(layout: Mapping[str, Any], x: float, y: float) -> Dict[str, Any] | None:
    for node in layout.get("nodes") or []:
        left = float(node["x"])
        top = float(node["y"])
        if left <= x <= left + float(node["w"]) and top <= y <= top + float(node["h"]):
            return dict(node)
    return None


def node_detail(node: Mapping[str, Any]) -> Dict[str, Any]:
    fields = dict(node.get("fields") or node)
    detail = {key: fields.get(key) for key in DETAIL_KEYS if key in fields or key == "id"}
    detail["id"] = fields.get("id") or node.get("id")
    leftover = {
        key: value
        for key, value in fields.items()
        if key not in DETAIL_KEYS
    }
    detail["leftover"] = leftover
    return detail
