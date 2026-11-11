"""Fora→agent context helpers. Composer tokens and tool scope live here."""

from __future__ import annotations

from typing import Any, Dict, Mapping


def _text(value: Any) -> str:
    return str(value or "").strip()


def _mapping(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def resolve_model_token(context: Mapping[str, Any] | None) -> str:
    """Read the composer model pick. UI sends selected_model_token, not `model`."""
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("selected_model_token"),
        overrides.get("selected_model_token"),
        captured.get("selected_model_token"),
        ctx.get("model_token"),
        ctx.get("model"),
        ctx.get("selected_model"),
    ):
        token = _text(candidate)
        if token:
            return token
    return ""


DEFAULT_COMPLETE_TIMEOUT_SECONDS = 300
MIN_COMPLETE_TIMEOUT_SECONDS = 60
MAX_COMPLETE_TIMEOUT_SECONDS = 600

# Per-tool wall clock: a hung tool must fail loudly instead of parking the
# whole turn in `waiting` forever with no `tool_finished` ever posting.
DEFAULT_TOOL_TIMEOUT_SECONDS = 120
MIN_TOOL_TIMEOUT_SECONDS = 15
MAX_TOOL_TIMEOUT_SECONDS = 600


def clamp_complete_timeout_seconds(value: Any) -> int:
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        seconds = DEFAULT_COMPLETE_TIMEOUT_SECONDS
    return max(MIN_COMPLETE_TIMEOUT_SECONDS, min(MAX_COMPLETE_TIMEOUT_SECONDS, seconds))


def resolve_complete_timeout_seconds(context: Mapping[str, Any] | None) -> int:
    """Query Options complete timeout. Default 5 minutes. Engine max is 10."""
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("complete_timeout_seconds"),
        ctx.get("timeout_seconds"),
        overrides.get("complete_timeout_seconds"),
        overrides.get("timeout_seconds"),
        captured.get("complete_timeout_seconds"),
        captured.get("timeout_seconds"),
    ):
        if candidate in (None, ""):
            continue
        return clamp_complete_timeout_seconds(candidate)
    return DEFAULT_COMPLETE_TIMEOUT_SECONDS


def clamp_tool_timeout_seconds(value: Any) -> int:
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        seconds = DEFAULT_TOOL_TIMEOUT_SECONDS
    return max(MIN_TOOL_TIMEOUT_SECONDS, min(MAX_TOOL_TIMEOUT_SECONDS, seconds))


def resolve_tool_timeout_seconds(context: Mapping[str, Any] | None) -> int:
    """Per-tool wall clock. Default 2 minutes. A hung tool fails instead of
    parking the turn in `waiting` forever with no `tool_finished` posted."""
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("tool_timeout_seconds"),
        overrides.get("tool_timeout_seconds"),
        captured.get("tool_timeout_seconds"),
    ):
        if candidate in (None, ""):
            continue
        return clamp_tool_timeout_seconds(candidate)
    return DEFAULT_TOOL_TIMEOUT_SECONDS


DEFAULT_AUTO_COMPACT_PERCENT = 80
MIN_AUTO_COMPACT_PERCENT = 50
MAX_AUTO_COMPACT_PERCENT = 95


def clamp_auto_compact_percent(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = DEFAULT_AUTO_COMPACT_PERCENT
    return max(MIN_AUTO_COMPACT_PERCENT, min(MAX_AUTO_COMPACT_PERCENT, parsed))


def resolve_auto_compact_percent(context: Mapping[str, Any] | None) -> int:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("auto_compact_percent"),
        overrides.get("auto_compact_percent"),
        captured.get("auto_compact_percent"),
    ):
        if candidate in (None, ""):
            continue
        return clamp_auto_compact_percent(candidate)
    return DEFAULT_AUTO_COMPACT_PERCENT


DEFAULT_MAX_TOOL_HOPS = 24
DEFAULT_MAX_PULSES = 24
DEFAULT_MAX_NODES = 16
# Don't Stop / Ultimate: None means no hop/pulse/node ceiling. User aborts.


