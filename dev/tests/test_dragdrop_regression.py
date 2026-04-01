from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
QUERY_BAR_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "QueryBar.tsx"
)
FILES_PANEL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "FilesPanel.tsx"
)
CONTEXT_PANEL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "ContextPanel.tsx"
)
TOOLS_TAB_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "ToolsTab.tsx"
WORKSPACE_SHELL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "WorkspaceShell.tsx"
)
GLOBALS_CSS_PATH = ROOT / "dev" / "frontend" / "src" / "app" / "globals.css"


def test_querybar_supports_internal_and_external_drop_paths() -> None:
    text = QUERY_BAR_PATH.read_text(encoding="utf-8")
    assert "readContextDragPayload(event.dataTransfer)" in text
    assert "event.dataTransfer.files.length > 0" in text
    assert "accepted.forEach((file) => {" in text
    assert "attachContextReference(" in text
    assert "@${token} " in text
    assert "Unsupported file type:" in text
    assert "payload.token ?? payload.name" in text


def test_files_panel_exposes_workspace_file_drag_payloads() -> None:
    text = FILES_PANEL_PATH.read_text(encoding="utf-8")
    assert "encodeContextDragPayload({" in text
    assert 'fromSection: "files"' in text
    assert "event.dataTransfer.setData(CONTEXT_FILE_DRAG_MIME, payload)" in text
    assert "draggable" in text


def test_right_rail_headers_wrap_under_resize() -> None:
    text = GLOBALS_CSS_PATH.read_text(encoding="utf-8")
    assert ".context-resource-note {" in text
    assert "flex-wrap: wrap;" in text
    assert ".context-tool-collection-header {" in text
    assert ".context-tool-item__controls {" in text


def test_contextpanel_retains_section_move_and_file_drop_paths() -> None:
    text = CONTEXT_PANEL_PATH.read_text(encoding="utf-8")
    assert "const handleSectionDrop = useCallback(" in text
    assert "hasContextDragPayload(event.dataTransfer)" in text
    assert "if (event.dataTransfer.files.length > 0)" in text
    assert "applyToSection(sourceSection" in text
    assert "applyToSection(targetSection" in text
    assert "MAX_ATTACHMENT_BYTES" in text
    assert "context-upload-queue" in text
    assert "context-preview-overlay" in text


def test_contextpanel_favorites_are_only_set_from_context_menu() -> None:
    text = CONTEXT_PANEL_PATH.read_text(encoding="utf-8")
    assert "Add to favorites" in text
    assert "Remove favorite" in text
    assert 'title={isFavorite ? "Unpin" : "Pin"}' not in text


def test_context_surfaces_use_preview_and_vision_wording() -> None:
    context_panel = CONTEXT_PANEL_PATH.read_text(encoding="utf-8")
    tools_tab = TOOLS_TAB_PATH.read_text(encoding="utf-8")
    assert "Visions" in context_panel
    assert "Visions" in tools_tab
    assert 'title="Add vision file"' in tools_tab
    assert "No visions yet." in tools_tab
    assert "Visions (Assets)" not in tools_tab
    assert "No assets yet." not in tools_tab


def test_contextpanel_sanitizes_persisted_context_files() -> None:
    text = CONTEXT_PANEL_PATH.read_text(encoding="utf-8")
    assert "sanitizePersistedFiles(parsed.visionFiles.filter(isContextFile))" in text
    assert "sanitizePersistedFiles(parsed.files.filter(isContextFile))" in text


def test_overlay_exposes_parameter_and_drawing_tools() -> None:
    text = WORKSPACE_SHELL_PATH.read_text(encoding="utf-8")
    assert "julia:add-vagueness-file" in text
    assert "Save to Vagueness" in text
    assert "Model parameters" in text
    assert "updateModelParams" in text

