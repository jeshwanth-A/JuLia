"""Decide from a host brief. Never executes Fora tools."""

from __future__ import annotations

from contextlib import contextmanager
import json
import re
import threading
from typing import Any, Callable, Dict, Iterator, List, Mapping

from agent.forge.contract.host_letter_v1 import mint_runtime_id, parse_letter
from agent.forge.engine_client import (
    DEFAULT_COMPLETE_TIMEOUT_SECONDS,
    clamp_complete_timeout,
    complete as engine_complete,
)
from agent.forge.runtime.activate import (
    is_question_text,
    reset_turn_budgets,
    run_activations,
    said_to_human_this_turn,
    top_node_is_done,
    tree_work_this_turn,
    unfinished_worker_ids,
    worker_reports_this_turn,
)
from agent.forge.runtime.models import parse_availability
from agent.forge.runtime.run_store import RunStore
from agent.forge.runtime.tree import HARNESS_CODE, ROOT_CODE, normalize_mode, seed_if_empty, top_code


ABORT_DRAIN_SECONDS = 5.0
STOPPED_TEXT = "Stopped."

# Runs with a pulse in flight in *this* process. Persisted node status alone
# cannot say whether a think is live: a Forge restart leaves `activating` on
# disk forever, and a parked letter must never start a second think beside a
# live one on another HTTP thread.
_LIVE_COND = threading.Condition()
_LIVE_RUNS: Dict[str, int] = {}


@contextmanager
def _live_run(runtime_id: str) -> Iterator[None]:
    key = str(runtime_id or "")
    with _LIVE_COND:
        _LIVE_RUNS[key] = _LIVE_RUNS.get(key, 0) + 1
    try:
        yield
    finally:
        with _LIVE_COND:
            left = _LIVE_RUNS.get(key, 1) - 1
            if left > 0:
                _LIVE_RUNS[key] = left
            else:
                _LIVE_RUNS.pop(key, None)
            _LIVE_COND.notify_all()


def run_is_live(runtime_id: str) -> bool:
    with _LIVE_COND:
        return _LIVE_RUNS.get(str(runtime_id or ""), 0) > 0


def _wait_until_quiet(runtime_id: str, timeout: float) -> bool:
    key = str(runtime_id or "")
    with _LIVE_COND:
        return _LIVE_COND.wait_for(lambda: _LIVE_RUNS.get(key, 0) == 0, timeout=timeout)


def _control_letter(
    run: Dict[str, Any],
    latest: Mapping[str, Any],
    *,
    store: RunStore,
    runtime_id: str,
    harness_id: str,
    engine_url: str,
) -> Dict[str, Any] | None:
    """Stop / park / late-after-stop letters. None means a normal turn."""
    from agent.forge.contract.host_letter_v1 import make_ask
    from agent.forge.runtime.activate import (
        _append_mail as _append_mail_fn,
        heal_interrupted_thinks,
        settle_aborted,
    )

    kind = str(latest.get("kind") or "")
    body = latest.get("body") if isinstance(latest.get("body"), Mapping) else {}
    op = str(body.get("op") or "").strip().lower()

    def _reply(asks: List[Dict[str, Any]], text: str) -> Dict[str, Any]:
        return make_ask(
            agent_id="forge",
            harness_id=harness_id,
            runtime_id=runtime_id,
            asks=asks,
            runtime=store.snapshot(runtime_id),
            public_text=text,
        )

    if kind == "you_may_continue" and op == "abort":
        # The live pulse (if any) sees the flag within a poll and settles the
        # tree itself; otherwise settle now.
        run["abort_requested"] = True
        if not run_is_live(runtime_id):
            settle_aborted(run)
        return _reply([{"kind": "done"}], STOPPED_TEXT)

    if kind == "tool_finished" and run.get("abort_requested"):
        # Results from an exchange the human already stopped. Do not wake
        # the tree for them.
        if not run_is_live(runtime_id):
            settle_aborted(run)
        return _reply([{"kind": "blocked", "reason": "stopped by user"}], STOPPED_TEXT)

    if kind != "user_said" or not engine_url:
        return None

    if run.get("abort_requested"):
        # The human pressed stop and is now sending something new (Redo
        # sends cancel + the same question back-to-back). Never park it on
        # the tree that was just stopped — nobody would pulse it. Let the old
        # pulse notice the stop, make sure the tree is settled (the stop may
        # have landed after the live pulse's last check), then run fresh.
        if run_is_live(runtime_id):
            _wait_until_quiet(runtime_id, ABORT_DRAIN_SECONDS)
        if not run_is_live(runtime_id):
            settle_aborted(run)
            run["abort_requested"] = False
            heal_interrupted_thinks(run)
            return None

    text = str(body.get("text") or latest.get("text") or "").strip()
    if bool(body.get("park")) or run_is_live(runtime_id):
        # The harness still has an exchange open (or a pulse is live here):
        # ride n0's train. The live exchange drains it on n0's next pulse.
        _append_mail_fn(run, src=HARNESS_CODE, dst=ROOT_CODE, text=text or "(queued)")
        closing = "Queued behind the current think."
        return _reply([{"kind": "more_world", "text": closing}], closing)

    # Nothing is live for this run: any `activating` status is a dead think.
    heal_interrupted_thinks(run)
    return None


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
    top = top_code(str(data.get("mode") or "single"))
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
    """Never close a real tree with the bare fallback 'ok'.

    Falls back only to what was said to the human *this turn*: an answer
    from an earlier turn must never pose as this one's.
    """
    token = str(text or "").strip()
    if token and token.lower() != "ok":
        return token
    data = run if isinstance(run, Mapping) else {}
    said = [item for item in said_to_human_this_turn(data) if not _is_engine_failure(item)]
    if said:
        return said[-1]
    if unfinished_worker_ids(data):
        return "Work is still running in the tree. Open view work — this is not done."
    if any(str(item.get("op") or "") in {"create", "letter"} for item in list(data.get("activations") or [])):
        return "The tree finished without a report. Open view work for what changed."
    return token or "ok"


