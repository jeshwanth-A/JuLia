from agent.forge.runtime.models import (
    SELF_MODEL_TOKEN,
    format_when_help,
    parse_availability,
    pick_created_model,
    pick_created_thinking,
    selected_role_tokens,
)


def test_parse_availability_reads_when_aliases():
    parsed = parse_availability(
        {
            "parent": ["cp/grok-4.6", "cp/claude-sonnet"],
            "child": ["cp/gemini-3.7-flash-high"],
            "parent_when": {"cp/grok-4.6": "planning"},
            "child_specializations": {"cp/gemini-3.7-flash-high": "implementation"},
        }
    )
    assert parsed["parent"] == ["cp/grok-4.6", "cp/claude-sonnet"]
    assert parsed["parent_specializations"]["cp/grok-4.6"] == "planning"
    assert parsed["child_specializations"]["cp/gemini-3.7-flash-high"] == "implementation"
    help_text = format_when_help(parsed)
    assert "when: planning" in help_text
    assert "when: implementation" in help_text
    assert selected_role_tokens(parsed, "child") == ["cp/gemini-3.7-flash-high"]
    assert selected_role_tokens({"child": ["__none__"]}, "child") == [SELF_MODEL_TOKEN]
    assert selected_role_tokens({}, "child") == [SELF_MODEL_TOKEN]
    assert selected_role_tokens({"child": ["self"]}, "child") == [SELF_MODEL_TOKEN]


def test_pick_created_model_matches_when_note_to_heading():
    availability = {
        "parent": ["cp/grok-4.6", "cp/claude-sonnet"],
        "child": ["cp/gemini-3.7-flash-high", "cp/gpt-5.5"],
        "parent_specializations": {
            "cp/grok-4.6": "planning / coordination",
            "cp/claude-sonnet": "review",
        },
        "child_specializations": {
            "cp/gemini-3.7-flash-high": "implementation",
            "cp/gpt-5.5": "tests",
        },
    }
    assert (
        pick_created_model(
            role="parent",
            heading="Review the architecture",
            requested="",
            availability=availability,
            fallback="cp/query-bar",
        )
        == "cp/claude-sonnet"
    )
    assert (
        pick_created_model(
            role="child",
            heading="implementation of the hero",
            requested="",
            availability=availability,
            fallback="cp/query-bar",
        )
        == "cp/gemini-3.7-flash-high"
    )
    assert (
        pick_created_model(
            role="child",
            heading="misc",
            requested="cp/gpt-5.5",
            availability=availability,
            fallback="cp/query-bar",
        )
        == "cp/gpt-5.5"
    )
    assert (
        pick_created_model(
            role="parent",
            heading="anything",
            requested="",
            availability={"parent": ["__none__"], "child": []},
            fallback="cp/query-bar",
        )
        == "cp/query-bar"
    )


def test_empty_availability_uses_query_bar_for_created_nodes():
    assert (
        pick_created_model(
            role="parent",
            heading="planning",
            requested="cp/claude-sonnet",
            availability={"parent": [], "child": []},
            fallback="cp/query-bar",
        )
        == "cp/query-bar"
    )
    assert (
        pick_created_model(
            role="child",
            heading="implementation",
            requested="cp/gpt-5.5",
            availability={"parent": [], "child": []},
            fallback="cp/query-bar",
        )
        == "cp/query-bar"
    )


def test_self_token_is_query_bar_llm_on_a_new_node():
    mixed = {
        "parent": [SELF_MODEL_TOKEN, "cp/grok-4.6"],
        "child": ["self", "cp/gemini-3.7-flash-high"],
        "parent_specializations": {SELF_MODEL_TOKEN: "same llm as god"},
        "child_specializations": {"self": "same llm as query bar"},
    }
    parsed = parse_availability(mixed)
    assert parsed["parent"][0] == SELF_MODEL_TOKEN
    assert parsed["child"][0] == SELF_MODEL_TOKEN
    assert (
        pick_created_model(
            role="parent",
            heading="anything",
            requested="__self__",
            availability=mixed,
            fallback="cp/gemini-3.7-flash-high",
        )
        == "cp/gemini-3.7-flash-high"
    )
    assert (
        pick_created_model(
            role="parent",
            heading="anything",
            requested="self",
            availability=mixed,
            fallback="cp/gemini-3.7-flash-high",
        )
        == "cp/gemini-3.7-flash-high"
    )
    assert (
        pick_created_model(
            role="child",
            heading="misc",
            requested="cp/gemini-3.7-flash-high",
            availability=mixed,
            fallback="cp/query-bar",
        )
        == "cp/gemini-3.7-flash-high"
    )
    help_text = format_when_help(mixed, fallback="cp/gemini-3.7-flash-high")
    assert "Self (cp/gemini-3.7-flash-high)" in help_text
    assert "not the same node" in help_text
    assert "query-bar LLM and thinking" in help_text
    assert pick_created_thinking(
        role="parent",
        model_token="cp/gemini-3.7-flash-high",
        availability={"parent": [SELF_MODEL_TOKEN], "child": []},
        default_thinking="high",
    ) == "high"
    assert pick_created_thinking(
        role="child",
        model_token="cp/gemini-3.7-flash-high",
        availability={
            "child": [SELF_MODEL_TOKEN],
            "child_specializations": {SELF_MODEL_TOKEN: "[thinking:low] same llm"},
        },
        default_thinking="high",
    ) == "low"
    assert pick_created_thinking(
        role="child",
        model_token="cp/grok-4.6",
        availability={
            "child": ["cp/grok-4.6"],
            "child_specializations": {"cp/grok-4.6": "[thinking:medium] review"},
        },
        default_thinking="high",
    ) == "medium"
