"""Node activation: one LLM pulse → ops (create / letter / up / stop / done)."""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Mapping

from agent.forge.engine_client import (
    DEFAULT_COMPLETE_TIMEOUT_SECONDS,
    clamp_complete_timeout,
)
from agent.forge.runtime.models import (
    display_role_models,
    format_when_help,
    is_self_token,
    pick_created_model,
    pick_created_thinking,
    selected_role_tokens,
)
from agent.forge.runtime.tree import (
    HARNESS_CODE,
    MAX_NODES,
    can_create,
    children_of,
    create_node,
    get_node,
    resolve_model,
    seed_if_empty,
    top_code,
    visible_to,
)

MAX_PULSES = 24
MAX_PULSES_PER_NODE = 16
TOP_TRANSIENT_RETRY_LIMIT = 3

DEFAULT_WORK_TOOLS = [
    {"name": "read_file", "args": "path", "why": "read a project file"},
    {"name": "list_dir", "args": "path", "why": "list a folder on disk"},
    {"name": "search_code", "args": "pattern, path, glob", "why": "search file contents"},
    {
        "name": "search_replace",
        "args": "path, old_string, new_string",
        "why": "edit one hunk of a file",
    },
    {
        "name": "write_file",
        "args": "path, content",
        "why": "create or overwrite a project file",
    },
    {
        "name": "run_script",
        "args": "command or path",
        "why": "run a script in the project",
    },
    {
        "name": "create_item",
        "args": "title, content",
        "why": "create a workspace item",
    },
    {"name": "get_item", "args": "item_id", "why": "read one workspace item"},
    {"name": "list_items", "args": "query", "why": "list workspace items"},
    {"name": "search_items", "args": "query", "why": "search workspace items"},
    {
        "name": "update_item",
        "args": "item_id, title, content",
        "why": "update a workspace item",
    },
    {"name": "delete_item", "args": "item_id", "why": "delete a workspace item"},
]

_FENCE_OPEN = re.compile(r"```(?:activation|json)\b", re.IGNORECASE)
_QUESTION_HINTS = (
    "wait for",
    "standing by",
    "your answer",
    "please specify",
    "would you like",
    "should we",
    "keep or delete",
)


def is_question_text(text: str) -> bool:
    token = str(text or "").strip()
    if not token:
        return False
    if "?" in token:
        return True
    lowered = token.lower()
    return any(hint in lowered for hint in _QUESTION_HINTS)


def _extract_json_value(blob: str) -> Any | None:
    text = str(blob or "")
    for opener, closer in (("[", "]"), ("{", "}")):
        start = text.find(opener)
        if start < 0:
            continue
        depth = 0
        in_str = False
        escape = False
        for index, char in enumerate(text[start:], start):
            if in_str:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_str = False
                continue
            if char == '"':
                in_str = True
                continue
            if char == opener:
                depth += 1
            elif char == closer:
                depth -= 1
                if depth == 0:
                    candidate = text[start : index + 1]
                    try:
                        return json.loads(candidate)
                    except json.JSONDecodeError:
                        pass
                    try:
                        return json.loads(candidate, strict=False)
                    except json.JSONDecodeError:
                        break
    return None


def parse_activation(text: str) -> List[Dict[str, Any]]:
    blob = str(text or "").strip()
    if not blob:
        return []
    raw = blob
    match = _FENCE_OPEN.search(blob)
    if match:
        raw = blob[match.end() :]
        if raw.startswith("\n"):
            raw = raw[1:]
    else:
        header_match = re.match(r"^(?:activation|json)\s*\n+", raw, re.IGNORECASE)
        if header_match:
            raw = raw[header_match.end() :]

    parsed: Any = _extract_json_value(raw)
    if parsed is None and raw is not blob:
        parsed = _extract_json_value(blob)
    if parsed is None:
        up_match = re.search(r'["\']op["\']\s*:\s*["\']up["\']\s*,\s*["\']text["\']\s*:\s*["\'](.*?)["\']\s*(?:}|\n|,)', blob, re.DOTALL)
        if up_match:
            return [{"op": "up", "text": up_match.group(1).replace("\\n", "\n")}]
        cleaned_blob = re.sub(r"^(?:activation|json)\s*\n+", "", blob, flags=re.IGNORECASE).strip()
        return [{"op": "up", "text": cleaned_blob}]
    if isinstance(parsed, dict):
        if isinstance(parsed.get("actions") or parsed.get("ops"), list):
            parsed = parsed.get("actions") or parsed.get("ops")
        elif parsed.get("op") or parsed.get("kind"):
            parsed = [parsed]
        else:
            return [{"op": "up", "text": blob}]
    if not isinstance(parsed, list):
        return [{"op": "up", "text": blob}]
    ops: List[Dict[str, Any]] = []
    for item in parsed:
        if not isinstance(item, Mapping):
            continue
        op = str(item.get("op") or item.get("kind") or "").strip().lower()
        op = {
            "create_node": "create",
            "write": "letter",
            "send": "letter",
            "report": "up",
            "halt": "stop",
            "retire": "stop",
            "ask_human": "ask",
            "question": "ask",
        }.get(op, op)
        if op not in {"create", "letter", "up", "stop", "done", "ask"}:
            continue
        rec = {
            "op": op,
            "role": str(item.get("role") or "").strip().lower(),
            "heading": str(item.get("heading") or item.get("name") or "").strip(),
            "to": str(item.get("to") or item.get("code") or item.get("id") or "").strip(),
            "text": str(item.get("text") or item.get("body") or item.get("prompt") or "").strip(),
            "speech": str(item.get("speech") or item.get("speech_text") or "").strip(),
            "model": str(item.get("model") or item.get("model_token") or "").strip(),
            "options": item.get("options") if isinstance(item.get("options"), list) else [],
        }
        if "done" in item:
            rec["done"] = item.get("done")
        ops.append(rec)
    return ops or [{"op": "up", "text": blob}]