def _is_truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    token = str(value or "").strip().lower()
    return token in {"true", "1", "yes", "on", "dont_stop", "no_caps"}


def resolve_dont_stop(context: Mapping[str, Any] | None) -> bool:
    """Read whether the Don't Stop (No Caps) mode is active.

    Ultimate is the Dev master switch: it forces Don't Stop.
    """
    if resolve_ultimate_access(context):
        return True
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("dont_stop"),
        ctx.get("no_caps"),
        overrides.get("dont_stop"),
        overrides.get("no_caps"),
        captured.get("dont_stop"),
        captured.get("no_caps"),
    ):
        if candidate is not None and candidate != "":
            return _is_truthy(candidate)
    return False


def resolve_max_tool_hops(context: Mapping[str, Any] | None) -> int | None:
    """Max tool hops. None when Don't Stop — no ceiling."""
    if resolve_dont_stop(context):
        return None
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("max_tool_hops"),
        ctx.get("max_hops"),
        overrides.get("max_tool_hops"),
        overrides.get("max_hops"),
        captured.get("max_tool_hops"),
        captured.get("max_hops"),
    ):
        if candidate in (None, ""):
            continue
        try:
            val = int(candidate)
            if val > 0:
                return val
        except (TypeError, ValueError):
            continue
    return DEFAULT_MAX_TOOL_HOPS


def resolve_max_pulses(context: Mapping[str, Any] | None) -> int | None:
    """Max Forge pulses. None when Don't Stop — no ceiling."""
    if resolve_dont_stop(context):
        return None
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("max_pulses"),
        overrides.get("max_pulses"),
        captured.get("max_pulses"),
    ):
        if candidate in (None, ""):
            continue
        try:
            val = int(candidate)
            if val > 0:
                return val
        except (TypeError, ValueError):
            continue
    return DEFAULT_MAX_PULSES


def resolve_max_nodes(context: Mapping[str, Any] | None) -> int | None:
    """Max tree nodes. None when Don't Stop — no ceiling."""
    if resolve_dont_stop(context):
        return None
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("max_nodes"),
        overrides.get("max_nodes"),
        captured.get("max_nodes"),
    ):
        if candidate in (None, ""):
            continue
        try:
            val = int(candidate)
            if val > 0:
                return val
        except (TypeError, ValueError):
            continue
    return DEFAULT_MAX_NODES


def letter_wait_seconds(complete_timeout_seconds: int) -> float:
    """HTTP wait for POST /v1/letter. Always at least 600s, and always longer than one complete."""
    seconds = clamp_complete_timeout_seconds(complete_timeout_seconds)
    return float(max(600, seconds + 30))


def resolve_thinking(context: Mapping[str, Any] | None) -> str:
    """Query-bar thinking / variant chip."""
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("thinking"),
        ctx.get("variant"),
        overrides.get("thinking"),
        overrides.get("variant"),
        captured.get("thinking"),
        captured.get("variant"),
    ):
        token = _text(candidate)
        if token:
            return token
    return ""


def resolve_response_surface(context: Mapping[str, Any] | None) -> str:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    token = _text(
        ctx.get("response_surface_mode")
        or overrides.get("response_surface_mode")
        or captured.get("response_surface_mode")
    ).lower()
    if token in {"irb", "full", "advanced"}:
        return "irb"
    return "simple"


SELF_MODEL_TOKEN = "__self__"
_SELF_ALIASES = {SELF_MODEL_TOKEN, "self"}


def _canonical_model_token(value: Any) -> str:
    token = _text(value)
    if not token or token == "__none__":
        return ""
    if token.lower() in _SELF_ALIASES:
        return SELF_MODEL_TOKEN
    return token


def _token_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple, set)):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        if isinstance(item, Mapping):
            token = _canonical_model_token(
                item.get("model_token") or item.get("model") or item.get("token")
            )
        else:
            token = _canonical_model_token(item)
        if not token or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def _role_model_tokens(value: Any) -> list[str]:
    """Empty parent/child lists mean Self: query-bar LLM on a new node."""
    tokens = _token_list(value)
    return tokens or [SELF_MODEL_TOKEN]


