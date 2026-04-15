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
SETTINGS_TAB_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "SettingsTab.tsx"
WORKSPACE_SHELL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "WorkspaceShell.tsx"
)
GLOBALS_CSS_PATH = ROOT / "dev" / "frontend" / "src" / "app" / "globals.css"


def test_querybar_supports_internal_and_external_drop_paths() -> None:
    text = QUERY_BAR_PATH.read_text(encoding="utf-8")
    assert "readContextDragPayload(event.dataTransfer)" in text
    assert "event.dataTransfer.files.length > 0" in text
    assert "const droppedFiles = Array.from(event.dataTransfer.files ?? []);" in text
    assert 'attachFilesFromInput(droppedFiles, "drop")' in text
    assert "accepted.forEach((file) => {" in text
    assert "attachContextReference(" in text
    assert "withTriggerPrefix(reference.trigger, reference.token)" in text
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


def test_contextpanel_mounts_split_resource_surfaces() -> None:
    text = CONTEXT_PANEL_PATH.read_text(encoding="utf-8")
    assert "const [mountedTabs, setMountedTabs]" in text
    assert "<FilesPanel projectId={currentProjectId} />" in text
    assert "<ProgramsPanel projectId={currentProjectId} />" in text
    assert "<ProjectHubTab />" in text
    assert "<ToolsTab />" in text
    assert "<SettingsTab />" in text
    assert "<ViewsTab />" in text


def test_files_panel_exposes_inline_favorite_controls() -> None:
    text = FILES_PANEL_PATH.read_text(encoding="utf-8")
    assert "toggleFavorite(file.file_id, !file.favorite)" in text
    assert 'title={file.favorite ? "Remove favorite" : "Add favorite"}' in text


def test_context_surfaces_use_preview_and_vision_wording() -> None:
    query_bar = QUERY_BAR_PATH.read_text(encoding="utf-8")
    settings_tab = SETTINGS_TAB_PATH.read_text(encoding="utf-8")
    assert 'label: "Workspace preview"' in query_bar
    assert 'label: "Saved view"' in query_bar
    assert 'label: "Preview"' in query_bar
    assert 'create_vision: "Create vision"' in settings_tab
    assert 'delete_vision: "Delete vision"' in settings_tab


def test_tools_tab_keeps_drag_and_configuration_contracts() -> None:
    text = TOOLS_TAB_PATH.read_text(encoding="utf-8")
    assert "encodeContextDragPayload({" in text
    assert 'fromSection: "tool"' in text
    assert "context-tool-item__controls" in text
    assert "Configure" in text


def test_workspace_shell_keeps_settings_and_store_overlays() -> None:
    text = WORKSPACE_SHELL_PATH.read_text(encoding="utf-8")
    assert 'import { SettingsOverlay } from "./SettingsOverlay";' in text
    assert 'import { StoreOverlay } from "./StoreOverlay";' in text
    assert "<SettingsOverlay />" in text
    assert "<StoreOverlay />" in text

