"""Node activation: letter in → pulse → ops (create / letter / delete / up)."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait as wait_futures
import json
import re
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Tuple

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
    ROOT_CODE,
    can_create,
    children_of,
    max_nodes_for,
    why_cannot_create,
    create_node,
    delete_subtree,
    get_node,
    is_agent_node,
    letter_targets,
    normalize_mode,
    resolve_model,
    seed_if_empty,
    visible_to,
)

MAX_PULSES = 24
MAX_PULSES_PER_NODE = 16
# Don't Stop re-pulses of a failing top node, per human turn (not per
# harness hop: every `tool_finished` used to restart the budget).
TOP_TRANSIENT_RETRY_LIMIT = 8
# Wait before each Don't Stop re-pulse of a failing n0 (the engine client
# already backed off ~53 s inside each call). Together they ride out about
# half an hour of provider or engine outage. Stop-aware.
TOP_REPULSE_BACKOFF_SECONDS = (0, 0, 0, 60, 120, 300, 600, 600)
# An empty reply gets one re-pulse (with a nudge) per turn, not three: a
# provider filter (Gemini `finish_reason: recitation`) blocks the identical
# prompt every time, so repeats only burn minutes (live 2026-11-04).
EMPTY_REPULSE_LIMIT = 1
# A worker whose pulses fail this many times in one human turn is down
# until the next turn; letters to it are refused with a note to its boss.
NODE_FAILURE_LIMIT = 3
# Forced re-pulses so a node can react to ops Forge refused (node limit,
# bad target), per node per human turn.
REFUSAL_REPULSE_LIMIT = 2
ABORT_POLL_SECONDS = 0.25
# Repeat guard: the same node calling the same tool with the same arguments
# this many times in a row is stuck (a live worker read one file 886 times,
# 2026-09-19). The call is answered "[repeat blocked]" instead of run; after
# REPEAT_GIVE_UP blocked tries the node is stopped and its boss told.
# Status/poll tools get a looser limit: polling a run is legitimate.
REPEAT_LIMIT = 3
REPEAT_POLL_LIMIT = 12
REPEAT_GIVE_UP = 3
_POLL_HINTS = ("status", "state", "poll", "wait", "logs", "list_runs", "tail")
EMPTY_REPLY_NUDGE = (
    "(Forge) Your last reply was empty: no text and no tool call. Reply now: call a "
    "tool, letter your parent or U0 with what you have, or say plainly what you are "
    "waiting for."
)
# Don't Stop: how many times per human turn n0 is told to keep going after it
# went quiet without done:true.
CONTINUE_NUDGE_LIMIT = 40
VERIFY_NUDGE = (
    "(Forge) You sent done, but files were changed after the last check that ran "
    "anything (run_script / start_run / get_run_status). Verify now: run the tests, "
    "the build or the thing the user will use, and read the result. If it passes, "
    'reply with only ```activation\n[{"op":"done"}]\n```; if it fails, fix it. If '
    "nothing can be run for this task, say why and send done."
)
# Nudges in a row with no tool call or new work from n0: it is not going to
# move, so the turn ends (its words stand as the reply).
IDLE_NUDGE_LIMIT = 3
CONTINUE_NUDGE = (
    "(Forge) Don't Stop is on and you did not send done:true, so the run continues. "
    "If the task is finished and verified, reply with only "
    '```activation\n[{"op":"done"}]\n``` (do not repeat your answer). '
    "Otherwise keep working now: call the next tool or letter a child. If you are "
    "blocked on the human, ask them."
)
COMPACT_SUMMARY_PROMPT = (
    "You compress an AI agent's earlier work log so it can keep working with a short "
    "context. Write plain notes, at most 600 words, under these headings: Goal; Done so "
    "far (with exact file paths, commands and results); Decisions; Open problems and "
    "failing checks (exact error lines); Next steps. Keep every path, id, URL and number "
    "exactly. Do not invent anything that is not in the log."
)
# Marks a tool row Forge wrote in place of a real result ("still running",
# "never reported back"). A real result arriving later is delivered as a late
# result instead of being dropped as a duplicate. Stripped before the engine.
FORGE_NOTE = "forge_note"
LATE_RESULTS_HEADER = (
    "[tool results] These finished after your last reply. They replace any "
    "'still running' or 'no result' note above for the same id."
)
LETTER_PREVIEW_CHARS = 280
TOP_ASK_PREVIEW_CHARS = 600
WORKER_ASK_PREVIEW_CHARS = 2000
PROMPT_TOOL_NAME_LIMIT = 48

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
                        return _tidy_strings(json.loads(candidate))
                    except json.JSONDecodeError:
                        pass
                    try:
                        return _tidy_strings(json.loads(candidate, strict=False))
                    except json.JSONDecodeError:
                        pass
                    try:
                        return _tidy_strings(json.loads(_repair_escapes(candidate), strict=False))
                    except json.JSONDecodeError:
                        break
    return None


_VALID_ESCAPE_OR_BACKSLASH = re.compile(r'\\(["\\/bfnrt]|u[0-9a-fA-F]{4})|\\')


def _repair_escapes(candidate: str) -> str:
    r"""Double every backslash that does not start a valid JSON escape.

    Models leak LaTeX/Windows-style backslashes into `text` (`\$5`, `\(x\)`,
    `C:\Users`), and one invalid escape makes the whole block unparseable,
    which used to drop every other op in it.
    """
    return _VALID_ESCAPE_OR_BACKSLASH.sub(
        lambda m: m.group(0) if m.group(1) else "\\\\", candidate
    )


def _tidy_strings(value: Any) -> Any:
    r"""A stray `\forty-three` is the valid JSON escape \f (a form feed) and
    `\bar` a backspace: neither belongs in a reply, so they go back to the
    backslash-letter the model wrote. Lone surrogates (`\ud800`) would crash
    the UTF-8 encoder later; they become U+FFFD."""
    if isinstance(value, str):
        out = value.replace("\x0c", "\\f").replace("\x08", "\\b")
        if any(0xD800 <= ord(ch) <= 0xDFFF for ch in out):
            out = "".join("\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in out)
        return out
    if isinstance(value, list):
        return [_tidy_strings(item) for item in value]
    if isinstance(value, dict):
        return {key: _tidy_strings(item) for key, item in value.items()}
    return value


_OP_ALIASES = {
    "create_node": "create",
    "write": "letter",
    "send": "letter",
    "report": "up",
    "halt": "delete",
    "retire": "delete",
    "stop": "delete",
    "ask_human": "ask",
    "question": "ask",
}
_KNOWN_OPS = {"create", "letter", "up", "delete", "stop", "done", "ask", "plan"}
PLAN_MAX_CHARS = 4000
# ```activation blocks that carried no op: never shown to the human.
_DEAD_ACTIVATION_BLOCK = re.compile(r"```activation\b[^\n]*\n?(.*?)(?:```|\Z)", re.IGNORECASE | re.DOTALL)
# A `Speech: …` / `**Speech:** …` line the model wrote into its text instead
# of the activation's `speech` field.
_SPEECH_HEAD = re.compile(
    r"^\s*(?:\*\*|__|\*|_)?\s*speech\s*(?:\*\*|__|\*|_)?\s*:\s*(?:\*\*|__|\*|_)?\s*",
    re.IGNORECASE,
)
_FIELD_KEYS = "op|kind|text|body|task|prompt|speech|speech_text|done|to|heading|name|model|thinking|role|options"
_FIELD_END = re.compile(r'\s*(?:,\s*"(?:' + _FIELD_KEYS + r')"\s*:|\}\s*(?:,|\]|$))')


def split_speech(text: str) -> Tuple[str, str]:
    """(reply, spoken digest): a trailing `Speech:` paragraph moves to speech.

    Only the last paragraph counts, so a document that merely mentions
    "Speech:" mid-text is left alone.
    """
    body = str(text or "").rstrip()
    lines = body.split("\n")
    for index in range(len(lines) - 1, -1, -1):
        if not lines[index].strip():
            break  # left the last paragraph without finding a speech line
        if _SPEECH_HEAD.match(lines[index]):
            spoken = " ".join(
                [_SPEECH_HEAD.sub("", lines[index], count=1).strip()]
                + [line.strip() for line in lines[index + 1 :]]
            ).strip()
            spoken = re.sub(r"(?:\*\*|__)\s*$", "", spoken).strip()
            reply = "\n".join(lines[:index]).strip()
            if not spoken:
                return body.strip(), ""
            return (reply or spoken), spoken
    return body.strip(), ""


def _with_split_speech(rec: Dict[str, Any]) -> Dict[str, Any]:
    if rec.get("op") != "up":
        return rec
    reply, spoken = split_speech(str(rec.get("text") or ""))
    if spoken:
        rec["text"] = reply
        if not str(rec.get("speech") or "").strip():
            rec["speech"] = spoken
    return rec


def _lenient_string(inner: str, key: str) -> str:
    """A string field from activation JSON that is not valid JSON.

    Models put raw quotes inside `text` (`Why "Living on Their Own" Is…`),
    which broke the whole block, so the human got raw JSON. The value ends at
    the first quote that is followed by the next field or the object's end.
    """
    found = re.search(r'"%s"\s*:\s*"' % re.escape(key), inner)
    if not found:
        return ""
    begin = pos = found.end()
    raw = ""
    while True:
        quote = inner.find('"', pos)
        if quote < 0:
            return ""
        slashes, back = 0, quote - 1
        while back >= begin and inner[back] == "\\":
            slashes += 1
            back -= 1
        if slashes % 2 == 0 and _FIELD_END.match(inner, quote + 1):
            raw = inner[begin:quote]
            break
        pos = quote + 1
    for candidate in (raw, re.sub(r'(?<!\\)"', r'\\"', raw)):
        try:
            value = json.loads(f'"{candidate}"', strict=False)
        except json.JSONDecodeError:
            continue
        if isinstance(value, str):
            return value
    return raw.replace("\\n", "\n").replace('\\"', '"')


def _salvage_up(blob: str) -> List[Dict[str, Any]]:
    """Recover the `up` from an activation block whose JSON does not parse."""
    match = _FENCE_OPEN.search(blob)
    inner = blob[match.end() :] if match else blob
    if match:
        close = inner.rfind("```")
        if close >= 0:
            inner = inner[:close]
    up = re.search(r'"(?:op|kind)"\s*:\s*"(?:up|report)"', inner)
    if not up:
        return []
    # Read fields from the up's own object, not the first "text" in the block
    # (that was often a create's task, shown to the human as the reply).
    start = inner.rfind("{", 0, up.start())
    inner = inner[start if start >= 0 else up.start() :]
    text = _lenient_string(inner, "text").strip()
    if not text:
        return []
    rec: Dict[str, Any] = {
        "op": "up",
        "role": "",
        "heading": "",
        "to": "",
        "text": text,
        "speech": _lenient_string(inner, "speech").strip(),
        "model": "",
        "thinking": "",
        "options": [],
    }
    if re.search(r'"done"\s*:\s*true', inner):
        rec["done"] = True
    return [_with_split_speech(rec)]


def _fallback_up(blob: str) -> List[Dict[str, Any]]:
    """Plain text is the message — minus dead activation blocks and Speech: lines."""
    cleaned = _DEAD_ACTIVATION_BLOCK.sub("", blob)
    cleaned = re.sub(r"^(?:activation|json)\s*\n+", "", cleaned.strip(), flags=re.IGNORECASE).strip()
    if not cleaned:
        return []  # an empty ```activation block on its own says nothing
    reply, spoken = split_speech(cleaned)
    rec: Dict[str, Any] = {"op": "up", "text": reply or cleaned}
    if spoken:
        rec["speech"] = spoken
    return [rec]


def _activation_ops(blob: str) -> Tuple[List[Dict[str, Any]], bool]:
    """(ops, parsed): ops from the activation JSON; parsed is False when no
    JSON value could be read at all."""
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
        return [], False
    if isinstance(parsed, dict):
        if isinstance(parsed.get("actions") or parsed.get("ops"), list):
            parsed = parsed.get("actions") or parsed.get("ops")
        elif parsed.get("op") or parsed.get("kind"):
            parsed = [parsed]
        else:
            return [], True
    if not isinstance(parsed, list):
        return [], True
    ops: List[Dict[str, Any]] = []
    for item in parsed:
        if not isinstance(item, Mapping):
            continue
        op = str(item.get("op") or item.get("kind") or "").strip().lower()
        op = _OP_ALIASES.get(op, op)
        if op not in _KNOWN_OPS:
            continue
        rec = {
            "op": op,
            "role": str(item.get("role") or "").strip().lower(),
            "heading": str(item.get("heading") or item.get("name") or "").strip(),
            "to": str(
                item.get("to")
                or item.get("child_id")
                or item.get("code")
                or item.get("id")
                or ""
            ).strip(),
            "text": str(
                item.get("text") or item.get("body") or item.get("prompt") or item.get("task") or ""
            ).strip(),
            "speech": str(item.get("speech") or item.get("speech_text") or "").strip(),
            "model": str(item.get("model") or item.get("model_token") or "").strip(),
            "thinking": str(item.get("thinking") or item.get("effort") or "").strip(),
            "options": item.get("options") if isinstance(item.get("options"), list) else [],
        }
        if "done" in item:
            rec["done"] = item.get("done")
        ops.append(rec)
    return ops, True


def _fence_body(blob: str) -> str:
    match = _FENCE_OPEN.search(blob)
    if not match:
        return ""
    inner = blob[match.end() :]
    close = inner.find("```")
    return (inner[:close] if close >= 0 else inner).strip()


def _loads_lenient(candidate: str) -> Any | None:
    for attempt in (
        lambda c: json.loads(c),
        lambda c: json.loads(c, strict=False),
        lambda c: json.loads(_repair_escapes(c), strict=False),
    ):
        try:
            return _tidy_strings(attempt(candidate))
        except json.JSONDecodeError:
            continue
    return None


def activation_is_broken(blob: str) -> bool:
    """True when an ```activation list is present but is not valid JSON."""
    body = _fence_body(str(blob or ""))
    return bool(body) and body.startswith("[") and _loads_lenient(body) is None


def _objects_lenient(body: str) -> List[Dict[str, Any]]:
    """Each top-level {...} in a broken list, parsed on its own; an `up` whose
    JSON is still bad keeps its own text (raw quotes salvaged)."""
    out: List[Dict[str, Any]] = []
    depth = 0
    start = -1
    in_str = escape = False
    for index, char in enumerate(body):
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
        elif char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}" and depth:
            depth -= 1
            if depth == 0 and start >= 0:
                piece = body[start : index + 1]
                value = _loads_lenient(piece)
                if isinstance(value, dict):
                    out.append(value)
                elif re.search(r'"(?:op|kind)"\s*:\s*"(?:up|report)"', piece):
                    rec: Dict[str, Any] = {"op": "up", "text": _lenient_string(piece, "text")}
                    speech = _lenient_string(piece, "speech")
                    if speech:
                        rec["speech"] = speech
                    if re.search(r'"done"\s*:\s*true', piece):
                        rec["done"] = True
                    out.append(rec)
    return out


def parse_activation(text: str, *, fallback: bool = True) -> List[Dict[str, Any]]:
    """Ops from a model reply.

    Valid activation JSON gives its ops. Broken JSON still yields its `up`
    text. With ``fallback``, plain text is an `up` — without empty
    ```activation blocks or a trailing `Speech:` line, which used to reach
    the human verbatim (live 2026-10-08).
    """
    blob = str(text or "").strip()
    if not blob:
        return []
    if activation_is_broken(blob):
        pieces = _objects_lenient(_fence_body(blob))
        if pieces:
            ops, _ = _activation_ops("```activation\n" + json.dumps(pieces) + "\n```")
            if ops:
                return [_with_split_speech(rec) for rec in ops]
    ops, parsed = _activation_ops(blob)
    if ops:
        return [_with_split_speech(rec) for rec in ops]
    if not parsed:
        salvaged = _salvage_up(blob)
        if salvaged:
            return salvaged
    if not fallback:
        return []
    return _fallback_up(blob)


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


def _append_row(run: Dict[str, Any], key: str, item: Dict[str, Any]) -> None:
    """Append in place under the run lock.

    A parked letter (another HTTP thread) can land while a pulse is live.
    Copy-then-reassign would drop whichever append lost the race.
    """
    with _train_lock(run):
        rows = run.get(key)
        if not isinstance(rows, list):
            rows = list(rows or [])
            run[key] = rows
        rows.append(item)


def _append_mail(run: Dict[str, Any], *, src: str, dst: str, text: str) -> None:
    item = {"from": src, "to": dst, "text": text}
    ident = train_push_letter(run, src=src, dst=dst, text=text)
    if ident:
        item["id"] = ident
    _append_row(run, "mail", item)


_TRAIN_LOCKS: Dict[str, Any] = {}
_TRAIN_LOCKS_GUARD = threading.Lock()
TRAIN_TAKE_LIMIT = 12
TRAIN_TOOL_OUTPUT_CAP = 8000


def _train_lock(run: Mapping[str, Any]):
    key = str(run.get("runtime_id") or id(run))
    with _TRAIN_LOCKS_GUARD:
        lock = _TRAIN_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _TRAIN_LOCKS[key] = lock
    return lock


def _trains(run: Dict[str, Any]) -> Dict[str, Any]:
    raw = run.get("trains")
    if not isinstance(raw, dict):
        run["trains"] = {}
        return run["trains"]
    return raw


def _next_train_id(run: Dict[str, Any], prefix: str) -> str:
    n = int(run.get("train_seq") or 0) + 1
    run["train_seq"] = n
    return f"{prefix}{n}"


def train_peek(run: Mapping[str, Any], node_id: str) -> List[Dict[str, Any]]:
    raw = run.get("trains") if isinstance(run.get("trains"), dict) else {}
    rows = list(raw.get(node_id) or [])
    return [dict(item) for item in rows if isinstance(item, Mapping)]


def train_nonempty(run: Mapping[str, Any] | None) -> bool:
    data = run if isinstance(run, Mapping) else {}
    raw = data.get("trains") if isinstance(data.get("trains"), dict) else {}
    for rows in raw.values():
        if rows:
            return True
    return False


def node_is_busy(run: Mapping[str, Any], node_id: str) -> bool:
    node = get_node(run.get("nodes") or [], node_id) or {}
    return str(node.get("status") or "idle") in {"activating", "waiting", "running_tools"}


def train_push_letter(run: Dict[str, Any], *, src: str, dst: str, text: str) -> str:
    dest = str(dst or "").strip()
    if not dest or dest in {HARNESS_CODE, "U0"}:
        return ""
    with _train_lock(run):
        ident = _next_train_id(run, "L")
        bucket = list(_trains(run).get(dest) or [])
        bucket.append({"id": ident, "kind": "letter", "from": str(src or ""), "text": str(text or "")})
        _trains(run)[dest] = bucket
    return ident


def train_push_tool(run: Dict[str, Any], node_id: str, row: Mapping[str, Any]) -> str:
    dest = str(node_id or "").strip()
    if not dest:
        return ""
    with _train_lock(run):
        ident = _next_train_id(run, "T")
        bucket = list(_trains(run).get(dest) or [])
        bucket.append(
            {
                "id": ident,
                "kind": "tool",
                "call_id": str(row.get("call_id") or ""),
                "name": str(row.get("name") or "tool"),
                "output": _clip_middle(_tool_output_text(row.get("output")), TRAIN_TOOL_OUTPUT_CAP, 3000),
                "ok": bool(row.get("ok", True)),
            }
        )
        _trains(run)[dest] = bucket
    return ident


def _canonical_tool_args(args: Any) -> str:
    """Canonical JSON for tool args so re-emits compare equal."""
    if isinstance(args, Mapping):
        try:
            return json.dumps(dict(args), ensure_ascii=False, sort_keys=True, default=str)
        except (TypeError, ValueError):
            return str(args)[:500]
    return str(args or "")[:500]


def _tool_identity_key(actor: str, name: str, args: Any) -> str:
    """Identity for duplicate suppression: actor + name + args hash.

    Call ids are positional per pulse (`c1`, `c2` …), so two different tools
    in different pulses share ids — ids alone cannot dedupe. Name+args can.
    """
    import hashlib

    blob = _canonical_tool_args(args).encode("utf-8", errors="replace")
    digest = hashlib.sha256(blob).hexdigest()[:16]
    return f"{actor.strip()}|{name.strip()}|{digest}"


_WRITE_TOOLS = {"write_file", "search_replace", "apply_patch", "edit_file", "multi_edit", "create_file"}
_CHECK_TOOLS = {"run_script", "start_run", "get_run_status", "control_run", "run_tests", "run_command"}


def _note_write_or_check(run: Dict[str, Any], name: str) -> None:
    """Order of edits vs. checks this turn (feeds the verify-before-done nudge)."""
    seq = int(run.get("turn_tool_seq") or 0) + 1
    run["turn_tool_seq"] = seq
    if name in _WRITE_TOOLS:
        run["turn_write_seq"] = seq
    elif name in _CHECK_TOOLS:
        run["turn_check_seq"] = seq


def _repeat_limit(name: str) -> int:
    low = name.lower()
    return REPEAT_POLL_LIMIT if any(h in low for h in _POLL_HINTS) else REPEAT_LIMIT


def repeat_guard_note(run: Dict[str, Any], actor: str, name: str, args: Any) -> Tuple[int, int]:
    """Count consecutive identical calls by ``actor``.

    Returns ``(count, blocked)``: how many times in a row this exact call has
    now been asked for, and how many of those were over the limit (0 = run it).
    Any different call by the same actor resets the streak.
    """
    guard = run.get("repeat_guard") if isinstance(run.get("repeat_guard"), dict) else {}
    run["repeat_guard"] = guard
    key = _tool_identity_key(actor, name, args)
    row = guard.get(actor) if isinstance(guard.get(actor), dict) else {}
    count = int(row.get("count") or 0) + 1 if row.get("key") == key else 1
    guard[actor] = {"key": key, "count": count}
    over = count - _repeat_limit(name)
    return count, max(0, over)


def _summarize_tool_args(args: Any) -> str:
    """Short human-readable arg summary for LNS (path-first, truncated)."""
    if not isinstance(args, Mapping):
        token = str(args or "").strip()
        return token[:120]
    for key in ("path", "file", "pattern", "command", "title", "tool_name", "name"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return f"{key}={val.strip()[:100]}"
    try:
        blob = json.dumps(dict(args), ensure_ascii=False)
    except (TypeError, ValueError):
        blob = str(args)[:160]
    return blob[:160]


def _record_inflight(run: Dict[str, Any], calls: List[Mapping[str, Any]]) -> None:
    rows = [dict(item) for item in list(run.get("inflight_tools") or []) if isinstance(item, Mapping)]
    seen = {str(item.get("call_id") or "") for item in rows}
    seen_keys = {str(item.get("identity") or "") for item in rows if str(item.get("identity") or "")}
    for call in calls:
        if not isinstance(call, Mapping):
            continue
        cid = str(call.get("call_id") or "")
        if not cid or cid in seen:
            continue
        actor, _orig = _untag_call_id(cid)
        name = str(call.get("name") or "tool")
        ident = _tool_identity_key(actor, name, call.get("args"))
        if ident in seen_keys:
            seen.add(cid)
            continue
        rows.append(
            {
                "call_id": cid,
                "node_id": actor,
                "name": name,
                "status": "running",
                "args_summary": _summarize_tool_args(call.get("args")),
                "identity": ident,
            }
        )
        seen.add(cid)
        seen_keys.add(ident)
    run["inflight_tools"] = rows


def _clear_inflight(run: Dict[str, Any], call_id: str, actor: str = "") -> None:
    """Remove a finished tool from the inflight ledger.

    Stored ids are tagged (`n0::c1`); results may arrive tagged or stripped
    (`c1`) after `_split_tool_results`. Match exact first, then fall back to
    actor-scoped suffix match so a stripped id only clears its own node's row.
    """
    cid = str(call_id or "").strip()
    if not cid:
        return
    tag_actor, orig = _untag_call_id(cid)
    scope_actor = str(actor or "").strip() or tag_actor
    rows = []
    for item in list(run.get("inflight_tools") or []):
        if not isinstance(item, Mapping):
            continue
        stored = str(item.get("call_id") or "")
        if stored == cid:
            continue
        if scope_actor and orig:
            stored_actor, stored_orig = _untag_call_id(stored)
            if stored_orig == orig and stored_actor == scope_actor:
                continue
            # Stored row itself may be untagged (legacy); match by actor field.
            if stored == orig and str(item.get("node_id") or "") == scope_actor:
                continue
        rows.append(dict(item))
    run["inflight_tools"] = rows


def _sanitize_inflight(run: Dict[str, Any]) -> None:
    """Drop inflight rows for settled nodes so stale badges self-heal."""
    rows = [dict(item) for item in list(run.get("inflight_tools") or []) if isinstance(item, Mapping)]
    if not rows:
        run["inflight_tools"] = []
        return
    unfinished = set(unfinished_worker_ids(run))
    waiting = {str(item) for item in list(run.get("waiting_ids") or []) if str(item)}
    legacy_waiting = str(run.get("waiting_id") or "").strip()
    if legacy_waiting:
        waiting.add(legacy_waiting)
    kept = []
    for item in rows:
        node_id = str(item.get("node_id") or "").strip()
        if not node_id or node_id in unfinished or node_id in waiting:
            kept.append(item)
    run["inflight_tools"] = kept


def _inflight_args_for_resume(item: Mapping[str, Any]) -> Dict[str, Any]:
    """Recover approximate args for a lost inflight row.

    The ledger stores only `args_summary` (`path=fun`), not full args —
    enough for `_append_tool_results` id-matching (which keys on call id,
    not args) and for the model to see what was lost.
    """
    summary = str(item.get("args_summary") or "").strip()
    if "=" in summary:
        key, _, val = summary.partition("=")
        if key.strip() and val.strip():
            return {key.strip(): val.strip()}
    return {}


def train_take(run: Dict[str, Any], node_id: str, *, limit: int = TRAIN_TAKE_LIMIT) -> List[Dict[str, Any]]:
    dest = str(node_id or "").strip()
    with _train_lock(run):
        bucket = [dict(item) for item in list(_trains(run).get(dest) or []) if isinstance(item, Mapping)]
        take, rest = bucket[: max(1, int(limit))], bucket[max(1, int(limit)) :]
        _trains(run)[dest] = rest
    return take


def _log(
    run: Dict[str, Any],
    *,
    src: str,
    op: str,
    to: str = "",
    text: str = "",
    role: str = "",
) -> None:
    _append_row(run, "activations", {"from": src, "op": op, "to": to, "text": text, "role": role})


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
    return letter_targets(run.get("nodes") or [], actor_id)


def _apply_model_on_node(
    run: Dict[str, Any],
    target: str,
    *,
    requested_model: str = "",
    requested_thinking: str = "",
    heading: str = "",
) -> None:
    node = get_node(run.get("nodes") or [], target)
    if node is None or not is_agent_node(node):
        return
    fallback = resolve_model(run)
    if requested_model:
        chosen = pick_created_model(
            heading=heading or str(node.get("heading") or ""),
            requested=requested_model,
            availability=run.get("model_availability"),
            fallback=fallback,
        )
        _set_node(run, target, model_token=chosen)
        node = get_node(run.get("nodes") or [], target) or node
    thinking = str(requested_thinking or "").strip()
    if not thinking and requested_model:
        thinking = pick_created_thinking(
            model_token=str(node.get("model_token") or fallback),
            availability=run.get("model_availability"),
            default_thinking=str(run.get("thinking") or ""),
            heading=heading or str(node.get("heading") or ""),
        )
    if thinking:
        _set_node(run, target, thinking=thinking)


def _forget_nodes(run: Dict[str, Any], removed: List[str]) -> None:
    """Drop every per-node trace of deleted ids.

    Codes are never reused (``retired_ids``), but a deleted node's transcript,
    train, inbox, and inflight rows must still go — otherwise its parked
    letters keep the tree "unfinished" and its lost tools poison resumes.
    """
    gone = {str(item) for item in removed if str(item)}
    if not gone:
        return
    run["queue"] = [ident for ident in list(run.get("queue") or []) if str(ident) not in gone]
    run["waiting_ids"] = [
        ident for ident in list(run.get("waiting_ids") or []) if str(ident) not in gone
    ]
    if str(run.get("waiting_id") or "") in gone:
        run["waiting_id"] = run["waiting_ids"][0] if run["waiting_ids"] else ""
    with _train_lock(run):
        for key in ("transcripts", "trains", "inbox_this_pulse"):
            bag = run.get(key)
            if isinstance(bag, dict):
                for ident in gone:
                    bag.pop(ident, None)
    run["inflight_tools"] = [
        dict(item)
        for item in list(run.get("inflight_tools") or [])
        if isinstance(item, Mapping) and str(item.get("node_id") or "") not in gone
    ]
    retired = [str(item) for item in list(run.get("retired_ids") or []) if str(item)]
    run["retired_ids"] = sorted(set(retired) | gone)


def _call_ids(message: Mapping[str, Any]) -> List[str]:
    calls = message.get("tool_calls") if isinstance(message, Mapping) else None
    if not isinstance(calls, list):
        return []
    return [
        str(call.get("id") or "").strip()
        for call in calls
        if isinstance(call, Mapping) and str(call.get("id") or "").strip()
    ]


def repair_tool_pairs(
    messages: list[Dict[str, Any]],
    *,
    missing_note: str = "(no result — this tool never reported back)",
) -> list[Dict[str, Any]]:
    """Every assistant tool call is answered right after it, in one block.

    Providers reject a transcript where a tool call is followed by anything
    but its results (OpenAI 400s; Anthropic needs the results next). Recovery
    paths used to append a user row first and the results after it, and a
    stop could leave calls unanswered mid-transcript. Results found later
    are moved into place, missing ones get ``missing_note``, and a result
    whose call was never declared becomes plain user text instead of an
    orphan the provider would reject.
    """
    rows = [dict(item) for item in list(messages or []) if isinstance(item, Mapping)]
    declared: set[str] = set()
    for item in rows:
        if str(item.get("role") or "") == "assistant":
            declared.update(_call_ids(item))
    results: Dict[str, Dict[str, Any]] = {}
    for item in rows:
        if str(item.get("role") or "") == "tool":
            cid = str(item.get("tool_call_id") or "").strip()
            if cid and cid not in results:
                results[cid] = item
    out: list[Dict[str, Any]] = []
    placed: set[str] = set()
    for item in rows:
        role = str(item.get("role") or "")
        if role == "tool":
            cid = str(item.get("tool_call_id") or "").strip()
            if cid in declared:
                continue  # placed right after its call below
            out.append(
                {
                    "role": "user",
                    "content": f"[tool result {item.get('name') or 'tool'}] {item.get('content') or ''}",
                }
            )
            continue
        out.append(item)
        if role != "assistant":
            continue
        calls = item.get("tool_calls")
        if not isinstance(calls, list) or not calls:
            continue
        for call in calls:
            if not isinstance(call, Mapping):
                continue
            cid = str(call.get("id") or "").strip()
            if not cid or cid in placed:
                continue
            placed.add(cid)
            found = results.get(cid)
            out.append(
                dict(found)
                if found is not None
                else {
                    "role": "tool",
                    "name": str(call.get("name") or "tool"),
                    "tool_call_id": cid,
                    "content": missing_note,
                    FORGE_NOTE: "missing",
                }
            )
    return out


def _close_open_tool_calls(run: Dict[str, Any], note: str) -> None:
    """Answer every unanswered call in every node transcript with ``note``.

    A ``still running`` stand-in is closed too: after a stop its result will
    never come, so the next turn must not wait for it.
    """
    bag = run.get("transcripts")
    if not isinstance(bag, dict):
        return
    for ident, rows in list(bag.items()):
        if isinstance(rows, list) and rows:
            fixed = repair_tool_pairs(rows, missing_note=note)
            for row in fixed:
                if row.get("role") == "tool" and row.get(FORGE_NOTE) == "pending":
                    row["content"] = note
                    row[FORGE_NOTE] = "stopped"
            bag[ident] = fixed


def _wire_messages(messages: List[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Copy of a transcript for the engine: Forge-only marks stripped."""
    return [
        {key: value for key, value in dict(item).items() if key != FORGE_NOTE}
        for item in list(messages or [])
        if isinstance(item, Mapping)
    ]