def _spec_map(value: Any) -> dict[str, str]:
    raw = _mapping(value)
    out: dict[str, str] = {}
    for key, item in raw.items():
        token = _canonical_model_token(key) or _text(key)
        text = _text(item)
        if token and text:
            out[token] = text
    return out


def _heading_rows(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, (list, tuple)):
        return []
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, Mapping):
            continue
        heading = _text(item.get("heading") or item.get("name") or item.get("label") or item.get("when"))
        model = _canonical_model_token(
            item.get("model") or item.get("model_token") or item.get("token")
        ) or SELF_MODEL_TOKEN
        thinking = _text(item.get("thinking") or item.get("effort"))
        when = _text(item.get("when") or item.get("note") or item.get("guidance"))
        heading = heading or when or "node"
        key = heading.lower()
        if key in seen:
            continue
        seen.add(key)
        rows.append({"heading": heading, "model": model, "thinking": thinking, "when": when})
    return rows


def resolve_model_availability(context: Mapping[str, Any] | None) -> dict[str, Any]:
    """Named headings (model + thinking) for spawned nodes.

    Empty lists become Self: the query-bar LLM and thinking on a new node.
    Legacy parent/child lists are still accepted and forwarded.
    """
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    raw = _mapping(ctx.get("model_availability"))
    if not raw:
        raw = _mapping(overrides.get("model_availability"))
    if not raw:
        raw = _mapping(captured.get("model_availability"))
    parent_specs = {
        **_spec_map(raw.get("parent_specializations")),
        **_spec_map(raw.get("parent_when")),
    }
    child_specs = {
        **_spec_map(raw.get("child_specializations")),
        **_spec_map(raw.get("child_when")),
    }
    parent = _role_model_tokens(raw.get("parent"))
    child = _role_model_tokens(raw.get("child"))
    headings = _heading_rows(raw.get("headings"))
    if not headings:
        for token in parent:
            note = parent_specs.get(token) or ""
            headings.append({"heading": note or "node", "model": token, "thinking": "", "when": note})
        for token in child:
            if token in {row["model"] for row in headings}:
                continue
            note = child_specs.get(token) or ""
            headings.append({"heading": note or "node", "model": token, "thinking": "", "when": note})
    if not headings:
        headings = [{"heading": "Self", "model": SELF_MODEL_TOKEN, "thinking": "", "when": ""}]
    return {
        "headings": headings,
        "parent": parent,
        "child": child,
        "parent_specializations": parent_specs,
        "child_specializations": child_specs,
    }


CORE_TOOL_NAMES = (
    "read_file",
    "list_dir",
    "search_code",
    "self_read",
    "search_replace",
    "write_file",
    "run_script",
    "create_run",
    "list_runs",
    "update_run",
    "start_run",
    "get_run_status",
    "delete_run",
    "create_item",
    "get_item",
    "update_item",
    "delete_item",
    "list_items_v2",
    "list_drawings",
    "get_drawing",
    "create_drawing",
    "draw_on_drawing",
    "web_search",
)

# Don't Stop / Ultimate kit: what a coding agent working alone for hours
# uses. The full registry (~120 tools, ~70k chars) used to ride on every pulse.
# Everything else stays registered and comes back when named with `#`
# (a tool id or a plugin id such as #github).
DONT_STOP_CORE_TOOL_NAMES = (
    "read_file",
    "list_dir",
    "find_files",
    "search_code",
    "search_replace",
    "write_file",
    "run_script",
    "create_run",
    "start_run",
    "get_run_status",
    "list_runs",
    "update_run",
    "delete_run",
    "web_search",
    "read_url",
    "update_focus_instructions",
    "self_read",
)

# Create-tools / store: in the Don't Stop kit only when the capability
# selection asks for them (Ultimate turns both on).
CREATE_TOOL_NAMES = frozenset(
    {
        "register_tool",
        "update_tool",
        "delete_tool",
        "test_tool",
        "list_tools_v2",
        "search_store",
        "install_store_package",
    }
)