def op_done_flag(raw: Mapping[str, Any] | None) -> bool:
    """True when an op carries done (on the up, or as its own op)."""
    data = raw if isinstance(raw, Mapping) else {}
    if str(data.get("op") or "") == "done":
        return True
    if "done" not in data:
        return False
    value = data.get("done")
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    token = str(value or "").strip().lower()
    return token in {"true", "1", "yes", "done"}


def _append_mail(run: Dict[str, Any], *, src: str, dst: str, text: str) -> None:
    mail = list(run.get("mail") or [])
    mail.append({"from": src, "to": dst, "text": text})
    run["mail"] = mail


def _log(
    run: Dict[str, Any],
    *,
    src: str,
    op: str,
    to: str = "",
    text: str = "",
    role: str = "",
) -> None:
    rows = list(run.get("activations") or [])
    rows.append({"from": src, "op": op, "to": to, "text": text, "role": role})
    run["activations"] = rows


def _mail_for(run: Mapping[str, Any], ident: str, *, incoming: bool) -> List[Dict[str, Any]]:
    key = "to" if incoming else "from"
    return [
        dict(item)
        for item in list(run.get("mail") or [])
        if str(item.get(key) or "") == ident
    ]


def _set_node(run: Dict[str, Any], ident: str, **fields: Any) -> None:
    nodes = list(run.get("nodes") or [])
    for node in nodes:
        if str(node.get("id") or "") == ident:
            node.update(fields)
            break
    run["nodes"] = nodes


def _allowed_targets(run: Mapping[str, Any], actor_id: str) -> set[str]:
    return {str(item.get("id") or "") for item in visible_to(run.get("nodes") or [], actor_id)}


def apply_ops(
    run: Dict[str, Any],
    actor_id: str,
    ops: List[Mapping[str, Any]],
) -> Dict[str, Any]:
    actor = get_node(run.get("nodes") or [], actor_id) or {}
    actor_role = str(actor.get("role") or "child")
    enqueue: List[str] = []
    public: List[str] = []
    speak: List[str] = []
    minted: set[str] = set()

    for raw in ops:
        op = str(raw.get("op") or "")
        if op == "create":
            role = str(raw.get("role") or "child")
            if role not in {"parent", "child"}:
                role = "child"
            if not can_create(actor_role, role):
                continue
            if not run.get("dont_stop"):
                max_nodes_limit = int(run.get("max_nodes") or MAX_NODES)
                if len([n for n in run.get("nodes") or [] if n.get("role") != "harness"]) >= max_nodes_limit:
                    continue
            heading = str(raw.get("heading") or role)
            chosen_model = pick_created_model(
                role=role,
                heading=heading,
                requested=str(raw.get("model") or ""),
                availability=run.get("model_availability"),
                fallback=resolve_model(run),
            )
            chosen_thinking = pick_created_thinking(
                role=role,
                model_token=chosen_model,
                availability=run.get("model_availability"),
                default_thinking=str(run.get("thinking") or ""),
            )
            node = create_node(
                run["nodes"],
                boss_id=actor_id,
                role=role,
                heading=heading,
                model_token=chosen_model,
                thinking=chosen_thinking,
            )
            minted.add(node["id"])
            _set_node(run, node["id"], summary=f"created by {actor_id}")
            _log(
                run,
                src=actor_id,
                op="create",
                to=node["id"],
                text=str(raw.get("heading") or ""),
                role=role,
            )
            continue
        if op == "letter":
            target = str(raw.get("to") or "")
            allowed = _allowed_targets(run, actor_id) | minted
            if not target or target not in allowed:
                continue
            text = str(raw.get("text") or "").strip() or "(no text)"
            _append_mail(run, src=actor_id, dst=target, text=text)
            _set_node(run, target, status="queued", summary=f"letter from {actor_id}")
            _log(run, src=actor_id, op="letter", to=target, text=text)
            if target not in enqueue:
                enqueue.append(target)
            continue
        if op == "stop":
            target = str(raw.get("to") or "")
            if actor_role == "child":
                continue
            allowed = _allowed_targets(run, actor_id) | minted
            if not target or target not in allowed or target == actor_id:
                continue
            _set_node(run, target, status="stopped", summary=f"stopped by {actor_id}")
            _log(run, src=actor_id, op="stop", to=target, text="")
            continue
        if op == "up":
            text = str(raw.get("text") or "").strip()
            if not text:
                continue
            boss = str(actor.get("boss_id") or HARNESS_CODE)
            _append_mail(run, src=actor_id, dst=boss, text=text)
            _log(run, src=actor_id, op="up", to=boss, text=text)
            if text.lower() != "ok":
                run["last_public"] = text
            if boss == HARNESS_CODE:
                public.append(text)
                if is_question_text(text):
                    run["asking_human"] = True
                    run["ask_prompt"] = text
                # Optional short spoken digest for read-aloud. The full up text
                # stays the chat/output version; speech is the TTS version.
                speech = str(raw.get("speech") or "").strip()
                if speech and speech.lower() != text.lower():
                    speak.append(speech)
                    run["last_speech"] = speech
            elif boss not in enqueue:
                enqueue.append(boss)
            if op_done_flag(raw) and not run.get("asking_human"):
                _set_node(run, actor_id, status="done", summary="done")
                _log(run, src=actor_id, op="done", to="", text="")
            continue
        if op == "ask":
            text = str(raw.get("text") or "").strip()
            if not text:
                continue
            _append_mail(run, src=actor_id, dst=HARNESS_CODE, text=text)
            _log(run, src=actor_id, op="ask", to=HARNESS_CODE, text=text)
            public.append(text)
            run["last_public"] = text
            run["asking_human"] = True
            run["ask_prompt"] = text
            options = raw.get("options") if isinstance(raw.get("options"), list) else []
            run["ask_options"] = options
            continue
        if op == "done":
            if run.get("asking_human"):
                continue
            _set_node(run, actor_id, status="done", summary="done")
            _log(run, src=actor_id, op="done", to="", text="")
    return {"enqueue": enqueue, "public": public, "speech": speak}