def _call_detail(name: str, args: Any) -> str:
    summary = _summarize_tool_args(args)
    return f"{name}({summary})" if summary else str(name or "tool")


_SAFE_CALL_ID = re.compile(r"[^A-Za-z0-9_-]")


def _declared_call_ids(messages: List[Mapping[str, Any]]) -> set[str]:
    ids: set[str] = set()
    for item in messages or []:
        if isinstance(item, Mapping) and str(item.get("role") or "") == "assistant":
            ids.update(_call_ids(item))
    return ids


def _assign_unique_call_ids(messages: List[Mapping[str, Any]], calls: List[Dict[str, Any]]) -> None:
    """Give this pulse's calls ids no earlier turn of the node already used.

    Text-fallback calls (and some providers) number calls per reply (`c1`,
    `c2` …), so a later pulse reused `c1`: its result was dropped as a
    duplicate and pairing broke. Ids are also made provider-safe
    (``[A-Za-z0-9_-]``, no ``::`` that would break harness tagging).
    """
    used = _declared_call_ids(messages)
    for index, call in enumerate(calls, 1):
        if not isinstance(call, dict):
            continue
        raw = str(call.get("call_id") or call.get("id") or "").strip()
        cid = _SAFE_CALL_ID.sub("_", raw)[:64] or f"c{index}"
        if cid in used:
            base, n = cid[:56], 2
            while f"{base}_{n}" in used:
                n += 1
            cid = f"{base}_{n}"
        used.add(cid)
        call["call_id"] = cid


