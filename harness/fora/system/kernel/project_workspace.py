"""Project workspace = real directory on disk.

A Forge project may bind to a local folder via state.workspace_path.
Files, tools, and the agent treat that path as the project's real tree.
No special "creator" product type — ownership is having the directory.
"""

from __future__ import annotations

import base64
import fnmatch
import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

WORKSPACE_PATH_STATE_KEYS = ("workspace_path", "workspace_root", "directory", "root_path")
WORKSPACE_FILE_ID_PREFIX = "wsfile:"
DEFAULT_WORKSPACE_MAX_DEPTH = 32

IGNORE_DIR_NAMES = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        ".next",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "coverage",
        "dist",
        "build",
        ".turbo",
        ".cache",
        "playwright-report",
        "test-results",
        ".codex",
        ".opencode",
        ".tmp",
    }
)
IGNORE_ROOT_DIR_NAMES = frozenset(
    {
        ".claude",
        ".codex-runlogs",
        ".playwright-cli",
        "dynamic_tools",
        "output",
        "store",
        "temp_scripts",
        "user",
    }
)

IGNORE_FILE_SUFFIXES = (".pyc", ".pyo", ".map", ".tsbuildinfo")
TEXT_CONTENT_MAX_BYTES = 512_000


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def extract_workspace_path_raw(state: Mapping[str, Any] | None) -> str:
    payload = state if isinstance(state, Mapping) else {}
    for key in WORKSPACE_PATH_STATE_KEYS:
        value = payload.get(key)
        token = str(value or "").strip()
        if token:
            return token
    return ""


def normalize_workspace_path(raw: str | Path | None) -> Path | None:
    token = str(raw or "").strip()
    if not token:
        return None
    try:
        path = Path(token).expanduser().resolve()
    except OSError:
        return None
    if not path.exists() or not path.is_dir():
        return None
    return path


def get_project_file_root(project: Mapping[str, Any] | None) -> Path | None:
    """Resolve the canonical real-directory root for a project.

    ``state.workspace_path`` is authoritative. Top-level workspace fields are
    accepted as a compatibility mirror for API payloads, but project titles do
    not imply a directory. JuLia itself is bound by the seed script just like
    any other real-directory project.

    For creator-home projects (JuLia), if the stored workspace path no longer
    exists (e.g. after moving from Windows to Linux), the path is automatically
    resolved to the live repo root so no manual reseed is needed.
    """

    if not isinstance(project, Mapping):
        return None
    state = project.get("state")
    state_map = state if isinstance(state, Mapping) else {}
    raw = extract_workspace_path_raw(state_map)
    resolved = normalize_workspace_path(raw) if raw else None
    if resolved is not None:
        return resolved

    # Try top-level workspace fields as compatibility mirror.
    top_raw = extract_workspace_path_raw(project)
    top_resolved = normalize_workspace_path(top_raw)
    if top_resolved is not None:
        return top_resolved

    # Creator-home remap only when a stored path exists and is stale.
    # A title of "JuLia" alone does not grant a directory.
    stale = str(raw or top_raw or "").strip()
    if stale:
        from system.kernel.creator_home import is_creator_home_project, repo_root

        if is_creator_home_project(
            title=str(project.get("title") or project.get("name") or ""),
            state=state_map,
        ):
            live_root = repo_root()
            if live_root.is_dir():
                return live_root

    return None


def workspace_path_from_project(project: Mapping[str, Any] | None) -> Path | None:
    """Compatibility alias for :func:`get_project_file_root`."""

    return get_project_file_root(project)


def ensure_workspace_path_in_state(
    state: Mapping[str, Any] | None,
    *,
    default_path: Path | str | None = None,
) -> dict[str, Any]:
    payload = dict(state) if isinstance(state, Mapping) else {}
    existing = normalize_workspace_path(extract_workspace_path_raw(payload))
    if existing is not None:
        payload["workspace_path"] = str(existing)
        return payload
    fallback = normalize_workspace_path(default_path)
    if fallback is not None:
        payload["workspace_path"] = str(fallback)
    return payload


def is_locked_project(project: Mapping[str, Any] | None) -> bool:
    if not isinstance(project, Mapping):
        return False
    state = project.get("state") if isinstance(project.get("state"), Mapping) else {}
    if bool(state.get("locked_home") or state.get("locked") or state.get("creator_home")):
        return True
    title = str(project.get("title") or project.get("name") or "").strip().lower()
    return title in {"julia", "forgefora"}


def file_id_for_rel(rel: str) -> str:
    clean = str(rel or "").replace("\\", "/").lstrip("/")
    return f"{WORKSPACE_FILE_ID_PREFIX}{clean}"


def rel_from_file_id(file_id: str) -> str:
    token = str(file_id or "").strip()
    if not token.startswith(WORKSPACE_FILE_ID_PREFIX):
        raise ValueError("Not a workspace file id.")
    rel = token[len(WORKSPACE_FILE_ID_PREFIX) :].replace("\\", "/").lstrip("/")
    if not rel or ".." in Path(rel).parts:
        raise ValueError("Invalid workspace path.")
    return rel


