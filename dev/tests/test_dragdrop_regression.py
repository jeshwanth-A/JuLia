from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
QUERY_BAR_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "QueryBar.tsx"
)
QUERY_BAR_CONTROLLER_PATH = (
    ROOT
    / "dev"
    / "frontend"
    / "src"
    / "components"
    / "workspace"
    / "queryBar"
    / "useQueryBarController.ts"
)
FILES_PANEL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "FilesPanel.tsx"
)
CONTEXT_PANEL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "ContextPanel.tsx"
)
TOOLS_TAB_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "ToolsTab.tsx"
SETTINGS_TAB_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "SettingsTab.tsx"
VIEWS_TAB_PATH = ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "ViewsTab.tsx"
WORKSPACE_SHELL_PATH = (
    ROOT / "dev" / "frontend" / "src" / "components" / "workspace" / "WorkspaceShell.tsx"
)
GLOBALS_CSS_PATH = ROOT / "dev" / "frontend" / "src" / "app" / "globals.css"


def test_querybar_supports_internal_and_external_drop_paths() -> None:
    query_bar = QUERY_BAR_PATH.read_text(encoding="utf-8")
    controller = QUERY_BAR_CONTROLLER_PATH.read_text(encoding="utf-8")
    assert "handleDragLeave={query.handleDragLeave}" in query_bar
    assert "handleDragOver={query.handleDragOver}" in query_bar
    assert "handleDrop={query.handleDrop}" in query_bar
    assert "readContextDragPayload(event.dataTransfer)" in controller
    assert "event.dataTransfer.files.length > 0" in controller
    assert "const droppedFiles = Array.from(event.dataTransfer.files ?? []);" in controller
    assert 'attachFilesFromInput(droppedFiles, "drop")' in controller
    assert "accepted.forEach((file) => {" in controller
    assert "attachContextReference(" in controller
    assert "withTriggerPrefix(reference.trigger, reference.token)" in controller
    assert "Unsupported file type:" in controller
    assert "payload.token ?? payload.name" in controller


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
    assert "<ToolsTab />" in text
    assert '<SettingsTab surface="models" />' in text
    assert '<SettingsTab surface="forge" />' in text
    assert "setStoreOverlayOpen(true)" in text
    assert "setSettingsOverlayOpen(true)" in text


def test_files_panel_exposes_favorite_controls() -> None:
    text = FILES_PANEL_PATH.read_text(encoding="utf-8")
    assert "const toggleFavorite = useCallback" in text
    assert "await toggleFavorite(menu.file.file_id, !menu.file.favorite);" in text
    assert 'fileActionMenu.file.favorite ? "Remove favorite" : "Add favorite"' in text


def test_context_surfaces_use_preview_and_vision_wording() -> None:
    settings_tab = SETTINGS_TAB_PATH.read_text(encoding="utf-8")
    views_tab = VIEWS_TAB_PATH.read_text(encoding="utf-8")
    assert "Saved view" in views_tab
    assert "Preview" in views_tab
    assert 'label: "Create visuals and models"' in settings_tab
    assert '"create_vision"' in settings_tab
    assert '"delete_vision"' in settings_tab


def test_tools_tab_keeps_scope_and_configuration_contracts() -> None:
    text = TOOLS_TAB_PATH.read_text(encoding="utf-8")
    assert "const FORGE_SCOPE_ID" in text
    assert "const ALL_SCOPE_ID" in text
    assert 'label: "Forge"' in text
    assert "ALL_PROJECTS_LABEL" in text
    assert "openCreateEditor" in text
    assert "openEditEditor" in text
    assert "handleTestDynamicTool" in text
    assert "handleDeleteDynamicTool" in text


def test_workspace_shell_keeps_settings_and_store_overlays() -> None:
    text = WORKSPACE_SHELL_PATH.read_text(encoding="utf-8")
    assert 'import { SettingsOverlay } from "./SettingsOverlay";' in text
    assert 'import { StoreOverlay } from "./StoreOverlay";' in text
    assert "<SettingsOverlay />" in text
    assert "<StoreOverlay />" in text

