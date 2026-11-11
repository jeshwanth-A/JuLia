"""Fold old ReAct transcript when the model window is filling up."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping

DEFAULT_AUTO_COMPACT_PERCENT = 80
MIN_AUTO_COMPACT_PERCENT = 50
MAX_AUTO_COMPACT_PERCENT = 95
DEFAULT_CONTEXT_WINDOW = 128_000
KEEP_TAIL = 8
# Quality drops and cost climbs long before a 1M window is full ("context
# rot"); a node re-sends its whole transcript every pulse. Fold at this many
# prompt tokens even when 80% of the window is far higher. Override with
# world.compact_at_tokens.
COMPACT_TOKEN_CEILING = 160_000
# Lighter first step: past this share of the fold threshold, old tool results
# (all but the last KEEP_RESULTS) are cleared to a short stub.
CLEAR_RESULTS_SHARE = 0.5
KEEP_RESULTS = 6
CLEARED_PREVIEW = 300
TASK_KEEP_CHARS = 6000
FOLD_LINES = 60
CLEARED_MARK = "[cleared old result"


def clamp_auto_compact_percent(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        parsed = DEFAULT_AUTO_COMPACT_PERCENT
    return max(MIN_AUTO_COMPACT_PERCENT, min(MAX_AUTO_COMPACT_PERCENT, parsed))


def estimate_tokens(messages: List[Any]) -> int:
    blob = json.dumps(messages, ensure_ascii=False, default=str)
    return max(1, len(blob) // 4)


def context_window_for_token(model_token: str, explicit: Any = None) -> int:
    try:
        given = int(explicit)
    except (TypeError, ValueError, OverflowError):
        given = 0
    if given >= 1000:
        return given
    token = str(model_token or "").strip().lower()
    if "/" in token:
        token = token.split("/", 1)[-1]
    if token.startswith("gemini-"):
        return 1_048_576
    if token.startswith("claude-"):
        return 200_000
    if token.startswith("gpt-5.4-mini"):
        return 400_000
    if token.startswith("gpt-5.6"):
        return 372_000
    if token.startswith("gpt-5.5") or token.startswith("codex-"):
        return 272_000
    if token.startswith("gpt-5.4"):
        return 1_050_000
    if "grok-4.20" in token:
        return 2_000_000
    if token.startswith("grok-4.6") or token.startswith("grok-4.5"):
        return 500_000
    if token.startswith("grok-4.3"):
        return 1_000_000
    return DEFAULT_CONTEXT_WINDOW


def _usage_int(value: Any) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return parsed if parsed > 0 else 0


def _first_usage_int(usage: Mapping[str, Any], keys: tuple[str, ...]) -> int:
    for key in keys:
        parsed = _usage_int(usage.get(key))
        if parsed:
            return parsed
    return 0


def usage_tokens(result: Mapping[str, Any] | None) -> tuple[int, int]:
    """Return (input_tokens, output_tokens) from an engine complete payload."""
    data = result if isinstance(result, Mapping) else {}
    usage = data.get("usage")
    if not isinstance(usage, Mapping):
        usage = data if ("inputTokens" in data or "prompt_tokens" in data or "totalTokens" in data) else {}
    if not isinstance(usage, Mapping):
        return 0, 0
    inp = _first_usage_int(usage, ("inputTokens", "prompt_tokens", "input_tokens", "input"))
    out = _first_usage_int(usage, ("outputTokens", "completion_tokens", "output_tokens", "output"))
    if not inp and not out:
        total = _first_usage_int(usage, ("totalTokens", "total_tokens", "total"))
        return total, 0
    return inp, out


def usage_prompt_tokens(result: Mapping[str, Any] | None) -> int:
    return usage_tokens(result)[0]


def apply_node_usage(
    run: Dict[str, Any],
    ident: str,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    model_token: str = "",
) -> None:
    """Add one complete's tokens onto the actor node and its per-model bucket."""
    inp = _usage_int(input_tokens)
    out = _usage_int(output_tokens)
    if inp == 0 and out == 0:
        return
    want = str(ident or "").strip()
    if not want:
        return
    total = inp + out
    nodes = list(run.get("nodes") or [])
    for node in nodes:
        if not isinstance(node, dict) or str(node.get("id") or "") != want:
            continue
        node["input_tokens"] = _usage_int(node.get("input_tokens")) + inp
        node["output_tokens"] = _usage_int(node.get("output_tokens")) + out
        node["tokens"] = _usage_int(node.get("tokens")) + total
        token = str(model_token or node.get("model_token") or "").strip()
        if token:
            by_model = dict(node.get("usage_by_model") or {})
            row = dict(by_model.get(token) or {})
            row["input_tokens"] = _usage_int(row.get("input_tokens")) + inp
            row["output_tokens"] = _usage_int(row.get("output_tokens")) + out
            row["tokens"] = _usage_int(row.get("tokens")) + total
            by_model[token] = row
            node["usage_by_model"] = by_model
        break
    run["nodes"] = nodes


