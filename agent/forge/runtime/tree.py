"""Uniform node tree: n0, n0.0, n0.1.0. No God/Parent/Child caste."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

NODE_MODEL = "cp/gemini-3.7-flash-high"
HARNESS_CODE = "U0"
ROOT_CODE = "n0"
MAX_NODES = 16
MAX_DEPTH = 3
MAX_CHILDREN = 8

MODES = frozenset({"single", "multi"})
_MODE_ALIASES = {
    "child": "single",
    "single_agent": "single",
    "agent": "single",
    "child_agent": "single",
    "parent": "multi",
    "god": "multi",
    "multi_agent": "multi",
    "advanced_multi_agent": "multi",
    "super_multi_agent": "multi",
    "super_agent": "multi",
    "parent_agent": "multi",
    "god_agent": "multi",
}


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def normalize_mode(value: str) -> str:
    token = str(value or "").strip().lower()
    token = _MODE_ALIASES.get(token, token)
    return token if token in MODES else "single"


def top_code(_mode: str = "") -> str:
    return ROOT_CODE


def is_root(ident: str) -> bool:
    return _text(ident) == ROOT_CODE


def is_agent_node(node: Mapping[str, Any] | None) -> bool:
    if not node:
        return False
    role = _text(node.get("role")).lower()
    ident = _text(node.get("id"))
    if ident == HARNESS_CODE or role == "harness":
        return False
    return bool(ident)


def node_depth(ident: str) -> int:
    token = _text(ident)
    if not token or token == HARNESS_CODE:
        return -1
    if token == ROOT_CODE:
        return 0
    return token.count(".")


def parent_id_of(ident: str) -> str | None:
    token = _text(ident)
    if not token or token == HARNESS_CODE:
        return None
    if token == ROOT_CODE:
        return HARNESS_CODE
    if "." not in token:
        return None
    return token.rsplit(".", 1)[0]


def make_node(
    ident: str,
    *,
    role: str = "",
    boss_id: str | None = None,
    heading: str = "",
    status: str = "idle",
    summary: str = "",
    model_token: str = "",
    thinking: str = "",
) -> Dict[str, Any]:
    token = _text(ident)
    parent = boss_id if boss_id is not None else parent_id_of(token)
    kind = _text(role).lower()
    if token == HARNESS_CODE or kind == "harness":
        kind = "harness"
    else:
        kind = "node"
    node: Dict[str, Any] = {
        "id": token,
        "role": kind,
        "status": status,
        "heading": heading or token,
        "summary": summary,
        "charter": "",
        "boss_id": parent,
        "parent_id": parent,
        "root_id": ROOT_CODE,
        "depth": max(node_depth(token), 0),
        "artifacts": [],
    }
    if kind != "harness":
        node["model_token"] = str(model_token or NODE_MODEL).strip() or NODE_MODEL
        if thinking:
            node["thinking"] = str(thinking).strip()
    return node


def resolve_model(run: Mapping[str, Any] | None = None, explicit: str = "") -> str:
    token = str(explicit or "").strip()
    if not token and run is not None:
        token = str(run.get("model_token") or "").strip()
    return token or NODE_MODEL


def seed_tree(mode: str = "single", model_token: str = "", thinking: str = "") -> List[Dict[str, Any]]:
    normalize_mode(mode)
    model = str(model_token or NODE_MODEL).strip() or NODE_MODEL
    return [
        make_node(HARNESS_CODE, role="harness", boss_id=None, heading="You"),
        make_node(
            ROOT_CODE,
            role="node",
            boss_id=HARNESS_CODE,
            heading="n0",
            model_token=model,
            thinking=thinking,
        ),
    ]


def get_node(nodes: Iterable[Mapping[str, Any]], ident: str) -> Dict[str, Any] | None:
    want = str(ident or "").strip()
    for item in nodes or []:
        if str(item.get("id") or "") == want:
            return item if isinstance(item, dict) else dict(item)
    return None


def next_code(
    nodes: Iterable[Mapping[str, Any]],
    boss_id: str,
    role: str = "",
    *,
    reserved: Iterable[str] = (),
) -> str:
    """Next free child code. ``reserved`` holds retired (deleted) codes.

    A deleted code is never handed out again, so a new node cannot inherit
    the old one's mail history in view work.
    """
    prefix = str(boss_id or "").strip()
    taken = {str(item.get("id") or "") for item in nodes or []}
    taken.update(str(item) for item in reserved or [] if str(item))
    index = 0
    while True:
        ident = f"{prefix}.{index}"
        if ident not in taken:
            return ident
        index += 1


def create_node(
    nodes: List[Dict[str, Any]],
    *,
    boss_id: str,
    role: str = "node",
    heading: str = "",
    model_token: str = "",
    thinking: str = "",
    reserved: Iterable[str] = (),
) -> Dict[str, Any]:
    ident = next_code(nodes, boss_id, role, reserved=reserved)
    node = make_node(
        ident,
        role="node",
        boss_id=boss_id,
        heading=heading or ident,
        model_token=model_token,
        thinking=thinking,
    )
    nodes.append(node)
    return node


def children_of(nodes: Iterable[Mapping[str, Any]], boss_id: str) -> List[Dict[str, Any]]:
    want = str(boss_id or "").strip()
    return [
        item if isinstance(item, dict) else dict(item)
        for item in nodes or []
        if str(item.get("boss_id") or item.get("parent_id") or "") == want
    ]


def subtree_ids(nodes: Iterable[Mapping[str, Any]], actor_id: str, *, include_self: bool = False) -> List[str]:
    rows = [item if isinstance(item, dict) else dict(item) for item in nodes or []]
    out: List[str] = []
    if include_self:
        out.append(str(actor_id or "").strip())
    stack = [str(item.get("id") or "") for item in children_of(rows, actor_id)]
    seen: set[str] = set(out)
    while stack:
        ident = stack.pop()
        if not ident or ident in seen:
            continue
        seen.add(ident)
        out.append(ident)
        stack.extend(str(child.get("id") or "") for child in children_of(rows, ident))
    order = {str(item.get("id") or ""): index for index, item in enumerate(rows)}
    out.sort(key=lambda ident: order.get(ident, 0))
    return [ident for ident in out if ident]


def subtree_of(nodes: Iterable[Mapping[str, Any]], actor_id: str) -> List[Dict[str, Any]]:
    rows = [item if isinstance(item, dict) else dict(item) for item in nodes or []]
    want = set(subtree_ids(rows, actor_id, include_self=False))
    return [item for item in rows if str(item.get("id") or "") in want]


def visible_to(nodes: Iterable[Mapping[str, Any]], actor_id: str) -> List[Dict[str, Any]]:
    """Self + descendants. Parent and siblings stay hidden from LNS."""
    rows = [item if isinstance(item, dict) else dict(item) for item in nodes or []]
    want = set(subtree_ids(rows, actor_id, include_self=True))
    want.discard(HARNESS_CODE)
    return [item for item in rows if str(item.get("id") or "") in want]


def letter_targets(nodes: Iterable[Mapping[str, Any]], actor_id: str) -> set[str]:
    """Parent, direct children, U0. No skip-level letters."""
    actor = get_node(nodes, actor_id) or {}
    allowed = {HARNESS_CODE}
    boss = str(actor.get("boss_id") or actor.get("parent_id") or "").strip()
    if boss:
        allowed.add(boss)
    for child in children_of(nodes, actor_id):
        ident = str(child.get("id") or "").strip()
        if ident:
            allowed.add(ident)
    allowed.discard(str(actor_id or "").strip())
    return {item for item in allowed if item}


def agent_node_count(nodes: Iterable[Mapping[str, Any]]) -> int:
    return sum(1 for item in nodes or [] if is_agent_node(item))


def max_nodes_for(run: Mapping[str, Any] | None) -> int:
    """The run's node ceiling (every agent node counts, n0 included)."""
    data = run if isinstance(run, Mapping) else {}
    try:
        value = int(data.get("max_nodes") or MAX_NODES)
    except (TypeError, ValueError, OverflowError):
        value = MAX_NODES
    return value if value > 0 else MAX_NODES


