"""Host adapter fulfills run_tool as tool_finished — shipped functions."""

from harness.fora.host_letter import make_ask, make_brief, mint_runtime_id, parse_letter
from harness.fora.host_adapter import (
    MAX_HOPS,
    _run_tool_item,
    as_provider_directory,
    exchange,
    fulfill_run_tools,
    post_letter,
    prefer_full_turn_speech,
    speech_to_user_this_turn,
)
from harness.fora.host_context import (
    clamp_tool_timeout_seconds,
    resolve_tool_timeout_seconds,
)


def test_as_provider_directory_rebuilds_from_flat_models():
    directory = as_provider_directory(
        {
            "models": [
                {
                    "id": "cp/gemini-3.7-flash-high",
                    "name": "Gemini",
                    "provider": "cp",
                    "variants": {"high": {"reasoningEffort": "high"}},
                }
            ],
            "connected": [],
        }
    )
    assert directory["connected"] == ["cp"]
    assert directory["all"][0]["id"] == "cp"
    model = directory["all"][0]["models"]["gemini-3.7-flash-high"]
    assert model["providerID"] == "cp"
    assert model["variants"]["high"]["reasoningEffort"] == "high"


def test_as_provider_directory_keeps_openrouter_slash_model_id():
    directory = as_provider_directory(
        {
            "models": [
                {
                    "id": "openrouter/stealth/ox-alpha",
                    "name": "Ox Alpha",
                    "provider": "openrouter",
                    "variants": {
                        "high": {"reasoning": {"enabled": True, "effort": "high"}}
                    },
                }
            ],
            "connected": [],
        }
    )
    assert directory["all"][0]["id"] == "openrouter"
    model = directory["all"][0]["models"]["stealth/ox-alpha"]
    assert model["providerID"] == "openrouter"
    assert model["variants"]["high"]["reasoning"]["effort"] == "high"


def test_as_provider_directory_keeps_engine_providers_and_fills_connected():
    directory = as_provider_directory(
        {
            "all": [
                {
                    "id": "zhipuai",
                    "name": "Zhipu",
                    "models": {
                        "glm-5": {
                            "id": "glm-5",
                            "providerID": "zhipuai",
                            "name": "GLM-5",
                            "variants": {"medium": {"reasoningEffort": "medium"}},
                        }
                    },
                }
            ],
            "connected": [],
        }
    )
    assert directory["connected"] == ["zhipuai"]
    assert directory["all"][0]["models"]["glm-5"]["variants"]["medium"]["reasoningEffort"] == "medium"


def test_letter_budget_covers_god_tool_hops():
    assert MAX_HOPS >= 24
    timeout = (post_letter.__kwdefaults__ or {}).get("timeout")
    assert timeout is not None and timeout >= 600


def test_speech_text_round_trips_through_the_ask_letter():
    """The read-aloud digest survives the Fora-side codec."""
    rid = mint_runtime_id()
    ask = parse_letter(
        make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "public_text", "text": "## Full output"}, {"kind": "done"}],
            public_text="## Full output",
            speech_text="Full output, said plainly.",
        )
    )
    assert ask["public_text"] == "## Full output"
    assert ask["speech_text"] == "Full output, said plainly."


def test_speech_text_defaults_to_empty_string():
    rid = mint_runtime_id()
    ask = parse_letter(
        make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "done"}],
            public_text="ok",
        )
    )
    assert ask["speech_text"] == ""


def test_fulfill_run_tools_calls_host_executor():
    rid = mint_runtime_id()
    ask = make_ask(
        agent_id="forge",
        harness_id="fora",
        runtime_id=rid,
        asks=[{"kind": "run_tool", "call_id": "c1", "name": "echo", "args": {"x": 1}}],
    )
    seen: list[tuple] = []

    def run_tool(name, args):
        seen.append((name, dict(args)))
        return "tool-out"

    results = fulfill_run_tools(ask, run_tool=run_tool)
    assert seen == [("echo", {"x": 1})]
    assert results[0]["ok"] is True
    assert results[0]["output"] == "tool-out"