# CRUD / create-tools / store. Never drop these from the letter kit.
KEEP_TOOL_NAMES = frozenset(
    {
        "list_items_v2",
        "get_item",
        "register_tool",
        "update_tool",
        "delete_tool",
        "test_tool",
        "list_tools_v2",
        "search_store",
        "install_store_package",
    }
)

# Inventory / chrome helpers. Keep them off the model's first-page kit.
NOISE_TOOL_NAMES = frozenset(
    {
        "list_files",
        "list_files_v2",
        "list_items",
        "list_agents",
        "list_agents_v2",
        "list_projects",
        "list_projects_v2",
        "list_tools",
        "list_visions",
        "list_visions_v2",
        "list_saved_views",
        "register_file",
        "format_adapter",
        "generate_test_code",
        "search_tests",
        "summarize_agents",
        "summarize_files",
        "summarize_items",
        "summarize_projects",
        "summarize_tools",
        "summarize_visions",
        "apply_saved_view",
        "save_view",
        "get_view_state",
        "update_view_state",
        "capture_viewport",
    }
)


def _tool_arg_names(item: Mapping[str, Any]) -> str:
    explicit = _text(item.get("args"))
    if explicit:
        return explicit
    schema = item.get("input_schema")
    if isinstance(schema, Mapping):
        props = schema.get("properties")
        if isinstance(props, Mapping) and props:
            return ", ".join(str(key) for key in list(props)[:8])
    return ""


def _selected_tool_ids(value: Any) -> list[str]:
    if isinstance(value, str):
        tokens = [part.strip() for part in value.split(",")]
    elif isinstance(value, (list, tuple, set)):
        tokens = [str(item).strip() for item in value]
    else:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if not token or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def is_user_facing_plugin_id(plugin_id: str, plugin_type: str = "") -> bool:
    """Kernel `base-*` / `preset-*` packages are not user plugins."""
    token = _text(plugin_id)
    if not token or token.startswith("base-") or token.startswith("preset-"):
        return False
    if _text(plugin_type).lower() == "preset":
        return False
    return True


def _capability_token(value: Any) -> str:
    token = _text(value).lstrip("#").lower()
    return token


def _tool_matches_plugin_token(item: Mapping[str, Any], token: str) -> bool:
    if not token:
        return False
    name = _text(item.get("name") or item.get("tool") or item.get("id")).lower()
    if not name:
        return False
    if name == token or name.startswith(f"{token}_"):
        return True
    if _text(item.get("category")).lower() == token:
        return True
    if _text(item.get("package_id")).lower() == token:
        return True
    metadata = item.get("metadata")
    if isinstance(metadata, Mapping):
        if _text(metadata.get("package_id") or metadata.get("plugin_id")).lower() == token:
            return True
        if _text(metadata.get("category")).lower() == token:
            return True
    return False


