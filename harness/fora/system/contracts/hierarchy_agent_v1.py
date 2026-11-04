"""God / Parent / Child hierarchy — thin physics only.

Rules (only these):
- Every node is an LLM with its own context.
- One boss per node; command one hop down; report one hop up.
- Role ceiling: act self or lower (never above mode).
- No mid-call interrupt; turns settle, then next context is built.
- Intelligence chooses via optional CRUD blueprints. Runtime only routes + prompts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping
from uuid import uuid4


SCHEMA = "hierarchy_run_v1"

# Public modes (product language)
MODES = {"child", "parent", "god"}
DEFAULT_MODE = "child"

# Role ranks: higher can act as lower
ROLE_RANK = {"child": 0, "parent": 1, "god": 2}

# Legacy aliases → product modes
MODE_ALIASES = {
    "single_agent": "child",
    "agent": "child",
    "multi_agent": "parent",
    "advanced_multi_agent": "parent",
    "super_multi_agent": "god",
    "super_agent": "god",
}

NODE_STATUSES = {
    "idle",
    "queued",
    "running",
    "waiting",  # boss allocated lower work; not eligible until kids settle
    "done",
    "blocked",
    "failed",
    "stopped",
    "deleted",
}

# Optional blueprints agents may emit (CRUD language)
BLUEPRINTS = {
    "create_node",
    "create_order",
    "create_report",
    "create_irb",  # top → human only (how hierarchy talks to the user)
    "ask_user",    # alias of create_irb
    "update_order",
    "update_node",
    "delete_order",
    "delete_node",
    "retire_node",
    "cancel_order",
    # read is ambient (inbox/tree in context) — not a wire message
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _list(value: Any) -> List[Any]:
    return list(value) if isinstance(value, (list, tuple, set)) else []


def normalize_hierarchy_mode(value: Any) -> str:
    token = _text(value).lower()
    token = MODE_ALIASES.get(token, token)
    return token if token in MODES else DEFAULT_MODE


def mode_ceiling_role(mode: str) -> str:
    """Root role for a run mode."""
    m = normalize_hierarchy_mode(mode)
    if m == "god":
        return "god"
    if m == "parent":
        return "parent"
    return "child"


def can_act_as(actor_role: str, target_role: str) -> bool:
    """Self or lower only."""
    if target_role not in ROLE_RANK or actor_role not in ROLE_RANK:
        return False
    return ROLE_RANK[target_role] <= ROLE_RANK[actor_role]


def can_create_role(creator_role: str, child_role: str) -> bool:
    """May only create strictly lower roles."""
    return ROLE_RANK.get(child_role, 99) < ROLE_RANK.get(creator_role, -1)


@dataclass
class HierarchyMessage:
    """One-hop mail: order (down) or report (up)."""

    message_id: str
    crud: str  # create | update | delete (read is ambient)
    blueprint: str
    direction: str  # down | up
    from_id: str
    to_id: str
    timestamp: str
    body: Dict[str, Any] = field(default_factory=dict)
    supersedes: str | None = None
    in_reply_to: str | None = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Any) -> "HierarchyMessage":
        data = _dict(value)
        return cls(
            message_id=_text(data.get("message_id")) or f"hm_{uuid4().hex}",
            crud=_text(data.get("crud"), "create").lower(),
            blueprint=_text(data.get("blueprint"), "create_order").lower(),
            direction=_text(data.get("direction"), "down").lower(),
            from_id=_text(data.get("from_id")),
            to_id=_text(data.get("to_id")),
            timestamp=_text(data.get("timestamp")) or _utc_now(),
            body=_dict(data.get("body")),
            supersedes=_text(data.get("supersedes")) or None,
            in_reply_to=_text(data.get("in_reply_to")) or None,
        )


@dataclass
class HierarchyNode:
    node_id: str
    role: str  # god | parent | child
    boss_id: str | None
    heading: str
    model_token: str = ""
    status: str = "idle"
    charter: str = ""
    summary: str = ""
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    private_notes: str = ""
    created_at: str = ""
    updated_at: str = ""
    finished_at: str | None = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Any) -> "HierarchyNode":
        data = _dict(value)
        role = _text(data.get("role"), "child").lower()
        if role not in ROLE_RANK:
            role = "child"
        status = _text(data.get("status"), "idle").lower()
        if status not in NODE_STATUSES:
            status = "idle"
        artifacts = [
            dict(item)
            for item in _list(data.get("artifacts"))
            if isinstance(item, Mapping)
        ]
        return cls(
            node_id=_text(data.get("node_id")) or f"hn_{uuid4().hex}",
            role=role,
            boss_id=_text(data.get("boss_id")) or None,
            heading=_text(data.get("heading")) or role.title(),
            model_token=_text(data.get("model_token")),
            status=status,
            charter=_text(data.get("charter")),
            summary=_text(data.get("summary")),
            artifacts=artifacts,
            private_notes=_text(data.get("private_notes")),
            created_at=_text(data.get("created_at")) or _utc_now(),
            updated_at=_text(data.get("updated_at")) or _utc_now(),
            finished_at=_text(data.get("finished_at")) or None,
        )


@dataclass
class HierarchyRun:
    schema: str = SCHEMA
    run_id: str = ""
    user_id: str = ""
    project_id: str = ""
    session_id: str = ""
    turn_id: str | None = None
    mode: str = DEFAULT_MODE
    status: str = "idle"
    objective: str = ""
    root_id: str = ""
    nodes: List[HierarchyNode] = field(default_factory=list)
    messages: List[HierarchyMessage] = field(default_factory=list)
    public_text: str = ""
    # Top-of-hierarchy IRB waiting on the human (how models talk to you)
    pending_irb: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA,
            "run_id": self.run_id,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "mode": normalize_hierarchy_mode(self.mode),
            "status": self.status,
            "objective": self.objective,
            "root_id": self.root_id,
            "nodes": [n.to_dict() for n in self.nodes],
            "messages": [m.to_dict() for m in self.messages],
            "public_text": self.public_text,
            "pending_irb": dict(self.pending_irb or {}),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            # product labels for UI
            "taskation_mode": _legacy_mode(self.mode),
            "hierarchy_mode": normalize_hierarchy_mode(self.mode),
        }

    @classmethod
    def from_dict(cls, value: Any) -> "HierarchyRun":
        data = _dict(value)
        nodes = [HierarchyNode.from_dict(n) for n in _list(data.get("nodes"))]
        messages = [HierarchyMessage.from_dict(m) for m in _list(data.get("messages"))]
        mode = normalize_hierarchy_mode(
            data.get("hierarchy_mode") or data.get("mode") or data.get("taskation_mode")
        )
        return cls(
            schema=SCHEMA,
            run_id=_text(data.get("run_id")) or f"hr_{uuid4().hex}",
            user_id=_text(data.get("user_id")),
            project_id=_text(data.get("project_id")),
            session_id=_text(data.get("session_id")),
            turn_id=_text(data.get("turn_id")) or None,
            mode=mode,
            status=_text(data.get("status"), "idle"),
            objective=_text(data.get("objective")),
            root_id=_text(data.get("root_id")),
            nodes=nodes,
            messages=messages,
            public_text=_text(data.get("public_text")),
            pending_irb=_dict(data.get("pending_irb")),
            created_at=_text(data.get("created_at")) or _utc_now(),
            updated_at=_text(data.get("updated_at")) or _utc_now(),
        )


def _legacy_mode(mode: str) -> str:
    """Wire old taskation_mode tokens for callers that still key off them."""
    m = normalize_hierarchy_mode(mode)
    return {
        "child": "single_agent",
        "parent": "multi_agent",
        "god": "super_multi_agent",
    }.get(m, "single_agent")


def tree_children(run: HierarchyRun, boss_id: str) -> List[HierarchyNode]:
    return [
        n
        for n in run.nodes
        if n.boss_id == boss_id and n.status != "deleted"
    ]


def get_node(run: HierarchyRun, node_id: str) -> HierarchyNode | None:
    for n in run.nodes:
        if n.node_id == node_id:
            return n
    return None


def standing_orders(run: HierarchyRun, node_id: str) -> List[HierarchyMessage]:
    """Latest non-superseded down messages to this node."""
    superseded: set[str] = set()
    downs = [
        m
        for m in run.messages
        if m.to_id == node_id and m.direction == "down"
    ]
    for m in downs:
        if m.supersedes:
            superseded.add(m.supersedes)
        if m.blueprint == "delete_order" or m.crud == "delete":
            target = _text(m.body.get("target_order_id") or m.in_reply_to)
            if target:
                superseded.add(target)
            superseded.add(m.message_id)
    live = [m for m in downs if m.message_id not in superseded]
    live.sort(key=lambda m: m.timestamp)
    return live


def inbox_up(run: HierarchyRun, boss_id: str) -> List[HierarchyMessage]:
    """Reports from direct reports."""
    child_ids = {n.node_id for n in tree_children(run, boss_id)}
    ups = [
        m
        for m in run.messages
        if m.direction == "up" and m.from_id in child_ids and m.to_id == boss_id
    ]
    ups.sort(key=lambda m: m.timestamp)
    return ups


__all__ = [
    "SCHEMA",
    "MODES",
    "DEFAULT_MODE",
    "ROLE_RANK",
    "MODE_ALIASES",
    "BLUEPRINTS",
    "HierarchyMessage",
    "HierarchyNode",
    "HierarchyRun",
    "normalize_hierarchy_mode",
    "mode_ceiling_role",
    "can_act_as",
    "can_create_role",
    "tree_children",
    "get_node",
    "standing_orders",
    "inbox_up",
]