def _answer_running_calls(run: Mapping[str, Any], actor_id: str, messages: List[Dict[str, Any]]) -> None:
    """Pair this node's still-running calls with a ``still running`` stand-in.

    A node may think again while some of its calls are still out (the
    design: a landed result wakes it; it does not wait for the rest). Those
    calls used to be pruned from its own turn, so the model lost track of
    them and their late results came back as orphans. Now the call stays,
    answered by a stand-in that says its result will follow; the real result
    arrives later as a tagged late result.
    """
    running: Dict[str, Mapping[str, Any]] = {}
    for item in list(run.get("inflight_tools") or []):
        if not isinstance(item, Mapping) or str(item.get("node_id") or "") != actor_id:
            continue
        _actor, orig = _untag_call_id(str(item.get("call_id") or ""))
        if orig:
            running[orig] = item
    if not running:
        return
    answered = {
        str(item.get("tool_call_id") or "")
        for item in messages
        if isinstance(item, Mapping) and item.get("role") == "tool"
    }
    for item in list(messages):
        if not isinstance(item, Mapping) or item.get("role") != "assistant":
            continue
        for call in list(item.get("tool_calls") or []):
            if not isinstance(call, Mapping):
                continue
            cid = str(call.get("id") or "").strip()
            if not cid or cid in answered or cid not in running:
                continue
            answered.add(cid)
            detail = _call_detail(str(call.get("name") or "tool"), call.get("arguments"))
            messages.append(
                {
                    "role": "tool",
                    "name": str(call.get("name") or "tool"),
                    "tool_call_id": cid,
                    "content": (
                        f"[still running] {detail} has not finished yet. Its result will "
                        f"come in a later message tagged [{cid}]. Do not call it again."
                    ),
                    FORGE_NOTE: "pending",
                }
            )


def _node_inflight_count(run: Mapping[str, Any], actor_id: str) -> int:
    return sum(
        1
        for item in list(run.get("inflight_tools") or [])
        if isinstance(item, Mapping) and str(item.get("node_id") or "") == actor_id
    )


def settle_aborted(run: Dict[str, Any]) -> None:
    """The human pressed stop: nothing in the tree keeps running.

    In-motion nodes go idle, queued work and parked trains are dropped, and
    inflight tools are forgotten (the harness already cancelled them). Their
    calls are answered "stopped by user" so the next pulse is a valid
    transcript. The next human letter starts from a quiet tree instead of
    resuming the subtree the human just stopped.
    """
    for node in list(run.get("nodes") or []):
        if not isinstance(node, dict) or not is_agent_node(node):
            continue
        if str(node.get("status") or "idle") in UNFINISHED_STATUSES:
            node["status"] = "idle"
            node["summary"] = "stopped by user"
    _close_open_tool_calls(run, "stopped by user — this tool was not run or its result was dropped")
    with _train_lock(run):
        run["trains"] = {}
        run["inbox_this_pulse"] = {}
    run["queue"] = []
    run["waiting_ids"] = []
    run["waiting_id"] = ""
    run["inflight_tools"] = []
    run["last_tools"] = []


def heal_interrupted_thinks(run: Dict[str, Any]) -> List[str]:
    """Re-queue nodes stuck `activating` / `running_tools` with no live pulse.

    Only call when nothing in this process is pulsing the run (Forge restart
    or an abandoned request). Without this a restart mid-think wedges the
    run: every later letter parks behind a think that no longer exists.
    """
    healed: List[str] = []
    for node in list(run.get("nodes") or []):
        if not isinstance(node, dict) or not is_agent_node(node):
            continue
        if str(node.get("status") or "") in {"activating", "running_tools"}:
            node["status"] = "queued"
            node["summary"] = "re-queued after an interrupted think"
            healed.append(str(node.get("id") or ""))
    if healed:
        queue = [str(item) for item in list(run.get("queue") or []) if str(item)]
        for ident in healed:
            if ident and ident not in queue:
                queue.append(ident)
        run["queue"] = queue
    return [ident for ident in healed if ident]