def _expand_selected_tool_ids(
    selected_ids: Any,
    rows: list[Mapping[str, Any]],
    by_name: Dict[str, Mapping[str, Any]],
) -> list[str]:
    """Map `#github` onto github_* / category / package_id matches."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in _selected_tool_ids(selected_ids):
        token = _capability_token(raw)
        if not token:
            continue
        if raw in by_name and raw not in seen:
            out.append(raw)
            seen.add(raw)
        elif token in by_name and token not in seen:
            out.append(token)
            seen.add(token)
        for item in rows:
            name = _text(item.get("name") or item.get("tool"))
            if not name or name in seen:
                continue
            if _tool_matches_plugin_token(item, token):
                out.append(name)
                seen.add(name)
    return out


def resolve_selected_tool_ids(context: Mapping[str, Any] | None) -> list[str]:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("selected_tool_ids"),
        overrides.get("selected_tool_ids"),
        captured.get("selected_tool_ids"),
    ):
        ids = _selected_tool_ids(candidate)
        if ids:
            return ids
    return []


def resolve_capability_selection(context: Mapping[str, Any] | None) -> list[str]:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("capability_selection"),
        overrides.get("capability_selection"),
        captured.get("capability_selection"),
    ):
        if isinstance(candidate, (list, tuple, set)) and candidate:
            return [str(item).strip() for item in candidate if str(item).strip()]
    return []


def resolve_ultimate_access(context: Mapping[str, Any] | None) -> bool:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    tools = _mapping(_mapping(ctx.get("plugin")).get("tools"))
    for candidate in (
        ctx.get("ultimate_access"),
        overrides.get("ultimate_access"),
        captured.get("ultimate_access"),
        tools.get("ultimate_access"),
    ):
        if candidate is not None and candidate != "":
            return _is_truthy(candidate)
    return False


def resolve_unlimited_kit(context: Mapping[str, Any] | None) -> bool:
    """No 20-tool cap. Under Don't Stop the kit is the coding kit, not the
    whole registry (see resolve_coding_kit)."""
    if resolve_dont_stop(context) or resolve_ultimate_access(context):
        return True
    caps = {item.lower() for item in resolve_capability_selection(context)}
    return "create_tools" in caps or "use_store" in caps


def resolve_coding_kit(context: Mapping[str, Any] | None) -> bool:
    """Don't Stop / Ultimate send DONT_STOP_CORE_TOOL_NAMES plus #-named tools."""
    return resolve_dont_stop(context) or resolve_ultimate_access(context)


def resolve_kit_create_tools(context: Mapping[str, Any] | None) -> bool:
    if resolve_ultimate_access(context):
        return True
    caps = {item.lower() for item in resolve_capability_selection(context)}
    return "create_tools" in caps or "use_store" in caps


def _kit_entry(name: str, item: Mapping[str, Any]) -> Dict[str, Any]:
    entry = {
        "name": name,
        "args": _tool_arg_names(item),
        "why": _text(item.get("description") or item.get("why")),
    }
    schema = item.get("input_schema")
    if isinstance(schema, Mapping) and schema:
        entry["input_schema"] = dict(schema)
    return entry


def letter_tool_kit(
    raw: Any,
    *,
    selected_ids: Any = None,
    unlimited: bool = False,
    limit: int = 20,
    plugin_ids: Any = None,
    coding_kit: bool = False,
    create_tools: bool = False,
) -> list[Dict[str, Any]]:
    """Rank work tools first, keep CRUD/create-tools, union #tool / #plugin ids.

    ``coding_kit`` (Don't Stop / Ultimate): only DONT_STOP_CORE_TOOL_NAMES,
    the create-tools when ``create_tools``, and what the user named with `#`.
    Enabled plugins are not held in that kit; `#github` brings them in.
    """
    rows = [item for item in list(raw or []) if isinstance(item, Mapping)]
    by_name: Dict[str, Mapping[str, Any]] = {}
    order: list[str] = []
    for item in rows:
        name = _text(item.get("name") or item.get("tool"))
        if not name or name in by_name:
            continue
        by_name[name] = item
        order.append(name)
    selected = _expand_selected_tool_ids(selected_ids, rows, by_name)
    if coding_kit:
        ranked = [name for name in DONT_STOP_CORE_TOOL_NAMES if name in by_name]
        if create_tools:
            ranked += [name for name in order if name in CREATE_TOOL_NAMES]
        for name in selected:
            if name not in ranked:
                ranked.append(name)
        return [_kit_entry(name, by_name[name]) for name in ranked]
    plugin_held = _expand_selected_tool_ids(plugin_ids, rows, by_name)
    core = [name for name in CORE_TOOL_NAMES if name in by_name]
    keep = [name for name in order if name in KEEP_TOOL_NAMES and name not in core]
    for name in plugin_held:
        if name not in core and name not in keep:
            keep.append(name)
    drop_noise = bool(core or keep)
    rest = [
        name
        for name in order
        if name not in core
        and name not in keep
        and name not in selected
        and not (drop_noise and name in NOISE_TOOL_NAMES)
    ]
    ranked: list[str] = []
    for group in (core, keep, selected, rest):
        for name in group:
            if name not in ranked:
                ranked.append(name)
    if not unlimited:
        cap = max(1, int(limit or 20))
        held_names = set(KEEP_TOOL_NAMES) | set(selected) | set(plugin_held)
        held = [name for name in ranked if name in held_names]
        head = [name for name in ranked if name not in held][:cap]
        ranked = []
        for name in head + held:
            if name not in ranked:
                ranked.append(name)
    return [_kit_entry(name, by_name[name]) for name in ranked]