def resolve_under_workspace(root: Path, rel: str) -> Path:
    root_resolved = root.resolve()
    target = (root_resolved / rel).resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise PermissionError("Path escapes project workspace.") from exc
    return target


def list_workspace_files(
    root: Path,
    *,
    project_id: str | None = None,
    limit: int = 500,
    path: str | None = None,
    query: str | None = None,
    glob: str | None = None,
    max_depth: int = DEFAULT_WORKSPACE_MAX_DEPTH,
) -> list[dict[str, Any]]:
    base = normalize_workspace_path(root)
    if base is None:
        return []
    try:
        scan_root = resolve_under_workspace(base, str(path or "."))
    except (OSError, PermissionError):
        return []
    if not scan_root.is_dir():
        return []

    depth_cap = max(0, min(int(max_depth), 64))
    query_token = str(query or "").strip().lower()
    glob_token = str(glob or "").strip().replace("\\", "/").lower()
    out: list[dict[str, Any]] = []
    for dirpath, dirnames, filenames in os.walk(scan_root):
        current = Path(dirpath)
        try:
            current_depth = len(current.relative_to(scan_root).parts)
        except ValueError:
            continue
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name.lower() not in IGNORE_DIR_NAMES
            and not name.lower().startswith(".tmp")
            and not (
                current_depth == 0 and name.lower() in IGNORE_ROOT_DIR_NAMES
            )
        )
        if current_depth >= depth_cap:
            dirnames[:] = []
        for filename in sorted(filenames):
            if filename.lower().endswith(IGNORE_FILE_SUFFIXES):
                continue
            full = Path(dirpath) / filename
            try:
                rel = full.relative_to(base).as_posix()
            except ValueError:
                continue
            if any(part.lower() in IGNORE_DIR_NAMES for part in Path(rel).parts):
                continue
            rel_lower = rel.lower()
            if query_token and query_token not in rel_lower:
                continue
            if glob_token and not (
                fnmatch.fnmatchcase(rel_lower, glob_token)
                or fnmatch.fnmatchcase(filename.lower(), glob_token)
            ):
                continue
            try:
                out.append(workspace_file_record(base, rel, project_id=project_id))
            except Exception:
                continue
            if len(out) >= max(1, int(limit)):
                return out
    return out


def workspace_file_record(
    root: Path,
    rel: str,
    *,
    project_id: str | None = None,
) -> dict[str, Any]:
    path = resolve_under_workspace(root, rel)
    if not path.is_file():
        raise FileNotFoundError(rel)
    media_type = mimetypes.guess_type(path.name)[0] or "text/plain"
    try:
        size = int(path.stat().st_size)
    except OSError:
        size = 0
    now = _utc_now()
    clean_rel = rel.replace("\\", "/")
    return {
        "schema": "file_record_v1",
        "file_id": file_id_for_rel(clean_rel),
        "title": path.name,
        "location": clean_rel,
        "source": "workspace",
        "role": "repo",
        "description": f"Project workspace file ({root.name})",
        "notes": "",
        "preview": "",
        "tags": ["project-workspace"],
        "favorite": False,
        "archived": False,
        "media_type": media_type,
        "size_bytes": size,
        "query_id": None,
        "related_vision_ids": [],
        "source_tool_name": "project_workspace",
        "project_id": project_id,
        "storage_mode": "workspace",
        "storage_ref": str(path),
        "created_at": now,
        "updated_at": now,
        "provenance": {"created_by": "project_workspace"},
    }


def workspace_file_content(root: Path, file_id: str) -> dict[str, Any]:
    rel = rel_from_file_id(file_id)
    path = resolve_under_workspace(root, rel)
    if not path.is_file():
        raise FileNotFoundError(rel)
    raw = path.read_bytes()
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    text: str | None = None
    if len(raw) <= TEXT_CONTENT_MAX_BYTES:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = None
    return {
        "file_id": file_id,
        "location": rel,
        "media_type": media_type,
        "size_bytes": len(raw),
        "encoding": "utf-8" if text is not None else "base64",
        "content": text if text is not None else base64.b64encode(raw).decode("ascii"),
        "content_base64": base64.b64encode(raw).decode("ascii"),
        "truncated": text is None,
    }


def write_workspace_file_content(
    root: Path,
    file_id: str,
    *,
    content: str | None = None,
    content_base64: str | None = None,
) -> dict[str, Any]:
    rel = rel_from_file_id(file_id)
    path = resolve_under_workspace(root, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    if content_base64 is not None and str(content_base64).strip():
        path.write_bytes(base64.b64decode(str(content_base64), validate=True))
    else:
        path.write_text(str(content or ""), encoding="utf-8")
    return workspace_file_record(root, rel)
