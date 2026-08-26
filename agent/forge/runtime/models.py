"""Parent/child model allowlists and When notes. No Fora imports."""

from __future__ import annotations

import re
from typing import Any, Dict, Mapping

# Sentinel in parent/child lists: same LLM as the query bar, on a new node.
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
    """Empty / legacy none = Self (query-bar LLM on a new node)."""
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


def parse_availability(value: Any) -> Dict[str, Any]:
    raw = _mapping(value)
    parent_specs = {
        **_spec_map(raw.get("parent_specializations")),
        **_spec_map(raw.get("parent_when")),
    }
    child_specs = {
        **_spec_map(raw.get("child_specializations")),
        **_spec_map(raw.get("child_when")),
    }
    return {
        "parent": _role_tokens(raw.get("parent")),
        "child": _role_tokens(raw.get("child")),
        "parent_specializations": parent_specs,
        "child_specializations": child_specs,
    }


def selected_role_tokens(availability: Mapping[str, Any] | None, role: str) -> list[str]:
    """Models picked for parent or child. Empty / none becomes Self."""
    data = parse_availability(availability)
    bucket = "parent" if _text(role).lower() == "parent" else "child"
    return list(data.get(bucket) or [SELF_MODEL_TOKEN])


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

    def _lines(role: str) -> str:
        tokens = selected_role_tokens(data, role)
        specs = _mapping(data.get(f"{role}_specializations"))
        rows = []
        for token in tokens:
            label = self_label if is_self_token(token) else token
            text = _text(specs.get(token))
            rows.append(f"  - {label} — when: {text}" if text else f"  - {label}")
        return f"{role.title()} models (pick model from this list):\n" + "\n".join(rows)

    return (
        f"{_lines('parent')}\n"
        f"{_lines('child')}\n"
        f"Self is {self_label}: the query-bar LLM and thinking on a new parent or child node, "
        "not the same node as you. God vs Child is the role (create vs do the work), not the LLM. "
        "God and Parent still create those nodes. "
        "When you create a parent or child, set model only from a selected list. "
        "Match a When note to the job when more than one model is selected."
    )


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


def extract_thinking_from_spec(spec_text: str) -> str:
    match = re.search(r"\[thinking:([a-zA-Z0-9_-]+)\]", str(spec_text or ""))
    if match:
        return match.group(1).strip()
    match = re.search(r"\bthinking:\s*([a-zA-Z0-9_-]+)", str(spec_text or ""), re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


def pick_created_thinking(
    *,
    role: str,
    model_token: str,
    availability: Mapping[str, Any] | None,
    default_thinking: str = "",
) -> str:
    """Thinking for a created node.

    Self copies query-bar thinking unless the Self When note sets ``[thinking:…]``.
    A catalog model uses its own When-note thinking chip when that model was picked.
    """
    data = parse_availability(availability)
    role_key = _text(role).lower()
    bucket = "parent" if role_key == "parent" else "child"
    specs = _mapping(data.get(f"{bucket}_specializations"))
    allowed = selected_role_tokens(data, role)
    catalog = [item for item in allowed if not is_self_token(item)]
    token = _text(model_token)
    if token and token in catalog:
        spec = _text(specs.get(token))
    elif any(is_self_token(item) for item in allowed):
        spec = _text(specs.get(SELF_MODEL_TOKEN))
    else:
        spec = _text(specs.get(token))
    extracted = extract_thinking_from_spec(spec)
    return extracted or default_thinking


def pick_created_model(
    *,
    role: str,
    heading: str = "",
    requested: str = "",
    availability: Mapping[str, Any] | None,
    fallback: str,
) -> str:
    """Pick a model for a newly created parent/child. Top node is not created here.

    Self / empty lists resolve to the query-bar fallback. That is a different
    node with the same LLM, not a skip-create instruction.
    """
    data = parse_availability(availability)
    role_key = _text(role).lower()
    bucket = "parent" if role_key == "parent" else "child"
    allowed = selected_role_tokens(data, role)
    specs = _mapping(data.get(f"{bucket}_specializations"))
    want = _text(requested)
    base = _text(fallback)

    def _realize(token: str) -> str:
        return base if is_self_token(token) else _text(token) or base

    realized = {_realize(item) for item in allowed}
    if want:
        if is_self_token(want):
            return base
        if want in realized or want in allowed:
            return want
    matched = _match_when(heading, specs, allowed)
    if matched:
        return _realize(matched)
    return _realize(allowed[0])