def _content_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return " ".join(
            str(part.get("text") or "") if isinstance(part, Mapping) else str(part) for part in value
        )
    return str(value or "")


def _args_brief(args: Any) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return args[:120]
    if not isinstance(args, Mapping):
        return ""
    for key in ("path", "file_path", "command", "cmd", "pattern", "query", "url", "run_id"):
        if args.get(key):
            return f"{key}={str(args.get(key))[:120]}"
    blob = json.dumps(args, ensure_ascii=False, default=str)
    return blob[:120]


def _fold_text(rows: List[Mapping[str, Any]]) -> str:
    lines: list[str] = []
    for item in rows:
        role = str(item.get("role") or "")
        if role == "tool":
            name = str(item.get("name") or "tool")
            body = _content_text(item.get("content")).replace("\n", " ")
            lines.append(f"- {name} result: {body[:240]}")
            continue
        if role == "assistant":
            calls = item.get("tool_calls")
            text = _content_text(item.get("content")).replace("\n", " ").strip()
            if text:
                lines.append(f"- said: {text[:400]}")
            if isinstance(calls, list) and calls:
                for call in calls:
                    if isinstance(call, Mapping) and call.get("name"):
                        lines.append(f"- called {call.get('name')}({_args_brief(call.get('arguments'))})")
            continue
        if role == "user":
            text = _content_text(item.get("content")).replace("\n", " ").strip()
            if text and text != "Continue.":
                lines.append(f"- message: {text[:400]}")
    if not lines:
        return f"{len(rows)} earlier messages folded."
    if len(lines) > FOLD_LINES:
        # The most recent work matters most; say how much older work there was.
        dropped = len(lines) - FOLD_LINES
        lines = [f"- ({dropped} older steps not listed)"] + lines[-FOLD_LINES:]
    return "\n".join(lines)


def log_for_summary(rows: List[Mapping[str, Any]], budget: int = 80_000) -> str:
    """A fuller log than the fold (each row up to 2,000 chars), newest kept first."""
    parts: list[str] = []
    for item in rows:
        role = str(item.get("role") or "")
        text = _content_text(item.get("content")).strip()
        calls = item.get("tool_calls") if role == "assistant" else None
        if isinstance(calls, list):
            for call in calls:
                if isinstance(call, Mapping):
                    text += f"\n-> {call.get('name')}({_args_brief(call.get('arguments'))})"
        if not text or text == "Continue.":
            continue
        if len(text) > 2000:
            text = text[:1400] + " … " + text[-600:]
        parts.append(f"[{role}] {text}")
    out: list[str] = []
    used = 0
    for part in reversed(parts):
        if used + len(part) > budget:
            out.append("[older log entries omitted]")
            break
        out.append(part)
        used += len(part)
    return "\n\n".join(reversed(out))