def compact_tool_schemas(
    raw: Any,
    *,
    limit: int = 20,
    selected_ids: Any = None,
    unlimited: bool = False,
    plugin_ids: Any = None,
) -> list[Dict[str, Any]]:
    """Keep disk-work tools first. Drop inventory/chrome noise from the letter kit."""
    return letter_tool_kit(
        raw,
        selected_ids=selected_ids,
        unlimited=unlimited,
        limit=limit,
        plugin_ids=plugin_ids,
    )


def resolve_enabled_plugin_ids(context: Mapping[str, Any] | None) -> list[str]:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get("enabled_plugin_ids"),
        overrides.get("enabled_plugin_ids"),
        captured.get("enabled_plugin_ids"),
    ):
        ids = [
            token
            for token in _selected_tool_ids(candidate)
            if is_user_facing_plugin_id(token)
        ]
        if ids:
            return ids
    return []


def resolve_tool_schemas(context: Mapping[str, Any] | None) -> list[Dict[str, Any]]:
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    selected = resolve_selected_tool_ids(ctx)
    unlimited = resolve_unlimited_kit(ctx)
    plugin_ids = resolve_enabled_plugin_ids(ctx)
    for candidate in (
        ctx.get("tool_schemas"),
        overrides.get("tool_schemas"),
        captured.get("tool_schemas"),
    ):
        if isinstance(candidate, (list, tuple)) and candidate:
            return letter_tool_kit(
                candidate,
                selected_ids=selected,
                unlimited=unlimited,
                plugin_ids=plugin_ids,
                coding_kit=resolve_coding_kit(ctx),
                create_tools=resolve_kit_create_tools(ctx),
            )
    return []


# Private tool-call keys only the host may set. A model that writes one into
# its args must not approve its own call, so the letter path drops them and
# sets its own. The executor reads them in tools/runtime/tool_executor.py.
LETTER_PRIVATE_TOOL_KEYS = (
    "_permission_approved",
    "_cost_approved",
    "__approved__",
    "_dont_stop_approved",
    "_harness_tool_timeout_seconds",
    "_line_numbers",
)
LETTER_TOOL_TIMEOUT_KEY = "_harness_tool_timeout_seconds"
DONT_STOP_APPROVED_KEY = "_dont_stop_approved"
LINE_NUMBERS_KEY = "_line_numbers"


def prepare_letter_tool_args(
    name: str,
    args: Mapping[str, Any] | None,
    *,
    dont_stop: bool = False,
    tool_timeout_seconds: int | None = None,
) -> Dict[str, Any]:
    """Model args for a letter `run_tool`, plus the host's own private keys.

    - Don't Stop / Ultimate: mark the call so the executor skips the
      confirmation gate for the tools it lists as autonomy-safe (run_script,
      web_search, read_url, delete_run). Nobody can answer a confirmation
      mid-run on the letter path, so without this those tools always failed.
    - The harness tool timeout, so run_script ends its process before the
      host gives up on the call.
    - read_file numbers its lines for the agent.
    """
    payload = dict(args) if isinstance(args, Mapping) else {}
    for key in LETTER_PRIVATE_TOOL_KEYS:
        payload.pop(key, None)
    if dont_stop:
        payload[DONT_STOP_APPROVED_KEY] = True
    if tool_timeout_seconds and _text(name) == "run_script":
        payload[LETTER_TOOL_TIMEOUT_KEY] = int(tool_timeout_seconds)
    if _text(name) == "read_file":
        payload[LINE_NUMBERS_KEY] = True
    return payload