def _format_tree_lines(nodes: List[Mapping[str, Any]]) -> str:
    if not nodes:
        return "(none yet)"
    lines = []
    for node in nodes:
        lines.append(
            f"- {node.get('id')} {node.get('role')} {node.get('status')} "
            f"{node.get('heading')}"
        )
    return "\n".join(lines)


def _format_mail(rows: List[Mapping[str, Any]]) -> str:
    if not rows:
        return "(none)"
    return "\n".join(f"- from {item.get('from')}: {item.get('text')}" for item in rows[-8:])


def _tool_arg_names(item: Mapping[str, Any]) -> str:
    explicit = str(item.get("args") or "").strip()
    if explicit:
        return explicit
    schema = item.get("input_schema")
    if isinstance(schema, Mapping):
        props = schema.get("properties")
        if isinstance(props, Mapping) and props:
            return ", ".join(str(key) for key in list(props)[:8])
    return ""


def _tool_output_text(value: Any) -> str:
    if isinstance(value, (dict, list)):
        try:
            return json.dumps(value, ensure_ascii=False)[:8000]
        except (TypeError, ValueError):
            return str(value)[:8000]
    return str(value or "")[:8000]


def _tools_for_engine(run: Mapping[str, Any], role: str = "") -> list[Dict[str, Any]]:
    actor_role = str(role or "").strip().lower()
    if actor_role in {"god", "parent"}:
        return []
    rows = [item for item in list(run.get("tool_schemas") or []) if isinstance(item, Mapping)]
    if not rows:
        rows = list(DEFAULT_WORK_TOOLS)
    tools: list[Dict[str, Any]] = []
    seen: set[str] = set()
    cap = len(rows) if run.get("dont_stop") or len(rows) > 32 else 32
    for item in rows[:cap]:
        name = str(item.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        schema = item.get("input_schema")
        if not isinstance(schema, Mapping) or not schema:
            schema = {"type": "object", "properties": {}}
        tools.append(
            {
                "name": name,
                "description": str(item.get("description") or item.get("why") or name),
                "input_schema": dict(schema),
            }
        )
    return tools


def _build_user_content(run: Mapping[str, Any], user_text: str) -> Any:
    audio_parts = list(run.get("audio_parts") or [])
    if not audio_parts:
        return user_text
    blocks: list[Dict[str, Any]] = []
    if user_text:
        blocks.append({"type": "text", "text": user_text})
    for audio in audio_parts:
        if not isinstance(audio, Mapping):
            continue
        data = audio.get("base64")
        if not data and isinstance(audio.get("raw"), (bytes, bytearray)):
            import base64
            data = base64.b64encode(audio["raw"]).decode("ascii")
        if not data:
            continue
        fmt = str(audio.get("format") or "").strip().lower()
        mime = str(audio.get("media_type") or "").strip().lower()
        if not fmt:
            fmt = mime.replace("audio/", "").split(";")[0].strip() if mime.startswith("audio/") else "wav"
        if fmt in {"mpeg", "x-mp3"}:
            fmt = "mp3"
        elif fmt in {"x-wav", "wave"}:
            fmt = "wav"
        elif fmt == "x-m4a":
            fmt = "m4a"
        blocks.append(
            {
                "type": "input_audio",
                "input_audio": {
                    "data": data,
                    "format": fmt,
                },
            }
        )
    return blocks if blocks else user_text


def _transcript_for(
    run: Dict[str, Any],
    actor_id: str,
    prompt: str,
    user_text: str,
) -> list[Dict[str, Any]]:
    bag = run.setdefault("transcripts", {})
    rows = bag.get(actor_id)
    if not isinstance(rows, list) or not rows:
        user_content = _build_user_content(run, user_text)
        rows = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_content},
        ]
        bag[actor_id] = rows
        return rows
    rows[0] = {"role": "system", "content": prompt}
    return rows


