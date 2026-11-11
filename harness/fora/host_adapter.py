"""Fora host adapter: send briefs to an agent and fulfill asks."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor
from concurrent.futures import wait as wait_futures
from contextvars import ContextVar
from http.client import HTTPException
import itertools
import json
import logging
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from harness.fora.host_context import (
    letter_wait_seconds,
    resolve_complete_timeout_seconds,
    resolve_dont_stop,
    resolve_max_tool_hops,
    resolve_tool_timeout_seconds,
)
from harness.fora.host_letter import make_brief, parse_letter

logger = logging.getLogger(__name__)

AGENT_UNREACHABLE_MESSAGE = (
    "The agent isn't reachable right now. Check that it's running and try again."
)
AGENT_ERROR_MESSAGE = (
    "The agent couldn't complete that request. Check the agent and try again."
)
AGENT_TIMEOUT_MESSAGE = (
    "The agent took too long to answer. Check that it's running and try again."
)


# Retries for POST /v1/letter. A refused connection never reached the agent,
# and Forge drops a second result for the same call id, so those are safe to
# send again. Backoff is a module value so tests can zero it.
LETTER_POST_ATTEMPTS = 4
RETRY_BACKOFF_SECONDS: tuple[float, ...] = (0.5, 1.0, 2.0, 4.0)
# Letters the agent can safely receive twice (results land once per call id;
# abort / continue are idempotent). A repeated user letter would be read twice.
REPEAT_SAFE_KINDS = {"tool_finished", "you_may_continue"}
# 5xx codes that mean "the agent did not handle it", safe for any letter.
UNHANDLED_HTTP_CODES = {502, 503, 504}


def _letter_kind(letter: Mapping[str, Any]) -> str:
    latest = letter.get("latest") if isinstance(letter, Mapping) else None
    return str((latest or {}).get("kind") or "") if isinstance(latest, Mapping) else ""


def _backoff(attempt: int) -> None:
    if not RETRY_BACKOFF_SECONDS:
        return
    delay = RETRY_BACKOFF_SECONDS[min(attempt - 1, len(RETRY_BACKOFF_SECONDS) - 1)]
    if delay > 0:
        time.sleep(delay)


def _connection_retryable(exc: BaseException, repeat_safe: bool) -> bool:
    """A failed connection worth one more try.

    Refused: the agent never saw the letter (it is restarting), so any letter
    may go again. Reset / dropped mid-request: the agent may have read it, so
    only letters it can take twice go again.
    """
    reason = getattr(exc, "reason", None) if isinstance(exc, URLError) else exc
    if isinstance(reason, ConnectionRefusedError):
        return True
    if not repeat_safe:
        return False
    return isinstance(reason, (OSError, HTTPException))


def post_letter(
    agent_url: str,
    letter: Dict[str, Any],
    *,
    timeout: float | None = 600.0,
    attempts: int | None = None,
) -> Dict[str, Any]:
    """POST one letter to the agent; retry connection failures and 5xx.

    Timeouts are not retried: closing the socket already told Forge the
    harness went away (it aborts that tree).
    """
    raw = json.dumps(letter).encode("utf-8")
    kind = _letter_kind(letter)
    repeat_safe = kind in REPEAT_SAFE_KINDS
    tries = max(1, int(attempts if attempts is not None else LETTER_POST_ATTEMPTS))
    for attempt in range(1, tries + 1):
        request = Request(
            agent_url.rstrip("/") + "/v1/letter",
            data=raw,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8") or "{}")
        except HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            except Exception:  # noqa: BLE001 — a dead body must not hide the code
                detail = str(exc)
            # Technical detail stays in the log; the chat gets a plain sentence.
            logger.warning(
                "agent letter %s failed HTTP %s at %s (try %s/%s): %s",
                kind or "?", exc.code, agent_url, attempt, tries, detail,
            )
            code = int(getattr(exc, "code", 0) or 0)
            if (
                attempt < tries
                and code >= 500
                and (repeat_safe or code in UNHANDLED_HTTP_CODES)
            ):
                _backoff(attempt)
                continue
            raise RuntimeError(AGENT_ERROR_MESSAGE) from exc
        except (URLError, TimeoutError, OSError, HTTPException, json.JSONDecodeError) as exc:
            logger.warning(
                "agent letter %s failed at %s (try %s/%s): %s",
                kind or "?", agent_url, attempt, tries, exc,
            )
            if isinstance(exc, json.JSONDecodeError):
                raise RuntimeError(AGENT_ERROR_MESSAGE) from exc
            timed_out = isinstance(exc, TimeoutError) or isinstance(
                getattr(exc, "reason", None), TimeoutError
            )
            if not timed_out and attempt < tries and _connection_retryable(exc, repeat_safe):
                _backoff(attempt)
                continue
            raise RuntimeError(
                AGENT_TIMEOUT_MESSAGE if timed_out else AGENT_UNREACHABLE_MESSAGE
            ) from exc
        if attempt > 1:
            logger.info("agent letter %s delivered on try %s/%s", kind or "?", attempt, tries)
        return parse_letter(payload)
    raise RuntimeError(AGENT_UNREACHABLE_MESSAGE)  # pragma: no cover — loop always returns or raises


def agent_healthy(agent_url: str, *, timeout: float = 5.0) -> bool:
    """True when the agent answers ``GET /health`` with 200."""
    try:
        with urlopen(agent_url.rstrip("/") + "/health", timeout=timeout) as response:
            return int(getattr(response, "status", 200) or 200) == 200
    except Exception:  # noqa: BLE001 — any failure means "not answering"
        return False


# Don't Stop: a pulse may legitimately run for a long time, and closing the
# socket makes Forge abort the tree (`_client_gone`). So the wait has a finite
# expiry (complete timeout + this grace); on expiry Fora asks /health: a
# healthy agent is still working and the wait goes on, a silent one gets the
# letter again (with post_letter's own retries) up to LETTER_REPOSTS times.
DONT_STOP_EXPIRY_GRACE_SECONDS = 60.0
LETTER_REPOSTS = 3


def post_letter_patiently(
    agent_url: str,
    letter: Dict[str, Any],
    *,
    expiry: float,
    post: Callable[..., Dict[str, Any]] | None = None,
    health: Callable[[str], bool] | None = None,
    max_reposts: int | None = None,
) -> Dict[str, Any]:
    send = post or post_letter
    probe = health or agent_healthy
    limit = LETTER_REPOSTS if max_reposts is None else max(0, int(max_reposts))
    expiry = max(0.05, float(expiry))
    reposts = 0
    kind = _letter_kind(letter) or "?"
    while True:
        box: Dict[str, Any] = {}
        finished = threading.Event()

        def _work() -> None:
            try:
                box["reply"] = send(agent_url, letter, timeout=None)
            except BaseException as exc:  # noqa: BLE001 — handed to the waiter
                box["error"] = exc
            finally:
                finished.set()

        threading.Thread(target=_work, name="fora-letter-post", daemon=True).start()
        started = time.monotonic()
        while not finished.wait(expiry):
            waited = time.monotonic() - started
            if probe(agent_url):
                logger.info(
                    "agent letter %s still running after %.0fs; agent healthy, waiting on",
                    kind, waited,
                )
                continue
            break
        if finished.is_set():
            if "error" in box:
                raise box["error"]
            return box["reply"]
        if reposts >= limit:
            logger.warning(
                "agent letter %s: agent silent after %s re-posts; giving up", kind, reposts
            )
            raise RuntimeError(AGENT_TIMEOUT_MESSAGE)
        reposts += 1
        logger.warning(
            "agent letter %s: no answer and /health silent; re-posting (%s/%s)",
            kind, reposts, limit,
        )


def _as_model_entry(meta: Any, *, provider_id: str, fallback_id: str) -> Dict[str, Any]:
    record = dict(meta) if isinstance(meta, dict) else {}
    mid = str(record.get("id") or record.get("modelID") or fallback_id or "").strip()
    if not mid:
        return {}
    if "/" in mid and mid.startswith(f"{provider_id}/"):
        mid = mid.split("/", 1)[1]
    variants = record.get("variants") if isinstance(record.get("variants"), dict) else {}
    return {
        "id": mid,
        "providerID": str(record.get("providerID") or provider_id).strip() or provider_id,
        "name": str(record.get("name") or mid),
        "variants": variants,
    }


def as_provider_directory(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    """Normalize Forge /v1/models into the query-bar provider directory."""
    data = dict(payload or {})
    all_raw = data.get("all")
    connected = [str(item).strip() for item in list(data.get("connected") or []) if str(item).strip()]
    providers: list[Dict[str, Any]] = []
    if isinstance(all_raw, list):
        for item in all_raw:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or item.get("providerID") or "").strip()
            nested = item.get("models")
            if not pid:
                continue
            models: Dict[str, Any] = {}
            if isinstance(nested, dict):
                for key, meta in nested.items():
                    entry = _as_model_entry(meta, provider_id=pid, fallback_id=str(key))
                    if entry:
                        models[str(entry["id"])] = entry
            elif isinstance(nested, list):
                for meta in nested:
                    entry = _as_model_entry(meta, provider_id=pid, fallback_id="")
                    if entry:
                        models[str(entry["id"])] = entry
            providers.append(
                {
                    "id": pid,
                    "name": str(item.get("name") or pid),
                    "env": list(item.get("env") or []),
                    "models": models,
                }
            )
    if not providers:
        grouped: Dict[str, Dict[str, Any]] = {}
        for row in list(data.get("models") or []):
            if not isinstance(row, dict):
                continue
            token = str(row.get("id") or "").strip()
            provider_id = str(row.get("provider") or row.get("providerID") or "").strip()
            model_id = token
            if "/" in token:
                left, right = token.split("/", 1)
                provider_id = provider_id or left
                model_id = right
            if not provider_id or not model_id:
                continue
            bucket = grouped.setdefault(
                provider_id,
                {"id": provider_id, "name": provider_id, "env": [], "models": {}},
            )
            entry = _as_model_entry(
                {**row, "id": model_id, "providerID": provider_id},
                provider_id=provider_id,
                fallback_id=model_id,
            )
            if entry:
                bucket["models"][str(entry["id"])] = entry
        providers = list(grouped.values())
    if not connected:
        connected = [str(item.get("id") or "") for item in providers if item.get("id")]
    data["all"] = providers
    data["connected"] = connected
    data.setdefault("default", data.get("default") or {})
    data.setdefault("source", "agent")
    return data


def fetch_models(agent_url: str, *, timeout: float = 10.0) -> Dict[str, Any]:
    """Provider directory from the agent's ``/v1/models``.

    Contract (read by ``GET /api/agent/models``): the shape is always the same.
    ``agent_reachable`` is True only when the agent answered with a usable
    catalog; otherwise it is False, ``all``/``connected`` are empty and
    ``error`` is ``agent_unavailable`` or ``bad_agent_payload``. Callers must
    check ``agent_reachable`` and not read empty lists as "nothing connected".
    """
    try:
        with urlopen(agent_url.rstrip("/") + "/v1/models", timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8") or "{}")
    except (URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError, HTTPException):
        return _unreachable_directory("agent_unavailable")
    if not isinstance(data, dict):
        return _unreachable_directory("bad_agent_payload")
    data.setdefault("source", "agent")
    directory = as_provider_directory(data)
    directory["agent_reachable"] = True
    return directory


def _unreachable_directory(error: str) -> Dict[str, Any]:
    directory = as_provider_directory({"models": [], "error": error, "source": "agent"})
    directory["agent_reachable"] = False
    return directory


def _run_tool_item(
    item: Mapping[str, Any],
    run_tool: Callable[[str, Dict[str, Any]], Any],
    timeout: float | None = None,
) -> Dict[str, Any]:
    name = str(item.get("name") or "")
    args = dict(item.get("args") or {})
    call_id = str(item.get("call_id") or name)
    if timeout is None:
        try:
            output = run_tool(name, args)
            ok = True
        except Exception as exc:  # noqa: BLE001 — host must report tool failure
            output = str(exc)
            ok = False
        return {"call_id": call_id, "name": name, "ok": ok, "output": output}
    # Bounded wait: run the tool on a daemon thread and stop waiting after
    # `timeout` — the result becomes a loud failure so `tool_finished` still
    # posts and the turn resumes instead of parking in `waiting` forever.
    # (The stray thread may still finish in the background; its late result
    # is dropped because the future is already consumed here.)
    import threading

    box: Dict[str, Any] = {}
    worker = threading.Thread(
        target=lambda: box.update(_guarded_run(run_tool, name, args)),
        daemon=True,
    )
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return {
            "call_id": call_id,
            "name": name,
            "ok": False,
            "output": f"tool timed out after {timeout}s: {name} did not return; turn continues without its result",
        }
    return {
        "call_id": call_id,
        "name": name,
        "ok": bool(box.get("ok", True)),
        "output": box.get("output", ""),
    }


def _guarded_run(
    run_tool: Callable[[str, Dict[str, Any]], Any],
    name: str,
    args: Dict[str, Any],
) -> Dict[str, Any]:
    try:
        return {"ok": True, "output": run_tool(name, args)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "output": str(exc)}


def _run_tool_items(ask: Mapping[str, Any]) -> list[Dict[str, Any]]:
    return [
        dict(item)
        for item in list(ask.get("asks") or [])
        if isinstance(item, Mapping) and str(item.get("kind") or "") == "run_tool"
    ]


def fulfill_run_tools(
    ask: Dict[str, Any],
    *,
    run_tool: Callable[[str, Dict[str, Any]], Any],
    timeout: float | None = None,
) -> list[Dict[str, Any]]:
    """Execute run_tool asks. Different nodes run in parallel. Same-node tools too."""
    items = _run_tool_items(ask)
    if not items:
        return []
    if len(items) == 1:
        return [_run_tool_item(items[0], run_tool, timeout=timeout)]
    with ThreadPoolExecutor(max_workers=min(16, len(items))) as pool:
        futs = [pool.submit(_run_tool_item, item, run_tool, timeout) for item in items]
        return [fut.result() for fut in futs]


MAX_HOPS = 24
STOP_KINDS = {"ask_human", "blocked", "more_world"}
HARNESS_CODE = "U0"
CANCEL_POLL_SECONDS = 0.25
ABORT_POST_TIMEOUT_SECONDS = 5.0


def abort_letter(brief: Mapping[str, Any], runtime_id: str) -> Dict[str, Any]:
    """`you_may_continue {op: abort}` for a tree: the human stopped or left."""
    return make_brief(
        harness_id=str((brief.get("from") or {}).get("id") or "fora"),
        agent_id=str((brief.get("to") or {}).get("id") or "forge"),
        runtime_id=runtime_id,
        who=dict(brief.get("who") or {}),
        underway=dict(brief.get("underway") or {}),
        world={},
        latest={"kind": "you_may_continue", "body": {"op": "abort"}},
    )
# The agent keeps at most ~8 KB of a result for the model. Posting more only
# bloats the letter: one raw grep over a build dir once sent 121 MB.
TOOL_OUTPUT_POST_CAP = 64_000


# Fields that say how a tool ended. They go first in a capped mapping and are
# never cut (a huge `error` is head+tail cut to STATUS_FIELD_CAP, never dropped).
STATUS_FIELD_KEYS = (
    "ok",
    "success",
    "exit_code",
    "exitcode",
    "returncode",
    "return_code",
    "code",
    "status",
    "timed_out",
    "error",
    "errors",
)
STATUS_FIELD_CAP = 4_000
MIN_FIELD_SHARE = 200


def _wire_size(value: Any) -> int:
    if isinstance(value, str):
        return len(value) + 2
    try:
        return len(json.dumps(value, ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return len(str(value))


def _cut_marker(cut: int) -> str:
    return f"\n… [{cut} chars cut] …\n"


def head_tail(text: str, limit: int) -> str:
    """Keep the start and the end of ``text`` within ``limit`` chars.

    The middle goes, replaced by an explicit ``[N chars cut]`` marker: the end
    of a log (the error, the exit line) matters as much as its start.
    """
    if len(text) <= limit:
        return text
    marker_room = len(_cut_marker(len(text)))
    keep = max(0, int(limit) - marker_room)
    head = keep // 2
    tail = keep - head
    cut = len(text) - head - tail
    return text[:head] + _cut_marker(cut) + (text[len(text) - tail:] if tail else "")


def _status_rank(key: Any) -> int:
    token = str(key).strip().lower()
    return STATUS_FIELD_KEYS.index(token) if token in STATUS_FIELD_KEYS else -1


def _cap_value(value: Any, limit: int) -> Any:
    limit = max(MIN_FIELD_SHARE, int(limit))
    if isinstance(value, str):
        return head_tail(value, limit)
    if isinstance(value, Mapping):
        return _cap_mapping(value, limit)
    if _wire_size(value) <= limit:
        return value
    try:
        blob = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        blob = str(value)
    return head_tail(blob, limit)


def _cap_mapping(value: Mapping[str, Any], limit: int) -> Dict[str, Any]:
    if _wire_size(value) <= limit:
        return dict(value)
    keys = list(value.keys())
    status_keys = sorted((k for k in keys if _status_rank(k) >= 0), key=_status_rank)
    other_keys = [k for k in keys if _status_rank(k) < 0]
    out: Dict[str, Any] = {}
    for key in status_keys:
        item = value[key]
        out[key] = item if _wire_size(item) <= STATUS_FIELD_CAP else _cap_value(item, STATUS_FIELD_CAP)
    # Key names and JSON punctuation are paid for up front.
    budget = limit - _wire_size(out) - sum(len(str(k)) + 6 for k in other_keys)
    capped: Dict[str, Any] = {}
    remaining = len(other_keys)
    for key in sorted(other_keys, key=lambda k: _wire_size(value[k])):
        item = value[key]
        size = _wire_size(item)
        share = max(MIN_FIELD_SHARE, budget // max(1, remaining))
        if size <= share:
            capped[key] = item
            budget -= size
        else:
            capped[key] = _cap_value(item, share)
            budget -= _wire_size(capped[key])
        remaining -= 1
    for key in other_keys:
        out[key] = capped[key]
    return out


def cap_tool_output(value: Any) -> Any:
    """Bound a tool output for the wire. Small outputs pass through untouched.

    Long text keeps its head and tail around a ``[N chars cut]`` marker. In a
    mapping, ok / exit code / error fields come first and are never cut; the
    other fields share what is left.
    """
    if isinstance(value, str):
        return head_tail(value, TOOL_OUTPUT_POST_CAP)
    if _wire_size(value) <= TOOL_OUTPUT_POST_CAP:
        return value
    return _cap_value(value, TOOL_OUTPUT_POST_CAP)


def cap_tool_result(row: Mapping[str, Any]) -> Dict[str, Any]:
    item = dict(row)
    item["output"] = cap_tool_output(item.get("output"))
    return item


def _ask_kinds(ask: Dict[str, Any]) -> set[str]:
    return {str(item.get("kind") or "") for item in list(ask.get("asks") or [])}


def speech_to_user_this_turn(runtime: Mapping[str, Any] | None) -> str:
    """Join every node→U0 up after the last user letter, in order.

    View work lists each of those ups. Chat used to keep only public_text /
    last_public (newest up), so an earlier greeting in the same turn vanished.
    """
    data = runtime if isinstance(runtime, Mapping) else {}
    mail = [item for item in list(data.get("mail") or []) if isinstance(item, Mapping)]
    start = 0
    for index, item in enumerate(mail):
        if str(item.get("from") or "") == HARNESS_CODE:
            start = index + 1
    chunks: list[str] = []
    for item in mail[start:]:
        if str(item.get("to") or "") != HARNESS_CODE:
            continue
        body = str(item.get("text") or "").strip()
        if not body or body.lower() == "ok":
            continue
        chunks.append(body)
    return "\n\n".join(chunks)


def prefer_full_turn_speech(public: str, runtime: Mapping[str, Any] | None) -> str:
    """If public_text is only the last up, expand it to every up this turn."""
    spoken = speech_to_user_this_turn(runtime)
    token = str(public or "").strip()
    if not spoken:
        return token
    if not token or token.lower() == "ok" or token in spoken:
        return spoken
    if spoken in token:
        return token
    return token


# Who hears about the run_tool calls an exchange has not delivered yet. The
# run supervisor sets it for its worker thread and writes them to disk, so a
# restarted Fora can tell Forge those calls died (see run_supervisor).
# Called as listener(runtime_id, calls, letter_template); calls == [] when
# nothing is outstanding. Never raises into the exchange.
InflightListener = Callable[[str, List[Dict[str, Any]], Dict[str, Any]], None]
INFLIGHT_LISTENER: ContextVar[InflightListener | None] = ContextVar(
    "fora_inflight_listener", default=None
)


def letter_template(brief: Mapping[str, Any]) -> Dict[str, Any]:
    """What a later letter for this run needs from its brief (no audio)."""
    world = dict(brief.get("world") or {}) if isinstance(brief.get("world"), Mapping) else {}
    world.pop("audio_parts", None)
    return {
        "from": dict(brief.get("from") or {}),
        "to": dict(brief.get("to") or {}),
        "who": dict(brief.get("who") or {}),
        "underway": dict(brief.get("underway") or {}),
        "world": world,
    }


def exchange(
    *,
    agent_url: str,
    brief: Dict[str, Any],
    run_tool: Callable[[str, Dict[str, Any]], Any],
    post_fn: Callable[[str, Dict[str, Any]], Dict[str, Any]] | None = None,
    max_hops: int | None = None,
    on_tools: Callable[[list[Dict[str, Any]]], None] | None = None,
    on_letter: Callable[[Dict[str, Any]], None] | None = None,
    refresh_world: Callable[[Dict[str, Any]], Dict[str, Any]] | None = None,
    cancel_event: threading.Event | None = None,
) -> Dict[str, Any]:
    """POST brief; run each ask's tools; deliver one ``tool_finished`` per ask.

    The tools of one ask letter run in parallel and are delivered together
    once all of them are done (each is bounded by the per-tool timeout), so
    Forge pulses the waiting nodes once per ask, not once per tool.

    Every tool this exchange started is delivered, even after the agent
    answers ``more_world`` / ``blocked`` / ``ask_human``: a node stays
    ``waiting`` until its result lands. Only ``cancel_event`` (the human
    pressed Stop) or the hop ceiling ends the exchange with tools still
    running. On cancel the agent is told to abort and its settled tree is
    returned, so every model call that did happen is in the snapshot the
    harness saves (token usage).

    Letters are sent with ``post_letter`` (retries on connection errors and
    5xx). Don't Stop has no hard HTTP timeout (closing the socket aborts the
    tree in Forge) but a finite expiry with a health probe
    (``post_letter_patiently``).
    """
    world0 = brief.get("world") if isinstance(brief.get("world"), dict) else {}
    dont_stop = resolve_dont_stop(world0)
    if post_fn is not None:
        sender = post_fn
    elif dont_stop:
        expiry = float(resolve_complete_timeout_seconds(world0)) + DONT_STOP_EXPIRY_GRACE_SECONDS
        sender = lambda url, letter, _expiry=expiry: post_letter_patiently(  # noqa: E731
            url, letter, expiry=_expiry
        )
    else:
        wait = letter_wait_seconds(resolve_complete_timeout_seconds(world0))
        sender = lambda url, letter, _wait=wait: post_letter(url, letter, timeout=_wait)  # noqa: E731
    abort_sender = post_fn or (
        lambda url, letter: post_letter(url, letter, timeout=ABORT_POST_TIMEOUT_SECONDS)
    )
    listener = INFLIGHT_LISTENER.get()
    template = letter_template(brief) if listener is not None else {}
    current = parse_letter(brief)
    ask = parse_letter(sender(agent_url, current))
    if on_letter:
        on_letter(ask)

    def _settle_cancelled(last: Dict[str, Any]) -> Dict[str, Any]:
        runtime_id = str(last.get("runtime_id") or brief.get("runtime_id") or "").strip()
        if not runtime_id:
            return last
        try:
            reply = parse_letter(abort_sender(agent_url, abort_letter(brief, runtime_id)))
        except Exception:  # noqa: BLE001 — agent down: keep the last tree we saw
            return last
        if on_letter:
            try:
                on_letter(reply)
            except Exception:  # noqa: BLE001
                pass
        return reply
    hops = 0
    resolved_hops = resolve_max_tool_hops(brief.get("world")) if max_hops is None else max_hops
    limit: int | None
    if resolved_hops is None:
        limit = None
    else:
        limit = max(1, int(resolved_hops or MAX_HOPS))

    # fut -> (ask group, position in that ask, the run_tool item)
    inflight: Dict[Future, Tuple[int, int, Dict[str, Any]]] = {}
    # ask group -> its calls, the results so far and the futures still running
    groups: Dict[int, Dict[str, Any]] = {}
    group_ids = itertools.count(1)
    workers = 32 if dont_stop else 16
    tool_timeout = resolve_tool_timeout_seconds(world0)
    pool = ThreadPoolExecutor(max_workers=workers)

    def _report_inflight() -> None:
        if listener is None:
            return
        calls = [
            {
                "call_id": str(item.get("call_id") or item.get("name") or ""),
                "name": str(item.get("name") or ""),
                "group": gid,
            }
            for gid in sorted(groups)
            for item in groups[gid]["items"]
        ]
        try:
            listener(str(ask.get("runtime_id") or brief.get("runtime_id") or ""), calls, template)
        except Exception:  # noqa: BLE001 — bookkeeping must never stop a run
            logger.debug("inflight listener failed", exc_info=True)

    def _spawn(letter: Mapping[str, Any]) -> None:
        items = _run_tool_items(letter)
        if not items:
            return
        # One group per node per ask (call ids are tagged `n0.1::c3`): a node's
        # results go back together (one re-pulse, not one per tool), while a
        # fast node never waits on a sibling's slow build.
        by_node: Dict[str, list[Dict[str, Any]]] = {}
        for item in items:
            cid = str(item.get("call_id") or "")
            node = cid.split("::", 1)[0] if "::" in cid else ""
            by_node.setdefault(node, []).append(item)
        for node_items in by_node.values():
            gid = next(group_ids)
            entry: Dict[str, Any] = {"items": node_items, "results": {}, "pending": set()}
            for index, item in enumerate(node_items):
                fut = pool.submit(_run_tool_item, item, run_tool, tool_timeout)
                inflight[fut] = (gid, index, item)
                entry["pending"].add(fut)
            groups[gid] = entry
        _report_inflight()

    def _deliver(results: list[Dict[str, Any]]) -> Dict[str, Any]:
        nonlocal hops
        if on_tools:
            on_tools(results)
        world = dict(brief.get("world") or {})
        if callable(refresh_world):
            try:
                refreshed = refresh_world(world)
                if isinstance(refreshed, dict) and refreshed:
                    world = refreshed
            except Exception:
                pass
        payload = make_brief(
            harness_id=str((brief.get("from") or {}).get("id") or "fora"),
            agent_id=str((brief.get("to") or {}).get("id") or "forge"),
            runtime_id=ask["runtime_id"],
            who=dict(brief.get("who") or {}),
            underway=dict(brief.get("underway") or {}),
            world=world,
            latest={
                "kind": "tool_finished",
                "body": {
                    "results": [cap_tool_result(row) for row in results],
                    "output": cap_tool_output(results[-1]["output"]) if results else "",
                },
            },
        )
        hops += 1
        nxt = parse_letter(sender(agent_url, payload))
        if on_letter:
            on_letter(nxt)
        return nxt

    def _cancelled() -> bool:
        return bool(cancel_event is not None and cancel_event.is_set())

    def _harvest() -> list[Dict[str, Any]]:
        """Collect finished futures; return the results of every complete ask."""
        for fut in list(inflight):
            if not fut.done():
                continue
            gid, index, item = inflight.pop(fut)
            entry = groups.get(gid)
            try:
                row = fut.result()
            except Exception as exc:  # noqa: BLE001 — never strand a future
                row = {
                    "call_id": str(item.get("call_id") or item.get("name") or "tool"),
                    "name": str(item.get("name") or "tool"),
                    "ok": False,
                    "output": f"tool future failed: {exc}",
                }
            if entry is not None:
                entry["results"][index] = row
                entry["pending"].discard(fut)
        ready: list[Dict[str, Any]] = []
        for gid in sorted(groups):
            entry = groups[gid]
            if entry["pending"]:
                continue
            ready.extend(entry["results"][i] for i in sorted(entry["results"]))
            del groups[gid]
        return ready

    try:
        if _cancelled():
            return _settle_cancelled(ask)
        if _ask_kinds(ask) & STOP_KINDS:
            return ask
        _spawn(ask)
        if not groups:
            return ask
        while groups and (limit is None or hops < limit):
            if inflight:
                wait_futures(tuple(inflight), timeout=CANCEL_POLL_SECONDS, return_when=FIRST_COMPLETED)
            if _cancelled():
                return _settle_cancelled(ask)
            results = _harvest()
            if not results:
                continue
            ask = _deliver(results)
            _report_inflight()
            if _cancelled():
                return _settle_cancelled(ask)
            if _ask_kinds(ask) & STOP_KINDS:
                # The agent paused, but tools another ask started may still
                # be running here. Keep delivering them (their nodes sit in
                # `waiting` until they land); start nothing new from this ask.
                continue
            _spawn(ask)
        return ask
    finally:
        # Do not block shutdown on hung tools: cancel what is still running
        # instead of `shutdown(wait=True)`, which parked the WS task forever
        # when a tool hung (the stuck-`waiting` turn).
        for fut in list(inflight):
            if not fut.done():
                fut.cancel()
        pool.shutdown(wait=False, cancel_futures=True)
        # This exchange is over (done, stopped or failed): nothing of it is
        # in flight any more as far as a restarted Fora is concerned.
        groups.clear()
        _report_inflight()
