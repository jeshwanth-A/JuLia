"""OpenAI/CLIProxy message normalization for no-assistant-prefill providers."""

from __future__ import annotations

from agents.providers.cliproxy_provider import CliproxyProvider
from agents.providers.openai_provider import ensure_messages_end_with_user


def test_ensure_messages_end_with_user_already_user() -> None:
    messages = [
        {"role": "system", "content": "You are Forge."},
        {"role": "user", "content": "hi"},
    ]
    out = ensure_messages_end_with_user(messages)
    assert out[-1]["role"] == "user"
    assert out[-1]["content"] == "hi"


def test_ensure_messages_end_with_user_trailing_assistant() -> None:
    messages = [
        {"role": "user", "content": "write a file"},
        {"role": "assistant", "content": "I will write it now."},
    ]
    out = ensure_messages_end_with_user(messages)
    assert out[-1]["role"] == "user"
    assert "I will write it now" in out[-1]["content"]
    assert "Respond to the user now" in out[-1]["content"]


def test_ensure_messages_end_with_user_trailing_system_tool_results() -> None:
    messages = [
        {"role": "user", "content": "list files"},
        {"role": "assistant", "content": "checking"},
        {"role": "system", "content": "TOOL_RESULTS: []"},
    ]
    out = ensure_messages_end_with_user(messages)
    assert out[-1]["role"] == "user"
    assert "TOOL_RESULTS" in out[-1]["content"]
    assert str(out[-1]["role"]) == "user"


def test_mid_system_not_dropped_leaving_assistant_last() -> None:
    """CLIProxy/Vertex often strip mid system rows; that used to expose assistant last."""
    messages = [
        {"role": "system", "content": "You are Forge."},
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
        {"role": "system", "content": "TOOL_RESULTS: {\"ok\": true}"},
    ]
    out = ensure_messages_end_with_user(messages)
    assert out[0]["role"] == "system"
    assert out[-1]["role"] == "user"
    assert "TOOL_RESULTS" in out[-1]["content"]
    # No trailing assistant.
    assert out[-1]["role"] != "assistant"


def test_empty_assistant_rows_are_stripped() -> None:
    """Vertex rejects empty assistant messages even when last role is user."""
    messages = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": ""},
        {"role": "assistant", "content": "   "},
        {"role": "user", "content": "ok?"},
    ]
    out = ensure_messages_end_with_user(messages)
    assert [m["role"] for m in out] == ["user", "user"] or (
        out[-1]["role"] == "user" and all(m.get("role") != "assistant" for m in out)
    )
    assert out[-1]["content"]


def test_cliproxy_safe_messages_strip_protocol_punt_and_end_user() -> None:
    provider = CliproxyProvider(settings_getter=lambda _key, default=None: default)
    messages = [
        {"role": "system", "content": "You are Forge."},
        {"role": "user", "content": "write reports/fix.md"},
        {
            "role": "assistant",
            "content": (
                "I'm still Forge with Jashu in JuLia. The tool-call format slipped; "
                "try that once more and I'll continue here."
            ),
        },
        {"role": "user", "content": "do it"},
    ]
    out = provider._cliproxy_safe_messages(messages)
    assert out[-1]["role"] == "user"
    joined = "\n".join(str(m.get("content") or "") for m in out)
    assert "format slipped" not in joined.lower()
    assert any(m.get("role") == "user" and "do it" in str(m.get("content") or "") for m in out)


def test_protocol_recovery_text_never_tells_user_format_slipped() -> None:
    from harness.fora.backend.services.agent_service import AgentService

    text = AgentService._protocol_recovery_text(
        {
            "project_title": "JuLia",
            "creator_name": "Jashu",
            "workspace_path": r"C:\Users\jeshw\Downloads\dev\JuLia",
        },
        failure={"kind": "missing_tool_calls"},
        existing_public=(
            "I'm still Forge with Jashu in JuLia. The tool-call format slipped; "
            "try that once more and I'll continue here."
        ),
    )
    assert text.startswith("I'm still Forge with Jashu in JuLia")
    assert "format slipped" not in text.lower()
    assert "try that once more" not in text.lower()
    assert "workspace tools" in text.lower() or "retries" in text.lower()


def test_protocol_recovery_text_keeps_clean_react_loop_message() -> None:
    from harness.fora.backend.services.agent_service import AgentService

    clean = (
        "I couldn't write the file this turn — the model never emitted a valid "
        "write tool call after retries."
    )
    text = AgentService._protocol_recovery_text(
        {"project_title": "JuLia", "creator_name": "Jashu"},
        failure={"kind": "missing_tool_calls"},
        existing_public=clean,
    )
    assert "I'm still Forge with Jashu in JuLia" in text
    assert "couldn't write the file" in text.lower()
    assert "format slipped" not in text.lower()