def test_hung_tool_fails_loudly_after_timeout():
    import time

    start = time.time()
    row = _run_tool_item(
        {"call_id": "c1", "name": "slow", "args": {}},
        lambda _name, _args: (time.sleep(30) or "never"),
        timeout=0.2,
    )
    assert time.time() - start < 5
    assert row["call_id"] == "c1"
    assert row["ok"] is False
    assert "timed out" in str(row["output"])


def test_tool_timeout_resolver_defaults_and_clamps():
    assert resolve_tool_timeout_seconds({}) == 120
    assert resolve_tool_timeout_seconds({"tool_timeout_seconds": 5}) == 15
    assert resolve_tool_timeout_seconds({"tool_timeout_seconds": 9999}) == 600
    assert clamp_tool_timeout_seconds("junk") == 120


def test_exchange_recovers_from_hung_tool():
    import time

    rid = mint_runtime_id()

    def post_fn(_url, letter):
        if letter["latest"]["kind"] == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[{"kind": "run_tool", "call_id": "c1", "name": "slow", "args": {}}],
            )
        body = letter["latest"]["body"]
        assert body["results"][0]["ok"] is False
        assert "timed out" in str(body["results"][0]["output"])
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "done"}],
            public_text="recovered",
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={},
        underway={"process": "chat_turn", "mode": "child"},
        world={"user_text": "go", "tool_timeout_seconds": 15},
        latest={"kind": "user_said", "body": {"text": "go"}},
    )
    start = time.time()
    final = exchange(
        agent_url="http://agent.test",
        brief=brief,
        run_tool=lambda _name, _args: (time.sleep(60) or "never"),
        post_fn=post_fn,
    )
    assert time.time() - start < 40
    assert {item["kind"] for item in final["asks"]} == {"done"}


def test_exchange_sends_tool_finished_after_stub_run_tool():
    rid = mint_runtime_id()
    letters: list[dict] = []

    def post_fn(_url, letter):
        letters.append(letter)
        if letter.get("direction") == "brief" and letter["latest"]["kind"] == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[
                    {
                        "kind": "run_tool",
                        "call_id": "c1",
                        "name": "echo",
                        "args": {"q": "hi"},
                    }
                ],
            )
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "done"}],
            public_text=str(letter["latest"]["body"]["output"]),
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=None,
        who={"user_id": "u"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"user_text": "hi"},
        latest={"kind": "user_said", "body": {"text": "hi"}},
    )
    final = exchange(
        agent_url="http://agent.test",
        brief=brief,
        run_tool=lambda name, args: f"{name}:{args['q']}",
        post_fn=post_fn,
    )
    assert letters[1]["latest"]["kind"] == "tool_finished"
    assert letters[1]["latest"]["body"]["output"] == "echo:hi"
    assert letters[1]["runtime_id"] == rid
    seen: list[list] = []
    letters_seen: list[dict] = []
    exchange(
        agent_url="http://agent.test",
        brief=brief,
        run_tool=lambda name, args: f"{name}:{args['q']}",
        post_fn=post_fn,
        on_tools=seen.append,
        on_letter=letters_seen.append,
    )
    assert seen and seen[0][0]["name"] == "echo"
    assert len(letters_seen) >= 2
    assert final["runtime_id"] == rid
    kinds = {item["kind"] for item in final["asks"]}
    assert "done" in kinds


