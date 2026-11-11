"""The Fora <-> Forge letter exchange holds up over hours.

* one ``tool_finished`` per ask (all its tools together), not one per tool;
* ``post_letter`` retries a 503 / refused connection, never repeats a user
  letter the agent may already have read;
* Don't Stop waits have a finite expiry with a /health probe and a re-post;
* the 64 KB cap keeps head and tail, and status fields first;
* the exchange reports its undelivered calls (restart recovery reads them).
"""

from __future__ import annotations

import contextvars
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List

import pytest

from harness.fora import host_adapter
from harness.fora.host_adapter import (
    AGENT_ERROR_MESSAGE,
    AGENT_TIMEOUT_MESSAGE,
    INFLIGHT_LISTENER,
    TOOL_OUTPUT_POST_CAP,
    cap_tool_output,
    exchange,
    head_tail,
    post_letter,
    post_letter_patiently,
)
from harness.fora.host_letter import make_ask, make_brief, mint_runtime_id


def _brief(rid: str, world: Dict[str, Any] | None = None) -> Dict[str, Any]:
    return make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u"},
        underway={"process": "chat_turn", "mode": "multi"},
        world=world or {"user_text": "go"},
        latest={"kind": "user_said", "body": {"text": "go"}},
    )


def _tool(call_id: str, delay: float, who: str) -> Dict[str, Any]:
    return {"kind": "run_tool", "call_id": call_id, "name": "echo", "args": {"delay": delay, "who": who}}


def _slow_echo(_name: str, args: Dict[str, Any]) -> str:
    time.sleep(float(args["delay"]))
    return str(args["who"])


# --------------------------------------------------------------------------- (d)
def test_one_nodes_tools_come_back_in_one_tool_finished() -> None:
    """A node's parallel calls go back together (one re-pulse, not one per tool)."""
    rid = mint_runtime_id()
    letters: List[Dict[str, Any]] = []

    def post_fn(_url: str, letter: Dict[str, Any]) -> Dict[str, Any]:
        letters.append(letter)
        if letter["latest"]["kind"] == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[_tool("n0::c1", 0.15, "slow"), _tool("n0::c2", 0.01, "fast"), _tool("n0::c3", 0.05, "middle")],
            )
        return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=[{"kind": "done"}])

    exchange(agent_url="http://agent.test", brief=_brief(rid), run_tool=_slow_echo, post_fn=post_fn)
    tool_posts = [item for item in letters if item["latest"]["kind"] == "tool_finished"]
    assert len(tool_posts) == 1
    results = tool_posts[0]["latest"]["body"]["results"]
    assert [row["output"] for row in results] == ["slow", "fast", "middle"]  # ask order


def test_a_fast_node_does_not_wait_for_a_slow_sibling() -> None:
    rid = mint_runtime_id()
    delivered: List[List[str]] = []

    def post_fn(_url: str, letter: Dict[str, Any]) -> Dict[str, Any]:
        if letter["latest"]["kind"] == "user_said":
            asks = [_tool("n0.0::c1", 0.3, "slow"), _tool("n0.1::c1", 0.01, "fast"), _tool("n0.1::c2", 0.02, "fast2")]
            return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=asks)
        delivered.append([row["output"] for row in letter["latest"]["body"]["results"]])
        if len(delivered) < 2:
            return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=[{"kind": "more_world"}])
        return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=[{"kind": "done"}])

    exchange(agent_url="http://agent.test", brief=_brief(rid), run_tool=_slow_echo, post_fn=post_fn)
    assert delivered == [["fast", "fast2"], ["slow"]]