def clear_old_tool_results(rows: List[Dict[str, Any]], keep: int = KEEP_RESULTS) -> int:
    """Replace all but the last ``keep`` tool results with a short stub.

    Pairing stays intact (the row and its id remain); only the body shrinks.
    Returns the number of rows cleared.
    """
    tool_idx = [i for i, row in enumerate(rows) if str(row.get("role") or "") == "tool"]
    cleared = 0
    for i in tool_idx[: max(0, len(tool_idx) - keep)]:
        body = _content_text(rows[i].get("content"))
        if len(body) <= CLEARED_PREVIEW * 2 or body.startswith(CLEARED_MARK):
            continue
        rows[i] = dict(rows[i])
        rows[i]["content"] = (
            f"{CLEARED_MARK}, {len(body)} chars; call the tool again if you need it] "
            + body[:CLEARED_PREVIEW]
        )
        cleared += 1
    return cleared


def compact_messages(
    messages: List[Any],
    *,
    keep_tail: int = KEEP_TAIL,
    summarize: Any = None,
) -> tuple[list[Dict[str, Any]], Dict[str, int]]:
    rows = [dict(item) for item in messages if isinstance(item, Mapping)]
    before = estimate_tokens(rows)
    if len(rows) <= 2 + max(2, keep_tail):
        return rows, {"folded": 0, "tokens_before": before, "tokens_after": before}
    system = rows[0] if str(rows[0].get("role") or "") == "system" else None
    start = 1 if system is not None else 0
    tail_n = max(2, int(keep_tail))
    if len(rows) - start <= tail_n:
        return rows, {"folded": 0, "tokens_before": before, "tokens_after": before}
    split_idx = len(rows) - tail_n
    while split_idx > start and str(rows[split_idx].get("role") or "") == "tool":
        split_idx -= 1
    head = rows[start:split_idx]
    tail = rows[split_idx:]
    if not head:
        return rows, {"folded": 0, "tokens_before": before, "tokens_after": before}
    folded: list[Dict[str, Any]] = []
    if system is not None:
        folded.append(system)
    # The task itself (the node's first user message) is never folded away.
    task = ""
    prior = ""
    rest = head
    for idx, row in enumerate(head):
        if str(row.get("role") or "") == "user":
            text = _content_text(row.get("content")).strip()
            if text.startswith("[compacted earlier work]"):
                marker = "\n[task, kept verbatim]\n"
                after = text.split(marker, 1)[1] if marker in text else text
                if marker in text:
                    task = after.split("\n[work so far]\n", 1)[0]
                if "\n[work so far]\n" in after:
                    prior = after.split("\n[work so far]\n", 1)[1]
                rest = head[idx + 1 :]
            else:
                task = text
            break
    if prior and len(prior) > TASK_KEEP_CHARS:
        prior = "…" + prior[-TASK_KEEP_CHARS:]
    digest = ""
    if callable(summarize):
        try:
            digest = str(summarize(head) or "").strip()
        except Exception:  # noqa: BLE001 - a failed summary falls back to the fold
            digest = ""
    if not digest:
        digest = _fold_text(rest)
        if prior:
            digest = prior + "\n" + digest
    body = "[compacted earlier work]"
    if task:
        if len(task) > TASK_KEEP_CHARS:
            task = task[:TASK_KEEP_CHARS] + " …[task text cut]"
        body += "\n[task, kept verbatim]\n" + task
    body += "\n[work so far]\n" + digest
    folded.append({"role": "user", "content": body})
    folded.extend(tail)
    after = estimate_tokens(folded)
    return folded, {
        "folded": len(head),
        "tokens_before": before,
        "tokens_after": after,
    }


def should_compact(
    *,
    used_tokens: int,
    window: int,
    percent: int,
    force: bool = False,
) -> bool:
    if force:
        return True
    if window < 1000 or used_tokens < 1:
        return False
    return used_tokens >= fold_threshold(window, percent)


