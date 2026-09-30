"""Named model headings for spawned nodes. No Fora imports."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping

# Sentinel: same LLM as the query bar, on a new node.
SELF_MODEL_TOKEN = "__self__"
_SELF_ALIASES = {SELF_MODEL_TOKEN, "self"}


def _text(value: Any, default: str = "") -> str:
    token = str(value or "").strip()
    return token or default


def _mapping(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def is_self_token(value: Any) -> bool:
    return _text(value).lower() in _SELF_ALIASES


def format_self_label(fallback: str = "") -> str:
    base = _text(fallback)
    if base:
        return f"Self ({base})"
    return "Self (query-bar model)"


def _canonical_token(value: Any) -> str:
    token = _text(value)
    if not token or token == "__none__":
        return ""
    if is_self_token(token):
        return SELF_MODEL_TOKEN
    return token


def _token_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple, set)):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        if isinstance(item, Mapping):
            token = _canonical_token(
                item.get("model_token") or item.get("model") or item.get("token")
            )
        else:
            token = _canonical_token(item)
        if not token or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def _role_tokens(value: Any) -> list[str]:
    tokens = _token_list(value)
    return tokens or [SELF_MODEL_TOKEN]


def _spec_map(value: Any) -> Dict[str, str]:
    raw = _mapping(value)
    out: Dict[str, str] = {}
    for key, item in raw.items():
        token = _canonical_token(key) or _text(key)
        text = _text(item)
        if token and text:
            out[token] = text
    return out


def extract_thinking_from_spec(spec_text: str) -> str:
    match = re.search(r"\[thinking:([a-zA-Z0-9_-]+)\]", str(spec_text or ""))
    if match:
        return match.group(1).strip()
    match = re.search(r"\bthinking:\s*([a-zA-Z0-9_-]+)", str(spec_text or ""), re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


def _heading_row(
    *,
    heading: str,
    model: str,
    thinking: str = "",
    when: str = "",
) -> Dict[str, str]:
    return {
        "heading": _text(heading) or "node",
        "model": _canonical_token(model) or SELF_MODEL_TOKEN,
        "thinking": _text(thinking),
        "when": _text(when),
    }


def _headings_from_role_lists(raw: Mapping[str, Any]) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for role in ("parent", "child"):
        tokens = _role_tokens(raw.get(role))
        specs = {
            **_spec_map(raw.get(f"{role}_specializations")),
            **_spec_map(raw.get(f"{role}_when")),
        }
        for token in tokens:
            spec = _text(specs.get(token))
            thinking = extract_thinking_from_spec(spec)
            heading = spec
            if thinking and spec:
                heading = re.sub(r"\[thinking:[^\]]+\]", "", spec, flags=re.I)
                heading = re.sub(r"\bthinking:\s*\w+", "", heading, flags=re.I).strip()
            heading = heading or role
            key = (heading.lower(), token)
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                _heading_row(heading=heading, model=token, thinking=thinking, when=spec)
            )
    return rows


def _headings_from_list(value: Any) -> List[Dict[str, str]]:
    if not isinstance(value, (list, tuple)):
        return []
    rows: List[Dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        heading = _text(
            item.get("heading") or item.get("name") or item.get("label") or item.get("when")
        )
        model = _canonical_token(
            item.get("model") or item.get("model_token") or item.get("token")
        )
        if not heading and not model:
            continue
        thinking = _text(item.get("thinking") or item.get("effort"))
        when = _text(item.get("when") or item.get("note") or item.get("guidance"))
        if not thinking:
            thinking = extract_thinking_from_spec(when)
        heading = heading or when or "node"
        key = heading.lower()
        if key in seen:
            continue
        seen.add(key)
        rows.append(_heading_row(heading=heading, model=model or SELF_MODEL_TOKEN, thinking=thinking, when=when))
    return rows


def parse_availability(value: Any) -> Dict[str, Any]:
    raw = _mapping(value)
    headings = _headings_from_list(raw.get("headings"))
    if not headings:
        headings = _headings_from_role_lists(raw)
    if not headings:
        headings = [_heading_row(heading="Self", model=SELF_MODEL_TOKEN)]
    parent_specs = {
        **_spec_map(raw.get("parent_specializations")),
        **_spec_map(raw.get("parent_when")),
    }
    child_specs = {
        **_spec_map(raw.get("child_specializations")),
        **_spec_map(raw.get("child_when")),
    }
    has_role_lists = "parent" in raw or "child" in raw
    parent_list = _role_tokens(raw.get("parent")) if has_role_lists else []
    child_list = _role_tokens(raw.get("child")) if has_role_lists else []
    if not parent_list and not child_list:
        models: list[str] = []
        seen_models: set[str] = set()
        for row in headings:
            token = row["model"]
            if token in seen_models:
                continue
            seen_models.add(token)
            models.append(token)
        parent_list = list(models) or [SELF_MODEL_TOKEN]
        child_list = list(models) or [SELF_MODEL_TOKEN]
    for row in headings:
        token = row["model"]
        note = row["when"] or row["heading"]
        if token and note:
            parent_specs.setdefault(token, note)
            child_specs.setdefault(token, note)
    return {
        "headings": headings,
        "parent": parent_list,
        "child": child_list,
        "parent_specializations": parent_specs,
        "child_specializations": child_specs,
    }


def selected_role_tokens(availability: Mapping[str, Any] | None, role: str = "") -> list[str]:
    data = parse_availability(availability)
    role_key = _text(role).lower()
    if role_key == "parent":
        tokens = _token_list(data.get("parent"))
    elif role_key == "child":
        tokens = _token_list(data.get("child"))
    else:
        tokens = []
        seen: set[str] = set()
        for item in list(data.get("parent") or []) + list(data.get("child") or []):
            token = _canonical_token(item) if not isinstance(item, str) else _canonical_token(item)
            if isinstance(item, str):
                token = _canonical_token(item)
            if not token or token in seen:
                continue
            seen.add(token)
            tokens.append(token)
        if not tokens:
            tokens = [row["model"] for row in list(data.get("headings") or []) if row.get("model")]
    return tokens or [SELF_MODEL_TOKEN]


def display_role_models(tokens: list[str] | None, fallback: str = "") -> str:
    parts: list[str] = []
    for token in list(tokens or []):
        if is_self_token(token):
            parts.append(format_self_label(fallback))
        else:
            parts.append(_text(token))
    return ", ".join(part for part in parts if part)


def format_when_help(availability: Mapping[str, Any] | None, fallback: str = "") -> str:
    data = parse_availability(availability)
    self_label = format_self_label(fallback)
    lines = ["Named headings (tag a down-letter with model + thinking from this list):"]
    for row in list(data.get("headings") or []):
        if not isinstance(row, Mapping):
            continue
        token = _text(row.get("model"))
        label = self_label if is_self_token(token) else token
        heading = _text(row.get("heading")) or "node"
        thinking = _text(row.get("thinking"))
        when = _text(row.get("when"))
        extra = []
        if thinking:
            extra.append(f"thinking {thinking}")
        if when:
            extra.append(f"when: {when}")
        suffix = f" — {'; '.join(extra)}" if extra else ""
        lines.append(f"  - {heading}: {label}{suffix}")
    lines.append(
        f"Self is {self_label}: the query-bar LLM and thinking on a new node, not the same node. "
        "A down-letter may set or change the child's model and thinking at any time. "
        "LNS shows the model each node is on."
    )
    return "\n".join(lines)


def _match_when(heading: str, specs: Mapping[str, str], allowed: list[str]) -> str:
    hay = heading.lower()
    if not hay:
        return ""
    for token, when in specs.items():
        if allowed and token not in allowed:
            continue
        note = when.lower()
        if not note:
            continue
        if note in hay:
            return token
        words = [word for word in note.replace("/", " ").replace(",", " ").split() if len(word) > 2]
        if words and any(word in hay for word in words):
            return token
    return ""


def _match_heading_row(heading: str, headings: List[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    hay = heading.lower()
    if not hay:
        return None
    for row in headings:
        name = _text(row.get("heading")).lower()
        when = _text(row.get("when")).lower()
        if name and (name == hay or name in hay or hay in name):
            return row
        if when and (when in hay or hay in when):
            return row
        words = [word for word in (when or name).replace("/", " ").replace(",", " ").split() if len(word) > 2]
        if words and any(word in hay for word in words):
            return row
    return None


def pick_created_thinking(
    *,
    role: str = "",
    model_token: str,
    availability: Mapping[str, Any] | None,
    default_thinking: str = "",
    heading: str = "",
) -> str:
    data = parse_availability(availability)
    headings = [item for item in list(data.get("headings") or []) if isinstance(item, Mapping)]
    token = _text(model_token)
    if heading:
        matched = _match_heading_row(heading, headings)
        if matched:
            extracted = _text(matched.get("thinking")) or extract_thinking_from_spec(
                _text(matched.get("when"))
            )
            if extracted:
                return extracted
    for row in headings:
        if _canonical_token(row.get("model")) == _canonical_token(token) or (
            is_self_token(row.get("model")) and is_self_token(token)
        ):
            extracted = _text(row.get("thinking")) or extract_thinking_from_spec(_text(row.get("when")))
            if extracted:
                return extracted
    specs = {
        **_mapping(data.get("parent_specializations")),
        **_mapping(data.get("child_specializations")),
    }
    extracted = extract_thinking_from_spec(_text(specs.get(token) or specs.get(SELF_MODEL_TOKEN)))
    return extracted or default_thinking


def pick_created_model(
    *,
    role: str = "",
    heading: str = "",
    requested: str = "",
    availability: Mapping[str, Any] | None,
    fallback: str,
) -> str:
    """Pick a model for a newly created node, or a down-letter override.

    A requested token always wins (parent may set any model). Otherwise match
    a named heading / When note. Empty lists resolve to the query-bar fallback.
    """
    data = parse_availability(availability)
    headings = [item for item in list(data.get("headings") or []) if isinstance(item, Mapping)]
    allowed = selected_role_tokens(data, role)
    want = _text(requested)
    base = _text(fallback)

    def _realize(token: str) -> str:
        return base if is_self_token(token) else _text(token) or base

    if want:
        return _realize(want)
    matched_row = _match_heading_row(heading, headings)
    if matched_row:
        return _realize(_text(matched_row.get("model")))
    specs = {
        **_mapping(data.get("parent_specializations")),
        **_mapping(data.get("child_specializations")),
    }
    matched = _match_when(heading, specs, allowed)
    if matched:
        return _realize(matched)
    if headings:
        return _realize(_text(headings[0].get("model")))
    return _realize(allowed[0] if allowed else SELF_MODEL_TOKEN)