def test_a_hung_tool_still_bounds_its_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """The per-call timeout ends the wait for the whole ask."""
    monkeypatch.setattr(host_adapter, "resolve_tool_timeout_seconds", lambda _world: 0.3)
    rid = mint_runtime_id()
    posted: List[Dict[str, Any]] = []
    gate = threading.Event()

    def run_tool(name: str, _args: Dict[str, Any]) -> str:
        if name == "hang":
            gate.wait(5)
        return name

    def post_fn(_url: str, letter: Dict[str, Any]) -> Dict[str, Any]:
        if letter["latest"]["kind"] == "user_said":
            asks = [
                {"kind": "run_tool", "call_id": "c1", "name": "quick", "args": {}},
                {"kind": "run_tool", "call_id": "c2", "name": "hang", "args": {}},
            ]
            return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=asks)
        posted.append(letter)
        return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=[{"kind": "done"}])

    t0 = time.time()
    try:
        exchange(
            agent_url="http://agent.test",
            brief=_brief(rid),
            run_tool=run_tool,
            post_fn=post_fn,
        )
    finally:
        gate.set()
    assert time.time() - t0 < 2
    results = posted[0]["latest"]["body"]["results"]
    assert [row["ok"] for row in results] == [True, False]
    assert "timed out" in results[1]["output"]


# ------------------------------------------------------------- inflight report
def test_exchange_reports_undelivered_calls_and_clears_them() -> None:
    rid = mint_runtime_id()
    reports: List[List[Dict[str, Any]]] = []
    templates: List[Dict[str, Any]] = []

    def listener(runtime_id: str, calls: List[Dict[str, Any]], template: Dict[str, Any]) -> None:
        assert runtime_id == rid
        reports.append([dict(c) for c in calls])
        templates.append(template)

    def post_fn(_url: str, letter: Dict[str, Any]) -> Dict[str, Any]:
        if letter["latest"]["kind"] == "user_said":
            asks = [_tool("n0::c1", 0.05, "x"), _tool("n0.1::c1", 0.05, "y")]
            return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=asks)
        return make_ask(agent_id="forge", harness_id="fora", runtime_id=rid, asks=[{"kind": "done"}])

    def run() -> None:
        INFLIGHT_LISTENER.set(listener)
        exchange(
            agent_url="http://agent.test",
            brief=_brief(rid, {"user_text": "go", "dont_stop": True, "audio_parts": ["big"]}),
            run_tool=_slow_echo,
            post_fn=post_fn,
        )

    contextvars.copy_context().run(run)
    assert [c["call_id"] for c in reports[0]] == ["n0::c1", "n0.1::c1"]
    assert reports[-1] == []
    # The template carries what a later letter needs (Don't Stop flag), not audio.
    assert templates[0]["world"]["dont_stop"] is True
    assert "audio_parts" not in templates[0]["world"]
    # No listener outside the context: nothing breaks.
    assert INFLIGHT_LISTENER.get() is None


# --------------------------------------------------------------------------- (e)
class _FlakyAgent:
    """Answers the first ``fail_first`` letters with ``status``, then a real ask."""

    def __init__(self, *, status: int, fail_first: int) -> None:
        self.status = status
        self.fail_first = fail_first
        self.kinds: List[str] = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def _handler(self):
        agent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                return

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                agent.kinds.append(str((body.get("latest") or {}).get("kind") or ""))
                if len(agent.kinds) <= agent.fail_first:
                    raw = b'{"error": "busy"}'
                    self.send_response(agent.status)
                else:
                    raw = json.dumps(
                        make_ask(
                            agent_id="forge",
                            harness_id="fora",
                            runtime_id=str(body.get("runtime_id") or "rt_x"),
                            asks=[{"kind": "done"}],
                            public_text="landed",
                        )
                    ).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        return Handler

    def __enter__(self) -> "_FlakyAgent":
        self.thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.server.shutdown()
        self.server.server_close()


def _tool_finished_letter(rid: str) -> Dict[str, Any]:
    return make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={},
        underway={},
        world={},
        latest={"kind": "tool_finished", "body": {"results": [{"call_id": "c1", "ok": True, "output": "x"}]}},
    )