def apply_ops(
    run: Dict[str, Any],
    actor_id: str,
    ops: List[Mapping[str, Any]],
) -> Dict[str, Any]:
    actor = get_node(run.get("nodes") or [], actor_id) or {}
    enqueue: List[str] = []
    public: List[str] = []
    speak: List[str] = []
    # Ops Forge did not carry out, in words the actor can act on. They used to
    # vanish silently (a create past max_nodes, a letter to a node that does
    # not exist), so the top node waited on workers that were never made.
    refused: List[str] = []
    minted: set[str] = set()
    mode = normalize_mode(str(run.get("mode") or "single"))
    failures = run.get("node_failures") if isinstance(run.get("node_failures"), dict) else {}

    def _down(target: str) -> int:
        count = int(failures.get(target) or 0)
        return count if count >= NODE_FAILURE_LIMIT else 0

    def _letter_to(target: str, text: str, *, model: str = "", thinking: str = "", heading: str = "") -> None:
        if target == HARNESS_CODE:
            body = text or "(no text)"
            _append_mail(run, src=actor_id, dst=HARNESS_CODE, text=body)
            _log(run, src=actor_id, op="letter", to=HARNESS_CODE, text=body)
            public.append(body)
            if body.lower() != "ok":
                run["last_public"] = body
            return
        if _down(target):
            refused.append(
                f"letter to {target} not delivered: {target} is down for this turn after "
                f"{_down(target)} failed pulses. Do its task yourself or create a new node."
            )
            return
        if model or thinking:
            _apply_model_on_node(
                run,
                target,
                requested_model=model,
                requested_thinking=thinking,
                heading=heading,
            )
        body = text or "(no text)"
        _append_mail(run, src=actor_id, dst=target, text=body)
        _log(run, src=actor_id, op="letter", to=target, text=body)
        if node_is_busy(run, target):
            waiting_n = len(train_peek(run, target))
            _set_node(run, target, summary=f"train: {waiting_n} waiting")
        else:
            _set_node(run, target, status="queued", summary=f"letter from {actor_id}")
            if target not in enqueue and target != actor_id:
                enqueue.append(target)

    for raw in ops:
        op = str(raw.get("op") or "")
        if op == "create":
            reason = why_cannot_create(run=run, creator_id=actor_id)
            if reason:
                heading = str(raw.get("heading") or "node")
                lost_task = " Its task was not sent." if str(raw.get("text") or "").strip() else ""
                refused.append(f"create '{heading}' refused: {reason}.{lost_task}")
                _note_turn_limit(run, reason)
                continue
            heading = str(raw.get("heading") or "node")
            chosen_model = pick_created_model(
                heading=heading,
                requested=str(raw.get("model") or ""),
                availability=run.get("model_availability"),
                fallback=resolve_model(run),
            )
            chosen_thinking = str(raw.get("thinking") or "").strip() or pick_created_thinking(
                model_token=chosen_model,
                availability=run.get("model_availability"),
                default_thinking=str(run.get("thinking") or ""),
                heading=heading,
            )
            node = create_node(
                run["nodes"],
                boss_id=actor_id,
                heading=heading,
                model_token=chosen_model,
                thinking=chosen_thinking,
                reserved=run.get("retired_ids") or [],
            )
            minted.add(node["id"])
            _set_node(run, node["id"], summary=f"created by {actor_id}", charter=str(raw.get("text") or ""))
            _log(run, src=actor_id, op="create", to=node["id"], text=heading, role="node")
            task = str(raw.get("text") or "").strip()
            if task:
                _letter_to(node["id"], task, heading=heading)
            continue
        if op == "letter":
            target = str(raw.get("to") or "")
            allowed = _allowed_targets(run, actor_id) | minted | {HARNESS_CODE}
            if not target or target not in allowed:
                refused.append(
                    f"letter to {target or '(no target)'} not delivered: "
                    f"{_bad_target_reason(run, actor_id, target)}"
                )
                continue
            _letter_to(
                target,
                str(raw.get("text") or "").strip() or "(no text)",
                model=str(raw.get("model") or ""),
                thinking=str(raw.get("thinking") or ""),
            )
            continue
        if op in {"delete", "stop"}:
            target = str(raw.get("to") or "")
            kids = {str(item.get("id") or "") for item in children_of(run.get("nodes") or [], actor_id)}
            if not target or target not in (kids | minted) or target == actor_id or target == ROOT_CODE:
                refused.append(
                    f"delete {target or '(no target)'} refused: only your direct children can be deleted."
                )
                continue
            removed = delete_subtree(run["nodes"], target)
            _forget_nodes(run, removed)
            enqueue[:] = [ident for ident in enqueue if ident not in set(removed)]
            _log(run, src=actor_id, op="delete", to=target, text=",".join(removed))
            continue
        if op == "up":
            text = str(raw.get("text") or "").strip()
            if not text:
                continue
            boss = str(actor.get("boss_id") or actor.get("parent_id") or HARNESS_CODE)
            _append_mail(run, src=actor_id, dst=boss, text=text)
            _log(run, src=actor_id, op="up", to=boss, text=text)
            if boss == HARNESS_CODE:
                # Only words meant for the human may stand in as the reply;
                # a worker's report to its boss used to end a turn as if it
                # were the answer.
                if text.lower() != "ok":
                    run["last_public"] = text
                public.append(text)
                if is_question_text(text):
                    run["ask_prompt"] = text
                speech = str(raw.get("speech") or "").strip()
                if speech and speech.lower() != text.lower():
                    speak.append(speech)
                    run["last_speech"] = speech
            elif boss not in enqueue:
                enqueue.append(boss)
            if op_done_flag(raw):
                _set_node(run, actor_id, status="idle", summary="done")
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
            run["ask_prompt"] = text
            options = raw.get("options") if isinstance(raw.get("options"), list) else []
            run["ask_options"] = options
            if actor_id == ROOT_CODE:
                # Only the top asks the human. decide turns this into an
                # ask_human ask (the harness's IRB); fresh human input clears it.
                run["asking_human"] = True
            continue
        if op == "plan":
            # The node's own living plan / progress list. Shown in its prompt
            # every pulse, so it survives compaction and long runs.
            text = str(raw.get("text") or "").strip()
            if text:
                _set_node(run, actor_id, plan=text[:PLAN_MAX_CHARS])
                _log(run, src=actor_id, op="plan", to="", text=text[:500])
            continue
        if op == "done":
            _set_node(run, actor_id, status="idle", summary="done")
            _log(run, src=actor_id, op="done", to="", text="")
    return {"enqueue": enqueue, "public": public, "speech": speak, "refused": refused}


def _note_turn_limit(run: Dict[str, Any], reason: str) -> None:
    """Count a ceiling hit this human turn (closing text names it)."""
    key = str(reason or "").split(" (", 1)[0].strip()
    if not key:
        return
    limits = run.get("turn_limits") if isinstance(run.get("turn_limits"), dict) else {}
    limits[key] = int(limits.get(key) or 0) + 1
    run["turn_limits"] = limits


def _bad_target_reason(run: Mapping[str, Any], actor_id: str, target: str) -> str:
    nodes = run.get("nodes") or []
    kids = [str(item.get("id") or "") for item in children_of(nodes, actor_id)]
    kids_line = f" Your direct children: {', '.join(kids)}." if kids else " You have no children."
    if not target:
        return "the letter named no target." + kids_line
    if target == actor_id:
        return "you cannot letter yourself." + kids_line
    if get_node(nodes, target) is None:
        gone = target in {str(item) for item in list(run.get("retired_ids") or [])}
        why = "it was deleted" if gone else "no such node (it was never created)"
        return f"{why}.{kids_line}"
    return "you may letter only your parent, your direct children, or U0." + kids_line


def refusal_note(refused: List[str]) -> str:
    lines = "\n".join(f"- {item}" for item in refused if item)
    return (
        "(Forge) Some ops in your last reply did not happen:\n"
        f"{lines}\n"
        "Adjust: do the remaining work yourself with tools, use the nodes you have, "
        "or tell U0 what could not be done."
    )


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


def _lns_letter_rows(run: Mapping[str, Any], actor_id: str) -> List[Dict[str, Any]]:
    visible = {str(item.get("id") or "") for item in visible_to(run.get("nodes") or [], actor_id)}
    visible.add(actor_id)
    actor = get_node(run.get("nodes") or [], actor_id) or {}
    boss = str(actor.get("boss_id") or actor.get("parent_id") or "")
    if boss:
        visible.add(boss)
    visible.add(HARNESS_CODE)
    rows: List[Dict[str, Any]] = []
    for item in list(run.get("mail") or []):
        if not isinstance(item, Mapping):
            continue
        src = str(item.get("from") or "")
        dst = str(item.get("to") or "")
        if src in visible and dst in visible:
            rows.append(dict(item))
    return rows[-12:]


def render_lns(run: Mapping[str, Any], actor_id: str) -> str:
    actor = get_node(run.get("nodes") or [], actor_id) or {}
    heading = str(actor.get("heading") or actor_id)
    model = str(actor.get("model_token") or resolve_model(run) or "")
    thinking = str(actor.get("thinking") or run.get("thinking") or "")
    lineage = []
    cursor = actor_id
    guard = 0
    while cursor and cursor != HARNESS_CODE and guard < 16:
        lineage.append(cursor)
        node = get_node(run.get("nodes") or [], cursor) or {}
        cursor = str(node.get("boss_id") or node.get("parent_id") or "")
        guard += 1
    lineage.reverse()
    tree_nodes = visible_to(run.get("nodes") or [], actor_id)
    topo: List[str] = []
    for node in tree_nodes:
        ident = str(node.get("id") or "")
        mark = " (You)" if ident == actor_id else ""
        model_bit = str(node.get("model_token") or "")
        think_bit = str(node.get("thinking") or "")
        extra = f" model={model_bit}" if model_bit else ""
        if think_bit:
            extra += f" thinking={think_bit}"
        topo.append(
            f"● {ident} [{str(node.get('status') or 'idle').upper()}] "
            f"{node.get('heading') or ident}{extra}{mark}"
        )
    letters = _lns_letter_rows(run, actor_id)
    letter_lines = [
        f"- {item.get('from')} -> {item.get('to')}: {item.get('text')}"
        for item in letters
    ] or ["- (none)"]
    ledger: List[str] = []
    waiting = str(run.get("waiting_id") or "")
    waiting_ids = [str(item) for item in list(run.get("waiting_ids") or []) if str(item)]
    for node in tree_nodes:
        ident = str(node.get("id") or "")
        status = str(node.get("status") or "idle")
        if status in {"waiting", "running_tools", "activating"}:
            mark = "⏳"
        elif status in {"idle", "done"}:
            mark = "✓"
        elif status == "error":
            mark = "✗"
        else:
            mark = "·"
        you = " (You)" if ident == actor_id else ""
        ledger.append(f"- {ident}{you}: {mark} {status}")
    if waiting or waiting_ids:
        ids = waiting_ids or ([waiting] if waiting else [])
        ledger.append(f"- waiting tools: {', '.join(ids)}")
    inflight = [
        dict(item)
        for item in list(run.get("inflight_tools") or [])
        if isinstance(item, Mapping)
    ]
    if inflight:
        ledger.append("- still running (already requested, do NOT re-issue — wait for results):")
        for item in inflight[:24]:
            name = str(item.get("name") or "tool")
            args_bit = str(item.get("args_summary") or "").strip()
            detail = f"{name} {args_bit}".strip() if args_bit else name
            ledger.append(f"  - {item.get('node_id') or '?'} :: {detail}")
        if len(inflight) > 24:
            ledger.append(f"  - … +{len(inflight) - 24} more still running")
        ledger.append("- rule: if a tool you need is listed above, do NOT emit it again this pulse.")
    think_line = f" thinking={thinking}" if thinking else ""
    claimed = [
        dict(item)
        for item in list((run.get("inbox_this_pulse") or {}).get(actor_id) or [])
        if isinstance(item, Mapping)
    ]
    queued = train_peek(run, actor_id)
    train_lines: List[str] = []
    if claimed:
        train_lines.append("This pulse — handle each id:")
        for item in claimed:
            ident = str(item.get("id") or "")
            if str(item.get("kind") or "") == "tool":
                train_lines.append(
                    f"- [{ident}] tool {item.get('name')} => {str(item.get('output') or '')[:240]}"
                )
            else:
                train_lines.append(
                    f"- [{ident}] letter from {item.get('from')}: {item.get('text')}"
                )
    if queued:
        train_lines.append("Queued behind this think (next pulse, do not handle yet):")
        for item in queued:
            ident = str(item.get("id") or "")
            kind = str(item.get("kind") or "letter")
            if kind == "tool":
                train_lines.append(f"- [{ident}] tool {item.get('name')} (landed)")
            else:
                train_lines.append(f"- [{ident}] from {item.get('from')}: {item.get('text')}")
    train_block = (
        "\n\n[TRAIN / INBOX]\n" + "\n".join(train_lines) if train_lines else "\n\n[TRAIN / INBOX]\n- (empty)"
    )
    return (
        "=== LIVE NODE STATUS ===\n"
        f"Node: {actor_id} ({heading}) | Lineage: {' -> '.join(lineage) or actor_id} | "
        f"model={model}{think_line}\n\n"
        "[SUBTREE TOPOLOGY]\n"
        + ("\n".join(topo) if topo else f"● {actor_id} [IDLE] (You)")
        + "\n\n[LETTERS (YOUR SUBTREE + PARENT BOUNDARY)]\n"
        + "\n".join(letter_lines)
        + train_block
        + "\n\n[TOOL EXECUTION LEDGER]\n"
        + ("\n".join(ledger) if ledger else "- (none)")
        + "\n========================"
    )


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


TOOL_OUTPUT_CAP = 12000
TOOL_OUTPUT_TAIL = 5000
_BASE64_BLOB = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=\s]{200,}")


def _clip_middle(text: str, cap: int = TOOL_OUTPUT_CAP, tail: int = TOOL_OUTPUT_TAIL) -> str:
    """Keep the head and the tail: errors and test summaries print last."""
    if len(text) <= cap:
        return text
    head = cap - tail
    cut = len(text) - head - tail
    return (
        text[:head]
        + f"\n… [{cut} chars cut from the middle; re-run with a narrower command or read "
        "a smaller range to see them] …\n"
        + text[-tail:]
    )


def _tool_output_text(value: Any) -> str:
    if isinstance(value, dict):
        # Harness bookkeeping (`_cost`, `_action_log`, `_truth`) is not for the model.
        value = {k: v for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, (dict, list)):
        try:
            text = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)
    else:
        text = str(value or "")
    if "base64," in text:
        text = _BASE64_BLOB.sub(lambda m: f"[base64 data, {len(m.group(0))} chars, not shown]", text)
    return _clip_middle(text)


def _tools_for_engine(run: Mapping[str, Any], role: str = "") -> list[Dict[str, Any]]:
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
    first_user: str = "",
) -> list[Dict[str, Any]]:
    """A node's running transcript. ``first_user`` opens a worker's transcript.

    A worker's first user turn is its boss's letter (the task), not the
    human's whole request — otherwise every child tries to do the whole job.
    """
    bag = run.setdefault("transcripts", {})
    rows = bag.get(actor_id)
    if not isinstance(rows, list) or not rows:
        user_content = first_user or _build_user_content(run, user_text)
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