def test_exchange_fulfills_two_tools_then_stops_on_done():
    rid = mint_runtime_id()
    letters: list[dict] = []

    def post_fn(_url, letter):
        letters.append(letter)
        latest = (letter.get("latest") or {}).get("kind")
        if latest == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[
                    {"kind": "run_tool", "call_id": "c1", "name": "echo", "args": {"q": "a"}},
                    {"kind": "run_tool", "call_id": "c2", "name": "echo", "args": {"q": "b"}},
                ],
            )
        results = letter["latest"]["body"]["results"]
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "public_text", "text": "both"}, {"kind": "done"}],
            public_text="both",
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=None,
        who={"user_id": "u"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"user_text": "hi"},
        latest={"kind": "user_said", "body": {"text": "hi"}},
    )
    final = exchange(
        agent_url="http://agent.test",
        brief=brief,
        run_tool=lambda name, args: f"{name}:{args['q']}",
        post_fn=post_fn,
    )
    tool_posts = [item for item in letters if (item.get("latest") or {}).get("kind") == "tool_finished"]
    got = {
        row["output"]
        for item in tool_posts
        for row in item["latest"]["body"]["results"]
    }
    assert got == {"echo:a", "echo:b"}


def test_exchange_respects_custom_max_hops_and_dont_stop():
    rid = mint_runtime_id()
    hops_count = 0

    def post_fn(_url, letter):
        nonlocal hops_count
        hops_count += 1
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[
                {
                    "kind": "run_tool",
                    "call_id": f"c{hops_count}",
                    "name": "echo",
                    "args": {"count": hops_count},
                }
            ],
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"max_tool_hops": 5},
        latest={"kind": "user_said", "body": {"text": "loop"}},
    )

    ask = exchange(
        agent_url="http://agent",
        brief=brief,
        run_tool=lambda _name, _args: "ok",
        post_fn=post_fn,
    )
    assert ask["asks"][0]["kind"] == "run_tool"
    # 1 initial post + 5 tool hops = 6 posts total
    assert hops_count == 6


def test_exchange_dont_stop_has_no_hop_ceiling():
    rid = mint_runtime_id()
    hops_count = 0
    past_default = 40

    def post_fn(_url, letter):
        nonlocal hops_count
        hops_count += 1
        if hops_count > past_default:
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[{"kind": "done"}],
                public_text="enough",
            )
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[
                {
                    "kind": "run_tool",
                    "call_id": f"c{hops_count}",
                    "name": "echo",
                    "args": {"count": hops_count},
                }
            ],
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u", "project_id": "p", "session_id": "s"},
        underway={"process": "chat_turn", "mode": "child"},
        world={"dont_stop": True},
        latest={"kind": "user_said", "body": {"text": "keep going"}},
    )

    ask = exchange(
        agent_url="http://agent",
        brief=brief,
        run_tool=lambda _name, _args: "ok",
        post_fn=post_fn,
    )
    assert ask["asks"][0]["kind"] == "done"
    assert hops_count == past_default + 1


def test_exchange_delivers_tagged_nodes_independently():
    import time

    rid = mint_runtime_id()
    finished_at: dict[str, float] = {}
    letters: list[dict] = []

    def run_tool(_name, args):
        time.sleep(float(args["delay"]))
        return str(args["who"])

    def post_fn(_url, letter):
        letters.append(letter)
        latest = (letter.get("latest") or {}).get("kind")
        if latest == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[
                    {
                        "kind": "run_tool",
                        "call_id": "n0.0::c1",
                        "name": "echo",
                        "args": {"delay": 0.05, "who": "fast"},
                    },
                    {
                        "kind": "run_tool",
                        "call_id": "n0.1::c1",
                        "name": "echo",
                        "args": {"delay": 0.2, "who": "slow"},
                    },
                ],
            )
        who = letter["latest"]["body"]["results"][0]["output"]
        finished_at[who] = time.time()
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "done"}] if who == "slow" else [{"kind": "public_text", "text": who}],
            public_text=who,
        )

    brief = make_brief(
        harness_id="fora",
        agent_id="forge",
        runtime_id=rid,
        who={"user_id": "u"},
        underway={"process": "chat_turn", "mode": "multi"},
        world={"user_text": "go"},
        latest={"kind": "user_said", "body": {"text": "go"}},
    )
    exchange(
        agent_url="http://agent.test",
        brief=brief,
        run_tool=run_tool,
        post_fn=post_fn,
    )
    tool_posts = [item for item in letters if (item.get("latest") or {}).get("kind") == "tool_finished"]
    assert len(tool_posts) == 2
    assert {item["latest"]["body"]["results"][0]["output"] for item in tool_posts} == {"fast", "slow"}
    assert finished_at["fast"] < finished_at["slow"]


