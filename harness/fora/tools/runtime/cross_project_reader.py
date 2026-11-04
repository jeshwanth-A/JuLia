"""Cross-project read tool: read-only file access to attached projects.

Mirrors the self_read jail: paths are resolved before containment is
checked (symlinks cannot escape), secret-named files are refused, and
only explicitly attached projects are reachable. A project title alone
grants nothing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping

_MAX_READ_CHARS = 256_000

_CREDENTIAL_NAMES = frozenset(
    {
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "auth.json",
        "auth_state.json",
        "credentials.json",
        ".netrc",
    }
)
_KEY_SUFFIXES = (".key", ".pem", ".p12", ".pfx", ".kdbx")
_DENY_DIRS = frozenset({".git", ".cli-proxy-api"})


def _denied_reason(path: Path) -> str | None:
    name = path.name.lower()
    if name.startswith(".env"):
        return "'.env*' files are denied"
    for suffix in _KEY_SUFFIXES:
        if name.endswith(suffix):
            return f"'*{suffix}' key material is denied"
    if name in _CREDENTIAL_NAMES or name.startswith(("id_rsa", "id_ed25519")):
        return "credential/key files are denied"
    for part in path.parts:
        if part.lower() in _DENY_DIRS:
            return f"directory '{part}' is denied"
    return None


class CrossProjectReader:
    def __init__(self, *, allowed: Mapping[str, Path | str]) -> None:
        self._roots: dict[str, Path] = {
            str(name).strip(): Path(str(root)).resolve()
            for name, root in (allowed or {}).items()
            if str(name).strip() and root
        }

    @property
    def allowed_projects(self) -> list[str]:
        return sorted(self._roots)

    def read(self, project_name: str, relative_path: str) -> dict:
        name = str(project_name or "").strip()
        root = self._roots.get(name)
        if root is None:
            return {
                "ok": False,
                "error": (
                    f"project '{name}' is not attached; attached projects: "
                    + (", ".join(self.allowed_projects) or "none")
                ),
            }
        raw_rel = str(relative_path or "").strip()
        if not raw_rel or raw_rel.startswith("/"):
            return {"ok": False, "error": "path must be a project-relative path."}

        candidate = (root / raw_rel).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return {"ok": False, "error": "path escapes the attached project."}
        reason = _denied_reason(candidate)
        if reason:
            return {"ok": False, "error": f"path denied ({reason})"}

        if not candidate.exists():
            return {"ok": False, "error": f"no such file: {raw_rel}"}
        if candidate.is_dir():
            try:
                entries = sorted(
                    p.name + ("/" if p.is_dir() else "") for p in candidate.iterdir()
                )[:500]
                return {"ok": True, "path": str(candidate), "listing": entries}
            except OSError as exc:
                return {"ok": False, "error": str(exc)}

        try:
            size = candidate.stat().st_size
            with open(candidate, "r", encoding="utf-8", errors="replace") as handle:
                content = handle.read(_MAX_READ_CHARS)
        except OSError as exc:
            return {"ok": False, "error": str(exc)}
        truncated = size > _MAX_READ_CHARS
        return {
            "ok": True,
            "path": str(candidate),
            "content": content,
            "truncated": truncated,
            "size_bytes": size,
        }
