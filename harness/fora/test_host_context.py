"""Composer model token + tool scope on the shipped host helpers."""

import pytest

from harness.fora.host_context import (
    SELF_MODEL_TOKEN,
    bind_tool_scope,
    compact_tool_schemas,
    ensure_self_read_allowed,
    gate_self_read_schemas,
    letter_tool_kit,
    letter_wait_seconds,
    resolve_auto_compact_percent,
    resolve_complete_timeout_seconds,
    resolve_dont_stop,
    resolve_max_nodes,
    resolve_max_pulses,
    resolve_max_tool_hops,
    resolve_model_availability,
    resolve_model_token,
    resolve_response_surface,
    resolve_self_read,
    resolve_thinking,
    resolve_tool_schemas,
    resolve_unlimited_kit,
)


def test_resolve_model_token_reads_composer_overrides():
    token = resolve_model_token(
        {
            "session_overrides": {"selected_model_token": "cp/grok-4.5"},
            "model": "openai/gpt-5",
        }
    )
    assert token == "cp/grok-4.5"


def test_resolve_model_token_reads_captured_turn_context():
    token = resolve_model_token(
        {
            "forge_captured_turn_context_v1": {
                "selected_model_token": "gb/grok-4.5",
            }
        }
    )
    assert token == "gb/grok-4.5"


def test_resolve_thinking_and_availability_and_surface():
    ctx = {
        "thinking": "high",
        "response_surface_mode": "simple",
        "model_availability": {
            "parent": ["cp/grok-4.6"],
            "child": ["cp/gemini-3.7-flash-high"],
            "parent_when": {"cp/grok-4.6": "planning"},
        },
    }
    assert resolve_thinking(ctx) == "high"
    assert resolve_response_surface(ctx) == "simple"
    availability = resolve_model_availability(ctx)
    assert availability["parent"] == ["cp/grok-4.6"]
    assert availability["parent_specializations"]["cp/grok-4.6"] == "planning"


def test_resolve_model_availability_empty_is_self():
    empty = resolve_model_availability({})
    assert empty["parent"] == [SELF_MODEL_TOKEN]
    assert empty["child"] == [SELF_MODEL_TOKEN]
    mixed = resolve_model_availability(
        {
            "model_availability": {
                "parent": ["self", "cp/grok-4.6"],
                "child": ["__none__"],
            }
        }
    )
    assert mixed["parent"] == [SELF_MODEL_TOKEN, "cp/grok-4.6"]
    assert mixed["child"] == [SELF_MODEL_TOKEN]


def test_resolve_complete_timeout_defaults_to_five_minutes():
    assert resolve_complete_timeout_seconds({}) == 300
    assert resolve_complete_timeout_seconds({"complete_timeout_seconds": 180}) == 180
    assert resolve_complete_timeout_seconds(
        {"session_overrides": {"complete_timeout_seconds": 600}}
    ) == 600
    assert resolve_complete_timeout_seconds({"complete_timeout_seconds": 12}) == 60
    assert resolve_complete_timeout_seconds({"complete_timeout_seconds": 9999}) == 600
    assert letter_wait_seconds(300) == 600
    assert letter_wait_seconds(600) == 630
    assert resolve_auto_compact_percent({}) == 80
    assert resolve_auto_compact_percent({"auto_compact_percent": 70}) == 70
    assert resolve_auto_compact_percent({"auto_compact_percent": 12}) == 50
    assert resolve_auto_compact_percent({"auto_compact_percent": 200}) == 95


def test_resolve_dont_stop_and_caps():
    assert resolve_dont_stop({}) is False
    assert resolve_max_tool_hops({}) == 24
    assert resolve_max_pulses({}) == 24
    assert resolve_max_nodes({}) == 16

    # Custom caps when dont_stop is off
    assert resolve_max_tool_hops({"max_tool_hops": 48}) == 48
    assert resolve_max_pulses({"max_pulses": 96}) == 96
    assert resolve_max_nodes({"max_nodes": 32}) == 32

    # Uncapped when dont_stop is true — no numeric ceiling
    uncapped = {"dont_stop": True}
    assert resolve_dont_stop(uncapped) is True
    assert resolve_max_tool_hops(uncapped) is None
    assert resolve_max_pulses(uncapped) is None
    assert resolve_max_nodes(uncapped) is None

    # Overrides nested
    assert resolve_dont_stop({"session_overrides": {"no_caps": True}}) is True
    assert resolve_max_tool_hops({"session_overrides": {"dont_stop": True}}) is None

    # Ultimate is the same uncap — no leftover 10k ceiling
    ultimate = {"ultimate_access": True, "max_tool_hops": 24}
    assert resolve_dont_stop(ultimate) is True
    assert resolve_max_tool_hops(ultimate) is None
    assert resolve_max_pulses(ultimate) is None
    assert resolve_max_nodes(ultimate) is None