def fold_threshold(window: int, percent: Any, ceiling: Any = None) -> int:
    try:
        cap = int(ceiling) if ceiling else COMPACT_TOKEN_CEILING
    except (TypeError, ValueError, OverflowError):
        cap = COMPACT_TOKEN_CEILING
    cap = max(20_000, cap)
    return min(window * clamp_auto_compact_percent(percent) // 100, cap)


def compact_run(
    run: Dict[str, Any],
    *,
    actor_id: str = "",
    force: bool = False,
    summarize: Any = None,
) -> Dict[str, Any]:
    """Fold transcripts on a run. Returns a public report."""
    percent = clamp_auto_compact_percent(run.get("auto_compact_percent"))
    window = context_window_for_token(
        str(run.get("model_token") or ""),
        run.get("context_window"),
    )
    bag = run.setdefault("transcripts", {})
    if not isinstance(bag, dict):
        bag = {}
        run["transcripts"] = bag
    keys = [actor_id] if actor_id else list(bag)
    if actor_id and actor_id not in bag:
        keys = []
    prompt_tokens_by_actor = run.get("last_prompt_tokens_by_actor")
    if not isinstance(prompt_tokens_by_actor, dict):
        prompt_tokens_by_actor = {}
        run["last_prompt_tokens_by_actor"] = prompt_tokens_by_actor
    reports: list[Dict[str, Any]] = []
    for key in keys:
        rows = bag.get(key)
        if not isinstance(rows, list) or not rows:
            continue
        # Each node may run on its own model: use that model's window.
        node_model = ""
        for node in list(run.get("nodes") or []):
            if isinstance(node, Mapping) and str(node.get("id") or "") == key:
                node_model = str(node.get("model_token") or "")
                break
        node_window = (
            context_window_for_token(node_model, run.get("context_window") if not node_model else None)
            if node_model
            else window
        )
        actor_prompt_tokens = _usage_int(prompt_tokens_by_actor.get(key))
        run_prompt_tokens = (
            _usage_int(run.get("last_prompt_tokens")) if len(bag) == 1 else 0
        )
        used = actor_prompt_tokens or run_prompt_tokens or estimate_tokens(rows)
        threshold = fold_threshold(node_window, percent, run.get("compact_at_tokens"))
        if not force and used < threshold:
            if used >= threshold * CLEAR_RESULTS_SHARE:
                rows = [dict(r) if isinstance(r, Mapping) else r for r in rows]
                if clear_old_tool_results(rows):
                    bag[key] = rows
                    prompt_tokens_by_actor[key] = estimate_tokens(rows)
            continue
        next_rows, stats = compact_messages(rows, summarize=summarize)
        if not stats.get("folded"):
            continue
        bag[key] = next_rows
        folded_prompt_tokens = estimate_tokens(next_rows)
        prompt_tokens_by_actor[key] = folded_prompt_tokens
        if len(bag) == 1:
            run["last_prompt_tokens"] = folded_prompt_tokens
        reports.append({"actor": key, **stats})
    run["last_compact"] = {
        "window": window,
        "percent": percent,
        "reports": reports,
    }
    return run["last_compact"]


def format_compact_report(report: Mapping[str, Any]) -> str:
    rows = list(report.get("reports") or [])
    if not rows:
        window = int(report.get("window") or 0)
        percent = int(report.get("percent") or DEFAULT_AUTO_COMPACT_PERCENT)
        return (
            f"Nothing to compact. Auto-compact is {percent}% of "
            f"the model window ({window:,} tokens)."
        )
    bits = []
    for row in rows:
        bits.append(
            f"{row.get('actor') or 'node'}: folded {row.get('folded')} messages "
            f"({row.get('tokens_before')} → {row.get('tokens_after')} tokens)"
        )
    return "Compacted. " + "; ".join(bits)
