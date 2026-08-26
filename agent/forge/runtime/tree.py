"""Hierarchy codes and visibility. No LLM calls."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

NODE_MODEL = "cp/gemini-3.7-flash-high"
HARNESS_CODE = "U0"
MAX_NODES = 16

_ROLE_RANK = {"harness": 3, "god": 2, "parent": 1, "child": 0}
_TOP = {"god": "G0", "parent": "P0", "child": "C0"}


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def top_code(mode: str) -> str:
    return _TOP.get(str(mode or "").strip().lower(), "C0")


def can_create(creator_role: str, child_role: str) -> bool:
    creator = str(creator_role or "").strip().lower()
    child = str(child_role or "").strip().lower()
    if creator not in {"god", "parent"}:
        return False
    if child not in {"parent", "child"}:
        return False
    return _ROLE_RANK[child] < _ROLE_RANK[creator]


def make_node(
    ident: str,
    *,
    role: str,
    boss_id: str | None,
    heading: str = "",
    status: str = "idle",
    summary: str = "",
    model_token: str = "",
    thinking: str = "",
) -> Dict[str, Any]:
    node: Dict[str, Any] = {
        "id": ident,
        "role": role,
        "status": status,
        "heading": heading or ident,
        "summary": summary,
        "charter": "",
        "boss_id": boss_id,
        "artifacts": [],
    }
    if role != "harness":
        node["model_token"] = str(model_token or NODE_MODEL).strip() or NODE_MODEL
        if thinking:
            node["thinking"] = str(thinking).strip()
    return node


def resolve_model(run: Mapping[str, Any] | None = None, explicit: str = "") -> str:
    token = str(explicit or "").strip()
    if not token and run is not None:
        token = str(run.get("model_token") or "").strip()
    return token or NODE_MODEL


def seed_tree(mode: str, model_token: str = "", thinking: str = "") -> List[Dict[str, Any]]:
    token = str(mode or "child").strip().lower()
    if token not in _TOP:
        token = "child"
    top = top_code(token)
    model = str(model_token or NODE_MODEL).strip() or NODE_MODEL
    return [
        make_node(HARNESS_CODE, role="harness", boss_id=None, heading="You"),
        make_node(top, role=token, boss_id=HARNESS_CODE, heading=token.title(), model_token=model, thinking=thinking),
    ]


def get_node(nodes: Iterable[Mapping[str, Any]], ident: str) -> Dict[str, Any] | None:
    want = str(ident or "").strip()
    for item in nodes or []:
        if str(item.get("id") or "") == want:
            return dict(item) if not isinstance(item, dict) else item
    return None


def next_code(nodes: Iterable[Mapping[str, Any]], boss_id: str, role: str) -> str:
    prefix = str(boss_id or "").strip().lower()
    mark = "p" if role == "parent" else "c"
    index = 0
    taken = {str(item.get("id") or "") for item in nodes or []}
    while True:
        ident = f"{prefix}{mark}{index}"
        if ident not in taken:
            return ident
        index += 1


def create_node(
    nodes: List[Dict[str, Any]],
    *,
    boss_id: str,
    role: str,
    heading: str = "",
    model_token: str = "",
    thinking: str = "",
) -> Dict[str, Any]:
    ident = next_code(nodes, boss_id, role)
    node = make_node(
        ident,
        role=role,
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
        if str(item.get("boss_id") or "") == want
    ]


def subtree_of(nodes: Iterable[Mapping[str, Any]], actor_id: str) -> List[Dict[str, Any]]:
    rows = [item if isinstance(item, dict) else dict(item) for item in nodes or []]
    out: List[Dict[str, Any]] = []
    stack = [str(item.get("id") or "") for item in children_of(rows, actor_id)]
    seen: set[str] = set()
    while stack:
        ident = stack.pop()
        if not ident or ident in seen:
            continue
        seen.add(ident)
        node = get_node(rows, ident)
        if node is None:
            continue
        out.append(node)
        stack.extend(str(child.get("id") or "") for child in children_of(rows, ident))
    order = {str(item.get("id") or ""): index for index, item in enumerate(rows)}
    out.sort(key=lambda item: order.get(str(item.get("id") or ""), 0))
    return out


def visible_to(nodes: Iterable[Mapping[str, Any]], actor_id: str) -> List[Dict[str, Any]]:
    return subtree_of(nodes, actor_id)


def seed_if_empty(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    nodes = list(run.get("nodes") or [])
    if nodes:
        run["nodes"] = nodes
        return nodes
    seeded = seed_tree(
        str(run.get("mode") or "child"),
        model_token=resolve_model(run),
        thinking=str(run.get("thinking") or "").strip(),
    )
    run["nodes"] = seeded
    run.setdefault("mail", [])
    run.setdefault("activations", [])
    return seeded