def test_compact_tool_schemas_keeps_crud_and_files_first():
    rows = compact_tool_schemas(
        [
            {"name": "web_search", "description": "search the web"},
            {
                "name": "create_item",
                "description": "create item",
                "input_schema": {"properties": {"title": {}, "content": {}}},
            },
            {"name": "write_file", "description": "write a file"},
            {"name": "obscure_helper", "description": "other"},
        ]
    )
    names = [row["name"] for row in rows]
    assert names.index("write_file") < names.index("create_item")
    assert names.index("create_item") < names.index("web_search")
    assert "obscure_helper" in names


def test_compact_tool_schemas_drops_inventory_when_work_tools_exist():
    rows = compact_tool_schemas(
        [
            {"name": "list_files", "description": "inventory"},
            {"name": "summarize_files", "description": "summarize"},
            {"name": "search_code", "description": "search code"},
            {"name": "search_replace", "description": "edit hunk"},
            {"name": "list_items_v2", "description": "list items"},
        ]
    )
    names = [row["name"] for row in rows]
    assert names[0] == "search_code"
    assert "search_replace" in names
    assert "list_items_v2" in names
    assert "list_files" not in names
    assert "summarize_files" not in names


def test_letter_kit_keeps_create_tools_and_item_list():
    rows = letter_tool_kit(
        [
            {"name": "write_file", "description": "w"},
            {"name": "register_tool", "description": "r"},
            {"name": "test_tool", "description": "t"},
            {"name": "list_items_v2", "description": "l"},
            {"name": "summarize_files", "description": "noise"},
            {"name": "search_store", "description": "store"},
        ],
        selected_ids=[],
        unlimited=True,
    )
    names = [row["name"] for row in rows]
    assert "register_tool" in names
    assert "test_tool" in names
    assert "list_items_v2" in names
    assert "search_store" in names
    assert "summarize_files" not in names


def test_letter_kit_expands_plugin_token_to_prefixed_tools():
    rows = letter_tool_kit(
        [
            {"name": "write_file"},
            {"name": "github_get_repo", "category": "github"},
            {"name": "github_list_issues", "category": "github"},
            {"name": "figma_get_file", "category": "figma"},
        ],
        selected_ids=["github"],
        unlimited=False,
        limit=1,
    )
    names = [row["name"] for row in rows]
    assert "github_get_repo" in names
    assert "github_list_issues" in names
    assert "figma_get_file" not in names


def test_letter_kit_holds_enabled_plugin_tools_without_mention():
    filler = [{"name": f"noise_{index}"} for index in range(30)]
    rows = letter_tool_kit(
        [
            {"name": "write_file"},
            {"name": "github_get_repo", "category": "github"},
            {"name": "sentry_list_issues", "package_id": "sentry"},
        ]
        + filler,
        selected_ids=[],
        plugin_ids=["github", "sentry"],
        unlimited=False,
        limit=1,
    )
    names = [row["name"] for row in rows]
    assert "github_get_repo" in names
    assert "sentry_list_issues" in names


def test_letter_kit_unions_selected_ids():
    rows = letter_tool_kit(
        [
            {"name": "write_file"},
            {"name": "register_tool"},
            {"name": "obscure_helper"},
        ],
        selected_ids=["register_tool", "obscure_helper"],
        unlimited=False,
    )
    names = [row["name"] for row in rows]
    assert "register_tool" in names
    assert "obscure_helper" in names


def test_letter_kit_keeps_create_tools_even_when_capped():
    filler = [{"name": f"write_file"}] + [
        {"name": name} for name in (
            "list_dir",
            "search_code",
            "search_replace",
            "run_script",
            "create_run",
            "list_runs",
            "update_run",
            "start_run",
            "delete_run",
            "create_item",
            "update_item",
            "delete_item",
            "list_drawings",
            "get_drawing",
            "create_drawing",
            "draw_on_drawing",
            "web_search",
            "install_package",
            "read_url",
        )
    ]
    rows = letter_tool_kit(
        filler + [{"name": "register_tool"}, {"name": "test_tool"}],
        unlimited=False,
        limit=20,
    )
    names = [row["name"] for row in rows]
    assert "register_tool" in names
    assert "test_tool" in names


