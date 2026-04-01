from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
HOME_PAGE_PATH = ROOT / "dev" / "frontend" / "src" / "app" / "page.tsx"
WORKSPACE_PAGE_PATH = ROOT / "dev" / "frontend" / "src" / "app" / "workspace" / "page.tsx"
WELCOME_PAGE_PATH = ROOT / "dev" / "frontend" / "src" / "app" / "welcome" / "page.tsx"
MIDDLEWARE_PATH = ROOT / "dev" / "frontend" / "middleware.ts"


def test_workspace_route_is_separate_from_landing() -> None:
    home = HOME_PAGE_PATH.read_text(encoding="utf-8")
    workspace = WORKSPACE_PAGE_PATH.read_text(encoding="utf-8")
    assert "Start onboarding" in home
    assert "WorkspaceShell" in workspace


def test_welcome_page_contains_diagnostics_panel() -> None:
    text = WELCOME_PAGE_PATH.read_text(encoding="utf-8")
    assert "DiagnosticsPanel" in text
    assert "Continue to workspace" in text


def test_middleware_marks_public_routes() -> None:
    text = MIDDLEWARE_PATH.read_text(encoding="utf-8")
    assert "PUBLIC_ROUTES" in text
    assert '"/welcome"' in text
    assert 'homeUrl.pathname = "/workspace"' in text

