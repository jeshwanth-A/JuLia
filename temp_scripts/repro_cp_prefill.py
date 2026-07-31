"""Reproduce CLIProxy Vertex prefill 400 and verify our normalizer."""
from __future__ import annotations

import json
import traceback

from openai import OpenAI

from agents.providers.cliproxy_catalog import cliproxy_api_key, cliproxy_base_url
from agents.providers.openai_provider import ensure_messages_end_with_user, to_openai_message

BASE = cliproxy_base_url()
KEY = cliproxy_api_key()
# Antigravity Claude via Vertex is the one that complains about prefill.
MODEL = "claude-opus-4-6-thinking"

client = OpenAI(base_url=BASE, api_key=KEY, timeout=60, max_retries=0)


def try_call(label: str, messages: list) -> None:
    print("\n===", label, "===")
    print("roles:", [m.get("role") for m in messages])
    print("last:", messages[-1].get("role"), str(messages[-1].get("content", ""))[:80])
    try:
        r = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            max_tokens=64,
        )
        print("OK:", (r.choices[0].message.content or "")[:120])
    except Exception as exc:
        print("FAIL:", type(exc).__name__, str(exc)[:500])


def main() -> None:
    print("base", BASE, "model", MODEL)

    # Case A: ends with assistant (should fail)
    try_call(
        "ends_assistant",
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello"},
        ],
    )

    # Case B: ends with user (should pass)
    try_call(
        "ends_user",
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": "hello"},
            {"role": "user", "content": "say ok"},
        ],
    )

    # Case C: system + user + assistant + system tool block (drop mid system?)
    try_call(
        "mid_system_tool",
        [
            {"role": "system", "content": "You are Forge."},
            {"role": "user", "content": "list files"},
            {"role": "assistant", "content": "checking"},
            {"role": "system", "content": "TOOL_RESULTS: []"},
        ],
    )

    # Case D: normalized mid_system_tool
    raw = [
        {"role": "system", "content": "You are Forge."},
        {"role": "user", "content": "list files"},
        {"role": "assistant", "content": "checking"},
        {"role": "system", "content": "TOOL_RESULTS: []"},
    ]
    fixed = [to_openai_message(m) for m in ensure_messages_end_with_user(raw)]
    try_call("normalized_mid_system", fixed)

    # Case E: long Forge-like history with many systems
    long = [{"role": "system", "content": "IDENTITY big block"}]
    for i in range(5):
        long.append({"role": "user", "content": f"msg {i}"})
        long.append({"role": "assistant", "content": f"reply {i}"})
    long.append({"role": "user", "content": "continue please"})
    try_call("long_ok", long)

    # Case F: tools enabled with ends user
    try:
        print("\n=== with tools ===")
        r = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": "say hi only, no tools"},
            ],
            max_tokens=32,
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "list_files",
                        "description": "list",
                        "parameters": {"type": "object", "properties": {}},
                    },
                }
            ],
            tool_choice="auto",
        )
        print("OK tools:", (r.choices[0].message.content or "")[:120])
    except Exception as exc:
        print("FAIL tools:", str(exc)[:500])

    # Case G: consecutive users
    try_call(
        "double_user",
        [
            {"role": "user", "content": "hi"},
            {"role": "user", "content": "again"},
        ],
    )

    # Case H: empty assistant middle
    try_call(
        "empty_assistant",
        [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": ""},
            {"role": "user", "content": "ok?"},
        ],
    )


if __name__ == "__main__":
    main()
