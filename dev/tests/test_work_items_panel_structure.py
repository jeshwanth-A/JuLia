from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent
WORK_ITEMS_PANEL_PATH = (
    ROOT
    / "dev"
    / "frontend"
    / "src"
    / "components"
    / "workspace"
    / "sidebar"
    / "WorkItemsPanel.tsx"
)
API_PATH = ROOT / "dev" / "frontend" / "src" / "lib" / "api.ts"
WORK_ITEM_SCOPE_PATH = ROOT / "dev" / "frontend" / "src" / "lib" / "workItemScope.ts"


def test_work_items_panel_passes_project_scope_to_delete_calls() -> None:
    text = WORK_ITEMS_PANEL_PATH.read_text(encoding="utf-8")
    assert "deleteWorkItem(id, { projectId: currentProjectId })" in text


def test_delete_work_item_api_supports_project_scoping() -> None:
    text = API_PATH.read_text(encoding="utf-8")
    assert "options?: { projectId?: string | null }" in text
    assert 'params.set("project_id", options.projectId);' in text


def test_work_item_scope_prefers_explicit_project_id_before_storage_ref() -> None:
    text = WORK_ITEM_SCOPE_PATH.read_text(encoding="utf-8")
    assert 'Pick<WorkItemRecord, "project_id" | "storage_ref">' in text
    assert "const explicitProjectId = normalizeProjectId(item.project_id);" in text
    assert "if (explicitProjectId) {" in text
