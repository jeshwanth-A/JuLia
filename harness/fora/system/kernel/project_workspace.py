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
import shutil
import subprocess
import time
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

# rg-backed candidate index for @-menu search: {cache_key: (mtime_ns, rels)}.
# 2s TTL keeps per-keystroke latency at scorer cost (~10ms) instead of
# re-listing 16k files each time (rg --files is ~30-280ms warm).
_WORKSPACE_INDEX_CACHE: dict[str, tuple[int, list[str]]] = {}
_WORKSPACE_INDEX_TTL_NS = 2_000_000_000


def _rel_is_indexed(rel: str) -> bool:
    lowered = rel.lower()
    if lowered.endswith(IGNORE_FILE_SUFFIXES):
        return True
    for part in Path(rel).parts:
        token = part.lower()
        if token in IGNORE_DIR_NAMES:
            return True
        if token.startswith(".next") or token.startswith(".tmp"):
            return True
    return False


def _rg_file_candidates(scan_root: Path) -> list[str] | None:
    rg = shutil.which("rg")
    if not rg:
        return None
    try:
        proc = subprocess.run(
            [rg, "--files", "--hidden", "--glob=!.git/*"],
            cwd=str(scan_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _walk_file_candidates(base: Path, scan_root: Path) -> list[str]:
    rels: list[str] = []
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
            and not name.lower().startswith(".next")
            and not (
                current_depth == 0
                and scan_root == base
                and name.lower() in IGNORE_ROOT_DIR_NAMES
            )
        )
        if current_depth >= DEFAULT_WORKSPACE_MAX_DEPTH:
            dirnames[:] = []
        for filename in sorted(filenames):
            if filename.lower().endswith(IGNORE_FILE_SUFFIXES):
                continue
            try:
                rel = (Path(dirpath) / filename).relative_to(base).as_posix()
            except ValueError:
                continue
            if _rel_is_indexed(rel):
                continue
            rels.append(rel)
    return rels


def _extract_dir_candidates(file_rels: list[str]) -> list[str]:
    seen: set[str] = set()
    dirs: list[str] = []
    for rel in file_rels:
        parts = rel.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i]) + "/"
            if d not in seen:
                seen.add(d)
                if not _rel_is_indexed(d):
                    dirs.append(d)
    return dirs


def _workspace_index_candidates(base: Path, scan_root: Path) -> list[str]:
    cache_key = f"{base}|{scan_root}"
    now = time.monotonic_ns()
    cached = _WORKSPACE_INDEX_CACHE.get(cache_key)
    if cached is not None and now - cached[0] < _WORKSPACE_INDEX_TTL_NS:
        return cached[1]
    file_rels: list[str] | None = None
    rg_rels = _rg_file_candidates(scan_root)
    if rg_rels is not None:
        prefix = ""
        if scan_root != base:
            try:
                prefix = f"{scan_root.relative_to(base).as_posix().rstrip('/')}/"
            except ValueError:
                prefix = ""
        file_rels = [
            f"{prefix}{rel}" if prefix else rel
            for rel in rg_rels
            if not _rel_is_indexed(f"{prefix}{rel}" if prefix else rel)
        ]
    if file_rels is None:
        file_rels = _walk_file_candidates(base, scan_root)

    dir_rels = _extract_dir_candidates(file_rels)
    dir_set = set(dir_rels)
    try:
        for entry in os.scandir(scan_root):
            if entry.is_dir():
                token = entry.name.lower()
                if (
                    token not in IGNORE_DIR_NAMES
                    and not token.startswith(".tmp")
                    and not token.startswith(".next")
                    and not (scan_root == base and token in IGNORE_ROOT_DIR_NAMES)
                ):
                    rel_d = Path(entry.path).relative_to(base).as_posix() + "/"
                    if rel_d not in dir_set and not _rel_is_indexed(rel_d):
                        dir_set.add(rel_d)
                        dir_rels.append(rel_d)
    except (OSError, ValueError):
        pass

    rels = dir_rels + file_rels
    _WORKSPACE_INDEX_CACHE[cache_key] = (now, rels)
    # Bound cache growth across many project roots.
    if len(_WORKSPACE_INDEX_CACHE) > 64:
        oldest = min(_WORKSPACE_INDEX_CACHE.items(), key=lambda item: item[1][0])[0]
        del _WORKSPACE_INDEX_CACHE[oldest]
    return rels


def _subsequence_score(haystack: str, needle: str) -> tuple[int, int] | None:
    """Subsequence match with contiguous bonus. Returns (score, span) or None.

    Score: +2 per contiguous char, +1 per gapped char, -span penalty keeps
    tight matches first. Span breaks ties toward compact paths.
    """
    if not needle:
        return (0, 0)
    h = haystack.lower()
    n = needle.lower()
    hi = 0
    score = 0
    first = -1
    last = -1
    prev = -2
    for ch in n:
        found = h.find(ch, hi)
        if found == -1:
            return None
        if first == -1:
            first = found
        last = found
        score += 2 if found == prev + 1 else 1
        prev = found
        hi = found + 1
    return (score, last - first)


