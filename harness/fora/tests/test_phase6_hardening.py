from __future__ import annotations

import json
from pathlib import Path

import pytest

from system import RUNTIME_SCHEMA_NAMES_V1
from system.kernel import paths as kernel_paths
from system.storage.context_store import ContextStore
from tools.runtime.tool_manager import ToolManager
from views import ViewManager


def _patch_kernel_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> dict[str, Path]:
    project_root = tmp_path / "project"
    system_root = project_root / "system"
    packages_root = system_root / "packages"
    user_root = project_root / "user"
    profiles_root = user_root / "profiles"
    local_profile_root = profiles_root / kernel_paths.PROFILE_ID
    settings_root = local_profile_root / "settings"
    sessions_root = local_profile_root / "sessions"
    files_root = local_profile_root / "files"
    visions_root = local_profile_root / "visions"
    state_root = local_profile_root / "state"
    logs_root = local_profile_root / "logs"
    cache_root = local_profile_root / "cache"
    views_root = state_root / "views"
    artifacts_root = state_root / "artifacts"
    action_logs_root = logs_root / "actions"
    workspace_data_root = project_root / "workspace_data"
    mapping = {
        "PROJECT_ROOT": project_root,
        "SYSTEM_ROOT": system_root,
        "PACKAGES_ROOT": packages_root,
        "PACKAGES_INSTALLED_ROOT": packages_root / "installed",
        "PACKAGES_AVAILABLE_ROOT": packages_root / "available",
        "PACKAGES_MANIFESTS_ROOT": packages_root / "manifests",
        "USER_ROOT": user_root,
        "ACTIVE_PROFILE_FILE": user_root / "active_profile.json",
        "PROFILES_ROOT": profiles_root,
        "LOCAL_PROFILE_ROOT": local_profile_root,
        "USER_SETTINGS_ROOT": settings_root,
        "USER_SESSIONS_ROOT": sessions_root,
        "USER_FILES_ROOT": files_root,
        "USER_VISIONS_ROOT": visions_root,
        "USER_STATE_ROOT": state_root,
        "USER_LOGS_ROOT": logs_root,
        "USER_CACHE_ROOT": cache_root,
        "USER_VIEWS_ROOT": views_root,
        "USER_ARTIFACTS_ROOT": artifacts_root,
        "USER_ACTION_LOGS_ROOT": action_logs_root,
        "WORKSPACE_DATA_ROOT": workspace_data_root,
        "WORKSPACE_MIGRATION_SENTINEL": state_root
        / "workspace-data-migration-v1.json",
    }
    for name, value in mapping.items():
        monkeypatch.setattr(kernel_paths, name, value)
    return mapping


def test_phase6_workspace_migration_is_idempotent_and_preserves_legacy_entries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    roots = _patch_kernel_paths(monkeypatch, tmp_path)
    workspace_data_root = roots["WORKSPACE_DATA_ROOT"]
    (workspace_data_root / "exports").mkdir(parents=True, exist_ok=True)
    (workspace_data_root / "visions").mkdir(parents=True, exist_ok=True)
    (workspace_data_root / "settings.json").write_text("{}", encoding="utf-8")
    (workspace_data_root / "exports" / "result.txt").write_text(
        "export payload",
        encoding="utf-8",
    )
    (workspace_data_root / "visions" / "legacy.png").write_bytes(b"png")
    (workspace_data_root / "notes.md").write_text("legacy notes", encoding="utf-8")

    first = kernel_paths.migrate_workspace_data_once()
    second = kernel_paths.migrate_workspace_data_once()

    assert first == second
    assert first["version"] == 1
    assert first["status"] == "migrated"
    assert roots["WORKSPACE_MIGRATION_SENTINEL"].exists()
    assert (roots["USER_SETTINGS_ROOT"] / "settings.json").exists()
    assert (roots["USER_SESSIONS_ROOT"] / "exports" / "result.txt").exists()
    assert (roots["USER_VISIONS_ROOT"] / "legacy.png").exists()
    assert (roots["USER_STATE_ROOT"] / "legacy" / "notes.md").exists()


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("{not-json", "not valid JSON"),
        (
            json.dumps({"version": 2, "status": "migrated", "operations": []}),
            "version must be 1",
        ),
        (
            json.dumps({"version": 1, "status": "broken", "operations": []}),
            "invalid status",
        ),
    ],
)
def test_phase6_workspace_migration_rejects_invalid_cached_sentinel(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    payload: str,
    message: str,
) -> None:
    roots = _patch_kernel_paths(monkeypatch, tmp_path)
    kernel_paths.ensure_canonical_roots()
    roots["WORKSPACE_MIGRATION_SENTINEL"].write_text(payload, encoding="utf-8")

    with pytest.raises(RuntimeError, match=message):
        kernel_paths.migrate_workspace_data_once()


