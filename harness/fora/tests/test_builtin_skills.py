"""Builtin skills: shipped markdown, present in every project."""

from __future__ import annotations

from harness.fora.backend.services.agent_service import build_abilities_note
from harness.fora.backend.services.builtin_skills_registry import (
    get_builtin_skill,
    builtin_skill_names,
)
from harness.fora.backend.services.skill_mention_service import resolve_mentions


def test_builtin_skills_ship_whatif_discuss_glancing() -> None:
    names = builtin_skill_names()
    assert "whatif" in names
    assert "discuss" in names
    assert "glancing" in names


def test_get_builtin_skill_shape() -> None:
    skill = get_builtin_skill("whatif")
    assert skill is not None
    assert skill["name"] == "whatif"
    assert skill["enabled"] is True
    assert "Petition Channel" in skill["body"]
    assert get_builtin_skill("nope") is None


def test_abilities_note_lists_builtins_without_project_rows() -> None:
    note = build_abilities_note()
    assert "@whatif" in note
    assert "@discuss" in note
    assert "@glancing" in note


def test_project_row_overrides_builtin_in_note_and_mention() -> None:
    note = build_abilities_note(
        enabled_skills=[{"name": "whatif", "trigger_description": "custom trigger"}]
    )
    # project row wins: its trigger shows, the builtin trigger does not
    assert "custom trigger" in note
    assert "file a strange idea upward for allocation" not in note

    def lookup(name: str):
        rows = {
            "whatif": {"name": "whatif", "enabled": True, "body": "PROJECT BODY"},
        }
        return rows.get(name)

    resolved = resolve_mentions(lookup, "@whatif")
    assert resolved[0][1]["body"] == "PROJECT BODY"


def test_builtin_resolves_on_mention_when_no_project_row() -> None:
    # mirrors memory_service._skill_lookup: project row first, builtin fallback
    def lookup(name: str):
        row = None  # empty project
        if row is not None:
            return row
        return get_builtin_skill(name)

    resolved = resolve_mentions(lookup, "use @discuss please")
    assert [name for name, _ in resolved] == ["discuss"]
    assert "Discussion Mode" in resolved[0][1]["body"]