def _declared_tool_call_ids(messages: list[Dict[str, Any]]) -> list[str]:
    for item in reversed(list(messages or [])):
        if not isinstance(item, Mapping) or item.get("role") != "assistant":
            continue
        calls = item.get("tool_calls")
        if not isinstance(calls, list) or not calls:
            continue
        ids: list[str] = []
        for call in calls:
            if isinstance(call, Mapping):
                cid = str(call.get("id") or "").strip()
                if cid:
                    ids.append(cid)
        return ids
    return []


def _pending_tool_call_ids(messages: list[Dict[str, Any]]) -> list[str]:
    declared = _declared_tool_call_ids(messages)
    have = {
        str(item.get("tool_call_id") or "")
        for item in messages
        if isinstance(item, Mapping) and item.get("role") == "tool"
    }
    return [cid for cid in declared if cid not in have]


def _append_tool_results(messages: list[Dict[str, Any]], results: list[Any]) -> None:
    """Land tool results in a node transcript without losing or faking a call.

    * A result for a declared, unanswered call becomes its tool row
      (``repair_tool_pairs`` moves it right after the call).
    * A result whose call already holds a Forge stand-in (``still running``,
      ``no result``) or that this transcript never declared (compacted away)
      arrived late: it goes into one tagged user row after the latest turn,
      so the model sees it land. No made-up assistant call with empty args.
    * A second real result for the same call is dropped.
    """
    declared: Dict[str, Mapping[str, Any]] = {}
    order: List[str] = []
    for item in messages:
        if isinstance(item, Mapping) and item.get("role") == "assistant":
            for call in list(item.get("tool_calls") or []):
                if isinstance(call, Mapping):
                    cid = str(call.get("id") or "").strip()
                    if cid and cid not in declared:
                        declared[cid] = call
                        order.append(cid)
    answered: Dict[str, Dict[str, Any]] = {}
    for item in messages:
        if isinstance(item, dict) and item.get("role") == "tool":
            cid = str(item.get("tool_call_id") or "").strip()
            if cid and cid not in answered:
                answered[cid] = item
    late: List[str] = []
    for row in results or []:
        if not isinstance(row, Mapping):
            continue
        raw_cid = str(row.get("call_id") or "").strip()
        _actor, orig = _untag_call_id(raw_cid)
        # `_split_tool_results` strips the actor tag (`n0::c1` -> `c1`) so
        # transcripts match the ids the model actually emitted. Match either.
        candidates = [c for c in (raw_cid, orig) if c]
        cid = next((c for c in candidates if c in declared), "")
        name = str(row.get("name") or "").strip()
        if not cid and name:
            # Harness sent no usable id: the oldest open call of that name.
            cid = next(
                (
                    c
                    for c in order
                    if str(declared[c].get("name") or "") == name
                    and (c not in answered or answered[c].get(FORGE_NOTE))
                ),
                "",
            )
        call = declared.get(cid) or {}
        name = name or str(call.get("name") or "tool")
        output = _tool_output_text(row.get("output"))
        if cid:
            existing = answered.get(cid)
            if existing is None:
                tool_row = {"role": "tool", "name": name, "tool_call_id": cid, "content": output}
                messages.append(tool_row)
                answered[cid] = tool_row
                continue
            if not existing.get(FORGE_NOTE):
                continue  # duplicate delivery of a result already in place
            existing.pop(FORGE_NOTE, None)  # stand-in settled; the result follows
        tag = cid or orig or raw_cid or name
        status = "" if row.get("ok", True) else " (failed)"
        detail = _call_detail(name, call.get("arguments") if call else row.get("args"))
        late.append(f"[{tag}] {detail}{status}:\n{output}")
    if late:
        messages.append({"role": "user", "content": LATE_RESULTS_HEADER + "\n\n" + "\n\n".join(late)})


def _append_user_turn(run: Dict[str, Any], actor_id: str, text: str, *, with_audio: bool = True) -> None:
    """Add a follow-up user row onto an existing node transcript.

    ``with_audio`` attaches this turn's voice recording; only the human's own
    words carry it (a worker's letter or a Forge note must not resend it).
    """
    body = str(text or "").strip()
    if not body and (not with_audio or (not run.get("audio_parts") and not run.get("has_audio"))):
        return
    if not actor_id:
        return
    bag = run.setdefault("transcripts", {})
    rows = bag.get(actor_id)
    if not isinstance(rows, list) or not rows:
        return
    last = rows[-1] if isinstance(rows[-1], Mapping) else {}
    user_content = _build_user_content(run, body) if with_audio else body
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
        # Names and argument names only: every tool also goes out as a native
        # schema (_tools_for_engine) carrying the same description, so repeating
        # it here only doubled the prompt (about 5,100 of ~10,800 characters).
        args = _tool_arg_names(item)
        lines.append(f"- {name}({args})" if args else f"- {name}")
    return "\n".join(lines) if lines else "- write_file(path, content)"


UNFINISHED_STATUSES = {"queued", "waiting", "activating", "running_tools"}
SETTLED_STATUSES = {"idle", "done", "stopped", "error"}


def unfinished_worker_ids(run: Mapping[str, Any] | None) -> list[str]:
    ids: list[str] = []
    for node in list((run or {}).get("nodes") or []):
        if not isinstance(node, Mapping):
            continue
        if not is_agent_node(node):
            continue
        ident = str(node.get("id") or "").strip()
        if not ident:
            continue
        if str(node.get("status") or "idle") in UNFINISHED_STATUSES:
            ids.append(ident)
        elif train_peek(run or {}, ident):
            ids.append(ident)
    return ids


def top_node_is_done(run: Mapping[str, Any] | None) -> bool:
    node = get_node((run or {}).get("nodes") or [], ROOT_CODE) or {}
    status = str(node.get("status") or "idle")
    return status in {"done", "idle"} and not unfinished_worker_ids(run)


def tree_is_quiescent(run: Mapping[str, Any] | None) -> bool:
    data = run if isinstance(run, Mapping) else {}
    if unfinished_worker_ids(data):
        return False
    queue = [str(item).strip() for item in list(data.get("queue") or []) if str(item).strip()]
    if queue:
        return False
    waiting = str(data.get("waiting_id") or "").strip()
    waiting_ids = [str(item) for item in list(data.get("waiting_ids") or []) if str(item)]
    if waiting or waiting_ids:
        return False
    if train_nonempty(data):
        return False
    for node in list(data.get("nodes") or []):
        if not isinstance(node, Mapping) or not is_agent_node(node):
            continue
        if str(node.get("status") or "idle") not in SETTLED_STATUSES:
            return False
    return True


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
    if all(str(item.get("status") or "idle") in SETTLED_STATUSES for item in kids):
        if boss not in queue and boss != HARNESS_CODE:
            queue.append(boss)


def role_work_guidance(
    role: str,
    availability: Mapping[str, Any] | None,
    query_bar_model: str = "",
    *,
    mode: str = "multi",
    is_top: bool = False,
    dont_stop: bool = False,
) -> str:
    models = selected_role_tokens(availability, "")
    model_list = display_role_models(models, query_bar_model)
    uses_self = any(is_self_token(item) for item in models)
    self_line = (
        "Self is a new node that uses the query-bar LLM and thinking. It is not this node. "
        if uses_self
        else ""
    )
    spawn = ""
    if mode == "single":
        spawn = (
            "This session is single-node. You cannot create children. "
            "Do the work with tools. Letter U0 anytime with progress or questions.\n"
        )
    else:
        spawn = (
            "You may create children when the job needs a split. "
            f"Heading models you may allocate: {model_list or 'Self (query bar)'}. "
            f"{self_line}"
            "On create or on a down-letter you may set model and thinking; that sticks until "
            "a later letter changes them. LNS shows each child's current model. "
            "Letter only your parent, your direct children, or U0. "
            "Delete a direct child to cascade its branch. "
            "Give children file boundaries in the letter so siblings do not write the same path.\n"
        )
    top_bits = ""
    if is_top:
        top_bits = (
            "`up` / letter to U0 is the user message. It does not wait for a reply; "
            "the tree keeps going or goes idle. Frame a question as a letter; IRB is only how "
            "the harness may display it. "
            + (
                "DON'T STOP IS ON: the run continues until you send done:true. Work the task "
                "through to the end without waiting for the human: plan, do, verify, repeat. "
                "Progress notes to U0 use done:false. Only when everything asked for is done "
                "and verified, send the final up with done:true. If you truly need the human, "
                "ask (or end your up on the question).\n"
                if dont_stop
                else "When the subtree is idle with no tools, the run is done.\n"
            )
            + "Keep text as the full output (Markdown is fine). Also give speech: a short "
            "read-aloud version of the same answer, 2-4 plain sentences, no Markdown, "
            "headings, tables, code, file paths, URLs, or tool names, under 500 characters.\n"
        )
    return (
        "You are a uniform node. Use tools (search_code, list_dir, search_replace, write_file, "
        "create_item, and the rest). Prefer search_replace over rewriting a whole file. "
        "Do not paste a whole app as markdown. "
        "A spec or markdown essay is not work.\n"
        f"{spawn}"
        f"{top_bits}"
        "Completion means verified, not attempted: before you report a build or "
        "launch task as ready, exercise the thing the user will actually use "
        "(start the named run, hit the served page, open the generated file) and "
        "read the evidence (status, exit code, stdout/stderr, response body). "
        "If it fails, fix it and try the exact user-facing path again. Passing "
        "unit tests or a different command do not prove the Run-panel entry or "
        "deliverable works. A saved run you never started is UNTESTED — say so "
        "plainly. `running` or `reused_existing` is not proof either; confirm the "
        "expected app behavior, then report. Never rerun destructive or expensive "
        "operations just to verify; when a task is plan/save-only or blocked, label "
        "it that way with the concrete reason instead of claiming done.\n"
        "After tools finish, letter your parent (or U0 if you are n0) with what changed.\n"
        "TRAIN / INBOX: handle every [L#]/[T#] under This pulse. "
        "Queued-behind items wait for the next pulse. Do not claim done while the train is nonempty.\n"
    )


def build_prompt(run: Mapping[str, Any], actor_id: str, user_text: str) -> str:
    actor = get_node(run.get("nodes") or [], actor_id) or {}
    role = str(actor.get("role") or "node")
    boss = str(actor.get("boss_id") or actor.get("parent_id") or HARNESS_CODE)
    incoming = _mail_for(run, actor_id, incoming=True)
    outgoing = _mail_for(run, actor_id, incoming=False)
    _ = incoming, outgoing
    extras: list[str] = []
    # Tool results live in the node's own transcript (paired with their
    # calls); repeating the run-wide last batch here cost up to 8k chars per
    # result in every node's system prompt, every pulse.
    plan = str(actor.get("plan") or "").strip()
    if plan:
        extras.append("YOUR PLAN (yours to keep current with the plan op; it survives compaction):")
        extras.append(plan)
    charter = str(actor.get("charter") or "").strip()
    if charter and actor_id != ROOT_CODE:
        extras.append("YOUR CHARTER (the task your boss gave you when it created you):")
        extras.append(charter[:PLAN_MAX_CHARS])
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

    mode = normalize_mode(str(run.get("mode") or "single"))
    is_top = actor_id == ROOT_CODE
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
    if not is_top and project_instructions:
        child_context_line += f"Project instructions (always on):\n{project_instructions[:4000]}\n"
    if is_top:
        model_lines = (
            f"You are n0. Use the query-bar model: {own_model}."
            f"{' Query-bar thinking: ' + own_thinking + '.' if own_thinking else ''}\n"
            "Do not pick a different model for yourself. Down-letters may set a child's model.\n"
        )
        if mode == "multi":
            model_lines += (
                f"{format_when_help(run.get('model_availability'), fallback=query_bar_model)}\n"
            )
    else:
        model_lines = (
            f"Your model is already chosen: {own_model}."
            f"{' Thinking: ' + own_thinking + '.' if own_thinking else ''}\n"
            "Do not change your own model. Your parent may change it on a down-letter.\n"
        )
    audio_note = ""
    if run.get("audio_parts") or run.get("has_audio"):
        audio_note = " (Spoken voice / audio recording attached. Listen to the audio to hear and answer the spoken request.)"
    if mode == "single":
        may = "do the work with tools; letter U0; you cannot create children"
    else:
        may = "create direct children; letter parent, direct children, or U0; delete a direct child; tools"
    lns = render_lns(run, actor_id)
    asked = user_text or "(spoken voice query / audio attached)"
    if is_top:
        ask_line = f"Boss: {boss}. User asked: {asked}{audio_note}\n\n"
    else:
        ask_line = (
            f"Boss: {boss}. Your job is the task in your boss's letters (TRAIN / INBOX "
            "and LETTERS below) — only that slice, not the whole request. "
            f"The human's overall request, for context only: {asked}\n\n"
        )

    return (
        f"You are {actor_id}, a uniform node.\n"
        f"{model_lines}"
        f"{top_context_block if is_top else child_context_line}"
        f"{ask_line}"
        f"{lns}\n"
        f"{extra_block}\n"
        f"You may: {may}.\n"
        "Created nodes stay idle until you letter them.\n"
        "Workspace tools (files, items/CRUD, create/update/delete/list tools, and other actions):\n"
        f"{format_work_tools(run)}\n"
        "You may emit several tool calls AND several letters in the same pulse. "
        "Letters fire now (children activate). Tools pause only you; results come back to you "
        "without holding sibling nodes. Then you activate again with live node status.\n"
        "Native tool calls, or:\n"
        "TOOL_CALLS:\n"
        '[{"name":"search_replace","arguments":{"path":"index.html","old_string":"old","new_string":"new"}}]\n'
        f"{role_work_guidance(role, run.get('model_availability'), query_bar_model=query_bar_model, mode=mode, is_top=is_top, dont_stop=bool(run.get('dont_stop')))}"
        "Format up text cleanly using structured Markdown (headings, bullet lists, tables, or tree/code blocks). "
        "Do not put unescaped markdown fences that break the activation JSON string syntax.\n"
        "A pulse may include tools AND an activation fence:\n"
        "```activation\n"
        '[{"op":"create","heading":"backend","model":"cp/grok-4.6","thinking":"high","text":"own backend/"},'
        '{"op":"letter","to":"n0.0","text":"...","model":"cp/gemini-3.7-flash-high","thinking":"low"},'
        '{"op":"delete","to":"n0.1"},'
        '{"op":"up","text":"...","speech":"...","done":true}]\n'
        "```\n"
        "For work longer than a few steps, keep a plan: "
        '{"op":"plan","text":"1. [x] read parser  2. [ ] port lexer  3. [ ] run tests"}. '
        "It replaces your previous plan, is shown to you every pulse and survives "
        "compaction; update it as steps finish.\n"
        f"{_irb_ask_line(run) if is_top else ''}"
    )