def test_exchange_stops_on_ask_human_without_running_tools():
    rid = mint_runtime_id()
    seen: list[str] = []

    def post_fn(_url, letter):
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[
                {"kind": "ask_human", "title": "Pick", "prompt": "A or B?"},
                {"kind": "run_tool", "call_id": "c1", "name": "echo", "args": {"q": "nope"}},
            ],
        )

    def run_tool(name, args):
        seen.append(name)
        return "no"

    final = exchange(
        agent_url="http://agent.test",
        brief=make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"user_text": "hi"},
            latest={"kind": "user_said", "body": {"text": "hi"}},
        ),
        run_tool=run_tool,
        post_fn=post_fn,
    )
    assert seen == []


def test_exchange_refresh_world_updates_tool_schemas_on_next_hop():
    rid = mint_runtime_id()
    hops = {"n": 0}
    worlds = []

    def post_fn(_url, letter):
        hops["n"] += 1
        worlds.append(dict((letter.get("world") or {})))
        if hops["n"] == 1:
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[
                    {
                        "kind": "run_tool",
                        "call_id": "c1",
                        "name": "register_tool",
                        "args": {"name": "kit_ping"},
                    }
                ],
            )
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "done"}],
            public_text="registered",
        )

    def refresh_world(world):
        updated = dict(world)
        updated["tool_schemas"] = [
            {"name": "register_tool"},
            {"name": "kit_ping"},
        ]
        return updated

    exchange(
        agent_url="http://agent.test",
        brief=make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "child"},
            world={"tool_schemas": [{"name": "register_tool"}]},
            latest={"kind": "user_said", "body": {"text": "register"}},
        ),
        run_tool=lambda _n, _a: "ok",
        post_fn=post_fn,
        refresh_world=refresh_world,
    )
    assert hops["n"] == 2
    names = [row.get("name") for row in worlds[1].get("tool_schemas") or []]
    assert "kit_ping" in names


def test_speech_to_user_this_turn_joins_every_up_after_the_user_letter():
    greeting = (
        "Hello! I'm ready to help you with your 3D modeling project. "
        "What kind of model, scene, or parametric design are you looking to create or work on today?"
    )
    follow = (
        "To get started on your 3D model, let me know what you'd like to build. "
        "What are you envisioning?"
    )
    runtime = {
        "mail": [
            {"from": "U0", "to": "n0", "text": "hi fora"},
            {"from": "n0", "to": "U0", "text": greeting},
            {"from": "n0", "to": "U0", "text": follow},
        ]
    }
    spoken = speech_to_user_this_turn(runtime)
    assert greeting in spoken
    assert follow in spoken
    assert spoken.index(greeting) < spoken.index(follow)
    # Last-up public_text must expand to both letters.
    assert prefer_full_turn_speech(follow, runtime) == spoken
    assert prefer_full_turn_speech("ok", runtime) == spoken


def test_speech_to_user_this_turn_ignores_previous_turn_mail():
    runtime = {
        "mail": [
            {"from": "U0", "to": "n0", "text": "old hi"},
            {"from": "n0", "to": "U0", "text": "old hello"},
            {"from": "U0", "to": "n0", "text": "hi fora"},
            {"from": "n0", "to": "U0", "text": "fresh reply"},
        ]
    }
    assert speech_to_user_this_turn(runtime) == "fresh reply"
    assert prefer_full_turn_speech("fresh reply", runtime) == "fresh reply"


