"""Decide from a host brief. Never executes Fora tools."""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List, Mapping

from agent.forge.contract.host_letter_v1 import mint_runtime_id, parse_letter
from agent.forge.engine_client import (
    DEFAULT_COMPLETE_TIMEOUT_SECONDS,
    clamp_complete_timeout,
    complete as engine_complete,
)
from agent.forge.runtime.activate import (
    is_question_text,
    run_activations,
    top_node_is_done,
    tree_work_this_turn,
    unfinished_worker_ids,
)
from agent.forge.runtime.models import parse_availability
from agent.forge.runtime.run_store import RunStore
from agent.forge.runtime.tree import HARNESS_CODE, seed_if_empty, top_code


def _last_ops_for(run: Mapping[str, Any] | None, actor_id: str) -> List[Dict[str, Any]]:
    ops: List[Dict[str, Any]] = []
    for item in reversed(list((run or {}).get("activations") or [])):
        if not isinstance(item, Mapping):
            continue
        if str(item.get("from") or "") != actor_id:
            if ops:
                break
            continue
        ops.append(dict(item))
    ops.reverse()
    return ops


def _top_is_asking_human(run: Mapping[str, Any] | None) -> bool:
    data = run if isinstance(run, Mapping) else {}
    if data.get("asking_human"):
        return True
    top = top_code(str(data.get("mode") or "child"))
    ops = _last_ops_for(data, top)
    if any(str(item.get("op") or "") == "ask" for item in ops):
        return True
    ups = [item for item in ops if str(item.get("op") or "") == "up"]
    if ups and is_question_text(str(ups[-1].get("text") or "")):
        return True
    return False


def _ask_human_payload(run: Mapping[str, Any] | None, text: str) -> Dict[str, Any]:
    data = run if isinstance(run, Mapping) else {}
    prompt = str(data.get("ask_prompt") or text or "").strip() or "Need a decision."
    item: Dict[str, Any] = {
        "kind": "ask_human",
        "title": "Question",
        "prompt": prompt,
    }
    options = data.get("ask_options")
    if isinstance(options, list) and options:
        item["options"] = options
    return item


def _speech_digest(run: Mapping[str, Any] | None, speech: str = "") -> str:
    """Short read-aloud version of the reply. Falls back to the run's last digest."""
    token = str(speech or "").strip()
    if token:
        return token
    data = run if isinstance(run, Mapping) else {}
    return str(data.get("last_speech") or "").strip()


def _user_facing_text(run: Mapping[str, Any] | None, text: str = "") -> str:
    """Never close a real tree with the bare fallback 'ok'."""
    token = str(text or "").strip()
    if token and token.lower() != "ok":
        return token
    data = run if isinstance(run, Mapping) else {}
    last = str(data.get("last_public") or "").strip()
    if last and last.lower() != "ok":
        return last
    for item in reversed(list(data.get("mail") or [])):
        if not isinstance(item, Mapping):
            continue
        if str(item.get("to") or "") != HARNESS_CODE:
            continue
        body = str(item.get("text") or "").strip()
        if body and body.lower() != "ok":
            return body
    if unfinished_worker_ids(data):
        return "Work is still running in the tree. Open view work — this is not done."
    if any(str(item.get("op") or "") in {"create", "letter"} for item in list(data.get("activations") or [])):
        return "The tree finished without a report. Open view work for what changed."
    return token or "ok"


_TOOL_CALLS_RE = re.compile(
    r"TOOL_CALLS\s*:?",
    re.IGNORECASE,
)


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


