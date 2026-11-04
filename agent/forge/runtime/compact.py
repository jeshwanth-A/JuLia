"""Fold old ReAct transcript when the model window is filling up."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping

DEFAULT_AUTO_COMPACT_PERCENT = 80
MIN_AUTO_COMPACT_PERCENT = 50
MAX_AUTO_COMPACT_PERCENT = 95
DEFAULT_CONTEXT_WINDOW = 128_000
KEEP_TAIL = 8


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


def _fold_text(rows: List[Mapping[str, Any]]) -> str:
    lines: list[str] = []
    for item in rows:
        role = str(item.get("role") or "")
        if role == "tool":
            name = str(item.get("name") or "tool")
            body = str(item.get("content") or "").replace("\n", " ")
            lines.append(f"- {name}: {body[:240]}")
            continue
        if role == "assistant":
            calls = item.get("tool_calls")
            if isinstance(calls, list) and calls:
                names = [
                    str(call.get("name") or "")
                    for call in calls
                    if isinstance(call, Mapping)
                ]
                names = [name for name in names if name]
                if names:
                    lines.append(f"- asked {', '.join(names)}")
                    continue
            text = str(item.get("content") or "").replace("\n", " ").strip()
            if text:
                lines.append(f"- said: {text[:240]}")
    if not lines:
        return f"{len(rows)} earlier messages folded."
    return "\n".join(lines[:40])


def compact_messages(
    messages: List[Any],
    *,
    keep_tail: int = KEEP_TAIL,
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
    folded.append(
        {
            "role": "user",
            "content": "[compacted earlier work]\n" + _fold_text(head),
        }
    )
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
    return used_tokens * 100 >= window * clamp_auto_compact_percent(percent)


def compact_run(
    run: Dict[str, Any],
    *,
    actor_id: str = "",
    force: bool = False,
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
        actor_prompt_tokens = _usage_int(prompt_tokens_by_actor.get(key))
        run_prompt_tokens = (
            _usage_int(run.get("last_prompt_tokens")) if len(bag) == 1 else 0
        )
        used = actor_prompt_tokens or run_prompt_tokens or estimate_tokens(rows)
        if not should_compact(
            used_tokens=used,
            window=window,
            percent=percent,
            force=force,
        ):
            continue
        next_rows, stats = compact_messages(rows)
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
