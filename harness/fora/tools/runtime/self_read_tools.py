"""self_read: read-only introspection of JuLia's own source code.

Registered as a builtin tool but only offered to the agent when the
session's self-read option is on (see ``host_context.resolve_self_read``
and ``gate_self_read_schemas``). Guardrails live here, not in prompts:
paths are jailed to the JuLia repo, secret-named files are refused, and
reads are size-capped.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from system.kernel.paths import julia_edit_root
from tools.contracts import ParamSchema, ToolDefinition

DEFAULT_MAX_BYTES = 256 * 1024

# Files that must never be served regardless of where they sit.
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
# Directories whose contents are never worth reading back.
_DENY_DIRS = frozenset({".git", ".cli-proxy-api"})


def self_read_root() -> Path:
    """Jail root: the live JuLia repo this Fora serves (not julia_copy)."""
    return julia_edit_root()


def _denied_reason(path: Path) -> Optional[str]:
    name = path.name.lower()
    if name.startswith(".env"):
        return "'.env*' files are denied"
    for suffix in _KEY_SUFFIXES:
        if name.endswith(suffix):
            return f"'*{suffix}' key material is denied"
    if name in _CREDENTIAL_NAMES or name.startswith(("id_rsa", "id_ed25519")):
        return "credential/key files are denied"
    for part in path.parts[:-1]:
        if part in _DENY_DIRS:
            return f"directory '{part}' is denied"
    return None


def resolve_self_read_path(root: Path, raw: Any) -> Path:
    """Resolve ``raw`` inside the jail; raise ValueError on any escape."""
    text = str(raw or "").strip()
    if not text:
        raise ValueError("Missing required parameter: path")
    root_resolved = Path(root).resolve()
    candidate = Path(text)
    if not candidate.is_absolute():
        candidate = root_resolved / candidate
    try:
        resolved = candidate.resolve()
    except OSError as exc:
        raise ValueError(f"path '{text}' could not be resolved: {exc}") from exc
    if resolved != root_resolved and not resolved.is_relative_to(root_resolved):
        raise ValueError(
            f"path '{text}' resolves outside the JuLia repo: {resolved}"
        )
    reason = _denied_reason(resolved)
    if reason:
        raise ValueError(f"path '{text}' is denied ({reason})")
    if not resolved.exists():
        raise ValueError(f"path '{text}' not found under the JuLia repo")
    if resolved.is_dir():
        raise ValueError(f"path '{text}' is a directory; self_read reads files only")
    return resolved


def register_self_read_tools(manager: Any) -> None:
    def handle_self_read(args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args if isinstance(args, Mapping) else {}
        try:
            requested = int(payload.get("max_bytes") or DEFAULT_MAX_BYTES)
        except (TypeError, ValueError):
            requested = DEFAULT_MAX_BYTES
        max_bytes = max(1024, min(requested, DEFAULT_MAX_BYTES))

        resolved = resolve_self_read_path(self_read_root(), payload.get("path"))
        data = resolved.read_bytes()
        content = data[:max_bytes].decode("utf-8", errors="replace")
        root_resolved = Path(self_read_root()).resolve()
        try:
            shown = resolved.relative_to(root_resolved).as_posix()
        except ValueError:
            shown = resolved.name
        return {
            "path": shown,
            "name": resolved.name,
            "total_bytes": len(data),
            "bytes_read": min(len(data), max_bytes),
            "truncated": len(data) > max_bytes,
            "content": content,
        }

    manager.register(
        ToolDefinition(
            name="self_read",
            description=(
                "Read-only introspection of JuLia's own source code "
                "(harness/, agent/, engine/). Use it whenever a question needs "
                "JuLia internal code or docs. Begin by reading AGENTS.md at the "
                "relevant folder root - every folder keeps an AGENTS.md contract "
                "plus a glance.md context next to it (start with 'AGENTS.md', "
                "then e.g. 'harness/fora/AGENTS.md' or 'agent/forge/glance.md'). "
                "Paths are jailed to the JuLia repo; secret files (.env*, keys, "
                "credentials) are refused."
            ),
            parameters={
                "path": ParamSchema(
                    type="string",
                    required=True,
                    description=(
                        "Repo-relative (or absolute) file path under the JuLia repo."
                    ),
                ),
                "max_bytes": ParamSchema(
                    type="integer",
                    description=f"Per-read byte cap, default {DEFAULT_MAX_BYTES}.",
                    default=DEFAULT_MAX_BYTES,
                ),
            },
            handler=handle_self_read,
            category="system",
            tool_type="system",
            interaction_type="toggle",
        )
    )