def parse_tool_calls(text: str) -> List[Dict[str, Any]]:
    blob = str(text or "")
    parsed: Any = None
    match = _TOOL_CALLS_RE.search(blob)
    if match:
        parsed = _extract_json_value(blob[match.end() :])
    if parsed is None:
        stripped = blob.strip()
        if stripped.startswith("[") or stripped.startswith("{"):
            parsed = _extract_json_value(stripped)
    if parsed is None:
        return []
    if isinstance(parsed, dict):
        if isinstance(parsed.get("tool_calls") or parsed.get("calls"), list):
            parsed = parsed.get("tool_calls") or parsed.get("calls")
        elif parsed.get("name") or parsed.get("tool"):
            parsed = [parsed]
        else:
            return []
    if not isinstance(parsed, list):
        return []
    calls: List[Dict[str, Any]] = []
    for index, item in enumerate(parsed):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("tool") or "").strip()
        if not name:
            continue
        args = item.get("arguments") or item.get("args") or {}
        if not isinstance(args, dict):
            args = {"value": args}
        calls.append(
            {
                "kind": "run_tool",
                "call_id": str(item.get("id") or item.get("call_id") or f"c{index + 1}"),
                "name": name,
                "args": args,
            }
        )
    return calls


def parse_native_tool_calls(result: Mapping[str, Any] | None) -> List[Dict[str, Any]]:
    """Read engine toolCalls / tool_calls into run_tool asks."""
    data = result if isinstance(result, Mapping) else {}
    raw = data.get("toolCalls")
    if raw is None:
        raw = data.get("tool_calls")
    if not isinstance(raw, list):
        return []
    calls: List[Dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("toolName") or item.get("tool") or "").strip()
        if not name:
            continue
        args = (
            item.get("arguments")
            if "arguments" in item
            else item.get("input")
            if "input" in item
            else item.get("args")
        )
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {"value": args}
        if not isinstance(args, dict):
            args = {} if args is None else {"value": args}
        calls.append(
            {
                "kind": "run_tool",
                "call_id": str(
                    item.get("id") or item.get("toolCallId") or item.get("call_id") or f"c{index + 1}"
                ),
                "name": name,
                "args": args,
            }
        )
    return calls


