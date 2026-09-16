"""Project doc fields riding the brief: instructions / goals / work-state."""

from __future__ import annotations

from typing import Any

from harness.fora.backend.services.agent_service import resolve_project_doc_fields


def _state(**overrides: Any) -> dict:
    state: dict[str, Any] = {}
    state.update(overrides)
    return state


def test_living_state_wins_over_profile_and_override() -> None:
    out = resolve_project_doc_fields(
        _state(
            project_instructions="Model-updated instructions.",
            project_goals="Current goal set.",
            work_state="Left off mid-slice.",
        ),
        profile_instructions="Seeded conventions.",
        ctx_instructions="Session override.",
    )
    assert out == {
        "project_instructions": "Model-updated instructions.",
        "project_goals": "Current goal set.",
        "work_state": "Left off mid-slice.",
    }


def test_profile_seed_used_when_state_has_no_docs() -> None:
    out = resolve_project_doc_fields(
        _state(),
        profile_instructions="Seeded conventions.",
        ctx_instructions="Session override.",
    )
    assert out == {
        "project_instructions": "Seeded conventions.",
        "project_goals": "",
        "work_state": "",
    }


def test_session_override_used_as_last_resort() -> None:
    out = resolve_project_doc_fields(
        _state(),
        profile_instructions="",
        ctx_instructions="Session override.",
    )
    assert out["project_instructions"] == "Session override."
    assert out["project_goals"] == ""
    assert out["work_state"] == ""


def test_blank_state_values_fall_through_to_lower_sources() -> None:
    out = resolve_project_doc_fields(
        _state(project_instructions="   ", project_goals=None),
        profile_instructions="Seeded conventions.",
        ctx_instructions="",
    )
    assert out["project_instructions"] == "Seeded conventions."
    assert out["project_goals"] == ""


from harness.fora.backend.services.agent_service import build_abilities_note


def test_abilities_note_reports_active_modes_and_doc_tool() -> None:
    note = build_abilities_note(dont_stop=True, self_read=True)
    assert "Don't Stop" in note
    assert "no ceilings" in note
    assert "self_read" in note
    assert "AGENTS.md" in note
    assert "update_focus_instructions" in note
    assert "project_goals" in note
    assert "work_state" in note


def test_abilities_note_lists_mentionable_skills() -> None:
    note = build_abilities_note(
        enabled_skills=[
            {"name": "whatif", "trigger_description": "petition a strange idea upward"},
            {"name": "glancing", "trigger_description": ""},
        ],
    )
    assert "#whatif" in note
    assert "petition a strange idea upward" in note
    assert "#glancing" in note
    # builtins always appear even without project rows
    plain = build_abilities_note(dont_stop=True)
    assert "#whatif" in plain


def test_abilities_note_lists_enabled_plugins_without_mention() -> None:
    note = build_abilities_note(
        enabled_plugins=[
            {"id": "github", "name": "GitHub"},
            {"id": "figma", "name": "Figma"},
            {"id": "sentry", "name": "Sentry"},
            {"id": "base-loop", "name": "Loop"},
        ]
    )
    assert "Plugin #github is ON" in note
    assert "Plugin #figma is ON" in note
    assert "never ask the human" in note.lower()
    assert "figma_get_comments" in note
    assert "Plugin #sentry is ON" in note
    assert "without mentioning them" in note
    assert "base-loop" not in note


def test_abilities_note_figma_status_says_token_is_in_plugins() -> None:
    note = build_abilities_note(
        enabled_plugins=[{"id": "figma", "name": "Figma"}],
        plugin_runtime_status={
            "figma": {
                "token_set": True,
                "bridge_connected": True,
                "file_key": "LiveKey123",
            }
        },
    )
    assert "token=set in Plugins" in note
    assert "bridge=connected" in note
    assert "file=LiveKey123" in note
    assert "never ask the human" in note.lower()


def test_abilities_note_omits_self_read_when_off_and_shows_caps() -> None:
    note = build_abilities_note(
        dont_stop=False, self_read=False, max_tool_hops=24
    )
    assert "self_read" not in note
    assert "24 tool hops" in note
    assert "update_focus_instructions" in note


def test_abilities_note_names_creator_tools_when_on() -> None:
    note = build_abilities_note(
        dont_stop=False, self_read=True, creator_context=True
    )
    assert "read_project" in note
    assert "creator" in note.lower()
    assert "self_read" in note


def test_abilities_note_silent_about_creator_when_off() -> None:
    note = build_abilities_note(
        dont_stop=False, self_read=False, creator_context=False
    )
    assert "read_project" not in note