def test_resolve_unlimited_kit_from_create_tools_and_ultimate():
    assert resolve_unlimited_kit({}) is False
    assert resolve_unlimited_kit({"dont_stop": True}) is True
    assert resolve_unlimited_kit({"ultimate_access": True}) is True
    assert resolve_unlimited_kit(
        {"capability_selection": ["use_existing_tools", "create_tools"]}
    ) is True


def test_compact_tool_schemas_keeps_run_lifecycle_tools_available():
    rows = compact_tool_schemas(
        [
            {"name": "create_run", "description": "create"},
            {"name": "list_runs", "description": "list"},
            {"name": "update_run", "description": "update"},
            {"name": "start_run", "description": "start"},
            {"name": "get_run_status", "description": "status"},
            {"name": "delete_run", "description": "delete"},
            {"name": "write_file", "description": "write"},
        ]
    )
    names = [row["name"] for row in rows]
    assert {
        "create_run",
        "list_runs",
        "update_run",
        "start_run",
        "get_run_status",
        "delete_run",
    }.issubset(names)


def test_resolve_tool_schemas_reads_context_and_overrides():
    schemas = resolve_tool_schemas(
        {
            "session_overrides": {
                "tool_schemas": [{"name": "list_items", "description": "list"}]
            }
        }
    )
    assert schemas[0]["name"] == "list_items"


def test_bind_tool_scope_sets_project_and_access():
    scoped = bind_tool_scope(
        {"path": "a.py"},
        project_id="proj-1",
        access_scope="project",
        user_id="u1",
    )
    assert scoped["path"] == "a.py"
    assert scoped["project_id"] == "proj-1"
    assert scoped["access_scope"] == "project"
    assert scoped["user_id"] == "u1"