def why_cannot_create(*, run: Mapping[str, Any] | None, creator_id: str) -> str:
    """'' when ``creator_id`` may create a child now, else the plain reason."""
    data = run if isinstance(run, Mapping) else {}
    mode = normalize_mode(str(data.get("mode") or "single"))
    if mode == "single":
        return "this session is single-node, so no node can create children"
    ident = _text(creator_id)
    if not ident or ident == HARNESS_CODE:
        return "only agent nodes can create children"
    nodes = list(data.get("nodes") or [])
    creator = get_node(nodes, ident)
    if creator is None or not is_agent_node(creator):
        return f"{ident} is not a live node"
    if data.get("dont_stop"):
        return ""
    limit = max_nodes_for(data)
    count = agent_node_count(nodes)
    if count >= limit:
        return (
            f"node limit reached (max_nodes={limit} counts every node, you included; "
            f"{count} in use)"
        )
    if node_depth(ident) >= MAX_DEPTH:
        return f"depth limit reached ({ident} is at depth {node_depth(ident)}; max {MAX_DEPTH})"
    if len(children_of(nodes, ident)) >= MAX_CHILDREN:
        return f"child limit reached ({MAX_CHILDREN} children per node)"
    return ""


def can_create(
    creator_role: str = "",
    child_role: str = "",
    *,
    run: Mapping[str, Any] | None = None,
    creator_id: str = "",
) -> bool:
    """Spawn is a mode+budget check, not a caste rank.

    ``creator_role`` / ``child_role`` are ignored leftovers so old call sites
    can be updated without a second helper name.
    """
    return not why_cannot_create(run=run, creator_id=creator_id)