def bind_tool_scope(
    args: Mapping[str, Any] | None,
    *,
    project_id: str = "",
    access_scope: str = "",
    user_id: str = "",
    session_id: str = "",
    focus_id: str = "",
) -> Dict[str, Any]:
    payload = dict(args) if isinstance(args, Mapping) else {}
    if _text(user_id):
        payload.setdefault("user_id", _text(user_id))
    if _text(project_id):
        payload.setdefault("project_id", _text(project_id))
    if _text(session_id):
        payload.setdefault("session_id", _text(session_id))
    if _text(focus_id):
        payload.setdefault("focus_id", _text(focus_id))
    if _text(access_scope):
        payload.setdefault("access_scope", _text(access_scope))
    return payload


SELF_READ_TOOL_NAME = "self_read"


def resolve_self_read(context: Mapping[str, Any] | None) -> bool:
    """Query Options self-read toggle. Off by default.

    On = agent may read JuLia's own source via the self_read tool.
    """
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get(SELF_READ_TOOL_NAME),
        overrides.get(SELF_READ_TOOL_NAME),
        captured.get(SELF_READ_TOOL_NAME),
    ):
        if candidate is not None and candidate != "":
            return _is_truthy(candidate)
    return False


def gate_self_read_schemas(
    schemas: Any,
    context: Mapping[str, Any] | None,
) -> list[Dict[str, Any]]:
    """Drop self_read from the letter kit unless self-read is on."""
    rows = list(schemas or [])
    if resolve_self_read(context):
        return rows
    kept: list[Dict[str, Any]] = []
    for item in rows:
        name = ""
        if isinstance(item, Mapping):
            name = _text(item.get("name") or item.get("tool"))
        if name == SELF_READ_TOOL_NAME:
            continue
        kept.append(item)
    return kept


def ensure_self_read_allowed(name: Any, context: Mapping[str, Any] | None) -> None:
    """Refuse run_tool('self_read', ...) when the self-read option is off."""
    if _text(name) == SELF_READ_TOOL_NAME and not resolve_self_read(context):
        raise PermissionError(
            "self_read requires the session's self-read option "
            "(Options > Toggles > Self Read)."
        )


CREATOR_CONTEXT_TOOL_NAME = "read_project"
CREATOR_CONTEXT_TOGGLE_KEY = "creator_context"


def resolve_creator_context(context: Mapping[str, Any] | None) -> bool:
    """Query Options creator-context toggle. Off by default.

    On = the brief names the creator and offers read_project over
    attached projects.
    """
    ctx = _mapping(context)
    captured = _mapping(
        ctx.get("forge_captured_turn_context_v1") or ctx.get("captured_turn_context")
    )
    overrides = _mapping(ctx.get("session_overrides"))
    for candidate in (
        ctx.get(CREATOR_CONTEXT_TOGGLE_KEY),
        overrides.get(CREATOR_CONTEXT_TOGGLE_KEY),
        captured.get(CREATOR_CONTEXT_TOGGLE_KEY),
    ):
        if candidate is not None and candidate != "":
            return _is_truthy(candidate)
    return False


def gate_creator_context_schemas(
    schemas: Any,
    context: Mapping[str, Any] | None,
) -> list[Dict[str, Any]]:
    """Drop read_project from the letter kit unless creator-context is on."""
    rows = list(schemas or [])
    if resolve_creator_context(context):
        return rows
    kept: list[Dict[str, Any]] = []
    for item in rows:
        name = ""
        if isinstance(item, Mapping):
            name = _text(item.get("name") or item.get("tool"))
        if name == CREATOR_CONTEXT_TOOL_NAME:
            continue
        kept.append(item)
    return kept


def ensure_creator_context_allowed(name: Any, context: Mapping[str, Any] | None) -> None:
    """Refuse run_tool('read_project', ...) when creator-context is off."""
    if _text(name) == CREATOR_CONTEXT_TOOL_NAME and not resolve_creator_context(context):
        raise PermissionError(
            "read_project requires the session's creator-context option "
            "(Options > Toggles > Creator Context)."
        )