def test_query_via_agent_uses_composer_token_and_scopes_tools():
    captured: dict = {}

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            captured["run"] = {
                "name": name,
                "args": dict(args or {}),
                "user_id": user_id,
                "project_id": project_id,
                "access_scope": access_scope,
            }
            return "ok"

    def fake_exchange(*, agent_url, brief, run_tool, on_tools=None, **_kwargs):
        captured["brief"] = brief
        run_tool("read_file", {"path": "a.py"})
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_test",
            "runtime": {},
            "asks": [{"kind": "done"}],
            "public_text": "ok",
            "error": None,
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        Dummy()._query_via_agent(
            "hi",
            {
                "user_id": "u1",
                "project_id": "proj-9",
                "access_scope": "project",
                "session_overrides": {
                    "selected_model_token": "nvidia/nemotron",
                    "thinking": "medium",
                    "model_availability": {
                        "parent": ["nvidia/nemotron"],
                        "child": [],
                        "parent_specializations": {"nvidia/nemotron": "planning"},
                    },
                },
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    assert captured["brief"]["world"]["model_token"] == "nvidia/nemotron"
    assert captured["brief"]["world"]["response_surface_mode"] == "simple"
    assert captured["brief"]["world"]["thinking"] == "medium"
    assert captured["brief"]["world"]["complete_timeout_seconds"] == 300
    assert captured["brief"]["world"]["model_availability"]["parent"] == ["nvidia/nemotron"]
    assert (
        captured["brief"]["world"]["model_availability"]["parent_specializations"]["nvidia/nemotron"]
        == "planning"
    )
    assert captured["run"]["project_id"] == "proj-9"
    assert captured["run"]["access_scope"] == "project"
    assert captured["run"]["args"]["project_id"] == "proj-9"
    assert captured["run"]["args"]["access_scope"] == "project"


def test_query_via_agent_returns_irb_and_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            return "ok"

    def fake_exchange(*, agent_url, brief, run_tool, on_tools=None, **_kwargs):
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_wait",
            "runtime": {"nodes": [{"id": "U0"}, {"id": "C0"}]},
            "asks": [{"kind": "ask_human", "title": "Pick", "prompt": "A or B?"}],
            "public_text": "Need a choice",
            "error": None,
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        payload = Dummy()._query_via_agent(
            "hi",
            {
                "user_id": "u1",
                "project_id": "p",
                "session_id": "s",
                "selected_model_token": "cp/gemini-3.7-flash-high",
                "response_surface_mode": "irb",
                "thinking": "high",
                "model_availability": {
                    "parent": ["cp/grok-4.6"],
                    "child": ["cp/gemini-3.7-flash-high"],
                    "parent_specializations": {"cp/grok-4.6": "planning"},
                },
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    assert payload["irb"]["schema"] == "forge_irb_v2"
    assert payload["runtime"]["nodes"]
    assert payload["status"] == "waiting"
    assert payload["via"] == "agent"


def test_query_via_agent_simple_mode_flattens_ask_human_to_text(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            return "ok"

    def fake_exchange(*, agent_url, brief, run_tool, on_tools=None, **_kwargs):
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_simple",
            "runtime": {"nodes": [{"id": "U0"}, {"id": "n0"}]},
            "asks": [{"kind": "ask_human", "title": "Pick", "prompt": "A or B?"}],
            "public_text": "Need a choice",
            "error": None,
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        payload = Dummy()._query_via_agent(
            "hi",
            {
                "user_id": "u1",
                "project_id": "p",
                "session_id": "s",
                "selected_model_token": "cp/gemini-3.7-flash-high",
                "response_surface_mode": "simple",
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    assert not payload.get("irb")
    assert "Need a choice" in payload["public_text"]
    assert "A or B?" in payload["public_text"]
    assert payload["status"] == "complete"


def test_query_via_agent_shows_every_up_this_turn(tmp_path, monkeypatch):
    """Regression: two G0→U0 ups in one turn must both reach chat, not last-up-wins."""
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    greeting = (
        "Hello! I'm ready to help you with your 3D modeling project. "
        "What kind of model, scene, or parametric design are you looking to create or work on today?"
    )
    follow = (
        "To get started on your 3D model, let me know what you'd like to build. "
        "What are you envisioning?"
    )

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            return "ok"

    def fake_exchange(*, agent_url, brief, run_tool, on_tools=None, **_kwargs):
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_two_ups",
            "runtime": {
                "last_public": follow,
                "mail": [
                    {"from": "U0", "to": "n0", "text": "hi fora"},
                    {"from": "n0", "to": "U0", "text": greeting},
                    {"from": "n0", "to": "U0", "text": follow},
                ],
                "activations": [
                    {"from": "U0", "op": "letter", "to": "n0", "text": "hi fora"},
                    {"from": "n0", "op": "up", "to": "U0", "text": greeting},
                    {"from": "n0", "op": "up", "to": "U0", "text": follow},
                ],
            },
            "asks": [{"kind": "ask_human", "title": "Question", "prompt": follow}],
            "public_text": follow,
            "error": None,
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        payload = Dummy()._query_via_agent(
            "hi fora",
            {
                "user_id": "u1",
                "project_id": "p",
                "session_id": "s",
                "selected_model_token": "cp/gemini-3.7-flash-high",
                "response_surface_mode": "simple",
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    public = payload["public_text"]
    assert greeting in public
    assert follow in public
    assert public.index(greeting) < public.index(follow)


def test_query_via_agent_sends_human_answered(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            return "ok"

    def fake_exchange(**kwargs):
        seen["brief"] = kwargs["brief"]
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "runtime_id": "rt_1",
            "runtime": {"nodes": [{"id": "U0"}, {"id": "C0"}]},
            "asks": [{"kind": "done"}],
            "public_text": "thanks",
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = lambda **kw: fake_exchange(**kw)
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        payload = Dummy()._query_via_agent(
            "continue",
            {
                "user_id": "u",
                "project_id": "p",
                "session_id": "s",
                "runtime_id": "rt_1",
                "latest_kind": "human_answered",
                "irb_id": "irb.a",
                "action_type": "continue",
                "state": {"choices": {"x": "1"}},
                "selected_model_token": "cp/gemini-3.7-flash-high",
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    assert seen["brief"]["latest"]["kind"] == "human_answered"
    assert seen["brief"]["runtime_id"] == "rt_1"
    assert payload["public_text"] == "thanks"


def test_query_via_agent_surfaces_blocked_letter(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            return "ok"

    def fake_exchange(**_kwargs):
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_block",
            "runtime": {
                "nodes": [
                    {"id": "U0", "role": "harness", "status": "idle"},
                    {"id": "n0", "role": "god", "status": "error"},
                ]
            },
            "asks": [{"kind": "blocked", "reason": "engine complete failed: timed out"}],
            "public_text": "",
            "error": "engine complete failed: timed out",
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        payload = Dummy()._query_via_agent(
            "Yeah build it",
            {
                "user_id": "u1",
                "project_id": "p",
                "session_id": "s",
                "taskation_mode": "god",
                "selected_model_token": "cp/gemini-3.7-flash-high",
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    assert "timed out" in (payload.get("public_text") or payload.get("response") or "")
    assert payload.get("status") in {"complete", "blocked", "error"}


def test_query_via_agent_injects_runtime_tool_schemas(tmp_path, monkeypatch):
    monkeypatch.setattr("harness.fora.session_runtime.USER_ROOT", tmp_path)
    seen = {}

    class Tools:
        def get_tool_schemas(self, capability_selection=None, execution_mode=None):
            seen["caps"] = capability_selection
            return [
                {
                    "name": "create_item",
                    "description": "create a workspace item",
                    "input_schema": {"properties": {"title": {}, "content": {}}},
                },
                {"name": "write_file", "description": "write a file"},
            ]

    class Dummy:
        def run_tool(self, name, args, *, user_id=None, project_id=None, access_scope=None):
            return "ok"

        def _runtime(self, user_id=None, project_id=None):
            return type("Runtime", (), {"tool_manager": Tools()})()

    def fake_exchange(**kwargs):
        seen["brief"] = kwargs["brief"]
        return {
            "schema": "host_letter_v1",
            "direction": "ask",
            "from": {"kind": "agent", "id": "forge"},
            "to": {"kind": "harness", "id": "fora"},
            "runtime_id": "rt_tools",
            "runtime": {"nodes": [{"id": "U0"}, {"id": "C0"}]},
            "asks": [{"kind": "done"}],
            "public_text": "ok",
        }

    import harness.fora.host_adapter as host_adapter
    from harness.fora.backend.services.agent_service import AgentService

    original = host_adapter.exchange
    host_adapter.exchange = fake_exchange
    try:
        Dummy._query_via_agent = AgentService._query_via_agent
        Dummy._live_letter_tool_schemas = AgentService._live_letter_tool_schemas
        Dummy._lift_create_irb_from_model_text = AgentService._lift_create_irb_from_model_text
        Dummy()._query_via_agent(
            "save a note",
            {
                "user_id": "u1",
                "project_id": "p",
                "session_id": "s",
                "taskation_mode": "parent",
                "capability_selection": ["use_existing_tools"],
                "selected_model_token": "cp/gemini-3.6-flash-high",
                "thinking": "high",
                "complete_timeout_seconds": 180,
            },
            agent_url="http://agent.test",
        )
    finally:
        host_adapter.exchange = original

    names = [row["name"] for row in seen["brief"]["world"]["tool_schemas"]]
    assert "create_item" in names
    assert "write_file" in names
    assert seen["brief"]["underway"]["mode"] == "multi"
    assert seen["brief"]["world"]["thinking"] == "high"
    assert seen["brief"]["world"]["complete_timeout_seconds"] == 180
    assert seen["caps"] == ["use_existing_tools"]


# --- self-read option: resolution, kit gating, execution gate -----------------


def test_resolve_self_read_defaults_off():
    assert resolve_self_read({}) is False
    assert resolve_self_read(None) is False


def test_resolve_self_read_reads_ctx_overrides_and_captured():
    assert resolve_self_read({"self_read": True}) is True
    assert (
        resolve_self_read({"session_overrides": {"self_read": "true"}}) is True
    )
    assert (
        resolve_self_read(
            {"forge_captured_turn_context_v1": {"self_read": True}}
        )
        is True
    )
    assert resolve_self_read({"self_read": False}) is False
    assert (
        resolve_self_read({"session_overrides": {"self_read": "0"}}) is False
    )


def test_letter_kit_ranks_self_read_as_core_when_present():
    schemas = [
        {"name": "list_drawings", "description": "d"},
        {"name": "self_read", "description": "read JuLia internals"},
    ]
    ranked = letter_tool_kit(schemas)
    assert ranked[0]["name"] == "self_read"


def test_gate_self_read_drops_schema_when_off():
    schemas = [
        {"name": "read_file", "description": "project read"},
        {"name": "self_read", "description": "JuLia internals"},
    ]
    gated = gate_self_read_schemas(schemas, {})
    assert [row["name"] for row in gated] == ["read_file"]


def test_gate_self_read_keeps_schema_when_on():
    schemas = [{"name": "self_read", "description": "JuLia internals"}]
    gated = gate_self_read_schemas(schemas, {"self_read": True})
    assert [row["name"] for row in gated] == ["self_read"]


def test_ensure_self_read_allowed_blocks_only_self_read_when_off():
    with pytest.raises(PermissionError):
        ensure_self_read_allowed("self_read", {})

    # Other tools pass even when self-read is off.
    ensure_self_read_allowed("read_file", {})
    # When the toggle is on, self_read passes.
    ensure_self_read_allowed("self_read", {"session_overrides": {"self_read": True}})
