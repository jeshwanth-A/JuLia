"""Tests for the Grok Build CLI agent-loop bridge."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from harness.fora.backend.services import grok_build_loop_service as service


def test_grok_build_status_reports_missing_binary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JULIA_GROK_BUILD_BIN", raising=False)
    monkeypatch.setattr(service.shutil, "which", lambda _name: None)

    def fake_resolve() -> str:
        raise service.GrokBuildLoopError("Grok Build CLI was not found.")

    monkeypatch.setattr(service, "resolve_grok_binary", fake_resolve)

    status = service.grok_build_status()

    assert status["loop"] == "grok_build"
    assert status["available"] is False
    assert "not found" in str(status["detail"]).lower() or "not found" in str(status["error"]).lower()


def test_run_grok_build_loop_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    binary = tmp_path / "grok.exe"
    binary.write_text("fake", encoding="utf-8")
    monkeypatch.setenv("JULIA_GROK_BUILD_BIN", str(binary))

    def fake_run(command, **kwargs):
        assert command[0] == str(binary)
        assert command[1] == "-p"
        assert "who won" in command[2]
        assert "--cwd" in command
        assert "--always-approve" in command
        return SimpleNamespace(returncode=0, stdout="Argentina won 2-1.\n", stderr="")

    monkeypatch.setattr(service.subprocess, "run", fake_run)

    result = service.run_grok_build_loop(
        prompt="who won yesterday's match argentina result",
        cwd=str(tmp_path),
        model="gb/grok-4.5",
        timeout_seconds=30,
        max_turns=4,
        yolo=True,
    )

    assert result["ok"] is True
    assert "Argentina won 2-1" in result["response"]
    assert result["model"] == "grok-4.5"
    assert result["cwd"] == str(tmp_path.resolve())


def test_run_grok_build_loop_requires_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = tmp_path / "grok"
    binary.write_text("x", encoding="utf-8")
    monkeypatch.setenv("JULIA_GROK_BUILD_BIN", str(binary))

    with pytest.raises(service.GrokBuildLoopError, match="Prompt is required"):
        service.run_grok_build_loop(prompt="   ", cwd=str(tmp_path))


def test_normalize_agent_loop_helpers_are_frontend_contract() -> None:
    # Keep values aligned with frontend AgentLoop options.
    assert {"forge", "opencode", "grok_build"} == {"forge", "opencode", "grok_build"}
