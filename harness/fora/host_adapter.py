"""Fora host adapter: send briefs to an agent and fulfill asks."""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from harness.fora.host_context import (
    letter_wait_seconds,
    resolve_complete_timeout_seconds,
    resolve_dont_stop,
    resolve_max_tool_hops,
)
from harness.fora.host_letter import make_brief, parse_letter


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
        raise RuntimeError(f"agent letter failed HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"agent letter failed: {exc}") from exc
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
    try:
        with urlopen(agent_url.rstrip("/") + "/v1/models", timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8") or "{}")
    except (URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return as_provider_directory({"models": [], "error": "agent_unavailable", "source": "agent"})
    if not isinstance(data, dict):
        return as_provider_directory({"models": [], "error": "bad_agent_payload", "source": "agent"})
    data.setdefault("source", "agent")
    return as_provider_directory(data)


def fulfill_run_tools(
    ask: Dict[str, Any],
    *,
    run_tool: Callable[[str, Dict[str, Any]], Any],
) -> list[Dict[str, Any]]:
    """Execute run_tool asks. Returns tool_finished bodies. Does not call the engine."""
    results: list[Dict[str, Any]] = []
    for item in list(ask.get("asks") or []):
        if str(item.get("kind") or "") != "run_tool":
            continue
        name = str(item.get("name") or "")
        args = dict(item.get("args") or {})
        call_id = str(item.get("call_id") or name)
        try:
            output = run_tool(name, args)
            ok = True
        except Exception as exc:  # noqa: BLE001 — host must report tool failure
            output = str(exc)
            ok = False
        results.append(
            {
                "call_id": call_id,
                "name": name,
                "ok": ok,
                "output": output,
            }
        )
    return results


MAX_HOPS = 24
STOP_KINDS = {"ask_human", "blocked", "more_world"}
HARNESS_CODE = "U0"


def _ask_kinds(ask: Dict[str, Any]) -> set[str]:
    return {str(item.get("kind") or "") for item in list(ask.get("asks") or [])}


def speech_to_user_this_turn(runtime: Mapping[str, Any] | None) -> str:
    """Join every G0→U0 up after the last user letter, in order.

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
) -> Dict[str, Any]:
    """POST brief; fulfill every run_tool hop until done, ask_human, or blocked."""
    world0 = brief.get("world") if isinstance(brief.get("world"), dict) else {}
    wait: float | None
    if resolve_dont_stop(world0):
        wait = None
    else:
        wait = letter_wait_seconds(resolve_complete_timeout_seconds(world0))
    sender = post_fn or (lambda url, letter, _wait=wait: post_letter(url, letter, timeout=_wait))
    current = parse_letter(brief)
    ask = parse_letter(sender(agent_url, current))
    if on_letter:
        on_letter(ask)
    hops = 0
    resolved_hops = resolve_max_tool_hops(brief.get("world")) if max_hops is None else max_hops
    limit: int | None
    if resolved_hops is None:
        limit = None
    else:
        limit = max(1, int(resolved_hops or MAX_HOPS))
    while limit is None or hops < limit:
        kinds = _ask_kinds(ask)
        if kinds & STOP_KINDS:
            return ask
        results = fulfill_run_tools(ask, run_tool=run_tool)
        if not results:
            return ask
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
        current = make_brief(
            harness_id=str((brief.get("from") or {}).get("id") or "fora"),
            agent_id=str((brief.get("to") or {}).get("id") or "forge"),
            runtime_id=ask["runtime_id"],
            who=dict(brief.get("who") or {}),
            underway=dict(brief.get("underway") or {}),
            world=world,
            latest={
                "kind": "tool_finished",
                "body": {
                    "results": results,
                    "output": results[-1]["output"] if results else "",
                },
            },
        )
        ask = parse_letter(sender(agent_url, current))
        if on_letter:
            on_letter(ask)
        hops += 1
    return ask