def test_exchange_keeps_delivering_sibling_tools_after_more_world():
    """A fast node's result may come back as more_world while a sibling's
    tool still runs. That tool must still be delivered, or its node sits in
    `waiting` forever."""
    import time

    rid = mint_runtime_id()
    delivered: list[str] = []

    def run_tool(_name, args):
        time.sleep(float(args["delay"]))
        return str(args["who"])

    def post_fn(_url, letter):
        if (letter.get("latest") or {}).get("kind") == "user_said":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[
                    {"kind": "run_tool", "call_id": "n0.0::c1", "name": "echo", "args": {"delay": 0.02, "who": "fast"}},
                    {"kind": "run_tool", "call_id": "n0.1::c1", "name": "echo", "args": {"delay": 0.3, "who": "slow"}},
                ],
            )
        who = letter["latest"]["body"]["results"][0]["output"]
        delivered.append(who)
        if who == "fast":
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[{"kind": "more_world", "text": "Work is still running in the tree."}],
            )
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "public_text", "text": "all done"}, {"kind": "done"}],
            public_text="all done",
        )

    final = exchange(
        agent_url="http://agent.test",
        brief=make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "multi"},
            world={"user_text": "go"},
            latest={"kind": "user_said", "body": {"text": "go"}},
        ),
        run_tool=run_tool,
        post_fn=post_fn,
    )
    assert delivered == ["fast", "slow"]
    assert final.get("public_text") == "all done"


def test_exchange_stops_posting_once_cancelled():
    import threading
    import time

    rid = mint_runtime_id()
    cancel = threading.Event()
    posts: list[str] = []

    def run_tool(_name, _args):
        time.sleep(0.3)
        return "late"

    def post_fn(_url, letter):
        latest = letter.get("latest") or {}
        posts.append(latest.get("kind"))
        if latest.get("kind") == "you_may_continue":
            assert (latest.get("body") or {}).get("op") == "abort"
            assert letter.get("runtime_id") == rid
            return make_ask(
                agent_id="forge",
                harness_id="fora",
                runtime_id=rid,
                asks=[{"kind": "done"}],
                runtime={"status": "stopped", "nodes": [{"id": "n0", "tokens": 42}]},
                public_text="Stopped.",
            )
        return make_ask(
            agent_id="forge",
            harness_id="fora",
            runtime_id=rid,
            asks=[{"kind": "run_tool", "call_id": "n0::c1", "name": "slow", "args": {}}],
        )

    threading.Timer(0.05, cancel.set).start()
    t0 = time.time()
    final = exchange(
        agent_url="http://agent.test",
        brief=make_brief(
            harness_id="fora",
            agent_id="forge",
            runtime_id=rid,
            who={},
            underway={"process": "chat_turn", "mode": "single"},
            world={"user_text": "go"},
            latest={"kind": "user_said", "body": {"text": "go"}},
        ),
        run_tool=run_tool,
        post_fn=post_fn,
        cancel_event=cancel,
    )
    # No tool results after stop; the tree is told to abort instead, and the
    # settled tree (with its token usage) is what the exchange hands back.
    assert posts == ["user_said", "you_may_continue"]
    assert final["runtime"]["nodes"][0]["tokens"] == 42
    assert time.time() - t0 < 1.0


def test_cap_tool_output_bounds_huge_results_only():
    from harness.fora.host_adapter import TOOL_OUTPUT_POST_CAP, cap_tool_output

    assert cap_tool_output("small") == "small"
    assert cap_tool_output({"stdout": "ok"}) == {"stdout": "ok"}
    huge = cap_tool_output("x" * (TOOL_OUTPUT_POST_CAP * 10))
    assert len(huge) < TOOL_OUTPUT_POST_CAP + 200
    capped = cap_tool_output({"stdout": "y" * 5_000_000, "exit_code": 0})
    assert capped["exit_code"] == 0
    assert len(capped["stdout"]) < TOOL_OUTPUT_POST_CAP + 200
