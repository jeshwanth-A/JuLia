#!/usr/bin/env python3
"""Live Dev unlimited battery. Exit 1 if any case fails.

Requires Fora :8000, Forge :7201, engine, CLIProxy. Dev-bypass header.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from typing import Any

API = "http://127.0.0.1:8000"
H = {"X-Julia-Dev-Bypass": "developer", "Content-Type": "application/json"}
PID = "5f4c24ba-fd6b-4640-b7a0-8446688bf654"
UID = "dev-local-user"
EXTRA = {
    "user_id": UID,
    "project_id": PID,
    "ultimate_access": True,
    "dont_stop": True,
    "capability_selection": ["use_existing_tools", "create_tools", "use_store"],
    "response_surface_mode": "irb",
    "control_policy": "forge_chooses",
    "complete_timeout_seconds": 90,
    "max_tool_hops": 12,
    "max_pulses": 10,
    "max_nodes": 8,
    "session_overrides": {
        "ultimate_access": True,
        "dont_stop": True,
        "capability_selection": ["use_existing_tools", "create_tools", "use_store"],
        "response_surface_mode": "irb",
        "complete_timeout_seconds": 90,
    },
}


def _req(method: str, path: str, payload: dict | None = None, timeout: int = 180) -> Any:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(API + path, data=data, headers=H, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def new_convo(title: str) -> str:
    return str(_req("POST", f"/api/projects/{PID}/conversations", {"title": title})["conversation"]["id"])


def query(text: str, session_id: str, *, model: str, mode: str = "child", extra: dict | None = None) -> dict:
    ctx = {
        **EXTRA,
        "session_id": session_id,
        "selected_model_token": model,
        "thinking": "low",
        "taskation_mode": mode,
        "work_mode": "build",
        "access_scope": "project",
        "memory_scope": "project",
    }
    ov = dict(ctx["session_overrides"])
    ov["selected_model_token"] = model
    ov["taskation_mode"] = mode
    ov["thinking"] = "low"
    if extra:
        more_ov = extra.get("session_overrides") if isinstance(extra.get("session_overrides"), dict) else None
        ctx.update({k: v for k, v in extra.items() if k != "session_overrides"})
        if more_ov:
            ov.update(more_ov)
    ctx["session_overrides"] = ov
    return _req(
        "POST",
        "/api/agent/query",
        {
            "text": text,
            "project_id": PID,
            "conversation_id": session_id,
            "session_id": session_id,
            "persist": True,
            "access_scope": "project",
            "memory_scope": "project",
            "context": ctx,
        },
        timeout=180,
    )


def steps_of(payload: dict) -> list[str]:
    rows = payload.get("public_steps") or payload.get("steps") or []
    names = []
    for row in rows:
        if isinstance(row, dict):
            names.append(str(row.get("tool_name") or row.get("name") or ""))
    return names


def kinds_of(payload: dict) -> list[str]:
    return [
        str(item.get("kind"))
        for item in (payload.get("asks") or [])
        if isinstance(item, dict)
    ]


def fail(label: str, message: str, payload: dict) -> None:
    print(f"FAIL {label}: {message}", file=sys.stderr)
    print("  status", payload.get("status"), "asks", kinds_of(payload), "steps", steps_of(payload), file=sys.stderr)
    print("  public", str(payload.get("public_text") or "")[:400], file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    flash = "cliproxyapi/gemini-3.7-flash-high"
    grok = "cliproxyapi/grok-4.5"
    failed = 0

    def run(label: str, fn):
        nonlocal failed
        try:
            fn()
            print(f"PASS {label}")
        except SystemExit:
            failed += 1
        except Exception as exc:
            print(f"FAIL {label}: {exc}", file=sys.stderr)
            failed += 1

    def case_a():
        sid = new_convo("battery-a-file")
        d = query(
            "Write notes/dev-probe.md containing exactly HELLO_FORA_DEV. Then read_file it. Use tools.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "write_file" not in names or "read_file" not in names:
            fail("A", "expected write_file + read_file", d)
        return sid

    file_sid = {"id": ""}

    def wrap_a():
        file_sid["id"] = case_a() or ""

    run("A file write/read", wrap_a)

    def case_b():
        sid = file_sid["id"] or new_convo("battery-b-followup")
        d = query(
            "Append a second line WORLD to notes/dev-probe.md using search_replace, then read_file it.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "search_replace" not in names or "read_file" not in names:
            fail("B", "expected search_replace + read_file", d)

    run("B file follow-up", case_b)

    def case_c():
        sid = new_convo("battery-c-item")
        d = query(
            "Create a workspace item titled 'dev-crud' with content 'v1'. Then update_item so content is 'v2'. Use tools.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "create_item" not in names or "update_item" not in names:
            fail("C", "expected create_item + update_item", d)

    run("C item create/update", case_c)

    def case_d():
        sid = new_convo("battery-d-list")
        d = query(
            "List my workspace items using list_items_v2. Do not use run_script.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "list_items_v2" not in names:
            fail("D", "expected list_items_v2", d)
        if "run_script" in names:
            fail("D", "used run_script instead of list_items_v2", d)

    run("D list items", case_d)

    ping_sid = {"id": ""}

    def case_e():
        sid = new_convo("battery-e-register")
        ping_sid["id"] = sid
        d = query(
            "Register a project tool named battery_ping that returns {ok:true, msg:'pong'}. Then test_tool it. Use register_tool and test_tool. No run_script substitute.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "register_tool" not in names:
            fail("E", "expected register_tool", d)
        if "test_tool" not in names:
            fail("E", "expected test_tool", d)

    run("E register_tool", case_e)

    def case_f():
        sid = ping_sid["id"] or new_convo("battery-f-use")
        d = query(
            "Call the battery_ping tool now.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "battery_ping" not in names:
            fail("F", "expected battery_ping on follow-up", d)

    run("F call created tool", case_f)

    wait_sid = {"id": ""}

    def case_g():
        sid = new_convo("battery-g-wait")
        wait_sid["id"] = sid
        d = query(
            "Do not create files. Ask me: items or files? Wait for my answer.",
            sid,
            model=flash,
        )
        kinds = kinds_of(d)
        if "ask_human" not in kinds:
            fail("G", "expected ask_human", d)
        if "done" in kinds:
            fail("G", "should not done while waiting", d)
        if d.get("status") != "waiting" or not d.get("irb"):
            fail("G", "expected waiting + irb", d)

    run("G wait IRB", case_g)

    def case_h():
        sid = wait_sid["id"]
        if not sid:
            fail("H", "no wait session", {})
            return
        d = query(
            "files",
            sid,
            model=flash,
            extra={"latest_kind": "human_answered", "action_type": "continue", "irb_id": "irb.letter.01"},
        )
        public = str(d.get("public_text") or "").lower()
        if d.get("status") == "waiting" and not steps_of(d) and "files" in public and "item" in public:
            return
        # Success: continued the same runtime and did not start a blank "what should we do"
        if "standing by" in public and "provide" in public:
            fail("H", "forgot the decision; treated files as a new blank ask", d)
        if not ("files" in public and "item" in public):
            fail("H", "did not act on human_answered=files", d)

    run("H human_answered files", case_h)

    def case_i():
        sid = new_convo("battery-i-recover")
        d = query(
            "Run a python script that prints FAIL and exits 1. If it fails, write notes/recovered.md containing RECOVERED. Use tools.",
            sid,
            model=flash,
        )
        names = steps_of(d)
        if "run_script" not in names or "write_file" not in names:
            fail("I", "expected run_script then write_file", d)

    run("I script recover", case_i)

    def case_j():
        sid = new_convo("battery-j-god-grok")
        d = query(
            "Create a workspace item titled 'god-grok' with content 'distributed'. Use a child to do the tool work.",
            sid,
            model=grok,
            mode="god",
            extra={
                "model_availability": {
                    "parent": [],
                    "child": [flash],
                },
                "session_overrides": {
                    "model_availability": {"parent": [], "child": [flash]},
                    "taskation_mode": "god",
                },
            },
        )
        names = steps_of(d)
        nodes = (d.get("runtime") or {}).get("nodes") or []
        roles = [str(n.get("role")) for n in nodes if isinstance(n, dict)]
        if "god" not in roles:
            fail("J", "expected god node", d)
        if "create_item" not in names:
            fail("J", "expected create_item via child", d)
        if d.get("status") == "blocked":
            fail("J", "god+grok blocked", d)

    run("J god+grok", case_j)

    def case_k():
        sid = new_convo("battery-k-god-gemini")
        d = query(
            "Create a workspace item titled 'god-gemini' with content 'kept'. Use a child.",
            sid,
            model=flash,
            mode="god",
            extra={
                "model_availability": {"parent": [], "child": [flash]},
                "session_overrides": {
                    "model_availability": {"parent": [], "child": [flash]},
                    "taskation_mode": "god",
                },
            },
        )
        public = str(d.get("public_text") or "")
        names = steps_of(d)
        if public.lower().startswith("engine complete failed") and "kept" not in public.lower():
            fail("K", "gemini 400 wiped child work", d)
        if "create_item" not in names:
            fail("K", f"no child create_item (status={d.get('status')})", d)
        if "kept" not in public.lower() and "god-gemini" not in public.lower():
            fail("K", "child work not reflected in final response", d)

    run("K god+gemini keeps work", case_k)

    def case_l():
        sid = new_convo("battery-l-selected")
        d = query(
            "Use register_tool to make selected_ping returning {ok:true}. Then test_tool it.",
            sid,
            model=flash,
            extra={"selected_tool_ids": ["register_tool", "test_tool"]},
        )
        names = steps_of(d)
        if "register_tool" not in names:
            fail("L", "selected_tool_ids did not surface register_tool", d)

    run("L selected_tool_ids", case_l)

    if failed:
        print(f"{failed} cases failed")
        raise SystemExit(1)
    print("all battery cases passed")


if __name__ == "__main__":
    main()