def _is_engine_failure(token: str) -> bool:
    return "engine complete failed" in str(token or "").lower()


def _no_reply_text(run: Mapping[str, Any] | None) -> str:
    """Honest closing when the top node ended the turn without a word to U0."""
    data = run if isinstance(run, Mapping) else {}
    from agent.forge.runtime.tree import max_nodes_for

    lines: List[str] = ["The agent finished this turn without a reply to you."]
    limits = data.get("turn_limits") if isinstance(data.get("turn_limits"), dict) else {}
    for key, entry in limits.items():
        count = int((entry or {}).get("count") or 0) if isinstance(entry, Mapping) else int(entry or 0)
        detail = str((entry or {}).get("detail") or key) if isinstance(entry, Mapping) else str(key)
        if key.startswith("node limit"):
            lines.append(
                f"- It hit the node limit (max_nodes={max_nodes_for(data)}), so {count} planned "
                "node(s) were never created."
            )
        elif key.startswith("pulse limit"):
            lines.append(f"- It hit the {detail}, so work stopped before it was done.")
        else:
            lines.append(f"- It hit a limit: {detail}.")
    reports = worker_reports_this_turn(data)
    if reports:
        lines.append("Reports that came back:")
        lines.extend(f"- {item}" for item in reports[-12:])
    lines.append("Open view work for details, or ask again.")
    return "\n".join(lines)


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
    should_stop: Callable[[], bool] | None = None,
) -> Dict[str, Any]:
    """Answer one harness brief.

    ``should_stop`` reports that the harness side of this exchange is gone
    (its HTTP request closed); the run then stops like a Stop instead of
    calling the model for nobody.
    """
    brief = parse_letter(payload)
    if brief["direction"] != "brief":
        raise ValueError("agent only accepts brief letters")

    latest = brief["latest"]
    runtime_id = brief.get("runtime_id")
    mode = normalize_mode(str(brief.get("underway", {}).get("mode") or "single"))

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
    harness_id = brief["from"].get("id") or "fora"
    from agent.forge.contract.host_letter_v1 import make_ask

    if run is not None:
        seed_if_empty(run)
        # Control letters (stop / park / late results after a stop) must not
        # touch turn state: a live pulse on another thread still owns it.
        control = _control_letter(
            run,
            latest,
            store=store,
            runtime_id=runtime_id,
            harness_id=harness_id,
            engine_url=engine_url,
        )
        if control is not None:
            return control
        run["latest_kind"] = str(latest.get("kind") or "")
        if latest["kind"] in {"user_said", "human_answered"}:
            # Fresh human input resolves any open question. asking_human is
            # otherwise sticky forever, so every later turn would re-serve the
            # stale ask_prompt instead of this turn's answer.
            run["asking_human"] = False
            run["ask_prompt"] = ""
            run["ask_options"] = []
            run["last_speech"] = ""
            run["abort_requested"] = False
            run.pop("abort_reason", None)
            # Retry / refusal budgets are per human turn, not per harness hop.
            reset_turn_budgets(run)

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
            from agent.forge.runtime.activate import (
                _append_mail as _append_mail_fn,
                _append_user_turn as _append_user_turn_fn,
            )

            _append_mail_fn(run, src="U0", dst=top_code(mode), text=text or "(answered)")
            _append_user_turn_fn(run, top_code(mode), text or "(answered)")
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
        with _live_run(runtime_id):
            return _decide_with_engine(
                run,
                brief=brief,
                latest=latest,
                store=store,
                runtime_id=runtime_id,
                harness_id=harness_id,
                engine_url=engine_url,
                complete_fn=complete_fn,
                user_text=user_text,
                model_token=model_token,
                mode=mode,
                should_stop=should_stop,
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


def _decide_with_engine(
    run: Dict[str, Any],
    *,
    brief: Mapping[str, Any],
    latest: Mapping[str, Any],
    store: RunStore,
    runtime_id: str,
    harness_id: str,
    engine_url: str,
    complete_fn: Callable[..., Dict[str, Any]] | None,
    user_text: str,
    model_token: str,
    mode: str,
    should_stop: Callable[[], bool] | None = None,
) -> Dict[str, Any]:
    """One exchange with the engine. Caller holds this run's live mark."""
    from agent.forge.contract.host_letter_v1 import make_ask

    world = brief.get("world") or {}
    from agent.forge.runtime.activate import (
        _append_mail as _append_mail_fn,
        _append_user_turn as _append_user_turn_fn,
        node_is_busy as _node_is_busy_fn,
    )

    completer = complete_fn or engine_complete

    def _stopped(partial: Mapping[str, Any]) -> Dict[str, Any]:
        said = str(partial.get("public_text") or "").strip()
        text = f"{said}\n\n{STOPPED_TEXT}".strip() if said else STOPPED_TEXT
        return make_ask(
            agent_id="forge",
            harness_id=harness_id,
            runtime_id=runtime_id,
            asks=[{"kind": "public_text", "text": text}, {"kind": "done"}],
            runtime=store.snapshot(runtime_id),
            public_text=text,
        )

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
    start_id = ROOT_CODE
    if latest["kind"] == "tool_finished":
        waiting_ids = [str(item) for item in list(run.get("waiting_ids") or []) if str(item)]
        start_id = waiting_ids[0] if waiting_ids else str(run.get("waiting_id") or start_id)
    elif latest["kind"] == "user_said" and _node_is_busy_fn(run, ROOT_CODE):
        # Fresh user turn while the top node is stuck `waiting` on tools
        # whose harness turn is dead (backend restart / hung exchange):
        # resume the run so orphaned inflight rows fail loudly and the
        # train (parked follow-ups, child reports) drains, instead of
        # parking yet another letter behind a think that will never end.
        _append_mail_fn(run, src=HARNESS_CODE, dst=ROOT_CODE, text=user_text or "(nudge)")
        _append_user_turn_fn(run, ROOT_CODE, user_text or "(nudge)")
        resume = True
    def _pulse(start: str, resumed: bool) -> Dict[str, Any]:
        """One pass of the pulse loop. Any failure comes back as an honest error.

        Only RuntimeError used to be caught; anything else escaped, the
        handler thread died and the harness saw a dropped connection.
        """
        try:
            return run_activations(
                run,
                engine_url=engine_url,
                complete_fn=completer,
                start_id=start,
                user_text=user_text,
                model_token=model_token,
                resume=resumed,
                should_stop=should_stop,
            )
        except Exception as exc:  # noqa: BLE001
            msg = str(exc) if isinstance(exc, RuntimeError) and str(exc) else (
                f"Forge failed while running the tree: {exc.__class__.__name__}: {exc}"
            )
            return {"public_text": "", "speech_text": "", "tool_calls": [], "error": msg, "error_public": msg}

    result = _pulse(start_id, resume)
    if result.get("aborted"):
        return _stopped(result)
    calls = list(result.get("tool_calls") or [])
    spoken = str(result.get("public_text") or "").strip()
    speech = str(result.get("speech_text") or "").strip()
    if not calls and not result.get("error"):
        leftover = unfinished_worker_ids(run)
        kicks = 0
        while leftover and kicks < 8:
            run["queue"] = leftover[1:]
            result = _pulse(leftover[0], True)
            if result.get("aborted"):
                return _stopped(result)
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
            result = _pulse(top_code(mode), True)
            if result.get("aborted"):
                return _stopped(result)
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
        failure_text = str(result.get("error_public") or err).strip()
        if fresh and fresh not in {err, failure_text}:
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
            asks=[{"kind": "blocked", "reason": failure_text}],
            runtime=store.snapshot(runtime_id),
            public_text=failure_text,
            error=err,
        )

    # Prefer everything spoken to the harness this exchange (all top-node
    # ups, joined in order). Failing that, the newest thing said to the human
    # *this turn* — never a previous turn's answer, never a worker's report
    # to its boss (that used to end a node-capped run as the "reply").
    fresh = str(text or "").strip()
    if fresh and fresh.lower() != "ok" and not _is_engine_failure(fresh):
        work_text = fresh
    else:
        said = [item for item in said_to_human_this_turn(run) if not _is_engine_failure(item)]
        work_text = said[-1] if said else ""
    if run is not None and run.get("asking_human"):
        # The top used the `ask` op: hand the harness an ask_human (its IRB,
        # or plain text on a simple surface) and wait for human_answered.
        # A question written as a plain `up` stays a letter and the turn ends.
        human = _ask_human_payload(run, work_text)
        return make_ask(
            agent_id="forge",
            harness_id=harness_id,
            runtime_id=runtime_id,
            asks=[human],
            runtime=store.snapshot(runtime_id),
            public_text=work_text or str(human.get("prompt") or ""),
            speech_text=_speech_digest(run, speech),
        )
    if unfinished_worker_ids(run):
        closing = work_text or "Work is still running in the tree. Open view work."
        return make_ask(
            agent_id="forge",
            harness_id=harness_id,
            runtime_id=runtime_id,
            asks=[{"kind": "more_world", "text": closing}],
            runtime=store.snapshot(runtime_id),
            public_text=closing,
            speech_text=_speech_digest(run, speech),
        )
    closing = work_text or _no_reply_text(run)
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