def _append_assistant_turn(
    messages: list[Dict[str, Any]],
    text: str,
    calls: list[Dict[str, Any]],
) -> None:
    message: Dict[str, Any] = {"role": "assistant", "content": str(text or "")}
    if calls:
        message["tool_calls"] = [
            {
                "id": str(item.get("call_id") or item.get("id") or f"c{index + 1}"),
                "name": str(item.get("name") or ""),
                "arguments": dict(item.get("args") or item.get("arguments") or {}),
            }
            for index, item in enumerate(calls)
            if isinstance(item, Mapping)
        ]
    messages.append(message)


def _append_tool_results(messages: list[Dict[str, Any]], results: list[Any]) -> None:
    declared_calls: Dict[str, str] = {}
    for item in messages:
        if isinstance(item, Mapping) and item.get("role") == "assistant":
            calls = item.get("tool_calls")
            if isinstance(calls, list):
                for call in calls:
                    if isinstance(call, Mapping):
                        cid = str(call.get("id") or "")
                        cname = str(call.get("name") or "")
                        if cid:
                            declared_calls[cid] = cname
                        if cname:
                            declared_calls[cname] = cname
    if not declared_calls:
        return
    seen = {
        str(item.get("tool_call_id") or "")
        for item in messages
        if isinstance(item, Mapping) and item.get("role") == "tool"
    }
    for row in results:
        if not isinstance(row, Mapping):
            continue
        call_id = str(row.get("call_id") or row.get("name") or "tool")
        name = str(row.get("name") or declared_calls.get(call_id) or "tool")
        if call_id in seen:
            continue
        if call_id not in declared_calls and name not in declared_calls:
            continue
        seen.add(call_id)
        messages.append(
            {
                "role": "tool",
                "name": name,
                "tool_call_id": call_id,
                "content": _tool_output_text(row.get("output")),
            }
        )


def _append_user_turn(run: Dict[str, Any], actor_id: str, text: str) -> None:
    """Add a follow-up user row onto an existing node transcript."""
    body = str(text or "").strip()
    if not body and not run.get("audio_parts") and not run.get("has_audio"):
        return
    if not actor_id:
        return
    bag = run.setdefault("transcripts", {})
    rows = bag.get(actor_id)
    if not isinstance(rows, list) or not rows:
        return
    last = rows[-1] if isinstance(rows[-1], Mapping) else {}
    user_content = _build_user_content(run, body)
    if str(last.get("role") or "") == "user" and last.get("content") == user_content:
        return
    rows.append({"role": "user", "content": user_content})


def _ensure_not_model_last(messages: list[Dict[str, Any]]) -> None:
    """Gemini / CLIProxy 400 if the last turn is the model.

    Native tool results count as a user-side function response. Plain assistant
    text does not — pad with Continue. Unanswered tool_calls get a stub result
    so the request does not end on a function call.
    """
    while messages:
        last = messages[-1]
        if not isinstance(last, Mapping):
            break
        role = str(last.get("role") or "")
        calls = last.get("tool_calls")
        has_calls = isinstance(calls, list) and bool(calls)
        if role == "assistant" and not has_calls and not str(last.get("content") or "").strip():
            messages.pop()
            continue
        break
    if not messages:
        messages.append({"role": "user", "content": "Continue."})
        return
    last = messages[-1]
    role = str(last.get("role") or "") if isinstance(last, Mapping) else ""
    if role == "user":
        return
    if role == "tool":
        has_preceding_call = False
        for item in reversed(messages[:-1]):
            if isinstance(item, Mapping) and item.get("role") == "assistant":
                calls = item.get("tool_calls")
                if isinstance(calls, list) and calls:
                    has_preceding_call = True
                break
        if has_preceding_call:
            return
        while messages and isinstance(messages[-1], Mapping) and messages[-1].get("role") == "tool":
            messages.pop()
        if not messages or (isinstance(messages[-1], Mapping) and messages[-1].get("role") == "assistant"):
            messages.append({"role": "user", "content": "Continue."})
        return
    if role == "assistant" and isinstance(last, Mapping):
        calls = last.get("tool_calls")
        if isinstance(calls, list) and calls:
            seen = {
                str(item.get("tool_call_id") or "")
                for item in messages
                if isinstance(item, Mapping) and item.get("role") == "tool"
            }
            missing = False
            for index, call in enumerate(calls):
                if not isinstance(call, Mapping):
                    continue
                call_id = str(call.get("id") or f"c{index + 1}")
                if call_id in seen:
                    continue
                missing = True
                messages.append(
                    {
                        "role": "tool",
                        "name": str(call.get("name") or "tool"),
                        "tool_call_id": call_id,
                        "content": "(no result)",
                    }
                )
            if missing:
                return
    messages.append({"role": "user", "content": "Continue."})


