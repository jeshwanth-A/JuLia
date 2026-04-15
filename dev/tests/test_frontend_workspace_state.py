from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
STATE_CONTEXT_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "WorkspaceStateContext.tsx"
WORKSPACE_SHELL_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "WorkspaceShell.tsx"


def test_workspace_state_context_defines_durable_vs_ephemeral_state() -> None:
    text = STATE_CONTEXT_PATH.read_text(encoding="utf-8")
    assert "DurableWorkspaceState" in text
    assert "WorkspaceState" in text
    assert "ContextPanelTab" in text
    assert "contextTab" in text
    assert "ResourceSubTab" in text
    assert "resourceSubTabToContextTab" in text
    assert "applyOptimistic" in text
    assert "julia-workspace-state-v1" in text
    assert "julia-context-active-tab-v1" in text


def test_workspace_shell_uses_shared_workspace_state_provider() -> None:
    text = WORKSPACE_SHELL_PATH.read_text(encoding="utf-8")
    assert "WorkspaceStateProvider" in text
    assert "useWorkspaceState" in text
    assert "setResourceSubTab" in text
    assert "setContextOpen" in text