def _irb_ask_line(run: Mapping[str, Any]) -> str:
    """Teach the top the `ask` op only when the harness shows asks as an IRB form."""
    if str((run or {}).get("response_surface_mode") or "") != "irb":
        return ""
    return (
        "To get a decision from U0, ask instead of up: "
        '{"op":"ask","text":"Which stack?","options":["Python","Rust"]}. '
        "The harness shows it as a form with those choices and the turn waits for the "
        "answer, which arrives as U0's next letter. Ask only for a real decision.\n"
    )


_CALL_SEP = "::"


def _tag_tool_call(actor_id: str, call: Mapping[str, Any]) -> Dict[str, Any]:
    row = dict(call)
    cid = str(row.get("call_id") or "")
    if _CALL_SEP not in cid:
        row["call_id"] = f"{actor_id}{_CALL_SEP}{cid or 'c1'}"
    return row


def _untag_call_id(call_id: str) -> Tuple[str, str]:
    token = str(call_id or "")
    if _CALL_SEP in token:
        actor, orig = token.split(_CALL_SEP, 1)
        return actor, orig
    return "", token


def _split_tool_results(results: List[Any], fallback: str) -> Dict[str, List[Dict[str, Any]]]:
    bags: Dict[str, List[Dict[str, Any]]] = {}
    for row in results:
        if not isinstance(row, Mapping):
            continue
        actor, orig = _untag_call_id(str(row.get("call_id") or ""))
        actor = actor or fallback
        item = dict(row)
        if orig:
            item["call_id"] = orig
        bags.setdefault(actor, []).append(item)
    return bags


def _node_thinking(run: Mapping[str, Any], node: Mapping[str, Any] | None) -> str:
    """Thinking level for a node's engine call (sent as the engine ``variant``).

    n0 runs on the query bar, so the chip on this brief (``run.thinking``)
    wins over whatever was stamped on n0 when the tree was seeded. A worker
    keeps the level its boss gave it, else the query bar's.
    """
    own = str((node or {}).get("thinking") or "").strip()
    bar = str(run.get("thinking") or "").strip()
    if str((node or {}).get("id") or "") == ROOT_CODE:
        return bar or own
    return own or bar


def explain_engine_error(msg: str, model: str = "") -> str:
    """Plain words for an engine failure the human (or a boss) will read."""
    from agent.forge.engine_client import EMPTY_RESPONSE_ATTEMPTS, is_empty_response_error

    text = str(msg or "").strip()
    if is_empty_response_error(text):
        who = f"The model {model}" if model else "The model"
        return (
            f"{who} sent back an empty reply (no text and no tool call), even when asked "
            f"again ({EMPTY_RESPONSE_ATTEMPTS} tries per think). Providers do this when a "
            "safety or recitation filter blocks the answer (Gemini blocks text that matches "
            "a known source), or when the model has nothing to add."
        )
    return text


def reset_turn_budgets(run: Dict[str, Any]) -> None:
    """A new human letter starts a new turn: failure and refusal budgets reset."""
    run["top_engine_retries"] = 0
    run["top_empty_retries"] = 0
    run["node_failures"] = {}
    run["refusal_repulses"] = {}
    run["turn_limits"] = {}
    run["repeat_guard"] = {}
    run["continue_nudges"] = 0
    run["verify_nudged"] = False
    run["turn_tool_seq"] = run["turn_write_seq"] = run["turn_check_seq"] = 0
    run["idle_nudges"] = 0


