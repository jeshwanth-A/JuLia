"""Vendored host_letter_v1 plus harness apply_ask.

Copied so this harness does not import JuLia mid-refactor.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping
from uuid import uuid4

SCHEMA = "host_letter_v1"
ASK_KINDS = frozenset(
    {"run_tool", "more_world", "ask_human", "public_text", "done", "blocked"}
)
LATEST_KINDS = frozenset(
    {"user_said", "tool_finished", "human_answered", "you_may_continue"}
)
MODES = frozenset({"single", "multi"})
PUBLIC_ASK_KINDS = frozenset({"public_text", "done"})
OTHER_ASK_KINDS = frozenset({"run_tool", "ask_human", "more_world", "blocked"})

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


def mint_runtime_id() -> str:
    return f"rt_{uuid4().hex}"


def normalize_mode(value: str) -> str:
    token = str(value or "").strip().lower()
    token = _MODE_ALIASES.get(token, token)
    return token if token in MODES else "single"


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def _dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _peer(*, kind: str, id: str) -> Dict[str, str]:
    return {"kind": _text(kind), "id": _text(id)}


def parse_letter(payload: dict) -> dict:
    """Validate and normalize a host letter. Raises ValueError."""
    data = _dict(payload)
    schema = _text(data.get("schema"))
    if schema != SCHEMA:
        raise ValueError(f"unsupported schema: {schema or '<missing>'}")
    direction = _text(data.get("direction")).lower()
    if direction not in {"brief", "ask"}:
        raise ValueError(f"unknown direction: {direction or '<missing>'}")

    src = _dict(data.get("from"))
    dst = _dict(data.get("to"))
    runtime_id = data.get("runtime_id")
    if runtime_id is not None:
        runtime_id = _text(runtime_id) or None

    if direction == "ask":
        if not runtime_id:
            raise ValueError("ask letter requires a non-empty runtime_id")
        asks_raw = data.get("asks")
        if not isinstance(asks_raw, Iterable) or isinstance(asks_raw, (str, bytes)):
            raise ValueError("ask letter requires asks[]")
        asks: list[Dict[str, Any]] = []
        for item in asks_raw:
            ask = _dict(item)
            kind = _text(ask.get("kind"))
            if kind not in ASK_KINDS:
                raise ValueError(f"unknown ask kind: {kind or '<missing>'}")
            asks.append(ask)
        runtime = _dict(data.get("runtime"))
        if runtime.get("mode") is not None:
            runtime["mode"] = normalize_mode(str(runtime.get("mode")))
        return {
            "schema": SCHEMA,
            "direction": "ask",
            "from": _peer(kind=_text(src.get("kind"), "agent"), id=_text(src.get("id"))),
            "to": _peer(kind=_text(dst.get("kind"), "harness"), id=_text(dst.get("id"))),
            "runtime_id": runtime_id,
            "runtime": runtime,
            "asks": asks,
            "public_text": str(data.get("public_text") or ""),
            "speech_text": str(data.get("speech_text") or ""),
            "error": data.get("error"),
        }

    latest = _dict(data.get("latest"))
    latest_kind = _text(latest.get("kind"))
    if latest_kind not in LATEST_KINDS:
        raise ValueError(f"unknown latest.kind: {latest_kind or '<missing>'}")
    latest["kind"] = latest_kind
    if "body" not in latest:
        latest["body"] = {}
    elif not isinstance(latest["body"], Mapping):
        latest["body"] = {"value": latest["body"]}
    else:
        latest["body"] = dict(latest["body"])

    underway = _dict(data.get("underway"))
    underway["process"] = _text(underway.get("process"), "chat_turn")
    underway["mode"] = normalize_mode(str(underway.get("mode") or "single"))

    return {
        "schema": SCHEMA,
        "direction": "brief",
        "from": _peer(kind=_text(src.get("kind"), "harness"), id=_text(src.get("id"))),
        "to": _peer(kind=_text(dst.get("kind"), "agent"), id=_text(dst.get("id"))),
        "runtime_id": runtime_id,
        "who": _dict(data.get("who")),
        "underway": underway,
        "world": _dict(data.get("world")),
        "latest": latest,
    }


def make_brief(
    *,
    harness_id: str,
    agent_id: str,
    runtime_id: str | None,
    who: Mapping[str, Any] | None,
    underway: Mapping[str, Any] | None,
    world: Mapping[str, Any] | None,
    latest: Mapping[str, Any],
) -> dict:
    underway_norm = _dict(underway)
    if "mode" in underway_norm or underway_norm:
        underway_norm["mode"] = normalize_mode(str(underway_norm.get("mode") or "single"))
        underway_norm.setdefault("process", "chat_turn")
    letter = {
        "schema": SCHEMA,
        "direction": "brief",
        "from": _peer(kind="harness", id=harness_id),
        "to": _peer(kind="agent", id=agent_id),
        "runtime_id": _text(runtime_id) or None,
        "who": _dict(who),
        "underway": underway_norm,
        "world": _dict(world),
        "latest": dict(latest),
    }
    return parse_letter(letter)


def make_ask(
    *,
    agent_id: str,
    harness_id: str,
    runtime_id: str,
    asks: Iterable[Mapping[str, Any]],
    runtime: Mapping[str, Any] | None = None,
    public_text: str = "",
    speech_text: str = "",
    error: Any = None,
) -> dict:
    letter = {
        "schema": SCHEMA,
        "direction": "ask",
        "from": _peer(kind="agent", id=agent_id),
        "to": _peer(kind="harness", id=harness_id),
        "runtime_id": runtime_id,
        "runtime": _dict(runtime),
        "asks": [dict(item) for item in asks],
        "public_text": public_text,
        "speech_text": speech_text,
        "error": error,
    }
    return parse_letter(letter)


def _ask_text(ask: Mapping[str, Any]) -> str:
    for key in ("text", "public_text", "body", "reason", "prompt"):
        value = ask.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def apply_ask(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Fold an ask letter into harness view state. Does not run tools."""
    letter = parse_letter(dict(payload))
    if letter["direction"] != "ask":
        raise ValueError("apply_ask expects an ask letter")
    runtime = _dict(letter.get("runtime"))
    nodes_raw = runtime.get("nodes") or []
    nodes = [_dict(item) for item in nodes_raw] if isinstance(nodes_raw, Iterable) else []
    asks = list(letter.get("asks") or [])
    chunks: list[str] = []
    public = str(letter.get("public_text") or "").strip()
    if public:
        chunks.append(public)
    other: list[Dict[str, Any]] = []
    done = False
    for item in asks:
        kind = _text(item.get("kind"))
        if kind == "done":
            done = True
        if kind in PUBLIC_ASK_KINDS:
            text = _ask_text(item)
            if text and text not in chunks:
                chunks.append(text)
        elif kind in OTHER_ASK_KINDS:
            other.append(dict(item))
    activations_raw = runtime.get("activations") or []
    activations = (
        [_dict(item) for item in activations_raw]
        if isinstance(activations_raw, Iterable)
        else []
    )
    return {
        "runtime_id": letter["runtime_id"],
        "response_text": "\n\n".join(chunks),
        "nodes": nodes,
        "activations": activations,
        "mode": normalize_mode(str(runtime.get("mode") or "single")),
        "status": _text(runtime.get("status"), "running"),
        "asks": asks,
        "other_asks": other,
        "done": done,
        "speech_text": letter.get("speech_text") or "",
        "error": letter.get("error"),
    }
