"""Creator-home project continuity helpers."""

from __future__ import annotations

from pathlib import Path

from system.kernel.creator_home import (
    append_creator_chat_log,
    creator_bootstrap_prompt_block,
    is_creator_home_project,
    load_project_instructions_template,
)


def test_repo_root_is_julia_not_fora(monkeypatch) -> None:
    from system.kernel.creator_home import repo_root
    from system.kernel.paths import JULIA_ROOT, julia_repo_root, resolve_user_root

    root = repo_root()
    assert root == julia_repo_root()
    assert root == JULIA_ROOT
    assert root.name == "JuLia"
    assert (root / "harness" / "fora").is_dir()
    assert (root / "agent" / "forge").is_dir()
    assert (root / "engine" / "opencode").is_dir()
    # Tests run on a temp JULIA_USER_ROOT (tests/hermetic_env.py): check the
    # default rule, not the live user folder.
    monkeypatch.delenv("JULIA_USER_ROOT", raising=False)
    assert resolve_user_root() == root / "user"
    assert resolve_user_root() != root / "harness" / "fora" / "user"
    assert (root / "user" / "README.md").is_file()


def test_repo_root_prefers_edit_root(tmp_path: Path, monkeypatch) -> None:
    from system.kernel import creator_home as mod

    live = tmp_path / "JuLia"
    live.mkdir()
    monkeypatch.setenv("JULIA_EDIT_ROOT", str(live))
    assert mod.repo_root() == live.resolve()


def test_detects_creator_home_by_title_and_marker() -> None:
    assert is_creator_home_project(title="JuLia")
    assert is_creator_home_project(title="forgefora")
    assert is_creator_home_project(project_instructions="CREATOR_HOME=1\nhello")
    assert is_creator_home_project(state={"creator_home": True})
    assert not is_creator_home_project(title="Random App")


def test_instructions_template_has_marker() -> None:
    text = load_project_instructions_template()
    assert "CREATOR_HOME=1" in text
    assert "creator/ourmemory.md" in text


def test_bootstrap_and_chat_log(tmp_path: Path, monkeypatch) -> None:
    # Point creator root at a temp tree by monkeypatching repo_root side effects
    # via creator_root used inside helpers — append uses creator_root().
    from system.kernel import creator_home as mod

    fake_root = tmp_path / "repo"
    creator = fake_root / "creator"
    (creator / "memory" / "chat-log").mkdir(parents=True)
    (creator / "ourmemory.md").write_text("# Our memory\n- test fact\n", encoding="utf-8")
    (creator / "open-threads.md").write_text("# Open\n- one\n", encoding="utf-8")
    (creator / "PROJECT_INSTRUCTIONS.md").write_text(
        "CREATOR_HOME=1\nDo the work.\n", encoding="utf-8"
    )

    monkeypatch.setattr(mod, "repo_root", lambda: fake_root)

    bootstrap = creator_bootstrap_prompt_block()
    assert "CREATOR_HOME_BLOCK" in bootstrap
    assert "test fact" in bootstrap

    path = append_creator_chat_log(
        session_id="s1",
        user_text="what is our plan?",
        assistant_text="JuLia project home.",
        project_id="p1",
        user_id="local-owner",
    )
    assert path is not None
    text = path.read_text(encoding="utf-8")
    assert "what is our plan?" in text
    assert "JuLia project home." in text