def decide_letter(
    payload: Dict[str, Any],
    *,
    store: RunStore,
    engine_url: str = "",
    complete_fn: Callable[..., Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    brief = parse_letter(payload)
    if brief["direction"] != "brief":
        raise ValueError("agent only accepts brief letters")

    latest = brief["latest"]
    runtime_id = brief.get("runtime_id")
    mode = str(brief.get("underway", {}).get("mode") or "child")

    if not runtime_id:
        if latest["kind"] != "user_said":
            return {
                "schema": "host_letter_v1",
                "direction": "ask",
                "from": {"kind": "agent", "id": "forge"},
                "to": {"kind": "harness", "id": brief["from"].get("id") or "fora"},
                "runtime_id": mint_runtime_id(),
                "runtime": {"status": "blocked", "mode": mode, "nodes": []},
                "asks": [
                    {
                        "kind": "blocked",
                        "reason": "follow-up requires a runtime_id from the first ask",
                    }
                ],
                "public_text": "",
                "error": "missing_runtime_id",
            }
        runtime_id = mint_runtime_id()
        store.create(runtime_id, mode=mode)
    else:
        existing = store.get(runtime_id)
        if existing is None:
            if latest["kind"] == "user_said":
                store.create(runtime_id, mode=mode)
            else:
                from agent.forge.contract.host_letter_v1 import make_ask

                return make_ask(
                    agent_id="forge",
                    harness_id=brief["from"].get("id") or "fora",
                    runtime_id=runtime_id,
                    asks=[
                        {
                            "kind": "blocked",
                            "reason": "unknown runtime_id",
                        }
                    ],
                    runtime={"status": "blocked", "mode": mode, "nodes": []},
                    error="unknown_runtime_id",
                )

    store.append_event(runtime_id, latest)
    run = store.live(runtime_id)
    if run is not None:
        seed_if_empty(run)
        if latest["kind"] in {"user_said", "human_answered"}:
            # Fresh human input resolves any open question. asking_human is
            # otherwise sticky forever, so every later turn would re-serve the
            # stale ask_prompt instead of this turn's answer.
            run["asking_human"] = False
            run["ask_prompt"] = ""
            run["ask_options"] = []
            run["last_speech"] = ""
    harness_id = brief["from"].get("id") or "fora"
    from agent.forge.contract.host_letter_v1 import make_ask

    if latest["kind"] == "tool_finished":
        body = latest.get("body") or {}
        results = []
        output = ""
        if isinstance(body, dict):
            raw_results = body.get("results")
            if isinstance(raw_results, list):
                results = [row for row in raw_results if isinstance(row, dict)]
            else:
                results = [
                    {
                        "output": str(body.get("output") or ""),
                        "ok": True,
                        "name": str(body.get("name") or ""),
                        "call_id": str(body.get("call_id") or ""),
                    }
                ]
            if results:
                output = str(results[-1].get("output") or body.get("output") or "")
            else:
                output = str(body.get("output") or "")
        if run is not None:
            run["last_tools"] = results
        if not (engine_url and run is not None):
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[{"kind": "public_text", "text": output or "ok"}, {"kind": "done"}],
                runtime=store.snapshot(runtime_id),
                public_text=output or "ok",
            )

    if latest["kind"] == "human_answered":
        body = latest.get("body") or {}
        text = str(body.get("text") or "") if isinstance(body, dict) else ""
        if run is not None:
            from agent.forge.runtime.activate import _append_mail, _append_user_turn

            _append_mail(run, src="U0", dst=top_code(mode), text=text or "(answered)")
            _append_user_turn(run, top_code(mode), text or "(answered)")
            run["last_human"] = body if isinstance(body, dict) else {"text": text}
        if not (engine_url and run is not None):
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[{"kind": "done"}],
                runtime=store.snapshot(runtime_id),
            )

    user_text = str((brief.get("world") or {}).get("user_text") or "")
    if latest["kind"] == "user_said":
        body = latest.get("body") or {}
        if isinstance(body, dict) and body.get("text"):
            user_text = str(body.get("text"))
        elif latest.get("text"):
            user_text = str(latest.get("text"))
    elif latest["kind"] == "human_answered":
        body = latest.get("body") or {}
        if isinstance(body, dict) and body.get("text"):
            user_text = str(body.get("text"))
        elif latest.get("text"):
            user_text = str(latest.get("text"))

    world = brief.get("world") or {}
    model_token = str(world.get("model_token") or "").strip()
    if run is not None:
        from agent.forge.runtime.compact import (
            clamp_auto_compact_percent,
            compact_run,
            context_window_for_token,
            format_compact_report,
        )

        if model_token:
            run["model_token"] = model_token
        if world.get("project_title"):
            run["project_title"] = str(world.get("project_title"))
        if world.get("workspace_path"):
            run["workspace_path"] = str(world.get("workspace_path"))
        if world.get("project_instructions"):
            run["project_instructions"] = str(world.get("project_instructions"))
        if world.get("project_goals"):
            run["project_goals"] = str(world.get("project_goals"))
        if world.get("work_state"):
            run["work_state"] = str(world.get("work_state"))
        if world.get("abilities_note"):
            run["abilities_note"] = str(world.get("abilities_note"))
        if world.get("creator_name"):
            run["creator_name"] = str(world.get("creator_name"))
        if world.get("creator_note"):
            run["creator_note"] = str(world.get("creator_note"))
        if world.get("creator_block"):
            run["creator_block"] = str(world.get("creator_block"))
        if "is_creator_home" in world:
            run["is_creator_home"] = bool(world.get("is_creator_home"))
        if "audio_parts" in world:
            run["audio_parts"] = list(world.get("audio_parts") or [])
        if "has_audio" in world:
            run["has_audio"] = bool(world.get("has_audio"))
        run["auto_compact_percent"] = clamp_auto_compact_percent(
            world.get("auto_compact_percent")
        )
        run["context_window"] = context_window_for_token(
            model_token or str(run.get("model_token") or ""),
            world.get("context_window"),
        )
        force_compact = bool(world.get("force_compact")) or (
            latest["kind"] == "you_may_continue"
            and str((latest.get("body") or {}).get("op") or "").strip().lower()
            == "compact"
        )
        if force_compact:
            report = compact_run(run, force=True)
            text = format_compact_report(report)
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[{"kind": "public_text", "text": text}, {"kind": "done"}],
                runtime=store.snapshot(runtime_id),
                public_text=text,
            )

    if engine_url and run is not None:
        completer = complete_fn or engine_complete
        if model_token:
            run["model_token"] = model_token
        run["model_availability"] = parse_availability(world.get("model_availability"))
        thinking = str(world.get("thinking") or world.get("variant") or "").strip()
        if thinking:
            run["thinking"] = thinking
        run["dont_stop"] = bool(world.get("dont_stop") or world.get("no_caps"))
        if world.get("max_pulses"):
            try:
                run["max_pulses"] = int(world.get("max_pulses"))
            except (TypeError, ValueError):
                pass
        if world.get("max_nodes"):
            try:
                run["max_nodes"] = int(world.get("max_nodes"))
            except (TypeError, ValueError):
                pass
        run["complete_timeout_seconds"] = clamp_complete_timeout(
            world.get("complete_timeout_seconds")
            if world.get("complete_timeout_seconds") not in (None, "")
            else world.get("timeout_seconds"),
            default=DEFAULT_COMPLETE_TIMEOUT_SECONDS,
        )
        surface = str(world.get("response_surface_mode") or "").strip().lower()
        if surface:
            run["response_surface_mode"] = "irb" if surface in {"irb", "full", "advanced"} else "simple"
        schemas = world.get("tool_schemas")
        if isinstance(schemas, list) and schemas:
            run["tool_schemas"] = [row for row in schemas if isinstance(row, dict)]
        resume = latest["kind"] in {"tool_finished", "human_answered"}
        start_id = top_code(mode)
        if latest["kind"] == "tool_finished":
            start_id = str(run.get("waiting_id") or start_id)
        try:
            result = run_activations(
                run,
                engine_url=engine_url,
                complete_fn=completer,
                start_id=start_id,
                user_text=user_text,
                model_token=model_token,
                resume=resume,
            )
        except RuntimeError as exc:
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[{"kind": "blocked", "reason": str(exc)}],
                runtime=store.snapshot(runtime_id),
                public_text=str(exc),
                error=str(exc),
            )
        calls = list(result.get("tool_calls") or [])
        spoken = str(result.get("public_text") or "").strip()
        speech = str(result.get("speech_text") or "").strip()
        if not calls and not result.get("error"):
            leftover = unfinished_worker_ids(run)
            kicks = 0
            while leftover and kicks < 8:
                run["queue"] = leftover[1:]
                result = run_activations(
                    run,
                    engine_url=engine_url,
                    complete_fn=completer,
                    start_id=leftover[0],
                    user_text=user_text,
                    model_token=model_token,
                    resume=True,
                )
                extra = str(result.get("public_text") or "").strip()
                if extra:
                    spoken = f"{spoken}\n\n{extra}".strip() if spoken else extra
                extra_speech = str(result.get("speech_text") or "").strip()
                if extra_speech:
                    speech = f"{speech}\n\n{extra_speech}".strip() if speech else extra_speech
                calls = list(result.get("tool_calls") or [])
                if calls or result.get("error"):
                    break
                nxt = unfinished_worker_ids(run)
                if nxt == leftover:
                    break
                leftover = nxt
                kicks += 1
            if (
                not calls
                and not result.get("error")
                and not unfinished_worker_ids(run)
                and not top_node_is_done(run)
                and not _top_is_asking_human(run)
                # Already spoke to the user and there is no tree to continue.
                # Do not poke the top node for a second user letter.
                and (not spoken or tree_work_this_turn(run))
            ):
                result = run_activations(
                    run,
                    engine_url=engine_url,
                    complete_fn=completer,
                    start_id=top_code(mode),
                    user_text=user_text,
                    model_token=model_token,
                    resume=True,
                )
                extra = str(result.get("public_text") or "").strip()
                if extra:
                    spoken = f"{spoken}\n\n{extra}".strip() if spoken else extra
                extra_speech = str(result.get("speech_text") or "").strip()
                if extra_speech:
                    speech = f"{speech}\n\n{extra_speech}".strip() if speech else extra_speech
                calls = list(result.get("tool_calls") or [])
        if calls:
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=calls,
                runtime=store.snapshot(runtime_id),
                public_text=_user_facing_text(run, spoken),
                speech_text=_speech_digest(run, speech),
            )
        text = spoken or str(result.get("public_text") or "").strip()
        err = str(result.get("error") or "").strip()
        if err:
            # Honest failure. Close with what was genuinely said during this
            # exchange (activate signals "nothing real" by falling back to the
            # error text itself); never let a leftover last_public from an
            # earlier turn pose as this message's answer.
            fresh = text.strip()
            if fresh and fresh != err:
                return make_ask(
                    agent_id="forge",
                    harness_id=harness_id,
                    runtime_id=runtime_id,
                    asks=[{"kind": "public_text", "text": fresh}, {"kind": "done"}],
                    runtime=store.snapshot(runtime_id),
                    public_text=fresh,
                    speech_text=_speech_digest(run, speech),
                    error=err,
                )
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[{"kind": "blocked", "reason": err}],
                runtime=store.snapshot(runtime_id),
                public_text=err,
                error=err,
            )

        def _is_engine_failure(token: str) -> bool:
            return "engine complete failed" in token.lower()

        # Prefer everything spoken to the harness this exchange (all top-node
        # ups, joined in order). last_public only holds the newest up, so
        # leading with it dropped every earlier speech from the chat surface.
        fresh = str(text or "").strip()
        if fresh and fresh.lower() != "ok" and not _is_engine_failure(fresh):
            work_text = fresh
        else:
            work_text = str((run or {}).get("last_public") or "").strip()
            if not work_text or _is_engine_failure(work_text):
                work_text = _user_facing_text(run, text)
            if work_text.lower() == "ok" or _is_engine_failure(work_text):
                work_text = text
        if _top_is_asking_human(run):
            human = _ask_human_payload(run, work_text or text)
            # ask_prompt is the newest question. Chat still needs every up
            # from this exchange, not last-question-wins.
            public = work_text or str(human.get("prompt") or text)
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[human],
                runtime=store.snapshot(runtime_id),
                public_text=public,
                speech_text=_speech_digest(run, speech),
            )
        if unfinished_worker_ids(run):
            closing = work_text or "Work is still running in the tree. Open view work."
            if closing.lower() == "ok":
                closing = "Work is still running in the tree. Open view work."
            return make_ask(
                agent_id="forge",
                harness_id=harness_id,
                runtime_id=runtime_id,
                asks=[{"kind": "more_world", "text": closing}],
                runtime=store.snapshot(runtime_id),
                public_text=closing,
                speech_text=_speech_digest(run, speech),
            )
        closing = work_text
        asks = [{"kind": "public_text", "text": closing}, {"kind": "done"}]
        return make_ask(
            agent_id="forge",
            harness_id=harness_id,
            runtime_id=runtime_id,
            asks=asks,
            runtime=store.snapshot(runtime_id),
            public_text=closing,
            speech_text=_speech_digest(run, speech),
            error=err or None,
        )

    # No engine: still a valid agent turn (Task 2 stub / offline).
    return make_ask(
        agent_id="forge",
        harness_id=harness_id,
        runtime_id=runtime_id,
        asks=[{"kind": "public_text", "text": "pong"}, {"kind": "done"}],
        runtime=store.snapshot(runtime_id),
        public_text="pong",
    )
