"""Fora host adapter: send briefs to an agent and fulfill asks."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor
from concurrent.futures import wait as wait_futures
from http.client import HTTPException
import json
import logging
import threading
from typing import Any, Callable, Dict, List, Mapping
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


def post_letter(agent_url: str, letter: Dict[str, Any], *, timeout: float | None = 600.0) -> Dict[str, Any]:
    raw = json.dumps(letter).encode("utf-8")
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
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        # Technical detail stays in the log; the chat gets a plain sentence.
        logger.warning("agent letter failed HTTP %s at %s: %s", exc.code, agent_url, detail)
        raise RuntimeError(AGENT_ERROR_MESSAGE) from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        logger.warning("agent letter failed at %s: %s", agent_url, exc)
        timed_out = isinstance(exc, TimeoutError) or isinstance(
            getattr(exc, "reason", None), TimeoutError
        )
        if isinstance(exc, json.JSONDecodeError):
            raise RuntimeError(AGENT_ERROR_MESSAGE) from exc
        raise RuntimeError(AGENT_TIMEOUT_MESSAGE if timed_out else AGENT_UNREACHABLE_MESSAGE) from exc
    return parse_letter(payload)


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


def _tool_owner(call_id: str) -> str:
    """One owner per call so a fast tool is delivered without waiting on a slower one."""
    token = str(call_id or "").strip()
    return token or "_"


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


def cap_tool_output(value: Any) -> Any:
    """Bound a tool output for the wire. Small outputs pass through untouched."""
    if isinstance(value, str):
        if len(value) <= TOOL_OUTPUT_POST_CAP:
            return value
        return value[:TOOL_OUTPUT_POST_CAP] + f"\n… [{len(value) - TOOL_OUTPUT_POST_CAP} chars truncated by Fora]"
    try:
        blob = json.dumps(value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        blob = str(value)
    if len(blob) <= TOOL_OUTPUT_POST_CAP:
        return value
    if isinstance(value, Mapping):
        each = max(1_000, TOOL_OUTPUT_POST_CAP // max(1, len(value)))
        return {
            key: (
                item[:each] + f"\n… [{len(item) - each} chars truncated by Fora]"
                if isinstance(item, str) and len(item) > each
                else item
            )
            for key, item in value.items()
        }
    return blob[:TOOL_OUTPUT_POST_CAP] + f"\n… [{len(blob) - TOOL_OUTPUT_POST_CAP} chars truncated by Fora]"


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
    """POST brief; run tools independently per node; deliver each node's results without holding siblings.

    Every tool this exchange started is delivered, even after the agent
    answers ``more_world`` / ``blocked`` / ``ask_human`` — a sibling node
    stays ``waiting`` until its result lands. Only ``cancel_event`` (the
    human pressed stop or the client went away) or the hop ceiling ends the
    exchange with tools still running. On cancel the agent is told to abort
    and its settled tree is returned, so every model call that did happen is
    in the snapshot the harness saves (token usage).
    """
    world0 = brief.get("world") if isinstance(brief.get("world"), dict) else {}
    wait: float | None
    if resolve_dont_stop(world0):
        wait = None
    else:
        wait = letter_wait_seconds(resolve_complete_timeout_seconds(world0))
    sender = post_fn or (lambda url, letter, _wait=wait: post_letter(url, letter, timeout=_wait))
    abort_sender = post_fn or (
        lambda url, letter: post_letter(url, letter, timeout=ABORT_POST_TIMEOUT_SECONDS)
    )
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

    inflight: Dict[Future, str] = {}
    workers = 32 if resolve_dont_stop(world0) else 16
    tool_timeout = resolve_tool_timeout_seconds(world0)
    pool = ThreadPoolExecutor(max_workers=workers)

    def _spawn(letter: Mapping[str, Any]) -> None:
        for item in _run_tool_items(letter):
            owner = _tool_owner(str(item.get("call_id") or item.get("name") or ""))
            fut = pool.submit(_run_tool_item, item, run_tool, tool_timeout)
            inflight[fut] = owner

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

    try:
        if _cancelled():
            return _settle_cancelled(ask)
        if _ask_kinds(ask) & STOP_KINDS:
            return ask
        _spawn(ask)
        if not inflight:
            return ask
        while inflight and (limit is None or hops < limit):
            wait_futures(tuple(inflight), timeout=CANCEL_POLL_SECONDS, return_when=FIRST_COMPLETED)
            if _cancelled():
                return _settle_cancelled(ask)
            results: List[Dict[str, Any]] = []
            for fut in list(inflight):
                if not fut.done():
                    continue
                owner = inflight.pop(fut)
                try:
                    results.append(fut.result())
                except Exception as exc:  # noqa: BLE001 — never strand a future
                    results.append({
                        "call_id": owner or "tool",
                        "name": "tool",
                        "ok": False,
                        "output": f"tool future failed: {exc}",
                    })
            if not results:
                continue
            ask = _deliver(results)
            if _cancelled():
                return _settle_cancelled(ask)
            if _ask_kinds(ask) & STOP_KINDS:
                # The agent paused, but tools other nodes asked for are still
                # running here. Keep delivering them (their nodes sit in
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
