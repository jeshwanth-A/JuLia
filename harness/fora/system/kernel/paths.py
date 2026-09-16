"""Canonical filesystem roots and workspace migration helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Any, Dict, List


def _path_from_env(name: str) -> Path | None:
    raw = str(os.environ.get(name, "") or "").strip()
    if not raw:
        return None
    try:
        return Path(raw).expanduser().resolve()
    except OSError:
        return None


def julia_edit_root(start: Path | None = None) -> Path:
    """Directory the JuLia project edits. Live repo, not julia_copy."""
    override = _path_from_env("JULIA_EDIT_ROOT")
    if override is not None:
        return override
    return julia_repo_root(start)


def resolve_user_root() -> Path:
    override = _path_from_env("JULIA_USER_ROOT")
    if override is not None:
        return override
    return julia_repo_root() / "user"


def julia_repo_root(start: Path | None = None) -> Path:
    """JuLia repo (harness/ + agent/ + engine/), not the Fora tree."""
    here = (start or Path(__file__)).resolve()
    for parent in (here, *here.parents):
        if (
            (parent / "harness").is_dir()
            and (parent / "agent").is_dir()
            and (parent / "engine").is_dir()
            and (parent / "glance.md").is_file()
        ):
            return parent
    return Path(__file__).resolve().parents[4]


# Fora tree (system packages live here). User persist lives on the JuLia repo.
FORA_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = FORA_ROOT
JULIA_ROOT = julia_repo_root()

SYSTEM_ROOT = PROJECT_ROOT / "system"
PACKAGES_ROOT = SYSTEM_ROOT / "packages"
PACKAGES_SEED_ROOT = PACKAGES_ROOT / "seed"
PACKAGES_INSTALLED_ROOT = PACKAGES_ROOT / "installed"
PACKAGES_AVAILABLE_ROOT = PACKAGES_ROOT / "available"
PACKAGES_MANIFESTS_ROOT = PACKAGES_ROOT / "manifests"

USER_ROOT = resolve_user_root()
ACTIVE_PROFILE_FILE = USER_ROOT / "active_profile.json"
PROFILE_ID = "local"
PROFILES_ROOT = USER_ROOT / "profiles"
LOCAL_PROFILE_ROOT = PROFILES_ROOT / PROFILE_ID
USER_SETTINGS_ROOT = LOCAL_PROFILE_ROOT / "settings"
USER_SESSIONS_ROOT = LOCAL_PROFILE_ROOT / "sessions"
USER_FILES_ROOT = LOCAL_PROFILE_ROOT / "files"
USER_DRAWINGS_ROOT = LOCAL_PROFILE_ROOT / "drawings"
USER_VISIONS_ROOT = LOCAL_PROFILE_ROOT / "visions"
USER_STATE_ROOT = LOCAL_PROFILE_ROOT / "state"
USER_LOGS_ROOT = LOCAL_PROFILE_ROOT / "logs"
USER_CACHE_ROOT = LOCAL_PROFILE_ROOT / "cache"
USER_VIEWS_ROOT = USER_STATE_ROOT / "views"
USER_ARTIFACTS_ROOT = USER_STATE_ROOT / "artifacts"
USER_ACTION_LOGS_ROOT = USER_LOGS_ROOT / "actions"

WORKSPACE_DATA_ROOT = PROJECT_ROOT / "workspace_data"
WORKSPACE_MIGRATION_SENTINEL = USER_STATE_ROOT / "workspace-data-migration-v1.json"


def filesystem_scope_token(value: str) -> str:
    token = str(value or "").strip()
    if not token:
        return "anonymous"
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]


def user_account_root(user_id: str) -> Path:
    token = str(user_id or "").strip()
    if not token:
        raise ValueError("user_id is required.")
    ensure_canonical_roots()
    root = USER_STATE_ROOT / "accounts" / filesystem_scope_token(token)
    root.mkdir(parents=True, exist_ok=True)
    return root


def user_opencode_profile_root(user_id: str) -> Path:
    root = user_account_root(user_id)
    for child in ("state", "settings", "cache"):
        (root / child).mkdir(parents=True, exist_ok=True)
    return root


def user_opencode_working_directory(user_id: str) -> Path:
    directory = user_opencode_profile_root(user_id) / "state"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def user_opencode_auth_json_path(user_id: str) -> Path:
    path = user_opencode_profile_root(user_id) / "state" / "opencode" / "auth.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_canonical_roots() -> None:
    for path in (
        PACKAGES_ROOT,
        PACKAGES_SEED_ROOT,
        PACKAGES_INSTALLED_ROOT,
        PACKAGES_AVAILABLE_ROOT,
        PACKAGES_MANIFESTS_ROOT,
        USER_SETTINGS_ROOT,
        USER_SESSIONS_ROOT,
        USER_FILES_ROOT,
        USER_DRAWINGS_ROOT,
        USER_VISIONS_ROOT,
        USER_STATE_ROOT,
        USER_LOGS_ROOT,
        USER_CACHE_ROOT,
        USER_VIEWS_ROOT,
        USER_ARTIFACTS_ROOT,
        USER_ACTION_LOGS_ROOT,
    ):
        path.mkdir(parents=True, exist_ok=True)

    if not ACTIVE_PROFILE_FILE.exists():
        ACTIVE_PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ACTIVE_PROFILE_FILE.write_text(
            json.dumps(
                {
                    "active_profile": PROFILE_ID,
                    "profiles": {
                        PROFILE_ID: {
                            "path": "user/profiles/local",
                            "created_at": _utc_now(),
                        }
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )


def _load_cached_workspace_migration() -> Dict[str, Any]:
    try:
        cached = json.loads(WORKSPACE_MIGRATION_SENTINEL.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError("workspace migration sentinel is not valid JSON") from exc
    if not isinstance(cached, dict):
        raise RuntimeError("workspace migration sentinel is not a JSON object")
    if cached.get("version") != 1:
        raise RuntimeError("workspace migration sentinel version must be 1")
    status = str(cached.get("status", "")).strip()
    if status not in {"skipped", "migrated"}:
        raise RuntimeError("workspace migration sentinel has an invalid status")
    operations = cached.get("operations")
    if not isinstance(operations, list):
        raise RuntimeError("workspace migration sentinel must include an operations list")
    return cached


def _copy_file(source: Path, target: Path, operations: List[Dict[str, str]]) -> None:
    if not source.exists() or not source.is_file():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    operations.append(
        {"type": "file", "source": str(source), "target": str(target), "action": "copy"}
    )


def _copy_tree(source: Path, target: Path, operations: List[Dict[str, str]]) -> None:
    if not source.exists() or not source.is_dir():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target, dirs_exist_ok=True)
    operations.append(
        {
            "type": "directory",
            "source": str(source),
            "target": str(target),
            "action": "merge-copy",
        }
    )


def migrate_workspace_data_once() -> Dict[str, Any]:
    ensure_canonical_roots()

    if WORKSPACE_MIGRATION_SENTINEL.exists():
        return _load_cached_workspace_migration()

    operations: List[Dict[str, str]] = []
    payload: Dict[str, Any] = {
        "version": 1,
        "status": "skipped",
        "source": str(WORKSPACE_DATA_ROOT),
        "migrated_at": _utc_now(),
        "operations": operations,
    }

    if WORKSPACE_DATA_ROOT.exists():
        file_map = {
            "settings.json": USER_SETTINGS_ROOT / "settings.json",
            "settings.example.json": USER_SETTINGS_ROOT / "settings.example.json",
            "auth_state.json": USER_SETTINGS_ROOT / "auth_state.json",
            "context.json": USER_SESSIONS_ROOT / "context.json",
        }
        dir_map = {
            "exports": USER_SESSIONS_ROOT / "exports",
            "visions": USER_VISIONS_ROOT,
            "dynamic_tools": USER_STATE_ROOT / "dynamic_tools",
            "plugins": USER_STATE_ROOT / "plugins",
            "plugin_rollbacks": USER_STATE_ROOT / "plugin_rollbacks",
            "store": USER_STATE_ROOT / "store",
            "store_installed": USER_STATE_ROOT / "store_installed",
            "test_store": USER_STATE_ROOT / "test_store",
            "basic_pack": USER_STATE_ROOT / "basic_pack",
            "temp_scripts": USER_CACHE_ROOT / "temp_scripts",
            "logs": USER_LOGS_ROOT,
            "cache": USER_CACHE_ROOT,
        }

        for source_name, target_path in file_map.items():
            _copy_file(WORKSPACE_DATA_ROOT / source_name, target_path, operations)
        for source_name, target_path in dir_map.items():
            _copy_tree(WORKSPACE_DATA_ROOT / source_name, target_path, operations)

        known = set(file_map.keys()) | set(dir_map.keys())
        legacy_root = USER_STATE_ROOT / "legacy"
        for item in sorted(WORKSPACE_DATA_ROOT.iterdir(), key=lambda path: path.name):
            if item.name in known:
                continue
            if item.is_dir():
                _copy_tree(item, legacy_root / item.name, operations)
            elif item.is_file():
                _copy_file(item, legacy_root / item.name, operations)

        payload["status"] = "migrated"

    WORKSPACE_MIGRATION_SENTINEL.write_text(
        json.dumps(payload, indent=2),
        encoding="utf-8",
    )
    return payload