def _turn_mail(run: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Mail since the human's latest letter (this turn)."""
    rows = [dict(item) for item in list(run.get("mail") or []) if isinstance(item, Mapping)]
    start = 0
    for index, item in enumerate(rows):
        if str(item.get("from") or "") == HARNESS_CODE:
            start = index + 1
    return rows[start:]


def said_to_human_this_turn(run: Mapping[str, Any]) -> List[str]:
    return [
        str(item.get("text") or "").strip()
        for item in _turn_mail(run)
        if str(item.get("to") or "") == HARNESS_CODE
        and str(item.get("text") or "").strip()
        and str(item.get("text") or "").strip().lower() != "ok"
    ]


def worker_reports_this_turn(run: Mapping[str, Any]) -> List[str]:
    """Workers' letters up to their boss this turn, as `n0.0 reported: …`."""
    nodes = run.get("nodes") or []
    out: List[str] = []
    for item in _turn_mail(run):
        src = str(item.get("from") or "")
        dst = str(item.get("to") or "")
        if not src or src == HARNESS_CODE or dst == HARNESS_CODE:
            continue
        node = get_node(nodes, src) or {}
        if dst != str(node.get("boss_id") or node.get("parent_id") or ""):
            continue
        body = str(item.get("text") or "").strip()
        if body and body.lower() != "ok":
            out.append(f"{src} reported: {body}")
    return out


def run_activations(
    run: Dict[str, Any],
    *,
    engine_url: str,
    complete_fn: Callable[..., Dict[str, Any]],
    start_id: str,
    user_text: str,
    model_token: str = "",
    resume: bool = False,
    should_stop: Callable[[], bool] | None = None,
) -> Dict[str, Any]:
    """Pulse the tree until it yields (tools to run, idle, or a stop).

    ``should_stop`` is an extra stop signal besides ``run.abort_requested``
    (the harness HTTP request went away); either one ends the loop within
    ABORT_POLL_SECONDS and keeps the engine client from retrying.
    """
    from agent.forge.runtime.decide import parse_native_tool_calls, parse_tool_calls

    if model_token:
        run["model_token"] = str(model_token).strip()
    seed_if_empty(run)
    if model_token:
        _set_node(run, ROOT_CODE, model_token=str(model_token).strip())
    run.setdefault("mail", [])
    run.setdefault("activations", [])
    start_id = str(start_id or ROOT_CODE).strip() or ROOT_CODE
    if start_id in {"G0", "P0", "C0", "g0", "p0", "c0"}:
        start_id = ROOT_CODE
    _sanitize_inflight(run)
    if not resume:
        reset_turn_budgets(run)
        _append_mail(run, src=HARNESS_CODE, dst=start_id, text=user_text)
        _log(run, src=HARNESS_CODE, op="letter", to=start_id, text=user_text)
        _append_user_turn(run, start_id, user_text)
    leftover = _restore_queue(run, start_id) if resume else []
    queue = [start_id]
    for ident in leftover:
        if ident not in queue:
            queue.append(ident)
    held_waiting: List[str] = []
    if resume:
        waiting = [str(item) for item in list(run.get("waiting_ids") or []) if str(item)]
        if not waiting and str(run.get("waiting_id") or "").strip():
            waiting = [str(run.get("waiting_id") or "").strip()]
        bags = _split_tool_results(list(run.get("last_tools") or []), start_id)
        resumed: list[str] = []
        actors = list(dict.fromkeys([*(waiting or []), *bags.keys(), start_id]))
        for actor in actors:
            rows = bags.get(actor) or []
            if not rows and actor == start_id and not any(
                _untag_call_id(str(item.get("call_id") or ""))[0]
                for item in list(run.get("last_tools") or [])
                if isinstance(item, Mapping)
            ):
                rows = [dict(item) for item in list(run.get("last_tools") or []) if isinstance(item, Mapping)]
            if not rows:
                # No results for a node the ledger still marks `waiting`:
                # its tools died with the harness turn (backend restart /
                # hung exchange) and no `tool_finished` will ever arrive.
                # Only synthesize failures when a fresh turn actually starts
                # for this node (a `user_said`/`human_answered` resume).
                # Mid-turn resumes (`tool_finished` with other actors'
                # results, `you_may_continue`) must not poison a node whose
                # tools are still legitimately running on the harness side.
                if (
                    actor in (waiting or [])
                    and str(run.get("latest_kind") or "") in {"user_said", "human_answered"}
                ):
                    # Carry the ledger's tagged ids plus args so the resume
                    # can pair rows with the transcript's declared calls.
                    ledger_by_actor = {
                        str(item.get("call_id") or ""): item
                        for item in list(run.get("inflight_tools") or [])
                        if isinstance(item, Mapping)
                        and str(item.get("node_id") or "") == actor
                    }
                    rows = [
                        {
                            "call_id": cid,
                            "name": str(item.get("name") or "tool"),
                            "args": _inflight_args_for_resume(item),
                            "output": (
                                "tool result lost (harness turn ended before "
                                "delivery) — re-issue the tool if its result is "
                                "still needed"
                            ),
                            "ok": False,
                        }
                        for cid, item in ledger_by_actor.items()
                    ]
                if not rows:
                    continue
            if get_node(run.get("nodes") or [], actor) is None:
                # Late results for a node its boss already deleted.
                for row in rows:
                    _clear_inflight(run, str(row.get("call_id") or ""), actor=actor)
                continue
            status = str((get_node(run.get("nodes") or [], actor) or {}).get("status") or "")
            if status == "activating":
                # One think at a time: results ride the train and land in the
                # transcript on the node's next pulse.
                for row in rows:
                    train_push_tool(run, actor, row)
                    _clear_inflight(run, str(row.get("call_id") or ""), actor=actor)
                continue
            prompt = build_prompt(run, actor, user_text)
            messages = _transcript_for(run, actor, prompt, user_text)
            # Calls still running stay declared; they get a `still running`
            # stand-in before the engine call (never pruned from the turn).
            _append_tool_results(messages, rows)
            run.setdefault("transcripts", {})[actor] = messages
            for row in rows:
                _clear_inflight(run, str(row.get("call_id") or ""), actor=actor)
            _set_node(run, actor, status="queued", summary="tool results")
            if actor not in queue:
                queue.append(actor)
            resumed.append(actor)
        held_waiting = [ident for ident in waiting if ident not in set(resumed)]
        run["last_tools"] = []
        run["waiting_ids"] = list(held_waiting)
        run["waiting_id"] = held_waiting[0] if held_waiting else ""
    pulses: Dict[str, int] = {}
    public: List[str] = []
    speak: List[str] = []
    steps = 0
    uncapped = bool(run.get("dont_stop"))
    try:
        max_pulses_limit = None if uncapped else max(1, int(run.get("max_pulses") or MAX_PULSES))
    except (TypeError, ValueError, OverflowError):
        max_pulses_limit = MAX_PULSES
    max_pulses_per_node_limit = None if uncapped else MAX_PULSES_PER_NODE
    pending_tools: List[Dict[str, Any]] = []
    new_waiting: List[str] = []

    def _is_down(ident: str) -> bool:
        failures = run.get("node_failures") if isinstance(run.get("node_failures"), dict) else {}
        return ident != ROOT_CODE and int(failures.get(ident) or 0) >= NODE_FAILURE_LIMIT

    def _keep_top_working(actor_id: str, ops: List[Dict[str, Any]], applied: Mapping[str, Any]) -> bool:
        """Don't Stop: n0 going quiet without done:true is not the end of the run.

        A progress note ("next I'll edit 12 files") used to end hours of work
        after one batch of tools. Re-pulse n0 with a nudge instead, unless it
        said done, asked the human, or ended on a question.
        """
        if actor_id != ROOT_CODE or not uncapped:
            return False
        if any(op_done_flag(op) for op in ops) and _needs_verify_nudge():
            run["verify_nudged"] = True
            _append_user_turn(run, actor_id, VERIFY_NUDGE, with_audio=False)
            _set_node(run, actor_id, status="queued", summary="verify before done")
            if actor_id not in queue:
                queue.append(actor_id)
            return True
        if any(op_done_flag(op) or str(op.get("op") or "") == "ask" for op in ops):
            return False
        if run.get("asking_human"):
            return False
        last_up = ""
        for op in ops:
            if str(op.get("op") or "") == "up" and str(op.get("to") or HARNESS_CODE) in {HARNESS_CODE, ""}:
                last_up = str(op.get("text") or "")
        if "?" in last_up.strip()[-240:]:
            return False
        if [w for w in unfinished_worker_ids(run) if w != ROOT_CODE] or train_peek(run, actor_id):
            return False  # workers or letters will wake n0 again
        if _node_inflight_count(run, actor_id):
            return False
        if applied.get("enqueue"):
            run["idle_nudges"] = 0  # it handed out work: that is progress
        idle = int(run.get("idle_nudges") or 0)
        used = int(run.get("continue_nudges") or 0)
        if used >= CONTINUE_NUDGE_LIMIT or idle >= IDLE_NUDGE_LIMIT:
            return False
        run["continue_nudges"] = used + 1
        run["idle_nudges"] = idle + 1
        _append_user_turn(run, actor_id, CONTINUE_NUDGE, with_audio=False)
        _set_node(run, actor_id, status="queued", summary=f"keep working ({used + 1})")
        if actor_id not in queue:
            queue.append(actor_id)
        return True

    def _needs_verify_nudge() -> bool:
        if run.get("verify_nudged"):
            return False
        return int(run.get("turn_write_seq") or 0) > int(run.get("turn_check_seq") or 0)

    def _finish_actor(actor_id: str, ops: List[Dict[str, Any]], applied: Dict[str, Any]) -> None:
        if _keep_top_working(actor_id, ops, applied):
            return
        last = ops[-1]["op"] if ops else "up"
        summary = str(ops[-1].get("text") or last)[:160] if ops else "activated"
        inbox = run.get("inbox_this_pulse")
        if isinstance(inbox, dict):
            inbox.pop(actor_id, None)
        running = _node_inflight_count(run, actor_id)
        if train_peek(run, actor_id):
            n = len(train_peek(run, actor_id))
            _set_node(run, actor_id, status="queued", summary=f"train: {n} waiting")
            if actor_id not in queue:
                queue.append(actor_id)
        elif running:
            # Calls from an earlier breath are still out: the node is not
            # done, it waits for them (their results wake it again).
            _set_node(run, actor_id, status="waiting", summary=f"waiting on {running} running tool(s)")
            if actor_id not in new_waiting:
                new_waiting.append(actor_id)
        else:
            _set_node(run, actor_id, status="idle", summary=summary)
        if last in {"done", "up", "ask"} or applied.get("enqueue"):
            _enqueue_boss_if_settled(run, actor_id, queue)
        for ident in applied.get("enqueue") or []:
            if ident not in queue and ident != HARNESS_CODE:
                queue.append(ident)

    def _handle_refusals(actor_id: str, refused: List[str], *, waiting_on_tools: bool) -> None:
        """Tell the actor which ops did not happen; let it react once or twice."""
        if not refused:
            return
        _append_user_turn(run, actor_id, refusal_note(refused), with_audio=False)
        _log(run, src=actor_id, op="refused", to="", text="; ".join(refused)[:500])
        if waiting_on_tools:
            return  # it sees the note with its tool results
        repulses = run.get("refusal_repulses") if isinstance(run.get("refusal_repulses"), dict) else {}
        used = int(repulses.get(actor_id) or 0)
        if used >= REFUSAL_REPULSE_LIMIT:
            return
        repulses[actor_id] = used + 1
        run["refusal_repulses"] = repulses
        if actor_id not in queue:
            _set_node(run, actor_id, status="queued", summary="ops refused; re-thinking")
            queue.append(actor_id)

    def _handle_engine_error(
        actor_id: str, node: Mapping[str, Any], msg: str, model: str
    ) -> Dict[str, Any] | None:
        boss = str((node or {}).get("boss_id") or HARNESS_CODE)
        from agent.forge.engine_client import (
            is_context_overflow_error,
            is_empty_response_error,
            is_transient_complete_error,
        )

        overflow = run.get("overflow_retries") if isinstance(run.get("overflow_retries"), dict) else {}
        if is_context_overflow_error(msg) and int(overflow.get(actor_id) or 0) < 1:
            # Too long for the model: fold this node's transcript now, try once more.
            overflow[actor_id] = int(overflow.get(actor_id) or 0) + 1
            run["overflow_retries"] = overflow
            compact_run(run, actor_id=actor_id, force=True)
            _set_node(run, actor_id, status="queued", summary="context too long; compacted, retrying")
            _log(run, src=actor_id, op="compact", to="", text=f"context overflow: {msg[:200]}")
            if actor_id not in queue:
                queue.append(actor_id)
            return None

        explained = explain_engine_error(msg, model)
        if boss == HARNESS_CODE:
            # Empty replies count per human turn (re-asking gets the same empty
            # reply); other transient errors count only while consecutive, so a
            # long Don't Stop turn survives rate-limit bursts between successes.
            key = "top_empty_retries" if is_empty_response_error(msg) else "top_engine_retries"
            used = int(run.get(key) or 0)
            limit = EMPTY_REPULSE_LIMIT if is_empty_response_error(msg) else TOP_TRANSIENT_RETRY_LIMIT
            if uncapped and is_transient_complete_error(msg) and used < limit:
                if not is_empty_response_error(msg):
                    _backoff_wait(TOP_REPULSE_BACKOFF_SECONDS[min(used, len(TOP_REPULSE_BACKOFF_SECONDS) - 1)])
                    if _aborted():
                        return _abort_result()
                run[key] = used + 1
                _set_node(run, actor_id, status="idle", summary=f"engine blip, re-pulse {used + 1}")
                _log(run, src=actor_id, op="up", to=boss, text=f"{msg} — dont_stop re-pulse {used + 1}")
                if is_empty_response_error(msg):
                    # Re-asking the identical prompt gets the identical empty
                    # reply; say what is missing.
                    _append_user_turn(run, actor_id, EMPTY_REPLY_NUDGE, with_audio=False)
                queue.append(actor_id)
                return None
            user_msg = explained
            if is_empty_response_error(msg):
                user_msg = f"{explained} I stopped retrying. Rephrase the request, or pick another model."
            elif is_transient_complete_error(msg):
                tries = f" after {used} re-tries this turn" if used else ""
                user_msg = (
                    f"{explained} I stopped retrying{tries}. Send your message again, "
                    "or pick another model."
                )
            _set_node(run, actor_id, status="error", summary=user_msg[:160])
            _append_mail(run, src=actor_id, dst=boss, text=user_msg)
            _log(run, src=actor_id, op="up", to=boss, text=user_msg)
            said = [item for item in public if item]
            # What genuinely happened this turn is the reply; a stale answer
            # from an earlier turn never stands in for it.
            reports = [] if said else worker_reports_this_turn(run)
            parts = [*said, *reports, user_msg] if (said or reports) else [user_msg]
            return {
                "public_text": "\n\n".join(parts).strip(),
                "speech_text": "\n\n".join(speak).strip(),
                "tool_calls": [],
                "error": msg,
                "error_public": user_msg,
            }
        failures = run.get("node_failures") if isinstance(run.get("node_failures"), dict) else {}
        count = int(failures.get(actor_id) or 0) + 1
        failures[actor_id] = count
        run["node_failures"] = failures
        if count >= NODE_FAILURE_LIMIT:
            note = (
                f"{actor_id} is down for this turn after {count} failed pulses. Last error: "
                f"{explained} Do not letter it again this turn; do its task yourself, or "
                "create a new node on another model."
            )
            summary = f"down: {explained}"[:160]
        else:
            note = f"{actor_id} failed ({count} of {NODE_FAILURE_LIMIT} this turn): {explained}"
            summary = explained[:160]
        _set_node(run, actor_id, status="error", summary=summary)
        _append_mail(run, src=actor_id, dst=boss, text=note)
        _log(run, src=actor_id, op="up", to=boss, text=note)
        _enqueue_boss_if_settled(run, actor_id, queue)
        return None

    def _backoff_wait(seconds: float) -> None:
        end = time.monotonic() + float(seconds)
        while time.monotonic() < end and not _aborted():
            time.sleep(min(ABORT_POLL_SECONDS, max(0.0, end - time.monotonic())))

    def _make_summarizer(model: str, timeout_seconds: int) -> Callable[[List[Mapping[str, Any]]], str]:
        def _summarize(rows: List[Mapping[str, Any]]) -> str:
            from agent.forge.runtime.compact import log_for_summary

            if complete_fn is None or _aborted():
                return ""
            sketch = log_for_summary(rows)
            result = complete_fn(
                engine_url=engine_url,
                messages=[
                    {"role": "system", "content": COMPACT_SUMMARY_PROMPT},
                    {"role": "user", "content": sketch},
                ],
                model_token=model,
                timeout_seconds=timeout_seconds,
                tools=[],
                thinking="",
                should_stop=_aborted,
            )
            text = str((result or {}).get("text") or (result or {}).get("content") or "").strip()
            return text[:8000]

        return _summarize

    def _stop_looping_actor(actor_id: str, node: Mapping[str, Any]) -> None:
        boss = str((node or {}).get("boss_id") or HARNESS_CODE)
        note = (
            f"{actor_id} was stopped: it kept asking for the same tool call after being told "
            "it was looping."
        )
        if boss == HARNESS_CODE:
            public.append(note + " Tell me how to proceed, or send the request again.")
            _set_node(run, actor_id, status="idle", summary="stopped: repeating one tool call")
            _log(run, src=actor_id, op="up", to=boss, text=note)
            return
        failures = run.get("node_failures") if isinstance(run.get("node_failures"), dict) else {}
        failures[actor_id] = NODE_FAILURE_LIMIT
        run["node_failures"] = failures
        note += " It is down for this turn: do its task another way or create a new node."
        _set_node(run, actor_id, status="error", summary="down: repeating one tool call")
        _append_mail(run, src=actor_id, dst=boss, text=note)
        _log(run, src=actor_id, op="up", to=boss, text=note)
        _enqueue_boss_if_settled(run, actor_id, queue)

    from agent.forge.runtime.compact import apply_node_usage, compact_run, usage_tokens

    # Re-emits of tools still running elsewhere in the tree must not execute
    # twice. Track inflight identities (plus this turn's new ones) and answer
    # re-emits with an `already running` stand-in. Finished results
    # (`last_tools`) are NOT in the set — polling the same tool again after
    # seeing its result (e.g. get_run_status) is legitimate and must execute.
    seen_tool_identities: Dict[str, str] = {}
    for item in list(run.get("inflight_tools") or []):
        if not isinstance(item, Mapping):
            continue
        stored_ident = str(item.get("identity") or "").strip()
        if stored_ident:
            seen_tool_identities[stored_ident] = _untag_call_id(str(item.get("call_id") or ""))[1]

    def _aborted() -> bool:
        if run.get("abort_requested"):
            return True
        if should_stop is not None:
            try:
                gone = bool(should_stop())
            except Exception:  # noqa: BLE001 — a broken probe must not stop work
                gone = False
            if gone:
                run["abort_requested"] = True
                run["abort_reason"] = "harness went away"
                return True
        return False

    def _abort_result() -> Dict[str, Any]:
        settle_aborted(run)
        return {
            "public_text": "\n\n".join(public).strip(),
            "speech_text": "\n\n".join(speak).strip(),
            "tool_calls": [],
            "aborted": True,
        }

    usage_lock = threading.Lock()

    def _record_usage(item: Dict[str, Any], result: Any) -> None:
        """Count a complete's tokens once, even if the pulse was abandoned."""
        with usage_lock:
            if item.get("_usage_done"):
                return
            item["_usage_done"] = True
        used_in, used_out = usage_tokens(result)
        with _train_lock(run):
            if used_in:
                run["last_prompt_tokens"] = used_in
                by_actor = run.get("last_prompt_tokens_by_actor")
                if not isinstance(by_actor, dict):
                    by_actor = {}
                    run["last_prompt_tokens_by_actor"] = by_actor
                by_actor[item["actor_id"]] = used_in  # compaction reads per node
            apply_node_usage(
                run,
                item["actor_id"],
                input_tokens=used_in,
                output_tokens=used_out,
                model_token=str(item.get("node_model") or ""),
            )

    def _wake_trained() -> None:
        """An idle node with letters on its train is pulsed (a human message
        sent mid-run used to sit unread while workers kept calling tools)."""
        for item in list(run.get("nodes") or []):
            if not isinstance(item, Mapping) or not is_agent_node(item):
                continue
            ident = str(item.get("id") or "")
            if not ident or ident in queue or _is_down(ident):
                continue
            if str(item.get("status") or "idle") not in {"idle", "error"}:
                continue
            if train_peek(run, ident):
                queue.append(ident)

    _wake_trained()
    while queue and (max_pulses_limit is None or steps < max_pulses_limit):
        if _aborted():
            return _abort_result()
        batch: List[str] = []
        seen: set[str] = set()
        rest: List[str] = []
        for ident in queue:
            token = str(ident or "").strip()
            if not token or token in seen:
                if token and token in seen:
                    rest.append(token)
                continue
            node = get_node(run.get("nodes") or [], token)
            if node is None or str(node.get("status") or "") == "stopped":
                continue
            if str(node.get("role") or "") == "harness":
                continue
            if _is_down(token):
                continue
            if max_pulses_per_node_limit is not None and pulses.get(token, 0) >= max_pulses_per_node_limit:
                continue
            if token in held_waiting or str(node.get("status") or "") == "waiting":
                rest.append(token)
                continue
            seen.add(token)
            batch.append(token)
        queue = rest
        if not batch:
            break
        prepared: List[Dict[str, Any]] = []
        try:
            for actor_id in batch:
                node = get_node(run.get("nodes") or [], actor_id)
                if node is None:
                    continue
                pulses[actor_id] = pulses.get(actor_id, 0) + 1
                steps += 1
                claimed = train_take(run, actor_id)
                run.setdefault("inbox_this_pulse", {})[actor_id] = claimed
                letter_turns: List[str] = []
                train_results: List[Dict[str, Any]] = []
                for item in claimed:
                    if str(item.get("kind") or "") == "tool":
                        train_results.append(
                            {
                                "call_id": str(item.get("call_id") or ""),
                                "name": str(item.get("name") or "tool"),
                                "output": item.get("output"),
                                "ok": bool(item.get("ok", True)),
                            }
                        )
                        continue
                    if str(item.get("kind") or "") != "letter":
                        continue
                    body = str(item.get("text") or "")
                    src = str(item.get("from") or "")
                    # The human's letter to n0 is already the user row.
                    if not body or (src == HARNESS_CODE and body == str(user_text or "")):
                        continue
                    letter_turns.append(f"[{item.get('id')}] from {src}: {body}")
                has_transcript = bool((run.get("transcripts") or {}).get(actor_id))
                if has_transcript:
                    for turn in letter_turns:
                        _append_user_turn(run, actor_id, turn, with_audio=False)
                _set_node(run, actor_id, status="activating", summary="activating")
                prompt = build_prompt(run, actor_id, user_text)
                node_model = str(node.get("model_token") or "").strip() or resolve_model(run)
                timeout_seconds = clamp_complete_timeout(
                    run.get("complete_timeout_seconds"),
                    default=DEFAULT_COMPLETE_TIMEOUT_SECONDS,
                )
                first_user = ""
                if not has_transcript and actor_id != ROOT_CODE and letter_turns:
                    first_user = "\n\n".join(letter_turns)
                messages = _transcript_for(run, actor_id, prompt, user_text, first_user=first_user)
                if not has_transcript and actor_id == ROOT_CODE:
                    for turn in letter_turns:
                        _append_user_turn(run, actor_id, turn, with_audio=False)
                if train_results:
                    # Results that landed while the node was thinking: the
                    # full output goes in the transcript (the LNS only names it).
                    _append_tool_results(messages, train_results)
                compact_run(
                    run,
                    actor_id=actor_id,
                    summarize=_make_summarizer(node_model, timeout_seconds),
                )
                messages = run.setdefault("transcripts", {}).get(actor_id) or messages
                _answer_running_calls(run, actor_id, messages)
                messages = repair_tool_pairs(messages)
                _ensure_not_model_last(messages)
                run["transcripts"][actor_id] = messages
                prepared.append(
                    {
                        "actor_id": actor_id,
                        "node": dict(node),
                        "messages": messages,
                        "node_model": node_model,
                        "thinking": _node_thinking(run, node),
                        "timeout_seconds": timeout_seconds,
                    }
                )
        except Exception:
            # Never leave a node `activating` with no think behind it.
            for actor_id in batch:
                node = get_node(run.get("nodes") or [], actor_id) or {}
                if str(node.get("status") or "") == "activating":
                    _set_node(run, actor_id, status="queued", summary="re-queued after a prepare error")
                    if actor_id not in queue:
                        queue.append(actor_id)
            raise

        def _call(item: Dict[str, Any]) -> Tuple[str, Any, str]:
            try:
                result = complete_fn(
                    engine_url=engine_url,
                    messages=_wire_messages(item["messages"]),
                    model_token=item["node_model"],
                    timeout_seconds=item["timeout_seconds"],
                    tools=_tools_for_engine(run, str(item["node"].get("role") or "")),
                    thinking=item["thinking"],
                    should_stop=_aborted,
                )
            except Exception as exc:  # noqa: BLE001
                return item["actor_id"], None, str(exc) or exc.__class__.__name__
            # Recorded here, not after the batch: a pulse abandoned by a stop
            # still spent these tokens.
            _record_usage(item, result)
            return item["actor_id"], result, ""

        # Engine calls run off-thread so a stop from the human is honored
        # within ABORT_POLL_SECONDS instead of after the slowest complete
        # (up to the complete timeout). An abandoned call's late reply is
        # dropped; it never reaches the tree (its usage is still counted).
        # Even under Don't Stop: a wide tree must not fire dozens of engine
        # calls at once (429 storms). The rest wait for the next batch slot.
        workers = min(8, len(prepared))
        pool = ThreadPoolExecutor(max_workers=max(1, workers))
        by_id: Dict[str, Tuple[str, Any, str]] = {}
        try:
            pending = {pool.submit(_call, item) for item in prepared}
            while pending:
                done, pending = wait_futures(
                    pending, timeout=ABORT_POLL_SECONDS, return_when=FIRST_COMPLETED
                )
                for fut in done:
                    actor_id, result, err = fut.result()
                    by_id[actor_id] = (actor_id, result, err)
                if _aborted():
                    break
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        if _aborted():
            return _abort_result()
        completed = [by_id[item["actor_id"]] for item in prepared if item["actor_id"] in by_id]

        fatal: Dict[str, Any] | None = None
        prepared_by = {item["actor_id"]: item for item in prepared}
        for actor_id, result, err in completed:
            item = prepared_by.get(actor_id) or {}
            if get_node(run.get("nodes") or [], actor_id) is None:
                # Its boss deleted it earlier in this batch: drop the reply
                # (it must not reach the boss — or the human — as a report).
                continue
            node = item.get("node") or get_node(run.get("nodes") or [], actor_id) or {}
            if err:
                failed = _handle_engine_error(actor_id, node, err, str(item.get("node_model") or ""))
                fatal = fatal or failed
                continue
            text = str((result or {}).get("text") or (result or {}).get("content") or "")
            if str((node or {}).get("boss_id") or HARNESS_CODE) == HARNESS_CODE:
                run["top_engine_retries"] = 0  # a good pulse ends the error streak
            elif isinstance(run.get("node_failures"), dict) and run["node_failures"].get(actor_id):
                # Only a streak takes a worker down; a good pulse clears it
                # (hours-long turns used to bank sporadic failures).
                if int(run["node_failures"][actor_id]) < NODE_FAILURE_LIMIT:
                    run["node_failures"][actor_id] = 0
            if isinstance(run.get("overflow_retries"), dict):
                run["overflow_retries"].pop(actor_id, None)
            calls = parse_native_tool_calls(result) or parse_tool_calls(text)
            ops = parse_activation(text, fallback=not bool(calls))
            # Broken JSON: at most the up text was salvaged; any create /
            # letter ops in it are lost. Say so, so the node re-sends them.
            parse_broken = activation_is_broken(text)
            messages = item.get("messages") or []
            if calls:
                _assign_unique_call_ids(messages, calls)
            _append_assistant_turn(messages, text, calls or [])
            applied: Dict[str, Any] = {"enqueue": [], "public": [], "speech": [], "refused": []}
            if ops:
                applied = apply_ops(run, actor_id, ops)
                public.extend(applied["public"])
                speak.extend(applied.get("speech") or [])
                if not calls:
                    _finish_actor(actor_id, ops, applied)
                else:
                    for ident in applied.get("enqueue") or []:
                        if ident not in queue and ident != HARNESS_CODE and ident != actor_id:
                            queue.append(ident)
            elif not calls:
                _finish_actor(actor_id, [], applied)
            fresh: List[Dict[str, Any]] = []
            repeat_blocked = 0
            repeat_worst = 0
            if calls:
                for call in calls:
                    tagged = _tag_tool_call(actor_id, call)
                    ident = _tool_identity_key(
                        actor_id,
                        str(tagged.get("name") or ""),
                        tagged.get("args"),
                    )
                    cid = str(call.get("call_id") or "")
                    count, blocked = repeat_guard_note(
                        run, actor_id, str(call.get("name") or ""), call.get("args")
                    )
                    if blocked:
                        repeat_blocked += 1
                        repeat_worst = max(repeat_worst, blocked)
                        detail = _call_detail(str(call.get("name") or "tool"), call.get("args"))
                        messages.append(
                            {
                                "role": "tool",
                                "name": str(call.get("name") or "tool"),
                                "tool_call_id": cid,
                                "content": (
                                    f"[repeat blocked] You have asked for the same {detail} "
                                    f"{count} times in a row; it was not run again and its "
                                    "result has not changed. You are looping. Do something "
                                    "different: use the result you already have, change the "
                                    "arguments, try another tool, or report what you have "
                                    "(up / done) and say what is blocking you."
                                ),
                                FORGE_NOTE: "repeat_blocked",
                            }
                        )
                        _log(run, src=actor_id, op="repeat_blocked", to="", text=detail[:300])
                        continue
                    if ident in seen_tool_identities:
                        # Same call already running: answer it in place so the
                        # turn stays paired; the original's result will land.
                        owner = seen_tool_identities.get(ident) or "an earlier call"
                        messages.append(
                            {
                                "role": "tool",
                                "name": str(call.get("name") or "tool"),
                                "tool_call_id": cid,
                                "content": (
                                    f"[already running] The same "
                                    f"{_call_detail(str(call.get('name') or 'tool'), call.get('args'))} "
                                    f"is still running as [{owner}]; its result will come in a "
                                    "later message. Not started twice."
                                ),
                                FORGE_NOTE: "already_running",
                            }
                        )
                        continue
                    seen_tool_identities[ident] = cid
                    fresh.append(tagged)
                    _note_write_or_check(run, str(call.get("name") or ""))
                if not fresh and repeat_blocked and repeat_worst > REPEAT_GIVE_UP:
                    # Still repeating after being told: stop the node.
                    _stop_looping_actor(actor_id, node)
                elif not fresh and repeat_blocked:
                    # Let it react to the block note at once.
                    _set_node(run, actor_id, status="queued", summary="repeat blocked; re-thinking")
                    if actor_id not in queue:
                        queue.append(actor_id)
                elif not fresh:
                    # Every call this pulse is already running elsewhere: the
                    # node has nothing new to wait on (its results arrive via
                    # the train / resume).
                    _finish_actor(actor_id, ops, applied)
                else:
                    if actor_id == ROOT_CODE:
                        run["idle_nudges"] = 0  # real work: the nudge streak resets
                        run["top_empty_retries"] = 0  # and a later empty reply gets its re-pulse
                    _set_node(run, actor_id, status="waiting", summary="asked for a tool")
                    if actor_id not in new_waiting:
                        new_waiting.append(actor_id)
                    pending_tools.extend(fresh)
            refused_now = list(applied.get("refused") or [])
            if parse_broken:
                refused_now.insert(
                    0,
                    "your ```activation block was not valid JSON. Forge read each op on its "
                    f"own and applied: {', '.join(str(o.get('op')) for o in ops) or 'nothing'}. "
                    "Re-send any op that is missing as a valid JSON list; escape quotes "
                    "inside text.",
                )
            _handle_refusals(actor_id, refused_now, waiting_on_tools=bool(fresh))
        if fatal:
            # The top node failed and the turn ends on that error, so calls
            # asked for in this loop are never handed to the harness. Their
            # nodes must not sit `waiting` on them (the old early return left
            # them `waiting`/`activating` with no ledger row, wedging the tree).
            dropped = {_untag_call_id(str(call.get("call_id") or ""))[0] for call in pending_tools}
            keep_waiting = []
            for ident in new_waiting:
                if ident in dropped and not _node_inflight_count(run, ident):
                    _set_node(
                        run,
                        ident,
                        status="idle",
                        summary="tool call not run: the turn ended on an engine error",
                    )
                else:
                    keep_waiting.append(ident)
            _settle_after_batch(run, queue, held_waiting, keep_waiting, [])
            return fatal
        _wake_trained()
        runnable = [
            ident
            for ident in queue
            if ident not in held_waiting
            and ident not in new_waiting
            and str((get_node(run.get("nodes") or [], ident) or {}).get("status") or "") != "waiting"
        ]
        if pending_tools and not runnable:
            break
    if max_pulses_limit is not None and steps >= max_pulses_limit and any(
        ident not in held_waiting
        and ident not in new_waiting
        and str((get_node(run.get("nodes") or [], ident) or {}).get("status") or "") != "waiting"
        for ident in queue
    ):
        _note_turn_limit(run, f"pulse limit reached (max_pulses={max_pulses_limit})")
    _settle_after_batch(run, queue, held_waiting, new_waiting, pending_tools)
    return {
        "public_text": "\n\n".join(public).strip() or "",
        "speech_text": "\n\n".join(speak).strip(),
        "tool_calls": pending_tools,
    }


def _settle_after_batch(
    run: Dict[str, Any],
    queue: List[str],
    held_waiting: List[str],
    new_waiting: List[str],
    pending_tools: List[Dict[str, Any]],
) -> None:
    """Persist queue / waiting / inflight when a pulse loop yields."""
    waiting_ids = list(dict.fromkeys([*held_waiting, *new_waiting]))
    run["waiting_id"] = waiting_ids[0] if waiting_ids else ""
    run["waiting_ids"] = waiting_ids
    run["queue"] = [ident for ident in queue if ident not in waiting_ids]
    if pending_tools:
        _record_inflight(run, pending_tools)
    else:
        _sanitize_inflight(run)