def test_phase6_output_truth_confirmation_and_attachment_contracts_are_stable(
    tmp_path: Path,
) -> None:
    store = ContextStore(root=tmp_path)
    manager = ToolManager(working_dir=tmp_path, context_store=store)

    capability = manager.get_capability_matrix(surface="api_runtime")
    truth_contract = capability["output_truth_contract"]
    assert truth_contract == {
        "requires_durable_write_or_metadata_commit": True,
        "requires_machine_readable_record": True,
        "requires_storage_reference": True,
        "requires_output_type": True,
        "requires_action_log_entry": True,
    }
    assert (
        capability["confirmation_policy_schema"]
        == RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"]
    )
    attachment_contract = capability["ui_exposure"]["attachment_contract"]
    assert attachment_contract["files"]["drag_drop"] is True
    assert attachment_contract["visions"]["query_bar_attach"] is True
    assert attachment_contract["tools"]["drag_drop"] is False
    assert attachment_contract["tools"]["reference_only"] is True

    policy = manager.get_confirmation_policy()
    destructive_rule = next(
        rule
        for rule in policy["rules"]
        if rule["surface"] == "destructive_or_external"
    )
    assert destructive_rule["confirmation_rule"] == "ask_user"
    assert destructive_rule["risk_level"] == "high"
    assert policy["destructive_boundary_requires_confirmation"] is True

    result = manager.execute(
        "write_file",
        {"path": str(tmp_path / "phase6-proof.txt"), "content": "phase6"},
    )
    assert result["_truth"]["output_type"] == "file"
    assert result["_truth"]["durable_write"] is True
    assert result["_truth"]["machine_recorded"] is True
    assert result["_truth"]["storage_ref"]
    assert result["_truth"]["record_refs"]
    assert result["_truth"]["action_log_id"]
    assert result["_truth"]["action_log_ref"]
    action_log = store.get_action_log(result["_action_log"]["action_id"])
    assert action_log is not None
    assert action_log.to_dict()["schema"] == RUNTIME_SCHEMA_NAMES_V1["action_log"]
    assert action_log.output["output_type"] == "file"
    assert action_log.confirmation["schema"] == policy["schema"]
    assert action_log.confirmation["policy_id"] == policy["policy_id"]


def test_phase6_runtime_records_preserve_boundaries_and_state_sync(
    tmp_path: Path,
) -> None:
    store = ContextStore(root=tmp_path)
    file_record = store.create_file(
        filename="notes\\phase6-spec.txt",
        content="phase6 spec",
        source="write_file",
        title="Phase 6 spec",
        source_tool_name="write_file",
    )
    initial_action = store.create_action_log(
        tool_name="write_file",
        output={"output_type": "file", "durable_write": True},
    )
    promoted = store.promote_file_to_vision(file_record.file_id, title="Phase 6 vision")
    promoted_again = store.promote_file_to_vision(
        file_record.file_id,
        title="Phase 6 vision updated",
        favorite=True,
    )
    work_item = store.create_work_item(
        title="Phase 6 deliverable",
        kind="assistant_response",
        content="Kept object boundaries intact.",
        related_vision_ids=[promoted.id],
        related_file_ids=[file_record.file_id],
        related_tool_ids=["write_file"],
        related_action_ids=[initial_action.action_id],
    )

    manager = ViewManager()
    manager.apply_view_state(
        {
            "name": "Phase 6 View",
            "layout": {"split_ratio": 0.33},
            "panels": {"context": {"visible": False}},
            "sidebar": {"active_tab": "settings"},
            "transient": {"selection_ids": ["edge-7"], "is_resizing": True},
        },
        actor="system",
        activate=True,
        commit_template=False,
    )
    snapshot = manager.capture_active_view_state(include_transient=True)
    saved_view = store.save_view(
        name="Phase 6 View",
        state=manager.normalize_persistent_state(snapshot["view"]),
        view_type="PERSPECTIVE",
        settings_snapshot=manager.get_settings_snapshot(),
        persistence_scope=manager.get_persistence_scope(),
    )

    reloaded = ContextStore(root=tmp_path)
    reloaded_file = reloaded.get_file_record(file_record.file_id)
    reloaded_vision = reloaded.get_vision_record(promoted.id)
    reloaded_work_item = reloaded.get_work_item(work_item.work_item_id)
    reloaded_saved_view = reloaded.get_saved_view(saved_view.view_id)

    assert promoted_again.id == promoted.id
    assert reloaded_file is not None
    assert reloaded_file.to_dict()["schema"] == RUNTIME_SCHEMA_NAMES_V1["file_record"]
    assert reloaded_file.related_vision_ids == [promoted.id]
    assert reloaded_vision is not None
    assert reloaded_vision.to_dict()["schema"] == RUNTIME_SCHEMA_NAMES_V1["vision_record"]
    assert reloaded_vision.source_file_id == file_record.file_id
    assert reloaded_work_item is not None
    assert (
        reloaded_work_item.to_dict()["schema"]
        == RUNTIME_SCHEMA_NAMES_V1["work_item_record"]
    )
    assert reloaded_work_item.related_file_ids == [file_record.file_id]
    assert reloaded_work_item.related_vision_ids == [promoted.id]
    assert reloaded_work_item.related_tool_ids == ["write_file"]
    assert reloaded_work_item.related_action_ids == [initial_action.action_id]
    assert snapshot["transient_state"]["selection_ids"] == ["edge-7"]
    assert "transient" not in snapshot["persistent_state"]
    assert reloaded_saved_view is not None
    assert (
        reloaded_saved_view.to_dict()["schema"] == RUNTIME_SCHEMA_NAMES_V1["saved_view"]
    )
    assert reloaded_saved_view.state["layout"]["split_ratio"] == 0.33
    assert reloaded_saved_view.state["panels"]["context"]["visible"] is False
    assert "transient" not in reloaded_saved_view.state
    assert "persistent" in reloaded_saved_view.persistence_scope