def test_post_letter_retries_a_503_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(host_adapter, "RETRY_BACKOFF_SECONDS", (0.0,))
    with _FlakyAgent(status=503, fail_first=2) as agent:
        reply = post_letter(agent.url, _brief(mint_runtime_id()), timeout=5)
    assert reply["public_text"] == "landed"
    assert agent.kinds == ["user_said", "user_said", "user_said"]


def test_post_letter_retries_a_500_only_for_letters_safe_to_repeat(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(host_adapter, "RETRY_BACKOFF_SECONDS", (0.0,))
    rid = mint_runtime_id()
    with _FlakyAgent(status=500, fail_first=1) as agent:
        # Forge may have read the user's letter before failing: never twice.
        with pytest.raises(RuntimeError) as info:
            post_letter(agent.url, _brief(rid), timeout=5)
        assert str(info.value) == AGENT_ERROR_MESSAGE
        assert agent.kinds == ["user_said"]
    with _FlakyAgent(status=500, fail_first=1) as agent:
        # Forge drops a second result for the same call id: safe to repeat.
        reply = post_letter(agent.url, _tool_finished_letter(rid), timeout=5)
        assert reply["public_text"] == "landed"
        assert agent.kinds == ["tool_finished", "tool_finished"]


def test_post_letter_gives_up_after_the_last_try(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(host_adapter, "RETRY_BACKOFF_SECONDS", (0.0,))
    with _FlakyAgent(status=503, fail_first=99) as agent:
        with pytest.raises(RuntimeError):
            post_letter(agent.url, _tool_finished_letter(mint_runtime_id()), timeout=5)
    assert len(agent.kinds) == host_adapter.LETTER_POST_ATTEMPTS


def test_post_letter_retries_a_refused_connection(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forge restarting: the first tries are refused, then it is back."""
    monkeypatch.setattr(host_adapter, "RETRY_BACKOFF_SECONDS", (0.0,))
    from urllib.error import URLError

    real = host_adapter.urlopen
    calls = {"n": 0}

    def flaky(request, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise URLError(ConnectionRefusedError(111, "Connection refused"))
        return real(request, timeout=timeout)

    monkeypatch.setattr(host_adapter, "urlopen", flaky)
    with _FlakyAgent(status=200, fail_first=0) as agent:
        reply = post_letter(agent.url, _brief(mint_runtime_id()), timeout=5)
    assert reply["public_text"] == "landed"
    assert calls["n"] == 3


# --------------------------------------------------------- Don't Stop expiry
def _reply() -> Dict[str, Any]:
    return make_ask(agent_id="forge", harness_id="fora", runtime_id="rt_a", asks=[{"kind": "done"}])


def test_patient_post_keeps_waiting_while_the_agent_is_healthy() -> None:
    release = threading.Event()
    posts: List[Any] = []
    probes: List[str] = []

    def post(_url, _letter, timeout=None):
        posts.append(timeout)
        release.wait(5)
        return _reply()

    def health(url: str) -> bool:
        probes.append(url)
        if len(probes) >= 3:
            release.set()
        return True

    reply = post_letter_patiently("http://agent", _tool_finished_letter("rt_a"), expiry=0.05, post=post, health=health)
    assert reply["asks"][0]["kind"] == "done"
    assert posts == [None], "a healthy agent is never sent the letter twice, and no socket timeout"
    assert len(probes) >= 3


def test_patient_post_reposts_when_the_agent_goes_silent() -> None:
    posts: List[int] = []
    stuck = threading.Event()

    def post(_url, _letter, timeout=None):
        posts.append(1)
        if len(posts) == 1:
            stuck.wait(5)  # the first socket is dead and never answers
        return _reply()

    try:
        reply = post_letter_patiently(
            "http://agent", _tool_finished_letter("rt_a"), expiry=0.05, post=post, health=lambda _u: False
        )
    finally:
        stuck.set()
    assert reply["asks"][0]["kind"] == "done"
    assert len(posts) == 2


def test_patient_post_gives_up_after_its_reposts() -> None:
    stuck = threading.Event()

    def post(_url, _letter, timeout=None):
        stuck.wait(5)
        return _reply()

    try:
        with pytest.raises(RuntimeError) as info:
            post_letter_patiently(
                "http://agent", _tool_finished_letter("rt_a"), expiry=0.05, post=post,
                health=lambda _u: False, max_reposts=1,
            )
    finally:
        stuck.set()
    assert str(info.value) == AGENT_TIMEOUT_MESSAGE


def test_dont_stop_exchange_uses_the_patient_sender(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: List[float] = []

    def fake_patient(_url, _letter, *, expiry):
        seen.append(expiry)
        return _reply()

    monkeypatch.setattr(host_adapter, "post_letter_patiently", fake_patient)
    exchange(
        agent_url="http://agent",
        brief=_brief("rt_a", {"user_text": "go", "dont_stop": True, "complete_timeout_seconds": 300}),
        run_tool=lambda *_a: "x",
    )
    assert seen == [300 + host_adapter.DONT_STOP_EXPIRY_GRACE_SECONDS]


# --------------------------------------------------------------------------- (f)
def test_head_tail_keeps_both_ends_and_names_the_cut() -> None:
    text = "HEAD-START " + ("m" * 200_000) + " TAIL-END"
    capped = head_tail(text, 1_000)
    assert len(capped) <= 1_000
    assert capped.startswith("HEAD-START")
    assert capped.endswith("TAIL-END")
    head, rest = capped.split("\n… [", 1)
    cut = int(rest.split(" chars cut]", 1)[0])
    tail = rest.split("] …\n", 1)[1]
    assert len(head) + cut + len(tail) == len(text)


def test_cap_tool_output_keeps_head_and_tail_of_a_string() -> None:
    text = "first line\n" + ("x" * (TOOL_OUTPUT_POST_CAP * 3)) + "\nError: the real failure"
    capped = cap_tool_output(text)
    assert len(capped) <= TOOL_OUTPUT_POST_CAP
    assert capped.startswith("first line")
    assert capped.endswith("Error: the real failure")
    assert "chars cut]" in capped
    assert cap_tool_output("small") == "small"


def test_cap_tool_output_puts_status_first_and_never_cuts_it() -> None:
    value = {
        "stdout": "build starts\n" + ("y" * 3_000_000) + "\nBUILD FAILED at step 9",
        "stderr": "warn\n" + ("z" * 500_000) + "\nfatal: disk full",
        "error": "make: *** [all] Error 2",
        "exit_code": 2,
        "ok": False,
    }
    capped = cap_tool_output(value)
    assert list(capped)[:3] == ["ok", "exit_code", "error"]
    assert capped["ok"] is False
    assert capped["exit_code"] == 2
    assert capped["error"] == "make: *** [all] Error 2"
    assert capped["stdout"].startswith("build starts")
    assert capped["stdout"].endswith("BUILD FAILED at step 9")
    assert capped["stderr"].endswith("fatal: disk full")
    assert "chars cut]" in capped["stdout"]
    assert len(json.dumps(capped)) <= TOOL_OUTPUT_POST_CAP + 1_000
    # Small mappings pass through untouched.
    assert cap_tool_output({"stdout": "ok", "exit_code": 0}) == {"stdout": "ok", "exit_code": 0}


def test_cap_tool_output_head_tails_nested_and_list_values() -> None:
    nested = {"result": {"log": "a" * 200_000 + "END"}, "rows": ["r" * 1000] * 300}
    capped = cap_tool_output(nested)
    assert capped["result"]["log"].endswith("END")
    assert isinstance(capped["rows"], str) and "chars cut]" in capped["rows"]
    assert len(json.dumps(capped)) <= TOOL_OUTPUT_POST_CAP + 1_000