def _rank_workspace_candidates(rels: list[str], needle: str, limit: int) -> list[str]:
    scored: list[tuple[int, int, int, int, str]] = []
    needle_clean = needle.rstrip("/").lower()
    needle_is_dir = needle.endswith("/")

    for rel in rels:
        is_dir = rel.endswith("/")
        clean_rel = rel.rstrip("/").lower()
        basename = clean_rel.rsplit("/", 1)[-1]

        # Tier -2: Exact full match (e.g. typing exact folder or file path)
        if clean_rel == needle_clean:
            dir_pref = -1 if (is_dir == needle_is_dir) else 0
            scored.append((-2, dir_pref, 0, 0, rel))
            continue

        # Tier -1: Exact basename match
        if basename == needle_clean:
            scored.append((-1, 0, len(rel), 0, rel))
            continue

        # Tier 0: Basename prefix match
        if basename.startswith(needle_clean):
            scored.append((0, -2, len(basename) - len(needle_clean), len(rel), rel))
            continue

        # Tier 1: Basename subsequence match
        hit = _subsequence_score(basename, needle_clean)
        if hit is not None:
            score, span = hit
            scored.append((1, -score, span, len(rel), rel))
            continue

        # Tier 2: Full path prefix match (e.g. typing JuLia/harness/...)
        if clean_rel.startswith(needle_clean):
            scored.append((2, 0, len(clean_rel) - len(needle_clean), len(rel), rel))
            continue

        # Tier 3: Full path subsequence match
        hit = _subsequence_score(clean_rel, needle_clean)
        if hit is not None:
            score, span = hit
            scored.append((3, -score, span, len(rel), rel))

    scored.sort(key=lambda entry: (entry[0], entry[1], entry[2], entry[3], entry[4]))
    return [rel for _, _, _, _, rel in scored[: max(1, int(limit))]]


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

    needle = str(query or "").strip().lower()
    glob_token = str(glob or "").strip().replace("\\", "/").lower()
    cap = max(1, int(limit))

    # Fuzzy path for @-menu search: rg-indexed candidate list, scored in
    # memory. os.walk + substring per keystroke is ~5s on JuLia-sized trees
    # (52k filtered files) and returns walk-order, not best matches.
    if needle:
        rels = _workspace_index_candidates(base, scan_root)
        ranked = _rank_workspace_candidates(rels, needle, cap)
        out: list[dict[str, Any]] = []
        for rel in ranked:
            try:
                out.append(workspace_file_record(base, rel, project_id=project_id))
            except Exception:
                continue
        if glob_token:
            out = [
                row
                for row in out
                if fnmatch.fnmatchcase(str(row.get("location", "")).lower(), glob_token)
                or fnmatch.fnmatchcase(str(row.get("title", "")).lower(), glob_token)
            ]
        return out

    depth_cap = max(0, min(int(max_depth), 64))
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
            and not name.lower().startswith(".next")
            and not (
                current_depth == 0
                and scan_root == base
                and name.lower() in IGNORE_ROOT_DIR_NAMES
            )
        )
        if current_depth >= depth_cap:
            dirnames[:] = []
        if current_depth == 0:
            for dirname in dirnames:
                rel_dir = f"{dirname}/"
                try:
                    out.append(workspace_file_record(base, rel_dir, project_id=project_id))
                except Exception:
                    continue
                if len(out) >= cap:
                    return out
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
            if glob_token and not (
                fnmatch.fnmatchcase(rel_lower, glob_token)
                or fnmatch.fnmatchcase(filename.lower(), glob_token)
            ):
                continue
            try:
                out.append(workspace_file_record(base, rel, project_id=project_id))
            except Exception:
                continue
            if len(out) >= cap:
                return out
    return out


def workspace_file_record(
    root: Path,
    rel: str,
    *,
    project_id: str | None = None,
) -> dict[str, Any]:
    path = resolve_under_workspace(root, rel)
    if not (path.is_file() or path.is_dir()):
        raise FileNotFoundError(rel)
    is_directory = path.is_dir()
    clean_rel = rel.replace("\\", "/").rstrip("/") + ("/" if is_directory else "")
    media_type = "inode/directory" if is_directory else (mimetypes.guess_type(path.name)[0] or "text/plain")
    size = 0
    if not is_directory:
        try:
            size = int(path.stat().st_size)
        except OSError:
            size = 0
    now = _utc_now()
    title = path.name + ("/" if is_directory else "")
    return {
        "schema": "file_record_v1",
        "file_id": file_id_for_rel(clean_rel),
        "title": title,
        "location": clean_rel,
        "source": "workspace",
        "role": "directory" if is_directory else "repo",
        "description": f"Project workspace {'directory' if is_directory else 'file'} ({root.name})",
        "notes": "",
        "preview": "",
        "tags": ["project-workspace", "directory"] if is_directory else ["project-workspace"],
        "favorite": False,
        "archived": False,
        "media_type": media_type,
        "size_bytes": size,
        "is_dir": is_directory,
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
