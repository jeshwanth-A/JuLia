"""access_scope_binding must always put the previous scope back.

If restoring the runtime budget settings raised, the old code never reached
the lines that restored the access scope and project id, so one turn's
project binding stayed on the shared ToolManager for the next turn.
"""

from __future__ import annotations

import pytest

from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager


def _manager(tmp_path) -> ToolManager:
    return ToolManager(
        working_dir=tmp_path,
        project_id="alpha",
        context_store=ContextStore(root=tmp_path, project_id="alpha"),
    )


def test_scope_is_restored_when_budget_restore_raises(tmp_path, monkeypatch) -> None:
    manager = _manager(tmp_path)
    assert manager._bound_access_scope is None
    assert manager._bound_project_id is None

    def failing_apply(**kwargs):
        raise RuntimeError("budget restore failed")

    monkeypatch.setattr(manager, "apply_runtime_settings", failing_apply)

    with pytest.raises(RuntimeError, match="budget restore failed"):
        with manager.access_scope_binding(access_scope="project", project_id="alpha"):
            assert manager._bound_project_id == "alpha"

    assert manager._bound_access_scope is None
    assert manager._bound_project_id is None
    assert manager._bound_project_settings == {}
    assert manager._bound_budget_policy == {}