def delete_subtree(nodes: List[Dict[str, Any]], child_id: str) -> List[str]:
    """Remove a direct-child branch. Returns deleted ids."""
    token = str(child_id or "").strip()
    if not token or token in {HARNESS_CODE, ROOT_CODE}:
        return []
    want = set(subtree_ids(nodes, token, include_self=True))
    want.discard(HARNESS_CODE)
    want.discard(ROOT_CODE)
    if not want:
        return []
    kept = [item for item in nodes if str(item.get("id") or "") not in want]
    nodes[:] = kept
    return sorted(want)


def _is_legacy_caste_tree(nodes: Iterable[Mapping[str, Any]]) -> bool:
    for item in nodes or []:
        ident = str(item.get("id") or "").strip()
        role = str(item.get("role") or "").strip().lower()
        if ident in {"G0", "P0", "C0"} or role in {"god", "parent", "child"}:
            return True
        if ident.lower().startswith("g0") or ident.lower().startswith("p0"):
            return True
    return False


def seed_if_empty(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    nodes = list(run.get("nodes") or [])
    if nodes and not _is_legacy_caste_tree(nodes):
        run["nodes"] = nodes
        run["mode"] = normalize_mode(str(run.get("mode") or "single"))
        return nodes
    if nodes and _is_legacy_caste_tree(nodes):
        run["mail"] = []
        run["activations"] = []
        run["transcripts"] = {}
        run["queue"] = []
        run["waiting_id"] = ""
        run["waiting_ids"] = []
    mode = normalize_mode(str(run.get("mode") or "single"))
    run["mode"] = mode
    seeded = seed_tree(
        mode,
        model_token=resolve_model(run),
        thinking=str(run.get("thinking") or "").strip(),
    )
    run["nodes"] = seeded
    run.setdefault("mail", [])
    run.setdefault("activations", [])
    return seeded
