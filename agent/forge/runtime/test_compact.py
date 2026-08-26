from agent.forge.runtime.compact import (
    apply_node_usage,
    compact_messages,
    compact_run,
    context_window_for_token,
    should_compact,
    usage_tokens,
)


def test_context_window_uses_family_and_explicit():
    assert context_window_for_token("cp/grok-4.6") == 500_000
    assert context_window_for_token("anthropic/claude-sonnet-4-6") == 200_000
    assert context_window_for_token("x", 12_000) == 12_000


def test_should_compact_at_percent():
    assert should_compact(used_tokens=800, window=1000, percent=80) is True
    assert should_compact(used_tokens=799, window=1000, percent=80) is False
    assert should_compact(used_tokens=10, window=1000, percent=80, force=True) is True


def test_compact_messages_keeps_system_and_tail():
    messages = [{"role": "system", "content": "sys"}]
    for index in range(20):
        messages.append({"role": "user", "content": f"u{index}"})
        messages.append({"role": "assistant", "content": f"a{index}"})
    folded, stats = compact_messages(messages, keep_tail=6)
    assert stats["folded"] > 0
    assert folded[0]["role"] == "system"
    assert folded[1]["content"].startswith("[compacted earlier work]")
    assert folded[-1]["content"] == "a19"
    assert stats["tokens_after"] < stats["tokens_before"]


def test_usage_tokens_reads_engine_and_openai_shapes():
    assert usage_tokens({"usage": {"inputTokens": 12, "outputTokens": 4}}) == (12, 4)
    assert usage_tokens({"usage": {"prompt_tokens": 9, "completion_tokens": 2}}) == (9, 2)
    assert usage_tokens({"usage": {"totalTokens": 40}}) == (40, 0)
    assert usage_tokens({"text": "ok"}) == (0, 0)


def test_apply_node_usage_accumulates_and_buckets_by_model():
    run = {
        "nodes": [
            {"id": "U0", "role": "harness"},
            {"id": "C0", "role": "child", "model_token": "cp/grok-4.6"},
        ]
    }
    apply_node_usage(run, "C0", input_tokens=100, output_tokens=20, model_token="cp/grok-4.6")
    apply_node_usage(run, "C0", input_tokens=10, output_tokens=5, model_token="cp/gemini-3.7-flash-high")
    apply_node_usage(run, "missing", input_tokens=9, output_tokens=1, model_token="cp/grok-4.6")
    by_id = {node["id"]: node for node in run["nodes"]}
    assert by_id["C0"]["tokens"] == 135
    assert by_id["C0"]["input_tokens"] == 110
    assert by_id["C0"]["output_tokens"] == 25
    assert by_id["C0"]["usage_by_model"]["cp/grok-4.6"]["tokens"] == 120
    assert by_id["C0"]["usage_by_model"]["cp/gemini-3.7-flash-high"]["tokens"] == 15
    assert "tokens" not in by_id["U0"]


def test_compact_run_respects_threshold():
    run = {
        "model_token": "openai/gpt-5.5",
        "context_window": 1000,
        "auto_compact_percent": 80,
        "last_prompt_tokens": 900,
        "transcripts": {
            "C0": [
                {"role": "system", "content": "sys"},
                *[{"role": "user", "content": f"x{i}" * 40} for i in range(12)],
            ]
        },
    }
    report = compact_run(run, actor_id="C0")
    assert report["reports"]
    assert run["transcripts"]["C0"][1]["content"].startswith("[compacted earlier work]")