def format_work_tools(run: Mapping[str, Any]) -> str:
    raw = run.get("tool_schemas")
    rows = [item for item in list(raw or []) if isinstance(item, Mapping)]
    if not rows:
        rows = list(DEFAULT_WORK_TOOLS)
    lines: List[str] = []
    seen: set[str] = set()
    for item in rows[:32]:
        name = str(item.get("name") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        args = _tool_arg_names(item)
        why = str(item.get("description") or item.get("why") or "").strip()
        suffix = f" — {why}" if why else ""
        lines.append(f"- {name}({args}){suffix}" if args else f"- {name}{suffix}")
    return "\n".join(lines) if lines else "- write_file(path, content)"


UNFINISHED_STATUSES = {"queued", "waiting", "activating"}


def unfinished_worker_ids(run: Mapping[str, Any] | None) -> list[str]:
    """Parent/child nodes that still owe work. The top node is not a worker."""
    top = top_code(str((run or {}).get("mode") or "child"))
    ids: list[str] = []
    for node in list((run or {}).get("nodes") or []):
        if not isinstance(node, Mapping):
            continue
        if str(node.get("role") or "") not in {"parent", "child"}:
            continue
        if str(node.get("status") or "") in UNFINISHED_STATUSES:
            ident = str(node.get("id") or "").strip()
            if ident and ident != top:
                ids.append(ident)
    return ids


def top_node_is_done(run: Mapping[str, Any] | None) -> bool:
    mode = str((run or {}).get("mode") or "child")
    node = get_node((run or {}).get("nodes") or [], top_code(mode)) or {}
    return str(node.get("status") or "") == "done"


def tree_work_this_turn(run: Mapping[str, Any] | None) -> bool:
    """True if the top node created or lettered workers after the last user letter."""
    acts = [
        item
        for item in list((run or {}).get("activations") or [])
        if isinstance(item, Mapping)
    ]
    start = 0
    for index, item in enumerate(acts):
        if str(item.get("op") or "") == "letter" and str(item.get("from") or "") == HARNESS_CODE:
            start = index + 1
    for item in acts[start:]:
        op = str(item.get("op") or "")
        if op == "create":
            return True
        if op == "letter" and str(item.get("from") or "") != HARNESS_CODE:
            return True
    return False


def _restore_queue(run: Dict[str, Any], start_id: str) -> List[str]:
    leftover = [
        str(item).strip()
        for item in list(run.get("queue") or [])
        if str(item).strip() and str(item).strip() != start_id
    ]
    run["queue"] = []
    return leftover


def _enqueue_boss_if_settled(
    run: Mapping[str, Any],
    actor_id: str,
    queue: List[str],
) -> None:
    node = get_node(run.get("nodes") or [], actor_id) or {}
    boss = str(node.get("boss_id") or "").strip()
    if not boss or boss == HARNESS_CODE:
        return
    kids = children_of(run.get("nodes") or [], boss)
    if not kids:
        return
    settled = {"done", "stopped", "error"}
    if all(str(item.get("status") or "") in settled for item in kids):
        if boss not in queue:
            queue.append(boss)


def role_work_guidance(
    role: str,
    availability: Mapping[str, Any] | None,
    query_bar_model: str = "",
) -> str:
    """God decides and distributes. Parent plans. Child does the work.

    Self in model availability is the query-bar LLM on a *new* node. It does
    not collapse God/Parent into doing the work themselves.
    """
    token = str(role or "child").strip().lower()
    child_models = selected_role_tokens(availability, "child")
    parent_models = selected_role_tokens(availability, "parent")
    child_list = display_role_models(child_models, query_bar_model)
    parent_list = display_role_models(parent_models, query_bar_model)
    uses_self = any(is_self_token(item) for item in parent_models + child_models)
    self_line = (
        "Self is a new node that uses the query-bar LLM and thinking. It is not this node. "
        "God vs Child is the role (create vs do the work), not which model. "
        "Create and letter those nodes; do not skip them because they share your LLM. "
        if uses_self
        else ""
    )

    if token == "child":
        return (
            "You are a work doer. Implement with tools "
            "(search_code, list_dir, search_replace, write_file, create_item, and the rest). "
            "Prefer search_replace over rewriting a whole file. "
            "Do not paste a whole app as markdown. Do not plan a tree or create nodes. "
            "Do not `stop` yourself. Use tools. "
            "Only `up` after the work ran, and name what changed.\n"
        )

    if token == "parent":
        return (
            "You are a work planner. Turn the decision into ordered slices. "
            f"Child models ({child_list}) are the work doers. "
            f"{self_line}"
            "Create or reuse children and `letter` each slice in the same activation: "
            "goal, paths, done-when. Do not do the file work yourself. "
            "Most work tokens should land on children — about 80% is the aim, not a hard meter. "
            "Talk/meta or one path / one fact you may handle. "
            "Do not `up` to your boss until the children have written files or reported. "
            "When you `up`, name what the children changed.\n"
        )

    return (
        "You are the ultimate decision maker and distributor. "
        "Decide what should happen and who should do it. "
        "Do not plan file-level steps. Do not do the work with tools.\n"
        f"Parent models ({parent_list}) are work planners. "
        f"Child models ({child_list}) are work doers. "
        f"{self_line}"
        "Default for a real job: create parent(s) and `letter` each the decision and scope "
        "in the same activation. One tiny slice may go straight to a child. "
        "Most work tokens should land on children — about 80% is the aim, not a hard meter.\n"
        "Letter text is a directed brief: decision, scope, done-when. "
        "Not \"look around\" or \"handle it\". "
        "`up` to U0 is the user message. Put done on that same up "
        "(true = this is the reply; false = the tree is still working). "
        "TOOL_CALLS yourself only for one path / one fact. "
        "Lower nodes report to you; you continue or stop them. "
        "Send done with the up after implementers have finished and you have said what changed.\n"
    )


def build_prompt(run: Mapping[str, Any], actor_id: str, user_text: str) -> str:
    actor = get_node(run.get("nodes") or [], actor_id) or {}
    role = str(actor.get("role") or "child")
    boss = str(actor.get("boss_id") or HARNESS_CODE)
    tree = visible_to(run.get("nodes") or [], actor_id)
    incoming = _mail_for(run, actor_id, incoming=True)
    outgoing = _mail_for(run, actor_id, incoming=False)
    if role == "god":
        may = "create parent or child; letter or stop anyone in your tree; write up to U0"
    elif role == "parent":
        may = "create child only; letter or stop your children; write up to your boss"
    else:
        may = "you cannot create; do the work; write up to your boss"
    extras: list[str] = []
    last_tools = list(run.get("last_tools") or [])
    if last_tools:
        extras.append("Last tool results:")
        for row in last_tools:
            if not isinstance(row, Mapping):
                continue
            extras.append(f"- {row.get('name') or 'tool'} => {row.get('output')}")
    last_human = run.get("last_human")
    if isinstance(last_human, Mapping) and last_human.get("text"):
        extras.append("Last human answer:")
        extras.append(f"- {last_human.get('text')}")
    extra_block = f"\n{chr(10).join(extras)}\n" if extras else ""
    query_bar_model = str(resolve_model(run) or "").strip()
    own_model = str(actor.get("model_token") or query_bar_model).strip()
    own_thinking = str(actor.get("thinking") or run.get("thinking") or "").strip()
    thinking_line = f" Query-bar thinking: {own_thinking}." if own_thinking else ""
    project_title = str(run.get("project_title") or "").strip()
    workspace_path = str(run.get("workspace_path") or "").strip()
    creator_name = str(run.get("creator_name") or "").strip()
    creator_note = str(run.get("creator_note") or "").strip()
    creator_block = str(run.get("creator_block") or "").strip()
    project_instructions = str(run.get("project_instructions") or "").strip()
    project_goals = str(run.get("project_goals") or "").strip()
    work_state = str(run.get("work_state") or "").strip()
    abilities_note = str(run.get("abilities_note") or "").strip()

    context_sections: list[str] = []
    if project_title:
        context_sections.append(f"Project: {project_title}")
    if workspace_path:
        context_sections.append(f"Workspace directory: {workspace_path}")
    if creator_name:
        context_sections.append(f"Creator: {creator_name}")
    if creator_note:
        context_sections.append(f"Creator context: {creator_note}")
    if creator_block:
        context_sections.append(creator_block)
    if project_instructions:
        context_sections.append(f"Project instructions (always on):\n{project_instructions}")
    if project_goals:
        context_sections.append(
            f"Project goals (the living plan; sharpen, never shrink):\n{project_goals}"
        )
    if work_state:
        context_sections.append(f"Where you left off:\n{work_state}")
    if abilities_note:
        context_sections.append(abilities_note)

    mode = str(run.get("mode") or "child")
    is_top = actor_id == top_code(mode)
    top_context_block = f"{chr(10).join(context_sections)}\n\n" if context_sections else ""
    child_context_line = ""
    if not is_top and (project_title or workspace_path or creator_name):
        parts: list[str] = []
        if project_title:
            parts.append(f"Project: {project_title}")
        if workspace_path:
            parts.append(f"Workspace: {workspace_path}")
        if creator_name:
            parts.append(f"Creator: {creator_name}")
        child_context_line = f"{', '.join(parts)}\n"
    if is_top:
        model_lines = (
            f"You are the top node. Use the model selected in the query bar: {own_model}.{thinking_line}\n"
            "Do not pick a different model for yourself.\n"
        )
        if role == "god":
            model_lines += (
                "When you create parent or child nodes, Forge picks their models from Model availability. "
                "You may set model on create to choose; otherwise Forge matches the When note to your heading.\n"
                f"{format_when_help(run.get('model_availability'), fallback=query_bar_model)}\n"
            )
        elif role == "parent":
            model_lines += (
                "When you create child nodes, Forge picks from Child model availability / When notes.\n"
                f"{format_when_help(run.get('model_availability'), fallback=query_bar_model)}\n"
            )
    else:
        if role == "parent":
            duty = "Plan the work. Do not change your model."
        elif role == "god":
            duty = "Decide and distribute. Do not change your model."
        else:
            duty = "Do the work. Do not change your model."
        model_lines = (
            f"Your model is already chosen: {own_model}.{thinking_line}\n"
            f"{duty}\n"
        )
    audio_note = ""
    if run.get("audio_parts") or run.get("has_audio"):
        audio_note = " (Spoken voice / audio recording attached. Listen to the audio to hear and answer the spoken request.)"

    return (
        f"You are {actor_id}, a {role} node.\n"
        f"{model_lines}"
        f"{top_context_block if is_top else child_context_line}"
        f"Boss: {boss}. User asked: {user_text or '(spoken voice query / audio attached)'}{audio_note}\n\n"
        f"Nodes you can see:\n{_format_tree_lines(tree)}\n\n"
        f"Mail to you:\n{_format_mail(incoming)}\n\n"
        f"Mail you already sent:\n{_format_mail(outgoing)}\n"
        f"{extra_block}\n"
        f"You may: {may}.\n"
        "Created nodes stay idle until you letter them.\n"
        "Letters only go to a node you can see. Up is how you talk to your boss.\n"
        "Workspace tools (files, items/CRUD, create/update/delete/list tools, and other actions; a spec or markdown essay is not work):\n"
        f"{format_work_tools(run)}\n"
        + (
            "Your message to the user is up. Put done on that same up: "
            '{"op":"up","text":"...","done":true} when this is the reply. '
            '{"op":"up","text":"...","done":false} when the tree is still working. '
            "A following {\"op\":\"done\"} is the same flag. "
            "Do not wait for another pulse to send done.\n"
            "Keep text as the full output (Markdown is fine). Also give speech: a short "
            "read-aloud version of the same answer, 2-4 plain sentences, no Markdown, "
            "headings, tables, code, file paths, URLs, or tool names, under 500 characters. "
            "Lead with the answer or outcome, then what changed or what happens next. "
            "If you cannot summarize yet, omit speech.\n"
            if is_top
            else ""
        )
        + "To wait for the user, op ask (or up a question) and do not done. "
        "The harness shows IRB; their reply comes back as human_answered. "
        "A question plus done is still a wait — do not finish the turn.\n"
        "If the complete call has tools, call them natively. "
        "Otherwise reply with ONLY this — no activation fence:\n"
        "TOOL_CALLS:\n"
        '[{"name":"search_replace","arguments":{"path":"index.html","old_string":"old","new_string":"new"}}]\n'
        f"{role_work_guidance(role, run.get('model_availability'), query_bar_model=query_bar_model)}"
        "Format up text cleanly using structured Markdown (headings, bullet lists, tables, or tree/code blocks). "
        "Do not put unescaped markdown fences that break the activation JSON string syntax.\n"
        "Reply with EITHER a TOOL_CALLS list OR an activation fence (not both):\n"
        "```activation\n"
        '[{"op":"create","role":"parent","heading":"backend","model":"cp/grok-4.6"},'
        '{"op":"letter","to":"g0p0","text":"..."},'
        '{"op":"stop","to":"g0p0c0"},'
        '{"op":"up","text":"...","speech":"...","done":true}]\n'
        "```\n"
    )


def run_activations(
    run: Dict[str, Any],
    *,
    engine_url: str,
    complete_fn: Callable[..., Dict[str, Any]],
    start_id: str,
    user_text: str,
    model_token: str = "",
    resume: bool = False,
) -> Dict[str, Any]:
    from agent.forge.runtime.decide import parse_native_tool_calls, parse_tool_calls

    if model_token:
        run["model_token"] = str(model_token).strip()
    seed_if_empty(run)
    if model_token:
        top = top_code(str(run.get("mode") or "child"))
        _set_node(run, top, model_token=str(model_token).strip())
    run.setdefault("mail", [])
    run.setdefault("activations", [])
    if not resume:
        _append_mail(run, src=HARNESS_CODE, dst=start_id, text=user_text)
        _log(run, src=HARNESS_CODE, op="letter", to=start_id, text=user_text)
        _append_user_turn(run, start_id, user_text)
    leftover = _restore_queue(run, start_id) if resume else []
    queue = [start_id]
    for ident in leftover:
        if ident not in queue:
            queue.append(ident)
    pulses: Dict[str, int] = {}
    public: List[str] = []
    speak: List[str] = []
    last_public_text = str(run.get("last_public") or "").strip()
    exchange_prior_public = last_public_text
    steps = 0
    uncapped = bool(run.get("dont_stop"))
    top_transient_retries = 0
    max_pulses_limit = None if uncapped else int(run.get("max_pulses") or MAX_PULSES)
    max_pulses_per_node_limit = None if uncapped else MAX_PULSES_PER_NODE
    while queue and (max_pulses_limit is None or steps < max_pulses_limit):
        actor_id = queue.pop(0)
        node = get_node(run.get("nodes") or [], actor_id)
        if node is None or str(node.get("status") or "") == "stopped":
            continue
        if str(node.get("role") or "") == "harness":
            continue
        if max_pulses_per_node_limit is not None and pulses.get(actor_id, 0) >= max_pulses_per_node_limit:
            continue
        pulses[actor_id] = pulses.get(actor_id, 0) + 1
        steps += 1
        _set_node(run, actor_id, status="activating", summary="activating")
        prompt = build_prompt(run, actor_id, user_text)
        node_model = str(node.get("model_token") or "").strip() or resolve_model(run)
        timeout_seconds = clamp_complete_timeout(
            run.get("complete_timeout_seconds"),
            default=DEFAULT_COMPLETE_TIMEOUT_SECONDS,
        )
        messages = _transcript_for(run, actor_id, prompt, user_text)
        if resume and actor_id == start_id and run.get("last_tools"):
            _append_tool_results(messages, list(run.get("last_tools") or []))
            run["last_tools"] = []
            resume = False
        from agent.forge.runtime.compact import apply_node_usage, compact_run, usage_tokens

        compact_run(run, actor_id=actor_id)
        messages = run.setdefault("transcripts", {}).get(actor_id) or messages
        _ensure_not_model_last(messages)
        run["transcripts"][actor_id] = messages
        try:
            result = complete_fn(
                engine_url=engine_url,
                messages=messages,
                model_token=node_model,
                timeout_seconds=timeout_seconds,
                tools=_tools_for_engine(run, str(node.get("role") or "")),
            )
        except Exception as exc:  # noqa: BLE001 — surface engine failure to the harness
            msg = str(exc) or exc.__class__.__name__
            boss = str((node or {}).get("boss_id") or HARNESS_CODE)
            from agent.forge.engine_client import is_transient_complete_error

            if (
                boss == HARNESS_CODE
                and uncapped
                and is_transient_complete_error(msg)
                and top_transient_retries < TOP_TRANSIENT_RETRY_LIMIT
            ):
                # Don't Stop: the top node has no boss to decide, so a transient
                # upstream blip must not end the turn. Re-queue it (engine_client
                # already backs off inside each attempt); capped so a dead engine
                # still surfaces instead of spinning forever.
                top_transient_retries += 1
                _set_node(run, actor_id, status="idle", summary=f"engine blip, re-pulse {top_transient_retries}")
                _log(run, src=actor_id, op="up", to=boss, text=f"{msg} — dont_stop re-pulse {top_transient_retries}")
                queue.append(actor_id)
                continue
            _set_node(run, actor_id, status="error", summary=msg[:160])
            _append_mail(run, src=actor_id, dst=boss, text=msg)
            _log(run, src=actor_id, op="up", to=boss, text=msg)
            if boss == HARNESS_CODE:
                # Top node failed — nothing above it to decide; end the turn
                # honestly. Keep only speech produced during THIS exchange:
                # a last_public left over from an earlier turn would read as
                # the answer to a message the model never saw.
                public.append(msg)
                kept = [item for item in public if item and item != msg]
                prior = str(run.get("last_public") or "").strip()
                if (
                    prior
                    and prior.lower() != "ok"
                    and "engine complete failed" not in prior.lower()
                    and prior != exchange_prior_public
                ):
                    kept.append(prior)
                return {
                    "public_text": "\n\n".join(kept).strip() or msg,
                    "speech_text": "\n\n".join(speak).strip(),
                    "tool_calls": [],
                    "error": msg,
                }
            # Worker failed: mail already went up. Let the boss read the mail
            # and re-letter / stop, instead of killing the whole exchange.
            _enqueue_boss_if_settled(run, actor_id, queue)
            if last_public_text:
                public.append(last_public_text)
                run["last_public"] = ""
            continue
        used_in, used_out = usage_tokens(result)
        if used_in:
            run["last_prompt_tokens"] = used_in
        apply_node_usage(
            run,
            actor_id,
            input_tokens=used_in,
            output_tokens=used_out,
            model_token=node_model,
        )
        text = str((result or {}).get("text") or (result or {}).get("content") or "")
        calls = parse_native_tool_calls(result) or parse_tool_calls(text)
        if calls:
            _append_assistant_turn(messages, text, calls)
            _set_node(run, actor_id, status="waiting", summary="asked for a tool")
            run["waiting_id"] = actor_id
            run["queue"] = list(queue)
            return {
                "public_text": "\n\n".join(public),
                "speech_text": "\n\n".join(speak).strip(),
                "tool_calls": calls,
            }
        ops = parse_activation(text)
        _append_assistant_turn(messages, text, [])
        applied = apply_ops(run, actor_id, ops)
        public.extend(applied["public"])
        speak.extend(applied.get("speech") or [])
        last = ops[-1]["op"] if ops else "up"
        current = get_node(run.get("nodes") or [], actor_id) or {}
        actor_boss = str(current.get("boss_id") or HARNESS_CODE)
        if run.get("asking_human") or last == "ask":
            _set_node(
                run,
                actor_id,
                status="waiting",
                summary=str(run.get("ask_prompt") or last)[:160],
            )
        elif last == "done" or str(current.get("status") or "") == "done":
            _enqueue_boss_if_settled(run, actor_id, queue)
        elif applied["enqueue"]:
            _set_node(
                run,
                actor_id,
                status="waiting",
                summary=str(ops[-1].get("text") or last)[:160] if ops else "activated",
            )
        elif last == "up" and actor_boss == HARNESS_CODE:
            # Speech to the user. The top node stays open until it sends done.
            _set_node(
                run,
                actor_id,
                status="waiting",
                summary=str(ops[-1].get("text") or last)[:160],
            )
        elif last == "up":
            _set_node(
                run,
                actor_id,
                status="done",
                summary=str(ops[-1].get("text") or last)[:160],
            )
            _enqueue_boss_if_settled(run, actor_id, queue)
        else:
            # Bare stop / empty fence is not finished work. Keep the node queued
            # so siblings can run and this one can be lettered again.
            _set_node(
                run,
                actor_id,
                status="queued",
                summary=str(ops[-1].get("text") or last)[:160] if ops else "activated",
            )
        for ident in applied["enqueue"]:
            if ident not in queue:
                queue.append(ident)
        if last not in {"done", "up"} and actor_id not in queue:
            queued_others = [
                ident
                for ident in unfinished_worker_ids(run)
                if ident != actor_id and ident not in queue
            ]
            queue.extend(queued_others)
    return {"public_text": "\n\n".join(public).strip() or "", "speech_text": "\n\n".join(speak).strip(), "tool_calls": []}
