"""Execution dispatch, built-in handlers, and dynamic tool loading for ToolManager."""

# ruff: noqa: F401
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from dataclasses import dataclass
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import uuid
from urllib import parse

from harness.fora.backend.services.persistence_service import PersistenceService
from harness.fora.backend.services.run_command import (
    format_missing_script_error,
    missing_script_report,
    normalize_on_setup,
    rewrite_python_module_clis,
)
from harness.fora.backend.services.run_process_manager import get_run_process_manager
from system.kernel.builder import UniversalCodeBuilder
from system.kernel.compute_bridge import ComputeBridge
from system.kernel.format_adapter import FormatAdapter
from system.kernel.http_client import fetch_url_bytes, validate_http_url
from system.kernel.audit import summarize_for_audit
from system.kernel.query_scope import normalize_access_scope
from system.kernel.scope_tokens import normalize_project_scope_token
from system.kernel.script_forge import ScriptForge
from system.kernel.verification import ResultVerifier
from system.kernel.cost_controller import CostConfig, CostController
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.project_workspace import (
    WORKSPACE_FILE_ID_PREFIX,
    rel_from_file_id,
    resolve_under_workspace,
    workspace_file_record,
)
from system.kernel.sandbox import SandboxManager
from system.settings.settings_registry import SettingsRegistry
from system.contracts.inventory_page_v1 import InventoryPage
from system.contracts.observation_record_v1 import Completeness
from system.storage.context_store import ContextStore
from system.storage.test_store import TestStore
from system.store.store_client import StoreClient
from tools.vision.media_tools import VisionToolbox
from system import (
    CapabilityEnvelope,
    CapabilityMatrixRecord,
    ConfirmationPolicyRecord,
    ConfirmationRule,
    PHASE1_CRUD_MATRIX_V1,
    PHASE1_OWNERSHIP_RULES_V1,
    ProvenanceMetadata,
    RUNTIME_SCHEMA_NAMES_V1,
    resolve_storage_ownership,
)
from tools.contracts import (
    ComputeRequirements,
    OutputSchema,
    ParamSchema,
    ToolDefinition,
    ToolHandler,
)
from .inventory_tools_v2 import (
    RESOURCE_SPECS,
    aggregate_from_items,
    get_inventory_spec,
    legacy_payload_from_page,
    page_to_v2_payload,
)
from .tool_authority import is_reserved_project_tool_name
from .tool_persistence import ToolPersistence
from .tool_confirmation import DONT_STOP_AUTO_APPROVED_TOOLS


SAFE_PACKAGE_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]*$")
SAFE_SCOPED_NPM_PACKAGE_PATTERN = re.compile(
    r"^@[a-zA-Z0-9][a-zA-Z0-9._-]*/[a-zA-Z0-9][a-zA-Z0-9._-]*$"
)
SAFE_DYNAMIC_TOOL_NAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{1,128}$")
logger = logging.getLogger(__name__)

VISION_TOOL_NAMES = {
    "create_vision",
    "generate_model",
    "generate_image",
    "capture_viewport",
    "fetch_reference",
    "export_model",
    "promote_item",
    "promote_to_vision",
    "set_parameter",
    "update_vision",
    "update_vision_metadata",
    "get_model_info",
    "register_tool",
    "register_vision_tool",
}

INTERACTION_TYPE_OVERRIDES = {
    "run_script": "choose",
    "search_store": "choose",
    "run_custom_test": "choose",
    "generate_test_code": "choose",
    "export_model": "choose",
}

_INSPECT_ROUTE_TOOL_HINTS = {
    "list_tools",
    "read_file",
    "read",
    "search_items",
    "list_items",
    "get_item",
}
_RECOVERY_ROUTE_TOOL_HINTS = {
    "search_store",
    "install_store_package",
    "register_tool",
}
_LIVE_CREATION_ROUTE_TOOL_HINTS = {
    "run_script",
    "write_file",
    "install_package",
    "register_tool",
}
_LOCAL_ROUTE_CLASS_HINTS = {
    "meta": "local_inspect",
    "retrieval": "local_inspect",
    "creative": "local_artifact",
    "operational": "local_artifact",
    "destructive": "local_artifact",
    "external": "local_artifact",
}
_READ_ONLY_TOOL_PREFIXES = ("get_", "list_", "read_", "search_", "summarize_")
_ADMINISTRATIVE_TOOL_NAMES = {"spawn_agent"}
_PERMISSION_CONFIRMATION_TOOL_NAMES = {
    "delete_agent",
    "delete_file",
    "delete_item",
    "delete_saved_view",
    "delete_tool",
    "delete_vision",
    "disable_agent",
    "disable_plugin",
    "enable_plugin",
    "fetch_reference",
    "install_package",
    "install_store_package",
    "read_url",
    "register_tool",
    "register_vision_tool",
    "run_custom_test",
    "run_script",
    "spawn_agent",
    "toggle_tool",
    "uninstall_plugin",
    "update_setting",
    "update_tool",
    "web_search",
}


def _slugify(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9._-]+", "_", value.strip())
    text = text.strip("._-")
    return text.lower() or "test"


def _truthy_env(name: str) -> bool:
    token = str(os.getenv(name, "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


def _csv_env(name: str) -> set[str]:
    raw = str(os.getenv(name, "")).strip()
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


def _normalize_project_id(project_id: Any) -> Optional[str]:
    return normalize_project_scope_token(project_id)


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _is_safe_package_name(token: str) -> bool:
    if SAFE_PACKAGE_NAME_PATTERN.fullmatch(token):
        return True
    return bool(SAFE_SCOPED_NPM_PACKAGE_PATTERN.fullmatch(token))


@dataclass
class _SimpleParam:
    value: float
    min: Optional[float] = None
    max: Optional[float] = None
    unit: str = "mm"
    description: str = ""


class _FallbackModel:
    def __init__(self):
        self.material = type("_Material", (), {"name": ""})()


class _FallbackBuilder:
    """Lightweight builder used when 3D geometry dependencies are unavailable."""

    def __init__(self):
        self.model = _FallbackModel()
        self._params: Dict[str, _SimpleParam] = {}

    def get_params(self) -> Dict[str, _SimpleParam]:
        return self._params

    def set_param(self, name: str, value: float) -> None:
        if name not in self._params:
            self._params[name] = _SimpleParam(
                value, None, None, "", "Dynamic parameter"
            )
            return
        param = self._params[name]
        candidate = value
        if isinstance(param.min, (int, float)):
            candidate = max(float(param.min), candidate)
        if isinstance(param.max, (int, float)):
            candidate = min(float(param.max), candidate)
        param.value = candidate

    def get_bounding_box(self):
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)

    def get_size(self):
        _minimum, maximum = self.get_bounding_box()
        return maximum

    def export_stl(self, filename: str):
        Path(filename).write_text("Fallback STL export\n", encoding="utf-8")

    def export_step(self, filename: str):
        Path(filename).write_text("Fallback STEP export\n", encoding="utf-8")

    def export_obj(self, filename: str):
        Path(filename).write_text("# Fallback OBJ export\n", encoding="utf-8")



def _compat_fetch_url_bytes(url: str, **kwargs: Any):
    manager_module = sys.modules.get("tools.runtime.tool_manager")
    fetcher = getattr(manager_module, "fetch_url_bytes", fetch_url_bytes)
    return fetcher(url, **kwargs)


def _compat_validate_http_url(url: str):
    manager_module = sys.modules.get("tools.runtime.tool_manager")
    validator = getattr(manager_module, "validate_http_url", validate_http_url)
    return validator(url)

# Must match host_context.DEFAULT_TOOL_TIMEOUT_SECONDS (the host's per-tool
# wall clock when the letter does not name one).
DEFAULT_HARNESS_TOOL_TIMEOUT_SECONDS = 120
RUN_SCRIPT_TIMEOUT_MARGIN_SECONDS = 5
RUN_SCRIPT_DEFAULT_TIMEOUT_SECONDS = 30

READ_FILE_DEFAULT_LIMIT = 2000
READ_FILE_DEFAULT_MAX_CHARS = 40000
READ_FILE_MAX_CHARS_CEILING = 200000
READ_FILE_LINE_MAX_CHARS = 2000


def _int_arg(value: Any, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else int(default)
    except (TypeError, ValueError):
        return int(default)


def _truthy_arg(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _atomic_write_text(target: Path, text: str) -> None:
    """Write next to the file, then rename over it: a reader (or a crash)
    never sees a half-written file. Keeps the file's permission bits."""
    import tempfile

    try:
        mode = target.stat().st_mode & 0o7777
    except OSError:
        mode = None
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, target)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _ripgrep_json_hits(output: str, limit: int, context: int) -> List[Dict[str, Any]]:
    """Matches from `rg --json -C n` with their before/after context lines."""
    hits: List[Dict[str, Any]] = []
    pending: List[tuple[str, int, str]] = []  # context lines seen before a match
    for raw in output.splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        kind = event.get("type")
        data = event.get("data") or {}
        if kind not in {"match", "context"}:
            if kind == "begin":
                pending = []
            continue
        path_text = str(((data.get("path") or {}).get("text")) or "")
        number = int(data.get("line_number") or 0)
        text = str(((data.get("lines") or {}).get("text")) or "").rstrip("\n")[:400]
        if kind == "context":
            if hits and hits[-1]["path"] == path_text and 0 < number - hits[-1]["line"] <= context:
                hits[-1]["after"].append(text)
            pending.append((path_text, number, text))
            pending = pending[-context:]
            continue
        if len(hits) >= limit:
            break
        before = [
            item[2]
            for item in pending
            if item[0] == path_text and 0 < number - item[1] <= context
        ]
        hits.append(
            {"path": path_text, "line": number, "text": text, "before": before, "after": []}
        )
        pending = []
    return hits


def _page_text_lines(
    content: str,
    *,
    path: str,
    size_bytes: int,
    offset: int,
    limit: int,
    max_chars: int,
    numbered: bool,
) -> Dict[str, Any]:
    """One page of a text file: whole lines, paging facts first, content last.

    The paging keys come before `content` so a reader (or a cap that cuts the
    serialized result) sees `truncated` / `next_offset` even when the content
    itself is cut off.
    """
    lines = content.splitlines()
    total = len(lines)
    start = min(offset, total + 1)
    width = max(4, len(str(total)))
    out: List[str] = []
    used = 0
    index = start - 1
    long_lines = 0
    while index < total and len(out) < limit:
        line = lines[index]
        if len(line) > READ_FILE_LINE_MAX_CHARS:
            line = line[:READ_FILE_LINE_MAX_CHARS] + f" … [line cut at {READ_FILE_LINE_MAX_CHARS} chars]"
            long_lines += 1
        text = f"{index + 1:>{width}}\t{line}" if numbered else line
        cost = len(text) + 1
        if out and used + cost > max_chars:
            break
        out.append(text)
        used += cost
        index += 1
    end = start + len(out) - 1
    truncated = index < total
    result: Dict[str, Any] = {
        "path": path,
        "total_lines": total,
        "offset": start,
        "end_line": max(end, start - 1),
        "truncated": truncated,
    }
    if truncated:
        result["next_offset"] = index + 1
        result["note"] = (
            f"Showing lines {start}-{end} of {total}. Call read_file with "
            f"offset={index + 1} to read the next page."
        )
    elif start > total and total:
        result["note"] = f"offset {offset} is past the end of the file ({total} lines)."
    if long_lines:
        result["long_lines_cut"] = long_lines
    result["size_bytes"] = size_bytes
    result["line_numbers"] = numbered
    if not numbered and start == 1 and not truncated and not long_lines:
        # Whole file, raw: hand back the exact text (trailing newline, CRLF).
        result["content"] = content
    else:
        result["content"] = "\n".join(out)
    return result


class ToolExecutionMixin:
    def _execute_unguarded(self, name: str, args: Dict[str, Any]) -> Any:
        tool = self._registry.get(name)
        if tool is None:
            raise KeyError(f"Unknown tool: {name}")
        if not tool.enabled:
            raise RuntimeError(f"Tool is disabled: {name}")
        if tool.requires_model and self.builder is None:
            raise RuntimeError(f"Tool requires an active model: {name}")

        normalized_args = self._normalize_compat_execute_args(name, args)
        payload = dict(tool.parameter_values)
        payload.update(normalized_args)
        payload = self._validate_execute_args(tool, payload)
        estimate = self.cost_controller.estimate(name, payload)
        approved_override = bool(
            payload.pop("_permission_approved", False)
            or payload.pop("_cost_approved", False)
            or payload.pop("__approved__", False)
        )
        if bool(payload.pop("_dont_stop_approved", False)) and (
            name in DONT_STOP_AUTO_APPROVED_TOOLS
        ):
            approved_override = True
        ultimate_active = bool(
            getattr(self, "is_ultimate_access_active", lambda: False)()
        )
        if ultimate_active:
            approved_override = True
            try:
                self.sandbox.allow_network_default = True
            except Exception:
                pass
        self._enforce_tool_permission(
            tool=tool,
            payload=payload,
            estimate=estimate,
            approved_override=approved_override,
        )
        decision = self.cost_controller.approve(
            estimate,
            user_approved=approved_override,
        )
        if not decision.approved:
            self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=decision.reason,
                status="blocked",
                result=None,
                error=decision.reason,
                approval_required=True,
            )
            raise RuntimeError(f"{decision.reason}. estimate={estimate.to_dict()}")

        success = False
        result: Any = None
        try:
            result = tool.handler(payload)
            success = True
            result = self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=decision.reason,
                status="succeeded",
                result=result,
                error="",
            )
            return self._attach_cost_metadata(result, estimate, decision.reason)
        except Exception as exc:
            self._record_tool_execution(
                tool=tool,
                payload=payload,
                estimate=estimate,
                approval_reason=decision.reason,
                status="failed",
                result=None,
                error=str(exc),
            )
            raise
        finally:
            self.cost_controller.record_execution(estimate, success=success)
    def execute(self, name: str, args: Dict[str, Any]) -> Any:
        scope = self.get_execution_scope()
        tool_name = str(name or "").strip()
        if (
            scope is not None
            and getattr(scope, "enforced", True)
            and not scope.is_tool_allowed(tool_name)
        ):
            raise RuntimeError(
                f"Tool '{tool_name}' is outside the approved execution scope."
            )
        tool = self.get_tool_definition(tool_name)
        if tool is not None and not self._filter_tools_for_scope(
            [tool], self._active_scope_project_id()
        ):
            raise RuntimeError(
                f"Tool '{tool_name}' is not active for the current project."
            )
        return self._execute_unguarded(tool_name, args)
    def _normalize_compat_execute_args(
        self,
        name: str,
        args: Dict[str, Any] | None,
    ) -> Dict[str, Any]:
        payload = dict(args or {})
        if str(name).strip().lower() != "web_search":
            return payload

        action = payload.get("action")
        if not isinstance(action, dict):
            return payload

        action_type = str(action.get("type", "")).strip().lower()
        if action_type != "search":
            return payload

        query = action.get("query")
        if "query" not in payload and query not in (None, ""):
            payload["query"] = query

        if "max_results" not in payload:
            for candidate_key in ("max_results", "numResults"):
                if candidate_key in action and action.get(candidate_key) not in (
                    None,
                    "",
                ):
                    payload["max_results"] = action.get(candidate_key)
                    break

        return payload
    def register_builtin_tools(self) -> None:
        self.register(
            ToolDefinition(
                name="read_file",
                description=(
                    "Read a text file (or a PDF's text) from the workspace, one page of "
                    f"lines at a time: up to {READ_FILE_DEFAULT_LIMIT} lines and "
                    f"{READ_FILE_DEFAULT_MAX_CHARS} characters per call. The result "
                    "gives total_lines, truncated and next_offset before the content; "
                    "when truncated is true, call again with offset=next_offset to read "
                    "the next page. Lines in content are numbered (\"  12\\t...\"); the "
                    "number and tab are not part of the file."
                ),
                parameters={
                    "path": ParamSchema(
                        type="string",
                        description="Absolute or workspace-relative file path",
                        required=True,
                    ),
                    "offset": ParamSchema(
                        type="integer",
                        description="First line to return (1-based). Default 1.",
                        default=1,
                    ),
                    "limit": ParamSchema(
                        type="integer",
                        description=f"Maximum lines to return. Default {READ_FILE_DEFAULT_LIMIT}.",
                        default=READ_FILE_DEFAULT_LIMIT,
                    ),
                    "max_chars": ParamSchema(
                        type="integer",
                        description=(
                            "Maximum characters of content per call (whole lines; "
                            f"default {READ_FILE_DEFAULT_MAX_CHARS})"
                        ),
                        default=READ_FILE_DEFAULT_MAX_CHARS,
                    ),
                },
                handler=self._handle_read_file,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="write_file",
                description=(
                    "Create or overwrite a UTF-8 text file in the workspace. "
                    "When the user asks for a file but does not provide a literal path, "
                    "choose a concise, descriptive filename with the appropriate extension."
                ),
                parameters={
                    "path": ParamSchema(
                        type="string",
                        description=(
                            "Absolute or workspace-relative output file path. "
                            "Use a safe, concise filename such as human-evolution.md when choosing one."
                        ),
                        required=True,
                    ),
                    "content": ParamSchema(
                        type="string",
                        description="Complete UTF-8 text content to write into the file",
                        required=True,
                    ),
                },
                handler=self._handle_write_file,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="list_dir",
                description=(
                    "List files and folders on disk in a workspace directory. "
                    "Use this to see the tree. Do not use list_files for that — "
                    "list_files is inventory records, not a folder listing."
                ),
                parameters={
                    "path": ParamSchema(
                        type="string",
                        description="Absolute or workspace-relative directory. Default is the workspace root.",
                        default=".",
                    ),
                    "max_entries": ParamSchema(
                        type="integer",
                        description="Maximum entries to return",
                        default=200,
                    ),
                    "include_hidden": ParamSchema(
                        type="boolean",
                        description="Include dotfiles and dot-directories",
                        default=False,
                    ),
                    "depth": ParamSchema(
                        type="integer",
                        description="Folder recursion depth (1 to 4). Default is 1 for immediate children only.",
                        default=1,
                    ),
                },
                handler=self._handle_list_dir,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="search_code",
                description=(
                    "Search file contents in the workspace for a pattern. "
                    "Prefer this over shelling out to find code."
                ),
                parameters={
                    "pattern": ParamSchema(
                        type="string",
                        description="Text or regular expression to search for",
                        required=True,
                    ),
                    "path": ParamSchema(
                        type="string",
                        description="File or directory to search. Default is the workspace root.",
                        default=".",
                    ),
                    "glob": ParamSchema(
                        type="string",
                        description="Optional filename glob such as *.py or *.ts",
                    ),
                    "max_results": ParamSchema(
                        type="integer",
                        description="Maximum matching lines to return",
                        default=50,
                    ),
                    "context": ParamSchema(
                        type="integer",
                        description="Lines of context to show before and after each match (0 to 10). Default 0.",
                        default=0,
                    ),
                },
                handler=self._handle_grep,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="find_files",
                description=(
                    "Find files by glob pattern, e.g. **/*.py or src/**/test_*.ts. "
                    "Returns matching file paths, newest first. Skips .git, "
                    "node_modules and __pycache__."
                ),
                parameters={
                    "pattern": ParamSchema(
                        type="string",
                        description="Glob pattern relative to path; ** matches any depth",
                        required=True,
                    ),
                    "path": ParamSchema(
                        type="string",
                        description="Directory to search from. Default is the workspace root.",
                        default=".",
                    ),
                    "max_results": ParamSchema(
                        type="integer",
                        description="Maximum paths to return (1 to 1000)",
                        default=200,
                    ),
                },
                handler=self._handle_find_files,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="search_replace",
                description=(
                    "Replace an exact text hunk in an existing file. "
                    "Prefer this over write_file when changing part of a file. "
                    "Fails if old_string is missing or occurs more than once, "
                    "unless replace_all is true. For several changes to one file, "
                    "pass edits=[{old_string, new_string, replace_all?}, ...]: they "
                    "apply in order and all-or-nothing (if one fails, the file is "
                    "left untouched). The file is written atomically."
                ),
                parameters={
                    "path": ParamSchema(
                        type="string",
                        description="Absolute or workspace-relative file path",
                        required=True,
                    ),
                    "old_string": ParamSchema(
                        type="string",
                        description="Exact text to find. Include enough surrounding lines to be unique. Not needed when edits is given.",
                    ),
                    "new_string": ParamSchema(
                        type="string",
                        description="Replacement text",
                    ),
                    "replace_all": ParamSchema(
                        type="boolean",
                        description="Replace every occurrence instead of requiring a unique match",
                        default=False,
                    ),
                    "edits": ParamSchema(
                        type="array",
                        description="Optional list of {old_string, new_string, replace_all} applied in order, all or nothing",
                    ),
                },
                handler=self._handle_search_replace,
                category="filesystem",
            )
        )

        self.register(
            ToolDefinition(
                name="run_script",
                description=(
                    "Run a short script (python, shell or node) and return its exit code, "
                    "stdout and stderr. Starts in the workspace root, or in cwd. Wall-clock "
                    f"timeout: {RUN_SCRIPT_DEFAULT_TIMEOUT_SECONDS} s by default, never more "
                    "than the host's tool timeout minus 5 s "
                    f"({DEFAULT_HARNESS_TOOL_TIMEOUT_SECONDS - RUN_SCRIPT_TIMEOUT_MARGIN_SECONDS} s "
                    "unless that was raised); on timeout the script and every process it "
                    "started are killed. For a dev server, a watcher, a long build or a "
                    "test suite that may outrun that, use create_run + start_run and poll "
                    "get_run_status instead. Python scripts cannot start subprocesses; "
                    "use language=shell for git, npm, pytest and other commands."
                ),
                parameters={
                    "code": ParamSchema(
                        type="string",
                        description="Script source (for shell: the commands to run)",
                        required=True,
                    ),
                    "language": ParamSchema(
                        type="string",
                        enum=["python", "shell", "node"],
                        default="python",
                        description="Script language",
                    ),
                    "cwd": ParamSchema(
                        type="string",
                        description="Working directory, absolute or workspace-relative; must be inside the workspace. Default the workspace root.",
                    ),
                    "env": ParamSchema(
                        type="object",
                        description="Extra environment variables for the script, e.g. {\"CI\": \"1\"}",
                    ),
                    "timeout_seconds": ParamSchema(
                        type="integer",
                        description=(
                            f"Wall-clock timeout in seconds (default {RUN_SCRIPT_DEFAULT_TIMEOUT_SECONDS}; "
                            "capped at the host tool timeout minus 5 s)"
                        ),
                    ),
                    "max_memory_mb": ParamSchema(
                        type="integer",
                        description="Optional address-space limit in MB. Off by default (node and numpy need more than a small cap).",
                    ),
                    "allow_network": ParamSchema(
                        type="boolean",
                        description="Enable outbound network access for python scripts",
                        default=False,
                    ),
                },
                handler=self._handle_run_script,
                category="execution",
            )
        )

        self.register(
            ToolDefinition(
                name="install_package",
                description="Install Python/npm package in workspace sandbox",
                parameters={
                    "name": ParamSchema(
                        type="string",
                        description="Package identifier",
                        required=True,
                    ),
                    "manager": ParamSchema(
                        type="string",
                        enum=["auto", "pip", "npm"],
                        default="auto",
                        description="Package manager",
                    ),
                },
                handler=self._handle_install_package,
                category="execution",
            )
        )

        self.register(
            ToolDefinition(
                name="web_search",
                description=(
                    "Search the public web and return top result links with titles "
                    "and snippets. Uses DuckDuckGo HTML/Lite (no API key)."
                ),
                parameters={
                    "query": ParamSchema(
                        type="string",
                        description="Search query",
                        required=True,
                    ),
                    "max_results": ParamSchema(
                        type="integer",
                        description="Maximum results (1-10)",
                        default=5,
                    ),
                },
                handler=self._handle_web_search,
                category="research",
            )
        )

        self.register(
            ToolDefinition(
                name="read_url",
                description="Fetch and extract text from URL",
                parameters={
                    "url": ParamSchema(
                        type="string",
                        description="HTTP/HTTPS URL",
                        required=True,
                    ),
                    "max_chars": ParamSchema(
                        type="integer",
                        description="Maximum characters in response",
                        default=15000,
                    ),
                },
                handler=self._handle_read_url,
                category="research",
            )
        )

        self.register(
            ToolDefinition(
                name="memory_store",
                description=(
                    "Store a legacy tool scratch note. This is not Forge memory "
                    "and is never injected into prompt-critical context."
                ),
                parameters={
                    "text": ParamSchema(
                        type="string",
                        description="Memory note text",
                        required=True,
                    ),
                    "tags": ParamSchema(
                        type="array",
                        description="Optional tags",
                        items={"type": "string"},
                    ),
                    "key": ParamSchema(
                        type="string",
                        description="Optional external key",
                    ),
                },
                handler=self._handle_memory_store,
                category="memory",
            )
        )

        self.register(
            ToolDefinition(
                name="format_adapter",
                description="Convert data or files between supported formats",
                parameters={
                    "source_path": ParamSchema(
                        type="string",
                        description="Source file path",
                        required=True,
                    ),
                    "target_format": ParamSchema(
                        type="string",
                        description="Target format token",
                        required=True,
                    ),
                    "target_path": ParamSchema(
                        type="string",
                        description="Optional output path",
                    ),
                },
                handler=self._handle_format_adapter,
                category="utility",
            )
        )

        self.register(
            ToolDefinition(
                name="search_store",
                description="Search store tools/tests/plugins",
                parameters={
                    "query": ParamSchema(
                        type="string",
                        description="Search query",
                        required=True,
                    ),
                    "category": ParamSchema(
                        type="string",
                        description="all/tools/tests/plugins",
                        default="all",
                    ),
                },
                handler=self._handle_search_store,
                category="store",
            )
        )

        self.register(
            ToolDefinition(
                name="install_store_package",
                description="Install package from local store mirror",
                parameters={
                    "package_id": ParamSchema(
                        type="string",
                        description="Package identifier",
                        required=True,
                    ),
                },
                handler=self._handle_install_store_package,
                category="store",
            )
        )

        self.register(
            ToolDefinition(
                name="set_parameter",
                description="Set a parametric model value",
                parameters={
                    "name": ParamSchema(
                        type="string",
                        description="Parameter name",
                        required=True,
                    ),
                    "value": ParamSchema(
                        type="number",
                        description="New numeric value",
                        required=True,
                    ),
                },
                handler=self._handle_set_parameter,
                category="model",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="get_model_info",
                description="Return model parameters, material, and bounding box",
                parameters={},
                handler=self._handle_get_model_info,
                category="model",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="run_test",
                description="Run a stored simulation test",
                parameters={
                    "test_id": ParamSchema(
                        type="string",
                        description="Test manifest id",
                        required=True,
                    ),
                    "parameters": ParamSchema(
                        type="object",
                        description="Optional parameter overrides",
                    ),
                    "compute": ParamSchema(
                        type="string",
                        description="Optional compute override cpu/small",
                    ),
                },
                handler=self._handle_run_test,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="run_custom_test",
                description="Run ad-hoc Python test code",
                parameters={
                    "name": ParamSchema(type="string", description="Display name"),
                    "code": ParamSchema(
                        type="string",
                        description="Python code containing run_test(context)",
                        required=True,
                    ),
                    "parameters": ParamSchema(
                        type="object",
                        description="Runtime parameter values",
                    ),
                    "model_data": ParamSchema(
                        type="string",
                        description="bbox or mesh",
                        enum=["bbox", "mesh"],
                    ),
                    "compute": ParamSchema(
                        type="string",
                        description="Optional compute override cpu/small",
                    ),
                },
                handler=self._handle_run_custom_test,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="search_tests",
                description="Search local test manifests",
                parameters={
                    "query": ParamSchema(
                        type="string",
                        description="Search text",
                        required=True,
                    )
                },
                handler=self._handle_search_tests,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="generate_test_code",
                description="Generate and register a new Python test package",
                parameters={
                    "description": ParamSchema(
                        type="string",
                        description="Natural language test requirement",
                        required=True,
                    ),
                    "model_data": ParamSchema(
                        type="string",
                        enum=["bbox", "mesh"],
                        description="Model payload type",
                        default="bbox",
                    ),
                    "target_metrics": ParamSchema(
                        type="array",
                        description="Metrics to include",
                        items={"type": "string"},
                    ),
                },
                handler=self._handle_generate_test,
                category="test",
            )
        )

        self.register(
            ToolDefinition(
                name="fetch_reference",
                description="Download web media into the vision store",
                parameters={
                    "url": ParamSchema(
                        type="string",
                        description="HTTP/HTTPS URL",
                        required=True,
                    )
                },
                handler=self._handle_fetch_reference,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="generate_model",
                description="Generate a template-based 3D concept model",
                parameters={
                    "prompt": ParamSchema(
                        type="string",
                        description="Concept prompt",
                        required=True,
                    ),
                    "title": ParamSchema(type="string", description="Optional title"),
                },
                handler=self._handle_generate_model,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="generate_image",
                description="Generate a concept image card",
                parameters={
                    "prompt": ParamSchema(
                        type="string",
                        description="Image prompt",
                        required=True,
                    ),
                    "title": ParamSchema(type="string", description="Optional title"),
                },
                handler=self._handle_generate_image,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="export_model",
                description="Export current model to stl/step/obj",
                parameters={
                    "format": ParamSchema(
                        type="string",
                        required=True,
                        enum=["stl", "step", "obj"],
                        description="Export file format",
                    ),
                    "path": ParamSchema(
                        type="string",
                        description="Optional output path",
                    ),
                },
                handler=self._handle_export_model,
                category="model",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="capture_viewport",
                description="Capture active viewport as base64 PNG",
                parameters={},
                handler=self._handle_capture_viewport,
                category="vision",
            )
        )

        self.register(
            ToolDefinition(
                name="suggest_parameter_fix",
                description="Suggest parameter changes for a failed test",
                parameters={
                    "test_id": ParamSchema(
                        type="string", description="Optional test id"
                    ),
                    "test_result": ParamSchema(
                        type="object",
                        description="Failed test payload",
                        required=True,
                    ),
                },
                handler=self._handle_suggest_fix,
                category="design",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="suggest_param_fix",
                description="Alias of suggest_parameter_fix",
                parameters={
                    "test_id": ParamSchema(
                        type="string", description="Optional test id"
                    ),
                    "test_result": ParamSchema(
                        type="object",
                        description="Failed test payload",
                        required=True,
                    ),
                },
                handler=self._handle_suggest_fix,
                category="design",
                requires_model=True,
            )
        )

        self.register(
            ToolDefinition(
                name="register_tool",
                description=(
                    "Register a new dynamic tool definition with executable handler code"
                ),
                parameters={
                    "name": ParamSchema(
                        type="string",
                        description="Unique tool id to register",
                        required=True,
                    ),
                    "description": ParamSchema(
                        type="string",
                        description="Tool description shown to users",
                        required=True,
                    ),
                    "interaction_type": ParamSchema(
                        type="string",
                        enum=["choose", "toggle", "configure"],
                        default="toggle",
                        description="UI interaction style for the tool",
                    ),
                    "category": ParamSchema(
                        type="string",
                        description="Tool category",
                        default="general",
                    ),
                    "tool_type": ParamSchema(
                        type="string",
                        description="Tool type token",
                        default="system",
                    ),
                    "parameters": ParamSchema(
                        type="object",
                        description="JSON-schema-like parameter definitions",
                        default={},
                    ),
                    "defaults": ParamSchema(
                        type="object",
                        description="Default parameter values",
                        default={},
                    ),
                    "output_message": ParamSchema(
                        type="string",
                        description="Optional fixed response message",
                    ),
                    "handler_code": ParamSchema(
                        type="string",
                        description="Optional Python handler code run in sandbox",
                    ),
                    "blueprint": ParamSchema(
                        type="object",
                        description="Reviewable tool plan/blueprint before install",
                        default={},
                    ),
                    "install_status": ParamSchema(
                        type="string",
                        description="Install lifecycle status such as draft, installed, or tested",
                        default="draft",
                    ),
                    "test_status": ParamSchema(
                        type="string",
                        description="Latest test status such as untested, passed, or failed",
                        default="untested",
                    ),
                    "secret_requirements": ParamSchema(
                        type="array",
                        description="Secret names/env vars required by the tool; raw values are stored separately",
                        default=[],
                        items={"type": "string"},
                    ),
                    "network_access": ParamSchema(
                        type="boolean",
                        description="Whether the sandboxed handler may use network access",
                        default=False,
                    ),
                    "network_allowlist": ParamSchema(
                        type="array",
                        description="Declared network hosts the handler expects",
                        default=[],
                        items={"type": "string"},
                    ),
                    "output_schema": ParamSchema(
                        type="object",
                        description="Optional output schema declaration",
                    ),
                    "compute": ParamSchema(
                        type="object",
                        description="Optional compute requirements",
                    ),
                },
                handler=self._handle_register_tool,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        from .drawing_tools import register_drawing_tools

        register_drawing_tools(self)

        from .self_read_tools import register_self_read_tools

        register_self_read_tools(self)

        from .cross_project_tools import register_cross_project_tools

        register_cross_project_tools(self)

        self.register(
            ToolDefinition(
                name="test_tool",
                description="Run a dynamic project tool with test arguments and record its test status",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                    "arguments": ParamSchema(type="object", default={}),
                },
                handler=self._handle_test_tool,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="register_vision_tool",
                description="Deprecated alias of register_tool (defaults category/tool_type to vision)",
                parameters={
                    "name": ParamSchema(type="string", required=True),
                    "description": ParamSchema(type="string", required=True),
                    "interaction_type": ParamSchema(
                        type="string",
                        enum=["choose", "toggle", "configure"],
                        default="toggle",
                    ),
                    "parameters": ParamSchema(type="object", default={}),
                    "defaults": ParamSchema(type="object", default={}),
                    "output_message": ParamSchema(type="string"),
                    "handler_code": ParamSchema(type="string"),
                    "output_schema": ParamSchema(type="object"),
                    "compute": ParamSchema(type="object"),
                },
                handler=self._handle_register_vision_tool,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="spawn_agent",
                description="Register a child agent with an inherited capability envelope",
                parameters={
                    "agent_id": ParamSchema(type="string", required=True),
                    "adapter": ParamSchema(type="string", required=True),
                    "name": ParamSchema(type="string"),
                    "description": ParamSchema(type="string"),
                    "capabilities": ParamSchema(type="object", default={}),
                    "enabled": ParamSchema(type="boolean", default=True),
                    "metadata": ParamSchema(type="object", default={}),
                    "adapter_ref": ParamSchema(type="string"),
                    "profile": ParamSchema(type="string"),
                    "settings_ref": ParamSchema(type="string"),
                    "adapter_reference": ParamSchema(type="object", default={}),
                    "creator_agent_id": ParamSchema(type="string"),
                },
                handler=self._handle_spawn_agent,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_agents",
                description="List the registered agent definitions and active agent",
                parameters={},
                handler=self._handle_list_agents,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="list_tools",
                description="List available tool definitions",
                parameters={
                    "include_disabled": ParamSchema(type="boolean", default=True),
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_tools,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="disable_agent",
                description="Disable a registered agent by ID",
                parameters={"agent_id": ParamSchema(type="string", required=True)},
                handler=self._handle_disable_agent,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_agent",
                description="Delete a registered agent by ID",
                parameters={"agent_id": ParamSchema(type="string", required=True)},
                handler=self._handle_delete_agent,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="toggle_tool",
                description="Enable or disable a tool by name",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                    "enabled": ParamSchema(type="boolean", required=True),
                },
                handler=self._handle_toggle_tool,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_tool",
                description="Delete a dynamic tool by name",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                },
                handler=self._handle_delete_tool,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_tool",
                description="Update a dynamic tool configuration by name",
                parameters={
                    "tool_name": ParamSchema(type="string", required=True),
                    "enabled": ParamSchema(type="boolean"),
                    "parameters": ParamSchema(type="object"),
                },
                handler=self._handle_update_tool,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="update_setting",
                description="Read or update a workspace setting value",
                parameters={
                    "key": ParamSchema(type="string", required=True),
                    "value": ParamSchema(type="string"),
                    "action": ParamSchema(
                        type="string",
                        enum=["read", "write"],
                        default="read",
                    ),
                },
                handler=self._handle_update_setting,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="enable_plugin",
                description="Enable and load a plugin by ID",
                parameters={"plugin_id": ParamSchema(type="string", required=True)},
                handler=self._handle_enable_plugin,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="disable_plugin",
                description="Disable and unload a plugin by ID",
                parameters={"plugin_id": ParamSchema(type="string", required=True)},
                handler=self._handle_disable_plugin,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="uninstall_plugin",
                description="Fully uninstall a plugin (backup + delete)",
                parameters={"plugin_id": ParamSchema(type="string", required=True)},
                handler=self._handle_uninstall_plugin,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="list_files",
                description=(
                    "List Fora file inventory records (not a folder on disk). "
                    "Use list_dir to list a workspace directory."
                ),
                parameters={
                    "role": ParamSchema(type="string", default="all"),
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                    "path": ParamSchema(
                        type="string",
                        description="Optional project-relative directory to scan",
                    ),
                    "query": ParamSchema(
                        type="string",
                        description="Optional case-insensitive filename/path substring",
                    ),
                    "glob": ParamSchema(
                        type="string",
                        description="Optional filename or project-relative path glob",
                    ),
                    "max_depth": ParamSchema(
                        type="integer",
                        default=32,
                        maximum=64,
                    ),
                },
                handler=self._handle_list_files,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="register_file",
                description="Register an existing file path as a durable file record",
                parameters={
                    "path": ParamSchema(
                        type="string",
                        required=True,
                        description="Absolute or workspace-relative path to an existing file",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional file metadata such as title, description, notes, tags, role, or favorite state",
                    ),
                },
                handler=self._handle_register_file,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="update_file",
                description="Update a registered file reference and its metadata",
                parameters={
                    "file_id": ParamSchema(type="string", required=True),
                    "path": ParamSchema(
                        type="string",
                        description="Optional new absolute or workspace-relative path for the file reference",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional file metadata such as title, description, notes, tags, role, or favorite state",
                    ),
                },
                handler=self._handle_update_file,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_file",
                description="Delete a registered file record and optionally its managed file contents",
                parameters={
                    "file_id": ParamSchema(type="string", required=True),
                    "delete_file": ParamSchema(
                        type="boolean",
                        default=False,
                        description="When true, also delete the underlying managed file when possible",
                    ),
                },
                handler=self._handle_delete_file,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="get_item",
                description="Read one durable runtime item by item_id",
                parameters={
                    "item_id": ParamSchema(
                        type="string",
                        required=True,
                        description="Item id returned by create_item or list_items_v2",
                    ),
                },
                handler=self._handle_get_item,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="create_item",
                description="Create a durable runtime item in the context store",
                parameters={
                    "title": ParamSchema(
                        type="string",
                        description="Human-readable title for the item",
                    ),
                    "content": ParamSchema(
                        type="string",
                        required=True,
                        description="Primary item content to persist",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional item metadata such as kind, tags, media_type, data_ref, or related IDs",
                    ),
                },
                handler=self._handle_create_item,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_items",
                description="List durable runtime items in the context store",
                parameters={
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                    "session_id": ParamSchema(type="string"),
                    "kind": ParamSchema(type="string"),
                },
                handler=self._handle_list_items,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_item",
                description="Update an existing runtime item by ID",
                parameters={
                    "item_id": ParamSchema(type="string", required=True),
                    "title": ParamSchema(
                        type="string",
                        description="Optional updated title for the item",
                    ),
                    "content": ParamSchema(
                        type="string",
                        description="Optional updated item content",
                    ),
                    "metadata": ParamSchema(
                        type="object",
                        default={},
                        description="Optional item metadata such as kind, tags, media_type, data_ref, or related IDs",
                    ),
                },
                handler=self._handle_update_item,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_item",
                description="Delete an existing runtime item by ID",
                parameters={
                    "item_id": ParamSchema(type="string", required=True),
                },
                handler=self._handle_delete_item,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        # ── Run CRUD tools ──────────────────────────────────────
        self.register(
            ToolDefinition(
                name="create_run",
                description=(
                    "Create a named Run-panel command. Files in the command must already "
                    "exist; Fora rewrites bare uvicorn/pytest/flask/gunicorn to "
                    "`python3 -m …`. on_setup is ask | auto | never (`fora` = auto; "
                    "Ultimate/auto may install into a project venv). Put pip/npm in "
                    "setup, not glued to every click. start=true starts now and opens "
                    "the URL; if that port is already in use Fora opens the existing server."
                ),
                parameters={
                    "name": ParamSchema(
                        type="string",
                        required=True,
                        description="Human-readable name for the run (e.g. 'Start Server')",
                    ),
                    "command": ParamSchema(
                        type="string",
                        required=True,
                        description="Start command. Use python3 -m uvicorn, not bare uvicorn.",
                    ),
                    "setup": ParamSchema(
                        type="string",
                        description=(
                            "Optional one-time install command "
                            "(e.g. python3 -m pip install -r requirements.txt)"
                        ),
                    ),
                    "on_setup": ParamSchema(
                        type="string",
                        enum=["ask", "auto", "never", "fora"],
                        description=(
                            "ask / auto / never when deps are missing. "
                            "fora is auto. Default auto."
                        ),
                    ),
                    "start": ParamSchema(
                        type="boolean",
                        default=False,
                        description="If true, start this run now and open the URL",
                    ),
                },
                handler=self._handle_create_run,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_runs",
                description="List this project's named command run configurations",
                parameters={
                    "limit": ParamSchema(type="integer", default=50, maximum=200),
                },
                handler=self._handle_list_runs,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_run",
                description="Update an existing named command run by ID",
                parameters={
                    "run_id": ParamSchema(
                        type="string",
                        required=True,
                        description="The run ID to update",
                    ),
                    "name": ParamSchema(
                        type="string",
                        description="Updated name for the run",
                    ),
                    "command": ParamSchema(
                        type="string",
                        description="Updated shell command",
                    ),
                    "setup": ParamSchema(
                        type="string",
                        description="Updated one-time install command",
                    ),
                    "on_setup": ParamSchema(
                        type="string",
                        enum=["ask", "auto", "never", "fora"],
                        description="ask / auto / never (`fora` = auto)",
                    ),
                },
                handler=self._handle_update_run,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="start_run",
                description=(
                    "Start a named run, open its URL, and reuse the port if something "
                    "is already listening. Same ask/auto/never setup policy as create_run."
                ),
                parameters={
                    "run_id": ParamSchema(
                        type="string",
                        required=True,
                        description="The run ID to start",
                    ),
                    "approve_setup": ParamSchema(
                        type="boolean",
                        default=False,
                        description="If on_setup=ask, true means install deps and start",
                    ),
                },
                handler=self._handle_start_run,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="get_run_status",
                description=(
                    "Check a named run's live execution snapshot (status, exit code, "
                    "stdout/stderr tail, url) WITHOUT starting or restarting it. "
                    "Read-only. Use after start_run to inspect evidence before "
                    "claiming a launch works."
                ),
                parameters={
                    "run_id": ParamSchema(
                        type="string",
                        required=True,
                        description="The run ID to inspect",
                    ),
                },
                handler=self._handle_get_run_status,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_run",
                description="Delete an existing named command run by ID",
                parameters={
                    "run_id": ParamSchema(
                        type="string",
                        required=True,
                        description="The run ID to delete",
                    ),
                },
                handler=self._handle_delete_run,
                category="agent",
                tool_type="system",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_visions",
                description="List all vision assets in the context store",
                parameters={
                    "kind": ParamSchema(
                        type="string",
                        enum=["image", "model", "text", "media", "all"],
                        default="all",
                    ),
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_visions,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="get_vision",
                description="Get metadata for a vision asset by ID",
                parameters={"vision_id": ParamSchema(type="string", required=True)},
                handler=self._handle_get_vision,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="get_view_state",
                description="Get the canonical live workspace view state",
                parameters={
                    "include_transient": ParamSchema(
                        type="boolean",
                        default=True,
                    ),
                },
                handler=self._handle_get_view_state,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_view_state",
                description="Update the live workspace view state",
                parameters={
                    "state": ParamSchema(type="object", required=True),
                    "activate": ParamSchema(type="boolean", default=True),
                    "commit_template": ParamSchema(type="boolean", default=False),
                },
                handler=self._handle_update_view_state,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="list_saved_views",
                description="List saved workspace views",
                parameters={
                    "limit": ParamSchema(type="integer", default=20, maximum=100),
                },
                handler=self._handle_list_saved_views,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="save_view",
                description="Persist the current or provided workspace view state",
                parameters={
                    "name": ParamSchema(type="string"),
                    "description": ParamSchema(type="string"),
                    "view_id": ParamSchema(type="string"),
                    "state": ParamSchema(type="object"),
                },
                handler=self._handle_save_view,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="apply_saved_view",
                description="Apply a saved workspace view by ID",
                parameters={
                    "view_id": ParamSchema(type="string", required=True),
                },
                handler=self._handle_apply_saved_view,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_saved_view",
                description="Delete a saved workspace view by ID",
                parameters={
                    "view_id": ParamSchema(type="string", required=True),
                },
                handler=self._handle_delete_saved_view,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="create_vision",
                description="Create or import a vision record from a file or location",
                parameters={
                    "location": ParamSchema(type="string"),
                    "source_file_id": ParamSchema(type="string"),
                    "kind": ParamSchema(type="string"),
                    "title": ParamSchema(type="string"),
                    "source": ParamSchema(type="string", default="local"),
                    "query_id": ParamSchema(type="string"),
                    "parent_vision_id": ParamSchema(type="string"),
                    "metadata": ParamSchema(type="object", default={}),
                },
                handler=self._handle_create_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="delete_vision",
                description="Delete a vision asset by ID",
                parameters={"vision_id": ParamSchema(type="string", required=True)},
                handler=self._handle_delete_vision,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="favorite_vision",
                description="Mark or unmark a vision asset as favorite",
                parameters={
                    "vision_id": ParamSchema(type="string", required=True),
                    "favorite": ParamSchema(type="boolean", required=True),
                },
                handler=self._handle_favorite_vision,
                category="agent",
                tool_type="system",
            )
        )

        self.register(
            ToolDefinition(
                name="update_vision",
                description="Update metadata for an existing vision record",
                parameters={
                    "vision_id": ParamSchema(type="string", required=True),
                    "metadata": ParamSchema(type="object", required=True),
                },
                handler=self._handle_update_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="update_vision_metadata",
                description="Update metadata for an existing vision record",
                parameters={
                    "vision_id": ParamSchema(type="string", required=True),
                    "metadata": ParamSchema(type="object", required=True),
                },
                handler=self._handle_update_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="promote_item",
                description="Promote an item record into a vision",
                parameters={
                    "item_id": ParamSchema(type="string", required=True),
                    "kind": ParamSchema(type="string"),
                    "title": ParamSchema(type="string"),
                    "source": ParamSchema(type="string", default="item"),
                    "metadata": ParamSchema(type="object", default={}),
                },
                handler=self._handle_promote_item,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="promote_to_vision",
                description="Promote a durable file record into a vision",
                parameters={
                    "file_id": ParamSchema(type="string", required=True),
                    "kind": ParamSchema(type="string"),
                    "title": ParamSchema(type="string"),
                    "source": ParamSchema(type="string"),
                    "query_id": ParamSchema(type="string"),
                    "parent_vision_id": ParamSchema(type="string"),
                    "metadata": ParamSchema(type="object", default={}),
                },
                handler=self._handle_promote_to_vision,
                category="vision",
                tool_type="vision",
                interaction_type="configure",
            )
        )

        self.register(
            ToolDefinition(
                name="set_routing",
                description="Change the AI model routing configuration",
                parameters={
                    "mode": ParamSchema(
                        type="string",
                        enum=["manual", "automatic"],
                    ),
                    "model": ParamSchema(type="string"),
                    "task_preset": ParamSchema(type="string"),
                },
                handler=self._handle_set_routing,
                category="agent",
                tool_type="system",
            )
        )

        self._register_inventory_tools_v2()
        self._register_focus_tools()
    def _register_focus_tools(self) -> None:
        self.register(
            ToolDefinition(
                name="update_focus_instructions",
                description=(
                    "Update this session's focus-group instructions, or the project "
                    "instructions, when auto-update is ON. Only succeeds when "
                    "auto-update is ON for that focus or project; otherwise returns "
                    "the reason it was skipped."
                ),
                parameters={
                    "focus_instructions": ParamSchema(
                        type="string",
                        description="New instructions for this session's focus group",
                    ),
                    "project_instructions": ParamSchema(
                        type="string",
                        description="New project-level instructions when they must change",
                    ),
                    "project_goals": ParamSchema(
                        type="string",
                        description=(
                            "Rewritten project goals for the living plan. Sharpen, "
                            "never shrink; say why in one line when you change them."
                        ),
                    ),
                    "work_state": ParamSchema(
                        type="string",
                        description=(
                            "Where you left off and the next move. Leave this before "
                            "stopping so the next shift continues instead of restarting."
                        ),
                    ),
                },
                handler=self._handle_update_focus_instructions,
                category="agent",
                tool_type="system",
            )
        )
    def _handle_update_focus_instructions(self, args: Dict[str, Any]) -> Dict[str, Any]:
        user_id = str(args.pop("_focus_user_id", "") or "").strip()
        project_id = str(args.pop("_focus_project_id", "") or "").strip()
        session_id = str(args.pop("_focus_session_id", "") or "").strip()
        if not user_id or not project_id:
            return {
                "updated": [],
                "skipped": "no_user_identity",
                "message": (
                    "Could not resolve the session identity in the tool layer; "
                    "no instructions were changed."
                ),
            }
        try:
            from harness.fora.backend.services.focus_service import FocusService

            result = FocusService().maybe_update_instructions(
                user_id,
                project_id,
                session_id=session_id or None,
                focus_instructions=(
                    str(args.get("focus_instructions") or "").strip() or None
                ),
                project_instructions=(
                    str(args.get("project_instructions") or "").strip() or None
                ),
                project_goals=(
                    str(args.get("project_goals") or "").strip() or None
                ),
                work_state=(
                    str(args.get("work_state") or "").strip() or None
                ),
            )
        except Exception as exc:  # pragma: no cover - defensive
            return {
                "updated": [],
                "skipped": "service_error",
                "error": str(exc),
                "message": (
                    "Instructions were not changed because the focus service "
                    "was unavailable."
                ),
            }
        updated = set(result.get("updated") or [])
        if "focus" in updated:
            message = "Focus instructions updated."
        elif "project" in updated and "project_goals" in updated:
            message = "Project instructions and goals updated."
        elif "project" in updated:
            message = "Project instructions updated."
        elif "project_goals" in updated:
            message = "Project goals updated."
        elif "work_state" in updated:
            message = "Work state noted."
        else:
            message = (
                "No changes: the focus/project toggles are off or no "
                "new instructions were provided."
            )
        return {
            **result,
            "message": message,
        }
    def _inventory_v2_parameters(self, resource_type: str) -> Dict[str, ParamSchema]:
        params: Dict[str, ParamSchema] = {
            "page_size": ParamSchema(type="integer", default=50, maximum=100),
            "cursor": ParamSchema(type="string"),
        }
        if resource_type == "tools":
            params["include_disabled"] = ParamSchema(type="boolean", default=True)
        elif resource_type == "projects":
            params["user_id"] = ParamSchema(type="string")
            params["include_archived"] = ParamSchema(type="boolean", default=False)
            params["project_id"] = ParamSchema(type="string")
        elif resource_type == "files":
            params["role"] = ParamSchema(type="string", default="all")
            params["path"] = ParamSchema(
                type="string",
                description="Optional project-relative directory to scan",
            )
            params["query"] = ParamSchema(
                type="string",
                description="Optional case-insensitive filename/path substring",
            )
            params["glob"] = ParamSchema(
                type="string",
                description="Optional filename or project-relative path glob",
            )
            params["max_depth"] = ParamSchema(
                type="integer",
                default=32,
                maximum=64,
            )
            params["limit"] = ParamSchema(
                type="integer",
                default=500,
                maximum=500,
                description="Maximum workspace files scanned into the bounded inventory",
            )
        elif resource_type == "items":
            params["kind"] = ParamSchema(type="string")
            params["session_id"] = ParamSchema(type="string")
        elif resource_type == "visions":
            params["kind"] = ParamSchema(type="string", default="all")
        return params
    def _inventory_summary_parameters(
        self,
        resource_type: str,
        default_group_field: str,
    ) -> Dict[str, ParamSchema]:
        params: Dict[str, ParamSchema] = {
            "group_by": ParamSchema(type="string", default=default_group_field),
        }
        if resource_type == "tools":
            params["include_disabled"] = ParamSchema(type="boolean", default=True)
        elif resource_type == "projects":
            params["user_id"] = ParamSchema(type="string")
            params["include_archived"] = ParamSchema(type="boolean", default=False)
            params["project_id"] = ParamSchema(type="string")
        elif resource_type == "files":
            params["role"] = ParamSchema(type="string", default="all")
            params["path"] = ParamSchema(type="string")
            params["query"] = ParamSchema(type="string")
            params["glob"] = ParamSchema(type="string")
            params["max_depth"] = ParamSchema(
                type="integer",
                default=32,
                maximum=64,
            )
            params["limit"] = ParamSchema(
                type="integer",
                default=500,
                maximum=500,
            )
        elif resource_type == "items":
            params["kind"] = ParamSchema(type="string")
            params["session_id"] = ParamSchema(type="string")
        elif resource_type == "visions":
            params["kind"] = ParamSchema(type="string", default="all")
        return params
    def _register_inventory_tools_v2(self) -> None:
        for spec in RESOURCE_SPECS.values():
            if spec.legacy_tool_name in self._registry:
                self._set_tool_schema_metadata(
                    spec.legacy_tool_name,
                    deprecated=True,
                    compatibility_only=True,
                    replacement_tools=[spec.v2_tool_name, spec.summary_tool_name],
                )
            elif spec.resource_type == "projects":
                self.register(
                    ToolDefinition(
                        name=spec.legacy_tool_name,
                        description="List workspace projects (compatibility inventory view)",
                        parameters={
                            "user_id": ParamSchema(type="string"),
                            "include_archived": ParamSchema(
                                type="boolean", default=False
                            ),
                            "project_id": ParamSchema(type="string"),
                            "limit": ParamSchema(
                                type="integer", default=20, maximum=100
                            ),
                        },
                        handler=lambda args,
                        rt=spec.resource_type: self._handle_inventory_legacy(rt, args),
                        category="agent",
                        tool_type="system",
                    )
                )
                self._set_tool_schema_metadata(
                    spec.legacy_tool_name,
                    deprecated=True,
                    compatibility_only=True,
                    replacement_tools=[spec.v2_tool_name, spec.summary_tool_name],
                )

            if spec.v2_tool_name not in self._registry:
                self.register(
                    ToolDefinition(
                        name=spec.v2_tool_name,
                        description=f"List {spec.label} using explicit inventory_page_v1 semantics",
                        parameters=self._inventory_v2_parameters(spec.resource_type),
                        handler=lambda args,
                        rt=spec.resource_type: self._handle_inventory_v2(rt, args),
                        category="agent",
                        tool_type="system",
                    )
                )

            if spec.summary_tool_name not in self._registry:
                self.register(
                    ToolDefinition(
                        name=spec.summary_tool_name,
                        description=f"Summarize {spec.label} using inventory_aggregate_v1 semantics",
                        parameters=self._inventory_summary_parameters(
                            spec.resource_type,
                            spec.default_group_field,
                        ),
                        handler=lambda args,
                        rt=spec.resource_type: self._handle_inventory_summary(rt, args),
                        category="agent",
                        tool_type="system",
                    )
                )
    def _handle_inventory_legacy(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._legacy_inventory_result(resource_type, args)
    def _handle_inventory_v2(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._v2_inventory_result(resource_type, args)
    def _handle_inventory_summary(
        self,
        resource_type: str,
        args: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self._summary_inventory_result(resource_type, args)
    def _handle_read_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = str(args.get("path", "")).strip()
        if not raw_path:
            raise ValueError("Missing required parameter: path")
        max_chars = _int_arg(args.get("max_chars"), READ_FILE_DEFAULT_MAX_CHARS)
        max_chars = max(256, min(READ_FILE_MAX_CHARS_CEILING, max_chars))
        offset = max(1, _int_arg(args.get("offset"), 1))
        limit = max(1, _int_arg(args.get("limit"), READ_FILE_DEFAULT_LIMIT))
        numbered = bool(args.get("_line_numbers") or args.get("line_numbers"))

        target = self._resolve_workspace_path(raw_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {target}")

        # Handle PDF files
        if target.suffix.lower() == ".pdf":
            return self._read_pdf_file(target, max_chars)

        # Handle binary files
        try:
            content = target.read_text(encoding="utf-8", errors="strict")
        except (UnicodeDecodeError, ValueError):
            size = target.stat().st_size
            return {
                "path": str(target),
                "binary": True,
                "truncated": False,
                "size_bytes": size,
                "content": f"[Binary file, {size} bytes. Cannot read as text.]",
            }
        return _page_text_lines(
            content,
            path=str(target),
            size_bytes=target.stat().st_size,
            offset=offset,
            limit=limit,
            max_chars=max_chars,
            numbered=numbered,
        )
    def _read_pdf_file(self, target: Path, max_chars: int) -> Dict[str, Any]:
        """Extract text from a PDF file."""
        pages_text: List[str] = []
        num_pages = 0

        # Try pypdf (modern) then PyPDF2 (legacy)
        reader = None
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(target))
        except ImportError:
            try:
                from PyPDF2 import PdfReader as LegacyPdfReader  # type: ignore[import-untyped]

                reader = LegacyPdfReader(str(target))
            except ImportError:
                pass

        if reader is not None:
            num_pages = len(reader.pages)
            total_chars = 0
            for i, page in enumerate(reader.pages):
                try:
                    text = page.extract_text() or ""
                except Exception:
                    text = f"[Page {i + 1}: text extraction failed]"
                if total_chars + len(text) > max_chars:
                    remaining = max_chars - total_chars
                    if remaining > 0:
                        pages_text.append(
                            f"--- Page {i + 1} ---\n{text[:remaining]}\n..."
                        )
                    break
                pages_text.append(f"--- Page {i + 1} ---\n{text}")
                total_chars += len(text)
        else:
            # Fallback: try to read raw bytes and extract printable text
            raw = target.read_bytes()
            # Extract ASCII-printable sequences
            import re as _re

            printable = _re.findall(rb"[\x20-\x7e]{4,}", raw)
            fallback_text = "\n".join(
                chunk.decode("ascii", errors="ignore") for chunk in printable[:500]
            )
            if len(fallback_text) > max_chars:
                fallback_text = fallback_text[:max_chars] + "\n..."
            pages_text = [
                fallback_text
                or "[Could not extract text. Install pypdf: pip install pypdf]"
            ]

        content = "\n\n".join(pages_text)
        return {
            "path": str(target),
            "content": content,
            "truncated": len(content) >= max_chars,
            "size_bytes": target.stat().st_size,
            "format": "pdf",
            "num_pages": num_pages,
        }
    def _handle_write_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = str(args.get("path", "")).strip()
        if not raw_path:
            raise ValueError("Missing required parameter: path")
        content = str(args.get("content", ""))

        target = self._resolve_workspace_path(raw_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        project_root = self._project_file_root()
        if project_root is not None:
            rel = target.relative_to(project_root).as_posix()
            workspace_record = workspace_file_record(
                project_root,
                rel,
                project_id=self._active_scope_project_id(),
            )
            return {
                "path": str(target),
                "file_id": workspace_record["file_id"],
                "location": workspace_record["location"],
                "storage_ref": workspace_record["storage_ref"],
                "size_bytes": len(content.encode("utf-8")),
                "written": True,
            }

        record = self.context_store.register_file(
            target,
            title=target.name,
            source="write_file",
            source_tool_name="write_file",
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )

        return {
            "path": str(target),
            "file_id": record.file_id,
            "location": record.location,
            "storage_ref": record.storage_ref,
            "size_bytes": len(content.encode("utf-8")),
            "written": True,
        }

    _SKIP_DIR_NAMES = frozenset(
        {
            ".git",
            ".hg",
            ".svn",
            "node_modules",
            "__pycache__",
            ".venv",
            "venv",
            "dist",
            "build",
            ".next",
            "target",
            "$recycle.bin",
            "system volume information",
            ".trash",
            ".ds_store",
            "thumbs.db",
        }
    )

    @staticmethod
    def _format_size_bytes(size_bytes: int) -> str:
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"

    def _handle_list_dir(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = str(args.get("path") or ".").strip() or "."
        include_hidden = bool(args.get("include_hidden"))
        try:
            limit = int(args.get("max_entries", 200) or 200)
        except (TypeError, ValueError):
            limit = 200
        limit = max(1, min(1000, limit))
        try:
            depth = int(args.get("depth", 1) or 1)
        except (TypeError, ValueError):
            depth = 1
        depth = max(1, min(4, depth))

        target = self._resolve_workspace_path(raw_path)
        if not target.exists():
            raise FileNotFoundError(f"Directory not found: {target}")
        if not target.is_dir():
            raise ValueError(f"Not a directory: {target}")

        rows: List[Dict[str, Any]] = []
        tree_lines: List[str] = [target.name or str(target)]
        dirs_count = 0
        files_count = 0
        truncated = False

        def _traverse(current_dir: Path, current_depth: int, prefix: str = ""):
            nonlocal dirs_count, files_count, truncated
            if current_depth > depth:
                return
            try:
                items = list(current_dir.iterdir())
            except OSError:
                return

            filtered: List[Path] = []
            for item in items:
                name = item.name
                if not include_hidden and name.startswith("."):
                    continue
                if name.lower() in self._SKIP_DIR_NAMES:
                    continue
                filtered.append(item)

            filtered.sort(key=lambda x: (not x.is_dir(), x.name.lower()))

            for idx, item in enumerate(filtered):
                if len(rows) >= limit:
                    truncated = True
                    break

                is_last = (idx == len(filtered) - 1)
                connector = "└── " if is_last else "├── "
                sub_prefix = "    " if is_last else "│   "

                is_dir = item.is_dir()
                size = 0
                size_formatted = ""
                if is_dir:
                    dirs_count += 1
                    line = f"{prefix}{connector}{item.name}/"
                else:
                    files_count += 1
                    try:
                        size = int(item.stat().st_size)
                    except OSError:
                        size = 0
                    size_formatted = self._format_size_bytes(size)
                    line = f"{prefix}{connector}{item.name} ({size_formatted})"

                tree_lines.append(line)
                row: Dict[str, Any] = {
                    "name": item.name,
                    "type": "dir" if is_dir else "file",
                    "path": str(item),
                    "size_bytes": size,
                    "depth": current_depth,
                }
                if not is_dir:
                    row["size_formatted"] = size_formatted
                rows.append(row)

                if is_dir and current_depth < depth:
                    _traverse(item, current_depth + 1, prefix + sub_prefix)

        _traverse(target, 1)

        return {
            "path": str(target),
            "entries": rows,
            "tree": "\n".join(tree_lines),
            "count": len(rows),
            "dirs_count": dirs_count,
            "files_count": files_count,
            "truncated": truncated,
        }

    def _handle_grep(self, args: Dict[str, Any]) -> Dict[str, Any]:
        pattern = str(args.get("pattern") or "")
        if not pattern:
            raise ValueError("Missing required parameter: pattern")
        raw_path = str(args.get("path") or ".").strip() or "."
        glob = str(args.get("glob") or "").strip()
        try:
            limit = int(args.get("max_results", 50) or 50)
        except (TypeError, ValueError):
            limit = 50
        limit = max(1, min(200, limit))
        context = max(0, min(10, _int_arg(args.get("context"), 0)))
        target = self._resolve_workspace_path(raw_path)
        if not target.exists():
            raise FileNotFoundError(f"Path not found: {target}")
        hits = self._grep_with_ripgrep(target, pattern, glob, limit, context)
        if hits is None:
            hits = self._grep_with_python(target, pattern, glob, limit, context)
        return {
            "path": str(target),
            "pattern": pattern,
            "count": len(hits),
            "hits": hits,
        }

    def _handle_find_files(self, args: Dict[str, Any]) -> Dict[str, Any]:
        pattern = str(args.get("pattern") or "").strip()
        if not pattern:
            raise ValueError("Missing required parameter: pattern")
        if Path(pattern).is_absolute() or ".." in Path(pattern).parts:
            raise ValueError("pattern must be relative to path and must not contain '..'")
        raw_path = str(args.get("path") or ".").strip() or "."
        limit = max(1, min(1000, _int_arg(args.get("max_results"), 200)))
        base = self._resolve_workspace_path(raw_path)
        if not base.is_dir():
            raise NotADirectoryError(f"Not a directory: {base}")
        scope_root = self._access_scope_root()
        found: List[tuple[float, str]] = []
        scanned = 0
        for path in base.glob(pattern):
            scanned += 1
            if scanned > 50000:
                break
            if any(part in self._SKIP_DIR_NAMES for part in path.relative_to(base).parts):
                continue
            if not path.is_file():
                continue
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if not _is_relative_to(resolved, scope_root):
                continue
            try:
                mtime = path.stat().st_mtime
            except OSError:
                mtime = 0.0
            found.append((mtime, str(path)))
        found.sort(key=lambda item: item[0], reverse=True)
        truncated = len(found) > limit
        return {
            "path": str(base),
            "pattern": pattern,
            "count": min(len(found), limit),
            "truncated": truncated,
            "paths": [item[1] for item in found[:limit]],
        }

    def _grep_with_ripgrep(
        self,
        target: Path,
        pattern: str,
        glob: str,
        limit: int,
        context: int = 0,
    ) -> Optional[List[Dict[str, Any]]]:
        import shutil

        binary = shutil.which("rg")
        if not binary:
            return None
        command = [
            binary,
            "-n",
            "-S",
            "--color",
            "never",
            "--max-count",
            str(limit),
            "--glob",
            "!**/.git/**",
            "--glob",
            "!**/node_modules/**",
            "--glob",
            "!**/__pycache__/**",
        ]
        if glob:
            command.extend(["--glob", glob])
        if context:
            command.extend(["--json", "--context", str(context)])
        command.extend(["--", pattern, str(target)])
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        # rg exits 2 on any error, including one unreadable file among many
        # matches; keep the matches it did print. A bad pattern prints none.
        if completed.returncode not in {0, 1} and not (completed.stdout or "").strip():
            if completed.returncode == 2 and "regex parse error" in (completed.stderr or ""):
                raise ValueError(f"Invalid pattern: {(completed.stderr or '').strip()[:400]}")
            return None
        if context:
            return _ripgrep_json_hits(completed.stdout or "", limit, context)
        hits: List[Dict[str, Any]] = []
        for line in (completed.stdout or "").splitlines():
            if len(hits) >= limit:
                break
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            path_text, line_no, text = parts[0], parts[1], parts[2]
            try:
                number = int(line_no)
            except ValueError:
                continue
            hits.append(
                {
                    "path": path_text,
                    "line": number,
                    "text": text[:400],
                }
            )
        return hits

    def _grep_with_python(
        self,
        target: Path,
        pattern: str,
        glob: str,
        limit: int,
        context: int = 0,
    ) -> List[Dict[str, Any]]:
        import fnmatch

        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid pattern: {exc}") from exc
        files: List[Path] = []
        if target.is_file():
            files = [target]
        else:
            for path in target.rglob("*"):
                if not path.is_file():
                    continue
                if any(part in self._SKIP_DIR_NAMES for part in path.parts):
                    continue
                if glob and not fnmatch.fnmatch(path.name, glob):
                    continue
                files.append(path)
                if len(files) > 4000:
                    break
        hits: List[Dict[str, Any]] = []
        for path in files:
            try:
                content = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            lines = content.splitlines()
            for index, line in enumerate(lines, 1):
                if regex.search(line):
                    hit: Dict[str, Any] = {
                        "path": str(path),
                        "line": index,
                        "text": line[:400],
                    }
                    if context:
                        hit["before"] = [
                            item[:400] for item in lines[max(0, index - 1 - context) : index - 1]
                        ]
                        hit["after"] = [item[:400] for item in lines[index : index + context]]
                    hits.append(hit)
                    if len(hits) >= limit:
                        return hits
        return hits

    def _handle_search_replace(self, args: Dict[str, Any]) -> Dict[str, Any]:
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            raise ValueError("Missing required parameter: path")
        raw_edits = args.get("edits")
        edits: List[Dict[str, Any]] = []
        if isinstance(raw_edits, list) and raw_edits:
            for index, item in enumerate(raw_edits, 1):
                if not isinstance(item, dict):
                    raise ValueError(f"edits[{index}] must be an object with old_string and new_string")
                edits.append(dict(item))
        else:
            edits.append(
                {
                    "old_string": args.get("old_string") if "old_string" in args else "",
                    "new_string": args.get("new_string") if "new_string" in args else "",
                    "replace_all": args.get("replace_all"),
                }
            )
        target = self._resolve_workspace_path(raw_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {target}")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"File is not UTF-8 text: {target}") from exc
        updated = content
        replaced_total = 0
        many = len(edits) > 1
        for index, edit in enumerate(edits, 1):
            label = f"edits[{index}]: " if many else ""
            old = str(edit.get("old_string") or "")
            if not old:
                raise ValueError(f"{label}Missing required parameter: old_string")
            new = str(edit.get("new_string") if edit.get("new_string") is not None else "")
            replace_all = _truthy_arg(edit.get("replace_all"))
            count = updated.count(old)
            if count == 0:
                raise ValueError(
                    f"{label}old_string was not found in the file."
                    + (" No edit was applied." if many else "")
                )
            if count > 1 and not replace_all:
                raise ValueError(
                    f"{label}old_string occurs {count} times. Pass replace_all=true "
                    "or include more surrounding text so the hunk is unique."
                    + (" No edit was applied." if many else "")
                )
            updated = updated.replace(old, new) if replace_all else updated.replace(old, new, 1)
            replaced_total += count if replace_all else 1
        _atomic_write_text(target, updated)
        result: Dict[str, Any] = {
            "path": str(target),
            "replaced": replaced_total,
            "size_bytes": len(updated.encode("utf-8")),
            "written": True,
        }
        if many:
            result["edits_applied"] = len(edits)
        return result
    def _handle_run_script(self, args: Dict[str, Any]) -> Dict[str, Any]:
        code = str(args.get("code", ""))
        if not code.strip():
            raise ValueError("Missing required parameter: code")

        language = str(args.get("language", "python")).strip().lower() or "python"
        requested = _int_arg(
            args.get("timeout_seconds"),
            RUN_SCRIPT_DEFAULT_TIMEOUT_SECONDS,
        )
        # The host stops waiting after its tool timeout; the script must be
        # dead before that, or it keeps running with nobody reading it.
        harness_timeout = _int_arg(
            args.get("_harness_tool_timeout_seconds"),
            DEFAULT_HARNESS_TOOL_TIMEOUT_SECONDS,
        )
        ceiling = max(1, harness_timeout - RUN_SCRIPT_TIMEOUT_MARGIN_SECONDS)
        timeout = max(1, min(requested, ceiling))
        raw_memory = args.get("max_memory_mb")
        memory_mb = _int_arg(raw_memory, 0) if raw_memory not in (None, "") else 0
        allow_network = bool(
            args.get("allow_network", self.sandbox.allow_network_default)
        )

        raw_allowed = args.get("allowed_paths")
        scope_root = self._access_scope_root()
        allowed_paths: List[Path] = [scope_root]
        if isinstance(raw_allowed, list):
            for item in raw_allowed:
                token = str(item).strip()
                if not token:
                    continue
                resolved = self._resolve_workspace_path(token)
                if resolved not in allowed_paths:
                    allowed_paths.append(resolved)

        cwd = scope_root
        raw_cwd = str(args.get("cwd") or "").strip()
        if raw_cwd:
            cwd = self._resolve_workspace_path(raw_cwd)
            if not cwd.is_dir():
                raise NotADirectoryError(f"cwd is not a directory: {cwd}")

        raw_env = args.get("env")
        env = (
            {str(key): str(value) for key, value in raw_env.items()}
            if isinstance(raw_env, dict)
            else {}
        )

        result = self.sandbox.execute(
            code=code,
            language=language,
            timeout_seconds=timeout,
            max_memory_mb=max(32, memory_mb) if memory_mb else 0,
            allowed_paths=allowed_paths,
            env=env,
            network_enabled=allow_network,
            cwd=cwd,
            resource_limits=bool(memory_mb),
        )
        payload = result.to_dict()
        if timeout < requested:
            payload.setdefault("metadata", {})["timeout_capped"] = {
                "requested_seconds": requested,
                "used_seconds": timeout,
                "reason": (
                    f"host tool timeout is {harness_timeout} s; scripts stop "
                    f"{RUN_SCRIPT_TIMEOUT_MARGIN_SECONDS} s before it. Use "
                    "create_run/start_run for longer work."
                ),
            }
        return payload
    def _handle_install_package(self, args: Dict[str, Any]) -> Dict[str, Any]:
        package_name = str(args.get("name", "")).strip()
        if not package_name:
            raise ValueError("Missing required parameter: name")
        if not _is_safe_package_name(package_name):
            raise ValueError(
                "Invalid package name. Allowed formats: package_name or @scope/package."
            )

        manager = str(args.get("manager", "auto")).strip().lower() or "auto"
        if manager not in {"auto", "pip", "npm"}:
            manager = "auto"
        if manager == "auto":
            manager = "npm" if package_name.startswith("@") else "pip"
        if manager == "pip" and package_name.startswith("@"):
            raise ValueError("Scoped packages require manager='npm'.")
        if manager == "pip" and "/" in package_name:
            raise ValueError("Invalid package name for pip manager.")

        allowlist = _csv_env("JULIA_PACKAGE_ALLOWLIST")
        if allowlist and package_name not in allowlist:
            raise PermissionError(
                f"Package '{package_name}' is not in JULIA_PACKAGE_ALLOWLIST."
            )
        if _truthy_env("JULIA_PACKAGE_INSTALL_STRICT") and not allowlist:
            raise PermissionError(
                "Package install denied: configure JULIA_PACKAGE_ALLOWLIST when JULIA_PACKAGE_INSTALL_STRICT=1."
            )

        timeout_seconds = int(args.get("timeout_seconds", 180) or 180)
        timeout_seconds = max(10, min(1800, timeout_seconds))

        if manager == "pip":
            target = self.working_dir / ".packages"
            target.mkdir(parents=True, exist_ok=True)
            command = [
                sys.executable,
                "-m",
                "pip",
                "install",
                package_name,
                "--target",
                str(target),
            ]
        else:
            target = self.working_dir / ".node_packages"
            target.mkdir(parents=True, exist_ok=True)
            command = [
                "npm",
                "install",
                package_name,
                "--prefix",
                str(target),
                "--no-audit",
                "--no-fund",
            ]

        try:
            completed = subprocess.run(
                command,
                cwd=str(self.working_dir),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                encoding="utf-8",
                errors="replace",
            )
            return {
                "success": completed.returncode == 0,
                "manager": manager,
                "package": package_name,
                "target": str(target),
                "exit_code": int(completed.returncode),
                "stdout": completed.stdout[-8000:],
                "stderr": completed.stderr[-8000:],
            }
        except FileNotFoundError as exc:
            return {
                "success": False,
                "manager": manager,
                "package": package_name,
                "target": str(target),
                "exit_code": 127,
                "stdout": "",
                "stderr": str(exc),
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "success": False,
                "manager": manager,
                "package": package_name,
                "target": str(target),
                "exit_code": 124,
                "stdout": str(exc.stdout or "")[-8000:],
                "stderr": str(exc.stderr or "")[-8000:],
                "message": f"Install timed out after {timeout_seconds}s",
            }
    def _handle_web_search(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = " ".join(str(args.get("query", "")).split())
        if not query:
            raise ValueError("Missing required parameter: query")
        max_results = int(args.get("max_results", 5) or 5)
        max_results = max(1, min(10, max_results))

        rows: List[Dict[str, Any]] = []
        source = ""
        last_error = ""
        for candidate_url, parser_name in self._web_search_candidate_urls(query):
            try:
                response = _compat_fetch_url_bytes(
                    candidate_url,
                    headers=self._web_search_request_headers(),
                    timeout=15,
                    raise_for_status=False,
                )
            except Exception as exc:
                last_error = str(exc)
                continue

            html = response.body.decode("utf-8", errors="ignore")
            status = int(getattr(response, "status", 200) or 200)
            if status >= 400:
                last_error = f"HTTP {status} from {candidate_url}"
                continue
            if self._web_search_looks_blocked(html):
                last_error = "Search provider returned a bot-challenge page"
                continue

            parsed_rows = self._parse_web_search_html(html, parser_name=parser_name)
            if parsed_rows:
                rows = parsed_rows[:max_results]
                source = parser_name
                break
            last_error = f"No parseable results from {parser_name}"

        if not rows:
            detail = f" ({last_error})" if last_error else ""
            raise RuntimeError(
                "web_search returned no results"
                f"{detail}. Try a different query or retry shortly."
            )

        return {
            "query": query,
            "count": len(rows),
            "results": rows,
            "source": source,
        }

    @staticmethod
    def _web_search_request_headers() -> Dict[str, str]:
        return {
            # Browser-like UA avoids DuckDuckGo bot-challenge pages that the
            # old JuLia-ToolManager token triggered on duckduckgo.com/html.
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

    @staticmethod
    def _web_search_candidate_urls(query: str) -> List[tuple[str, str]]:
        encoded = parse.quote_plus(query)
        return [
            (f"https://html.duckduckgo.com/html/?q={encoded}", "duckduckgo_html"),
            (f"https://lite.duckduckgo.com/lite/?q={encoded}", "duckduckgo_lite"),
            # Legacy path kept last; often returns challenge pages.
            (f"https://duckduckgo.com/html/?q={encoded}", "duckduckgo_legacy_html"),
        ]

    @staticmethod
    def _web_search_looks_blocked(html: str) -> bool:
        lowered = str(html or "").lower()
        markers = (
            "anomaly-modal",
            "anomaly-modal__title",
            "please complete the following challenge",
            "unusual traffic",
            "bot challenge",
            "captcha-delivery",
            "cf-challenge",
        )
        return any(marker in lowered for marker in markers)

    def _decode_web_search_href(self, href: str) -> str:
        value = str(href or "").strip()
        if not value:
            return ""
        if value.startswith("//"):
            value = "https:" + value
        # DuckDuckGo redirect wrappers: /l/?uddg=<urlencoded target>
        try:
            parsed = parse.urlparse(value)
            query = parse.parse_qs(parsed.query)
            if "uddg" in query and query["uddg"]:
                target = parse.unquote(str(query["uddg"][0] or "").strip())
                if target:
                    value = target
            elif "u" in query and "duckduckgo.com" in (parsed.netloc or ""):
                target = parse.unquote(str(query["u"][0] or "").strip())
                if target.startswith("http://") or target.startswith("https://"):
                    value = target
        except Exception:
            pass
        if value.startswith("//"):
            value = "https:" + value
        return value

    def _parse_web_search_html(
        self,
        html: str,
        *,
        parser_name: str,
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        seen_urls: set[str] = set()

        if parser_name in {"duckduckgo_html", "duckduckgo_legacy_html"}:
            anchor_pattern = re.compile(
                r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                re.IGNORECASE | re.DOTALL,
            )
            snippet_pattern = re.compile(
                r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>|'
                r'<div[^>]+class="result__snippet"[^>]*>(.*?)</div>',
                re.IGNORECASE | re.DOTALL,
            )
            snippet_texts = [
                self._strip_html(left or right)
                for left, right in snippet_pattern.findall(html)
            ]
            for idx, match in enumerate(anchor_pattern.finditer(html)):
                href = self._decode_web_search_href(match.group(1))
                title = self._strip_html(match.group(2))
                if not href or not title or href in seen_urls:
                    continue
                if not (href.startswith("http://") or href.startswith("https://")):
                    continue
                seen_urls.add(href)
                rows.append(
                    {
                        "title": title,
                        "url": href,
                        "snippet": (
                            snippet_texts[idx] if idx < len(snippet_texts) else ""
                        ),
                    }
                )
            return rows

        if parser_name == "duckduckgo_lite":
            # Lite markup uses result-link anchors; snippet is often the next cell.
            link_pattern = re.compile(
                r'<a[^>]+class="[^"]*result-link[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
                re.IGNORECASE | re.DOTALL,
            )
            for match in link_pattern.finditer(html):
                href = self._decode_web_search_href(match.group(1))
                title = self._strip_html(match.group(2))
                if not href or not title or href in seen_urls:
                    continue
                if not (href.startswith("http://") or href.startswith("https://")):
                    continue
                seen_urls.add(href)
                # Best-effort snippet from nearby result-snippet class if present.
                tail = html[match.end() : match.end() + 800]
                snippet_match = re.search(
                    r'class="[^"]*result-snippet[^"]*"[^>]*>(.*?)</(?:td|div|span|a)>',
                    tail,
                    re.IGNORECASE | re.DOTALL,
                )
                snippet = (
                    self._strip_html(snippet_match.group(1)) if snippet_match else ""
                )
                rows.append(
                    {
                        "title": title,
                        "url": href,
                        "snippet": snippet,
                    }
                )
            return rows

        return rows
    def _handle_read_url(self, args: Dict[str, Any]) -> Dict[str, Any]:
        url = str(args.get("url", "")).strip()
        if not url:
            raise ValueError("Missing required parameter: url")
        max_chars = int(args.get("max_chars", 15000) or 15000)
        max_chars = max(512, min(200000, max_chars))

        validated_url = _compat_validate_http_url(url).geturl()
        response = _compat_fetch_url_bytes(
            validated_url,
            headers={"User-Agent": "JuLia-ToolManager/0.1"},
            timeout=20,
        )
        body = response.body.decode("utf-8", errors="ignore")
        content_type = str(response.headers.get("Content-Type", "text/plain"))

        is_html = "html" in content_type.lower() or "<html" in body.lower()
        text = self._strip_html(body) if is_html else body
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars] + "\n..."

        return {
            "url": validated_url,
            "content_type": content_type,
            "content": text,
            "truncated": truncated,
            "size_chars": len(text),
        }
    def _handle_memory_store(self, args: Dict[str, Any]) -> Dict[str, Any]:
        text = " ".join(str(args.get("text", "")).split())
        if not text:
            raise ValueError("Missing required parameter: text")

        raw_tags = args.get("tags")
        tags: List[str] = []
        if isinstance(raw_tags, list):
            tags = [str(item).strip() for item in raw_tags if str(item).strip()]

        entry = {
            "id": str(args.get("key") or f"mem_{uuid.uuid4().hex[:10]}"),
            "text": text,
            "tags": tags,
        }
        self._memory_entries.append(entry)
        self._memory_entries = self._memory_entries[-400:]
        self._save_memory_entries()
        return {
            "stored": True,
            "entry": dict(entry),
            "count": len(self._memory_entries),
            "prompt_critical": False,
            "compatibility": "legacy_tool_scratch_memory",
        }
    def _handle_format_adapter(self, args: Dict[str, Any]) -> Dict[str, Any]:
        source_path = str(args.get("source_path", "")).strip()
        if not source_path:
            raise ValueError("Missing required parameter: source_path")
        target_format = str(args.get("target_format", "")).strip()
        if not target_format:
            raise ValueError("Missing required parameter: target_format")

        source = self._resolve_workspace_path(source_path)
        target_path_raw = str(args.get("target_path", "")).strip()
        target_path = (
            self._resolve_workspace_path(target_path_raw) if target_path_raw else None
        )

        output = self.format_adapter.adapt_file(
            source,
            target_format,
            target_path=target_path,
        )
        return {
            "success": True,
            "source_path": str(source),
            "target_format": target_format,
            "converted_path": str(output),
        }
    def _handle_search_store(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query", "")).strip()
        if not query:
            raise ValueError("Missing required parameter: query")
        category = str(args.get("category", "all")).strip() or "all"
        packages = self.store_client.search(query=query, category=category)
        return {
            "query": query,
            "category": category,
            "count": len(packages),
            "results": [item.to_dict() for item in packages[:24]],
        }
    def _handle_install_store_package(self, args: Dict[str, Any]) -> Dict[str, Any]:
        package_id = str(args.get("package_id", "")).strip()
        if not package_id:
            raise ValueError("Missing required parameter: package_id")
        result = self.store_client.install(package_id)
        payload = result.to_dict()
        if not result.success:
            return payload

        package_path = Path(result.path)
        capabilities = [
            dict(item)
            for item in (
                result.capabilities
                or self.store_client.discover_capabilities(package_id)
            )
        ]
        registered_tools: List[Dict[str, Any]] = []
        errors: List[str] = []
        for capability in capabilities:
            try:
                registered_tools.append(
                    self._register_store_package_capability(
                        package_id=package_id,
                        package_path=package_path,
                        capability=capability,
                        persist=True,
                    )
                )
            except Exception as exc:
                name = (
                    str(capability.get("name", "") or package_id).strip() or package_id
                )
                errors.append(f"{name}: {exc}")
        payload["capabilities"] = capabilities
        payload["registered_tools"] = registered_tools
        if errors:
            payload["capability_errors"] = errors
            raise RuntimeError("; ".join(errors))
        return payload
    def _build_store_capability_parameters(
        self,
        capability: Dict[str, Any],
    ) -> Dict[str, Dict[str, Any]]:
        schema = dict(capability.get("schema", {}) or {})
        properties = dict(schema.get("properties", {}) or {})
        required = {
            str(item)
            for item in list(schema.get("required", []) or [])
            if str(item).strip()
        }
        parameters: Dict[str, Dict[str, Any]] = {}
        for raw_name, raw_schema in properties.items():
            name = str(raw_name).strip()
            if not name or not isinstance(raw_schema, dict):
                continue
            parameters[name] = {
                "type": str(raw_schema.get("type", "string") or "string"),
                "description": str(raw_schema.get("description", "") or ""),
                "required": name in required,
            }
            if raw_schema.get("enum") is not None:
                parameters[name]["enum"] = list(raw_schema.get("enum") or [])
            if raw_schema.get("minimum") is not None:
                parameters[name]["minimum"] = raw_schema.get("minimum")
            if raw_schema.get("maximum") is not None:
                parameters[name]["maximum"] = raw_schema.get("maximum")
            if raw_schema.get("default") is not None:
                parameters[name]["default"] = raw_schema.get("default")
            if isinstance(raw_schema.get("items"), dict):
                parameters[name]["items"] = dict(raw_schema["items"])
        return parameters
    def _build_store_capability_handler_code(
        self,
        package_path: Path,
        capability: Dict[str, Any],
    ) -> str:
        handler_name = (
            str(capability.get("handler") or capability.get("method") or "run").strip()
            or "run"
        )
        entrypoint = str(capability.get("entrypoint", "") or "").strip()
        module_name = str(capability.get("module", "") or "").strip()
        if entrypoint:
            module_path = str((package_path / entrypoint).resolve())
            return (
                "import importlib.util\n"
                "import json\n"
                "from pathlib import Path\n"
                f"module_path = Path({json.dumps(module_path)})\n"
                "spec = importlib.util.spec_from_file_location('store_capability_module', module_path)\n"
                "if spec is None or spec.loader is None:\n"
                "    raise RuntimeError(f'Unable to load capability module: {module_path}')\n"
                "module = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(module)\n"
                f"handler = getattr(module, {json.dumps(handler_name)}, None)\n"
                "if handler is None:\n"
                f"    raise RuntimeError({json.dumps(f'Capability handler not found: {handler_name}')})\n"
                "result = handler(args)\n"
                "if result is None:\n"
                "    result = {'status': 'ok'}\n"
                "if not isinstance(result, dict):\n"
                "    result = {'result': result}\n"
                "print(json.dumps(result))\n"
            )
        if module_name:
            package_root = str(package_path.resolve())
            return (
                "import importlib\n"
                "import json\n"
                "import sys\n"
                f"package_root = {json.dumps(package_root)}\n"
                "if package_root not in sys.path:\n"
                "    sys.path.insert(0, package_root)\n"
                f"module = importlib.import_module({json.dumps(module_name)})\n"
                f"handler = getattr(module, {json.dumps(handler_name)}, None)\n"
                "if handler is None:\n"
                f"    raise RuntimeError({json.dumps(f'Capability handler not found: {handler_name}')})\n"
                "result = handler(args)\n"
                "if result is None:\n"
                "    result = {'status': 'ok'}\n"
                "if not isinstance(result, dict):\n"
                "    result = {'result': result}\n"
                "print(json.dumps(result))\n"
            )
        raise ValueError("Store capability must declare either entrypoint or module")
    def _register_store_package_capability(
        self,
        *,
        package_id: str,
        package_path: Path,
        capability: Dict[str, Any],
        persist: bool,
    ) -> Dict[str, Any]:
        name = str(capability.get("name", "") or "").strip()
        description = str(capability.get("description", "") or "").strip()
        if not name or not description:
            raise ValueError("Store capability requires name and description")
        handler_code = self._build_store_capability_handler_code(
            package_path, capability
        )
        registration = self._register_dynamic_tool(
            {
                "name": name,
                "description": description,
                "category": str(capability.get("category", "store") or "store"),
                "tool_type": str(capability.get("tool_type", "analysis") or "analysis"),
                "interaction_type": str(
                    capability.get("interaction_type", "configure") or "configure"
                ),
                "parameters": self._build_store_capability_parameters(capability),
                "output_schema": capability.get("output_schema")
                or dict(capability.get("schema", {}) or {}).get("output"),
                "compute": capability.get("compute"),
                "handler_code": handler_code,
                "source": "store_package",
                "provenance": {
                    "created_by": "store.install",
                    "source": "store_package",
                    "parent_id": package_id,
                },
            },
            check_capability=False,
            persist=False,
            legacy_vision_defaults=False,
        )
        self._set_tool_schema_metadata(
            name,
            package_id=package_id,
            scope_class="package",
        )
        if persist:
            capability_payload = dict(capability)
            capability_payload.setdefault("package_id", package_id)
            self.tool_persistence.save_package_capability(
                package_id=package_id,
                capability=capability_payload,
                handler_code=handler_code,
                project_id=self.project_id,
            )
        tool_payload = dict(registration.get("tool", {}) or {})
        tool_payload["package_id"] = package_id
        return tool_payload
    def _handle_set_parameter(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        name = str(args.get("name") or args.get("parameter") or "").strip()
        if not name:
            raise ValueError("Missing required parameter: name")

        raw_value = args.get("value")
        if raw_value is None:
            raise ValueError("Missing required parameter: value")

        try:
            requested = float(raw_value)
        except Exception as exc:
            raise ValueError(f"Invalid numeric value for '{name}'") from exc

        before = None
        param = self.builder.get_params().get(name)
        if param is not None:
            before = float(param.value)

        self.builder.set_param(name, requested)

        after_param = self.builder.get_params().get(name)
        resolved = float(after_param.value) if after_param is not None else requested
        changed = before is None or abs(before - resolved) > 1e-9
        return {
            "parameter": name,
            "requested": requested,
            "value": resolved,
            "changed": changed,
        }
    def _handle_get_model_info(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        params_payload: Dict[str, Any] = {}
        for name, param in self.builder.get_params().items():
            params_payload[name] = {
                "value": float(param.value),
                "min": float(param.min)
                if isinstance(param.min, (int, float))
                else None,
                "max": float(param.max)
                if isinstance(param.max, (int, float))
                else None,
                "unit": str(param.unit),
                "description": str(param.description),
            }

        (xmin, ymin, zmin), (xmax, ymax, zmax) = self.builder.get_bounding_box()
        sx, sy, sz = self.builder.get_size()
        model = getattr(self.builder, "model", None)
        material_name = "Unknown"
        material = getattr(model, "material", None)
        if material is not None and hasattr(material, "name"):
            material_name = str(material.name)

        return {
            "model": type(model).__name__ if model is not None else "Unknown",
            "material": material_name,
            "parameters": params_payload,
            "bounding_box": {
                "min": [float(xmin), float(ymin), float(zmin)],
                "max": [float(xmax), float(ymax), float(zmax)],
                "size": [float(sx), float(sy), float(sz)],
            },
        }
    def _handle_run_test(self, args: Dict[str, Any]) -> Dict[str, Any]:
        test_id = str(args.get("test_id", "")).strip()
        if not test_id:
            raise ValueError("Missing required parameter: test_id")

        parameters = args.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {}

        compute = str(args.get("compute", "")).strip() or None
        model_source = args.get("model_source")
        if model_source is None and self.builder is not None:
            model_source = self.builder.model

        result = self.compute_bridge.run_store_test(
            test_id=test_id,
            parameter_values=parameters,
            model_source=model_source or "chair",
            compute_override=compute,
        )
        if isinstance(result, dict):
            result.setdefault("test_id", test_id)
            result.setdefault("test_name", str(args.get("name") or test_id))
            result = self._enrich_test_verification(result, baseline_key=test_id)
        return result
    def _handle_run_custom_test(self, args: Dict[str, Any]) -> Dict[str, Any]:
        code = str(args.get("code", "")).strip()
        if not code:
            raise ValueError("Missing required parameter: code")

        name = str(args.get("name", "Custom Test")).strip() or "Custom Test"
        parameters = args.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {}

        model_data = str(args.get("model_data", "bbox")).strip().lower()
        if model_data not in {"bbox", "mesh"}:
            model_data = "bbox"

        pass_criteria = args.get("pass_criteria")
        if not isinstance(pass_criteria, list):
            pass_criteria = []

        compute = str(args.get("compute", "")).strip() or None
        model_source = args.get("model_source")
        if model_source is None and self.builder is not None:
            model_source = self.builder.model

        result = self.compute_bridge.run_custom_test(
            name=name,
            code=code,
            parameter_values=parameters,
            model_source=model_source or "chair",
            model_data=model_data,
            pass_criteria=pass_criteria,
            compute_override=compute,
        )
        if isinstance(result, dict):
            result.setdefault("test_name", name)
            result = self._enrich_test_verification(result, baseline_key="custom_test")
        return result
    def _handle_search_tests(self, args: Dict[str, Any]) -> Dict[str, Any]:
        query = str(args.get("query", "")).strip()
        matches = self.test_store.search(query)
        return {
            "count": len(matches),
            "results": [manifest.to_dict() for manifest in matches[:12]],
        }
    def _handle_generate_test(self, args: Dict[str, Any]) -> Dict[str, Any]:
        description = str(args.get("description", "")).strip()
        if not description:
            raise ValueError("Missing required parameter: description")

        model_data = str(args.get("model_data", "bbox")).strip().lower()
        if model_data not in {"bbox", "mesh"}:
            model_data = "bbox"

        target_metrics = args.get("target_metrics")
        if isinstance(target_metrics, list):
            metrics = [
                str(item).strip() for item in target_metrics if str(item).strip()
            ]
        else:
            metrics = []

        code = self._build_generated_test_code(description, metrics)
        if "def run_test(" not in code:
            raise RuntimeError("Generated test code is missing run_test(context)")

        base_name = _slugify(description)[:36]
        test_id = f"generated_{base_name}" if base_name else "generated_test"
        name = "Generated Test"
        if description:
            name = description[:72]

        manifest = {
            "id": test_id,
            "name": name,
            "version": "1.0.0",
            "description": f"Auto-generated test: {description}",
            "category": "generated",
            "tags": ["generated", "agent"],
            "model_data": model_data,
            "parameters": {
                "scale": {
                    "type": "float",
                    "default": 1.0,
                    "min": 0.1,
                    "max": 5.0,
                    "step": 0.1,
                }
            },
            "compute": {"prefer": "cpu", "node": "small", "estimated_seconds": 10},
            "outputs": [{"name": "score", "type": "float"}],
            "pass_criteria": [{"metric": "score", "operator": ">=", "threshold": 0.5}],
        }

        package = None
        attempt = 0
        while attempt < 5:
            try:
                package = self.test_store.add_test(manifest, code, overwrite=False)
                break
            except FileExistsError:
                attempt += 1
                manifest["id"] = f"{test_id}_{attempt}"

        if package is None:
            raise RuntimeError("Could not allocate a unique id for generated test")

        preview_lines = code.splitlines()[:14]
        preview = "\n".join(preview_lines)
        if len(code.splitlines()) > 14:
            preview += "\n..."

        return {
            "test_id": package.manifest.id,
            "name": package.manifest.name,
            "code_preview": preview,
            "manifest": package.manifest.to_dict(),
        }
    def _handle_fetch_reference(self, args: Dict[str, Any]) -> Dict[str, Any]:
        url = str(args.get("url", "")).strip()
        if not url:
            raise ValueError("Missing required parameter: url")
        asset = self.vision_toolbox.fetch_from_web(url)
        return {
            "vision_id": asset.id,
            "file_id": getattr(asset, "source_file_id", None),
            "title": asset.title,
            "location": asset.location,
            "preview": asset.preview,
        }
    def _handle_generate_model(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prompt = str(args.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("Missing required parameter: prompt")
        title = str(args.get("title", "")).strip() or None
        asset = self.vision_toolbox.generate_model(prompt, title=title)
        return {
            "vision_id": asset.id,
            "file_id": getattr(asset, "source_file_id", None),
            "title": asset.title,
            "location": asset.location,
            "preview": asset.preview,
        }
    def _handle_generate_image(self, args: Dict[str, Any]) -> Dict[str, Any]:
        prompt = str(args.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("Missing required parameter: prompt")
        title = str(args.get("title", "")).strip() or None
        asset = self.vision_toolbox.generate_image(prompt, title=title)
        return {
            "vision_id": asset.id,
            "file_id": getattr(asset, "source_file_id", None),
            "title": asset.title,
            "location": asset.location,
            "preview": asset.preview,
        }
    def _handle_export_model(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        fmt = str(args.get("format", "")).strip().lower()
        if fmt not in {"stl", "step", "obj"}:
            raise ValueError("format must be one of: stl, step, obj")

        raw_path = str(args.get("path", "")).strip()
        if raw_path:
            output_path = self._resolve_workspace_path(raw_path)
        else:
            export_dir = self._access_scope_root() / "exports"
            export_dir.mkdir(parents=True, exist_ok=True)
            output_path = export_dir / f"model_{uuid.uuid4().hex[:10]}.{fmt}"

        output_path.parent.mkdir(parents=True, exist_ok=True)

        if fmt == "stl":
            self.builder.export_stl(str(output_path))
        elif fmt == "step":
            self.builder.export_step(str(output_path))
        else:
            self.builder.export_obj(str(output_path))
        record = self.context_store.register_file(
            output_path,
            title=output_path.name,
            source="export",
            role="export",
            tags=["export", fmt],
            source_tool_name="export_model",
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )

        return {
            "format": fmt,
            "file_id": record.file_id,
            "location": record.location,
            "path": str(output_path),
            "storage_ref": record.storage_ref,
        }
    def _handle_capture_viewport(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        if self.viewport_capturer is None:
            return {
                "success": False,
                "message": "No viewport capturer is configured",
            }
        try:
            payload = self.viewport_capturer() or b""
        except Exception as exc:
            return {
                "success": False,
                "message": str(exc),
            }
        if not payload:
            return {"success": False, "message": "Viewport capture returned no bytes"}

        import base64

        encoded = base64.b64encode(payload).decode("ascii")
        return {
            "success": True,
            "image_base64": encoded,
            "size_bytes": len(payload),
        }
    def _handle_suggest_fix(self, args: Dict[str, Any]) -> Dict[str, Any]:
        if self.builder is None:
            raise RuntimeError("No active model builder")

        test_result = args.get("test_result")
        if not isinstance(test_result, dict):
            raise ValueError("Missing required parameter: test_result")

        params = self.builder.get_params()
        suggestions: List[Dict[str, Any]] = []

        def suggest(param_name: str, factor: float, reason: str) -> None:
            param = params.get(param_name)
            if param is None:
                return
            current = float(param.value)
            target = current * factor
            if isinstance(param.min, (int, float)):
                target = max(float(param.min), target)
            if isinstance(param.max, (int, float)):
                target = min(float(param.max), target)
            if abs(target - current) < 1e-9:
                return
            suggestions.append(
                {
                    "param": param_name,
                    "current": current,
                    "suggested": round(target, 4),
                    "reason": reason,
                }
            )

        criteria = test_result.get("criteria_results")
        if not isinstance(criteria, list):
            criteria = []

        for item in criteria:
            if not isinstance(item, dict):
                continue
            if bool(item.get("passed", False)):
                continue
            metric = str(item.get("metric", "")).lower()
            if "stress" in metric or "impact" in metric:
                suggest(
                    "seat_thickness", 1.1, "Increase section thickness to reduce stress"
                )
                suggest("leg_thickness", 1.08, "Thicker legs improve load handling")
            elif "deflection" in metric:
                suggest("seat_thickness", 1.15, "Higher stiffness lowers deflection")
            elif "tip" in metric or "stability" in metric:
                suggest("seat_width", 1.1, "Wider footprint improves stability")
                suggest("seat_depth", 1.08, "More depth increases support base")
            elif "utilization" in metric or "fit" in metric:
                suggest("seat_width", 0.92, "Slightly reduce width for enclosure fit")
                suggest("seat_depth", 0.92, "Slightly reduce depth for enclosure fit")

        if not suggestions:
            for fallback_name in ("seat_width", "seat_depth", "seat_height"):
                if fallback_name in params:
                    suggest(fallback_name, 0.97, "Conservative adjustment for retest")
                    break

        return {"suggestions": suggestions}
    def _dynamic_secret_env_name(self, value: Any) -> str:
        token = re.sub(r"[^A-Za-z0-9_]+", "_", str(value or "").strip()).strip("_")
        token = token.upper()
        if not token:
            token = "TOOL_SECRET"
        if token[0].isdigit():
            token = f"TOOL_{token}"
        return token
    def _dynamic_secret_ref(
        self,
        *,
        name: str,
        env_name: str,
        project_id: Optional[str],
    ) -> str:
        scope = f"project/{project_id}" if project_id else "workspace"
        return f"secret://{scope}/tools/{name}/{env_name}"
    def _normalize_dynamic_secret_metadata(
        self,
        *,
        name: str,
        project_id: Optional[str],
        raw_requirements: Any,
        raw_secret_values: Any,
        existing_metadata: Dict[str, Any],
        existing_secrets: Dict[str, str],
    ) -> tuple[List[Dict[str, Any]], Dict[str, str], Dict[str, str]]:
        secret_values = raw_secret_values if isinstance(raw_secret_values, dict) else {}
        if raw_requirements is None:
            raw_requirements = existing_metadata.get("secret_requirements", [])
        requirement_rows: List[Dict[str, Any]] = []
        seen_envs: set[str] = set()

        def add_requirement(raw: Any) -> None:
            if isinstance(raw, dict):
                raw_name = raw.get("name") or raw.get("id") or raw.get("env")
                env_name = self._dynamic_secret_env_name(raw.get("env") or raw_name)
                label = str(raw_name or env_name).strip() or env_name
                required = bool(raw.get("required", True))
                description = str(raw.get("description", "") or "")
            else:
                label = str(raw or "").strip()
                if not label:
                    return
                env_name = self._dynamic_secret_env_name(label)
                required = True
                description = ""
            if env_name in seen_envs:
                return
            seen_envs.add(env_name)
            value = (
                secret_values.get(env_name)
                if env_name in secret_values
                else secret_values.get(label)
            )
            requirement_rows.append(
                {
                    "name": label,
                    "env": env_name,
                    "required": required,
                    "description": description,
                    "ref": self._dynamic_secret_ref(
                        name=name,
                        env_name=env_name,
                        project_id=project_id,
                    ),
                    "set": value is not None or env_name in existing_secrets,
                }
            )

        for entry in list(raw_requirements or []):
            add_requirement(entry)
        for key in secret_values.keys():
            env_name = self._dynamic_secret_env_name(key)
            if env_name not in seen_envs:
                add_requirement({"name": str(key), "env": env_name, "required": True})

        secret_refs = {row["env"]: row["ref"] for row in requirement_rows}
        secrets_to_save: Dict[str, str] = {}
        for row in requirement_rows:
            env_name = row["env"]
            raw_value = (
                secret_values.get(env_name)
                if env_name in secret_values
                else secret_values.get(row["name"])
            )
            if raw_value is not None:
                secrets_to_save[env_name] = str(raw_value)
        return requirement_rows, secret_refs, secrets_to_save
    def _normalize_dynamic_tool_metadata(
        self,
        *,
        args: Dict[str, Any],
        name: str,
        project_id: Optional[str],
        existing_metadata: Dict[str, Any],
        existing_secrets: Dict[str, str],
    ) -> tuple[Dict[str, Any], Dict[str, str]]:
        incoming_metadata = args.get("metadata")
        metadata = dict(existing_metadata or {})
        if isinstance(incoming_metadata, dict):
            metadata.update(self._redacted_public_metadata(incoming_metadata))

        raw_secret_values = args.get("secret_values")
        if not isinstance(raw_secret_values, dict):
            raw_secret_values = args.get("secrets")
        requirements, secret_refs, secrets_to_save = self._normalize_dynamic_secret_metadata(
            name=name,
            project_id=project_id,
            raw_requirements=args.get(
                "secret_requirements",
                metadata.get("secret_requirements"),
            ),
            raw_secret_values=raw_secret_values,
            existing_metadata=metadata,
            existing_secrets=existing_secrets,
        )

        blueprint = args.get("blueprint", metadata.get("blueprint"))
        if isinstance(blueprint, str):
            blueprint = {"summary": blueprint}
        elif not isinstance(blueprint, dict):
            blueprint = dict(blueprint or {}) if blueprint else {}

        network_allowlist_raw = args.get(
            "network_allowlist",
            metadata.get("network_allowlist", []),
        )
        network_allowlist = [
            str(item).strip()
            for item in list(network_allowlist_raw or [])
            if str(item).strip()
        ]
        network_access = bool(args.get("network_access", metadata.get("network_access", False)))
        metadata.update(
            {
                "schema": "dynamic_tool_blueprint_v1",
                "blueprint": blueprint,
                "planning_status": str(
                    args.get(
                        "planning_status",
                        metadata.get("planning_status", "draft" if blueprint else "implicit"),
                    )
                    or "draft"
                ),
                "install_status": str(
                    args.get("install_status", metadata.get("install_status", "draft"))
                    or "draft"
                ),
                "test_status": str(
                    args.get("test_status", metadata.get("test_status", "untested"))
                    or "untested"
                ),
                "secret_requirements": requirements,
                "secret_refs": secret_refs,
                "network_access": network_access,
                "network_allowlist": network_allowlist,
            }
        )
        return self._redacted_public_metadata(metadata), secrets_to_save
    def _register_dynamic_tool(
        self,
        args: Dict[str, Any],
        *,
        check_capability: bool = True,
        persist: bool = True,
        legacy_vision_defaults: bool = False,
        audit: bool = True,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if check_capability:
            self._check_capability("can_register_tools")

        name = str(args.get("name", "")).strip()
        if not name:
            raise ValueError("Missing required parameter: name")
        if not SAFE_DYNAMIC_TOOL_NAME_PATTERN.fullmatch(name):
            raise ValueError(
                "Invalid tool name. Use 1-128 chars: letters, numbers, _, ., -."
            )
        if is_reserved_project_tool_name(name):
            raise ValueError(
                f"Tool name '{name}' is reserved by Forge or the OpenCode kernel."
            )

        existing_tool = self._registry.get(name)
        existing_handler_source = ""
        existing_metadata: Dict[str, Any] = {}
        if existing_tool is not None:
            existing = existing_tool
            if not getattr(existing, "is_dynamic", False):
                raise ValueError(f"Cannot overwrite builtin tool: {name}")
            existing_payload = self._tool_to_payload(existing)
            existing_handler_source = self._dynamic_handler_sources.get(name, "")
            existing_metadata = dict(getattr(existing, "metadata", {}) or {})
        else:
            existing_payload = None

        description = str(args.get("description", "")).strip()
        if not description:
            raise ValueError("Missing required parameter: description")

        interaction_type = str(args.get("interaction_type", "toggle")).strip().lower()
        if interaction_type not in {"choose", "toggle", "configure"}:
            raise ValueError(
                "interaction_type must be one of: choose, toggle, configure"
            )

        category_default = "vision" if legacy_vision_defaults else "general"
        type_default = "vision" if legacy_vision_defaults else "system"
        category = (
            str(args.get("category", category_default)).strip() or category_default
        )
        tool_type = str(args.get("tool_type", type_default)).strip() or type_default

        raw_params = args.get("parameters", {})
        if raw_params is None:
            raw_params = {}
        if not isinstance(raw_params, dict):
            raise ValueError("parameters must be an object")
        parameters: Dict[str, ParamSchema] = {}
        for raw_key, raw_schema in raw_params.items():
            key = str(raw_key).strip()
            if not key:
                continue
            parameters[key] = self._parse_param_schema(raw_schema)

        defaults = args.get("defaults", args.get("parameter_values"))
        parameter_values: Dict[str, Any] = {}
        if defaults is not None:
            if not isinstance(defaults, dict):
                raise ValueError("defaults must be an object")
            for raw_key, raw_value in defaults.items():
                key = str(raw_key).strip()
                if not key:
                    continue
                if key not in parameters:
                    raise ValueError(
                        f"Unknown default parameter '{key}' for tool '{name}'"
                    )
                parameter_values[key] = raw_value

        output_schema = self._parse_output_schema(args.get("output_schema"))
        compute = self._parse_compute_requirements(args.get("compute"))
        source = str(args.get("source", "dynamic") or "dynamic").strip() or "dynamic"
        enabled = bool(args.get("enabled", True))
        requested_project_id = _normalize_project_id(args.get("project_id"))
        if (
            requested_project_id is not None
            and self.project_id is not None
            and requested_project_id != self.project_id
        ):
            raise ValueError("Dynamic tool project scope does not match manager scope")
        effective_project_id = requested_project_id or self.project_id
        existing_secrets = self.tool_persistence.load_secrets(
            name,
            project_id=effective_project_id,
        )
        dynamic_metadata, secrets_to_save = self._normalize_dynamic_tool_metadata(
            args=args,
            name=name,
            project_id=effective_project_id,
            existing_metadata=existing_metadata,
            existing_secrets=existing_secrets,
        )
        raw_provenance = args.get("provenance")
        if isinstance(raw_provenance, ProvenanceMetadata):
            provenance = raw_provenance
        elif isinstance(raw_provenance, dict):
            provenance = ProvenanceMetadata(
                created_by=str(
                    raw_provenance.get("created_by", "tool.register") or "tool.register"
                ),
                parent_id=(
                    str(raw_provenance.get("parent_id")).strip()
                    if raw_provenance.get("parent_id") is not None
                    and str(raw_provenance.get("parent_id")).strip()
                    else None
                ),
                source=str(raw_provenance.get("source", source) or source),
                version=str(raw_provenance.get("version", "1.0.0") or "1.0.0"),
            )
        else:
            provenance = ProvenanceMetadata(
                created_by="tool.register",
                source=source,
            )

        output_message = str(args.get("output_message", "")).strip()
        handler_code_supplied = "handler_code" in args
        handler_code = (
            str(args.get("handler_code", "")).strip()
            if handler_code_supplied
            else existing_handler_source
        )
        if handler_code and len(handler_code) > 50_000:
            raise ValueError("Handler code exceeds 50KB limit")

        dynamic_handler: ToolHandler
        if handler_code:
            frozen_code = str(handler_code)
            network_enabled = bool(dynamic_metadata.get("network_access", False))

            def _dynamic_handler_with_code(payload: Dict[str, Any]) -> Dict[str, Any]:
                import json as _json

                wrapped = (
                    "import json\n"
                    f"args = json.loads({_json.dumps(_json.dumps(payload))})\n"
                    f"{frozen_code}\n"
                )
                secret_env = self.tool_persistence.load_secrets(
                    name,
                    project_id=effective_project_id,
                )
                result = self.sandbox.execute(
                    code=wrapped,
                    language="python",
                    timeout_seconds=compute.timeout_seconds
                    if compute
                    else self.default_sandbox_timeout,
                    max_memory_mb=compute.memory_mb
                    if compute
                    else self.default_sandbox_memory_mb,
                    allowed_paths=[self._access_scope_root()],
                    env=secret_env,
                    network_enabled=network_enabled,
                    inherit_env=False,
                )
                if result.exit_code != 0:
                    raise RuntimeError(f"Tool execution failed: {result.stderr}")
                stdout = (result.stdout or "").strip()
                if not stdout:
                    return {"status": "ok", "tool": name}
                try:
                    return _json.loads(stdout)
                except _json.JSONDecodeError:
                    tail = stdout.splitlines()[-1] if stdout.splitlines() else stdout
                    try:
                        return _json.loads(tail)
                    except _json.JSONDecodeError:
                        return {"status": "ok", "output": stdout}

            dynamic_handler = _dynamic_handler_with_code

        else:

            def _dynamic_handler_message(_payload: Dict[str, Any]) -> Dict[str, Any]:
                message = output_message or f"Tool '{name}' executed."
                return {"status": "ok", "tool": name, "message": message}

            dynamic_handler = _dynamic_handler_message

        self.register(
            ToolDefinition(
                name=name,
                description=description,
                parameters=parameters,
                handler=dynamic_handler,
                enabled=enabled,
                category=category,
                tool_type=tool_type,
                interaction_type=interaction_type,
                parameter_values=parameter_values,
                is_dynamic=True,
                source=source,
                output_schema=output_schema,
                compute=compute,
                provenance=provenance,
                project_id=effective_project_id,
                metadata=dynamic_metadata,
            )
        )
        self._dynamic_handler_sources[name] = handler_code
        if persist:
            self.tool_persistence.save(
                self._registry[name],
                handler_code,
                project_id=effective_project_id,
            )
            if secrets_to_save:
                merged_secrets = dict(existing_secrets)
                merged_secrets.update(secrets_to_save)
                self.tool_persistence.save_secrets(
                    name,
                    merged_secrets,
                    project_id=effective_project_id,
                )
        tool_payload = self._tool_to_payload(self._registry[name])
        if audit:
            self._audit_tool_crud(
                operation="update" if existing_payload is not None else "create",
                before=existing_payload,
                after=tool_payload,
                actor=audit_actor,
                actor_id=audit_actor_id,
            )
        return {"registered": True, "tool": tool_payload}
    def _handle_register_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        actor_id = self._resolve_audit_actor_id("agent")
        return self._register_dynamic_tool(
            args,
            check_capability=True,
            persist=True,
            legacy_vision_defaults=False,
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
    def _handle_register_vision_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        actor_id = self._resolve_audit_actor_id("agent")
        legacy_args = dict(args or {})
        legacy_args.setdefault("category", "vision")
        legacy_args.setdefault("tool_type", "vision")
        return self._register_dynamic_tool(
            legacy_args,
            check_capability=True,
            persist=True,
            legacy_vision_defaults=True,
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
    def _handle_toggle_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_toggle_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        enabled = bool(args.get("enabled", True))
        result = self.update_tool(
            tool_name,
            enabled=enabled,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return {"tool_name": tool_name, "enabled": bool(result.get("enabled", enabled))}
    def _handle_spawn_agent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_agents")
        controller = self._require_agent_manager(
            "register_agent",
            "get_active_agent_id",
            "get_definition",
        )
        definition, creator_id = self._build_agent_definition(args, controller)
        adapter = self._resolve_agent_adapter(controller, definition.adapter)
        registered = controller.register_agent(
            definition,
            adapter=adapter,
            creator_agent_id=creator_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id(
                "agent",
                preferred_agent_id=creator_id,
            ),
        )
        return {
            "agent": registered.to_dict(),
            "active_agent_id": controller.get_active_agent_id(),
        }
    def _handle_list_agents(self, _args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("agents", _args)
    def _handle_list_tools(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("tools", args)
    def _handle_disable_agent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_agents")
        controller = self._require_agent_manager("disable_agent", "get_active_agent_id")
        agent_id = str(args.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("Missing required parameter: agent_id")
        definition = controller.disable_agent(
            agent_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return {
            "agent": definition.to_dict(),
            "active_agent_id": controller.get_active_agent_id(),
        }
    def _handle_delete_agent(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_agents")
        controller = self._require_agent_manager("delete_agent", "get_active_agent_id")
        agent_id = str(args.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("Missing required parameter: agent_id")
        removed = controller.delete_agent(
            agent_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return {
            "agent": removed.to_dict(),
            "active_agent_id": controller.get_active_agent_id(),
            "deleted": True,
        }
    def _handle_delete_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_register_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        return self.delete_dynamic_tool(
            tool_name,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
    def _handle_test_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_register_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        arguments = args.get("arguments", {})
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise ValueError("arguments must be an object")
        return self.test_tool(
            tool_name,
            arguments,
            approved_for_execution=True,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
    def _handle_update_tool(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_register_tools")
        tool_name = str(args.get("tool_name", "")).strip()
        if not tool_name:
            raise ValueError("Missing required parameter: tool_name")
        tool = self._registry.get(tool_name)
        if tool is None:
            raise KeyError(f"Unknown tool: {tool_name}")
        if not bool(getattr(tool, "is_dynamic", False)):
            raise ValueError(f"Cannot update builtin tool: {tool_name}")

        enabled = bool(args.get("enabled")) if "enabled" in args else None
        parameter_values = args.get("parameters")
        if parameter_values is None and "parameter_values" in args:
            parameter_values = args.get("parameter_values")
        if parameter_values is not None and not isinstance(parameter_values, dict):
            raise ValueError("parameters must be an object")
        if enabled is None and parameter_values is None:
            raise ValueError("Missing required parameter: enabled or parameters")
        return self.update_tool(
            tool_name,
            enabled=enabled,
            parameter_values=parameter_values,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
    def _handle_update_setting(self, args: Dict[str, Any]) -> Dict[str, Any]:
        key = str(args.get("key", "")).strip()
        if not key:
            raise ValueError("Missing required parameter: key")
        action = str(args.get("action", "read")).strip().lower() or "read"
        if action not in {"read", "write"}:
            raise ValueError("action must be one of: read, write")
        if action == "read":
            return {
                "action": "read",
                "key": key,
                "value": self.settings_registry.get(key),
            }

        self._check_capability("can_change_settings")
        if "value" not in args:
            raise ValueError("Missing required parameter: value")
        raw_value = args.get("value")
        value: Any = raw_value
        if isinstance(raw_value, str):
            token = raw_value.strip()
            if token:
                try:
                    value = json.loads(token)
                except Exception:
                    value = raw_value
        self.settings_registry.set(key, value)
        if self.agent_controller is not None and hasattr(
            self.agent_controller, "update_config"
        ):
            try:
                payload = self.settings_registry.to_legacy(
                    self.settings_registry.load()
                )
                self.agent_controller.update_config(**payload)
            except Exception:
                pass
        return {"action": "write", "key": key, "value": value}
    def _handle_enable_plugin(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_plugins")
        plugin_id = str(args.get("plugin_id", "")).strip()
        if not plugin_id:
            raise ValueError("Missing required parameter: plugin_id")
        if self.plugin_manager is None:
            raise RuntimeError("Plugin manager is unavailable")
        self.plugin_manager.enable(plugin_id)
        loaded = self.plugin_manager.load(plugin_id)
        return {"plugin_id": plugin_id, "enabled": True, "loaded": bool(loaded)}
    def _handle_disable_plugin(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_plugins")
        plugin_id = str(args.get("plugin_id", "")).strip()
        if not plugin_id:
            raise ValueError("Missing required parameter: plugin_id")
        if self.plugin_manager is None:
            raise RuntimeError("Plugin manager is unavailable")
        self.plugin_manager.disable(plugin_id)
        unloaded = self.plugin_manager.unload(plugin_id)
        return {"plugin_id": plugin_id, "enabled": False, "unloaded": bool(unloaded)}
    def _handle_uninstall_plugin(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_plugins")
        plugin_id = str(args.get("plugin_id", "")).strip()
        if not plugin_id:
            raise ValueError("Missing required parameter: plugin_id")
        if self.plugin_manager is None:
            raise RuntimeError("Plugin manager is unavailable")
        uninstalled = self.plugin_manager.uninstall(plugin_id)
        return {"plugin_id": plugin_id, "uninstalled": bool(uninstalled)}
    def _coerce_string_list(self, value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            candidates = value.split(",")
        elif isinstance(value, (list, tuple, set)):
            candidates = list(value)
        else:
            candidates = [value]
        return sorted({str(item).strip() for item in candidates if str(item).strip()})
    def _coerce_metadata_payload(self, args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args.get("metadata")
        metadata: Dict[str, Any] = dict(payload) if isinstance(payload, dict) else {}
        for key in (
            "title",
            "description",
            "notes",
            "role",
            "preview",
            "thumbnail_ref",
            "favorite",
            "archived",
        ):
            if key in args:
                metadata[key] = args.get(key)
        if "tags" in args:
            metadata["tags"] = args.get("tags")
        return metadata
    def _coerce_file_management_payload(self, args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args.get("metadata")
        metadata: Dict[str, Any] = dict(payload) if isinstance(payload, dict) else {}
        for key in (
            "title",
            "description",
            "notes",
            "role",
            "source",
            "favorite",
            "archived",
            "query_id",
        ):
            if key in args:
                metadata[key] = args.get(key)
        for key in ("tags", "related_vision_ids"):
            if key in args:
                metadata[key] = args.get(key)
        return metadata
    def _coerce_item_payload(self, args: Dict[str, Any]) -> Dict[str, Any]:
        payload = args.get("metadata")
        metadata: Dict[str, Any] = dict(payload) if isinstance(payload, dict) else {}
        for key in (
            "title",
            "content",
            "kind",
            "media_type",
            "data_ref",
            "session_id",
        ):
            if key in args:
                metadata[key] = args.get(key)
        for key in ("tags", "related_vision_ids", "related_tool_ids"):
            if key in args:
                metadata[key] = args.get(key)
        return metadata
    def _require_agent_manager(self, *required_methods: str) -> Any:
        controller = self.agent_controller
        if controller is None:
            raise RuntimeError("Agent manager is unavailable")
        for method_name in required_methods:
            candidate = getattr(controller, method_name, None)
            if not callable(candidate):
                raise RuntimeError("Agent manager is unavailable")
        return controller
    def _resolve_creator_agent_id(
        self,
        args: Dict[str, Any],
        controller: Any,
    ) -> Optional[str]:
        explicit = str(args.get("creator_agent_id", "")).strip()
        if explicit:
            return explicit
        getter = getattr(controller, "get_active_agent_id", None)
        if callable(getter):
            active_id = getter()
            token = str(active_id or "").strip()
            if token:
                return token
        return None
    def _build_agent_definition(
        self,
        args: Dict[str, Any],
        controller: Any,
    ) -> tuple[Any, Optional[str]]:
        try:
            from agents.contracts import AgentDefinition
        except ModuleNotFoundError:  # pragma: no cover - package import fallback
            from JuLia.agents.contracts import AgentDefinition

        agent_id = str(args.get("agent_id", "")).strip()
        if not agent_id:
            raise ValueError("Missing required parameter: agent_id")
        adapter = str(args.get("adapter", "")).strip().lower()
        if not adapter:
            raise ValueError("Missing required parameter: adapter")
        metadata = args.get("metadata")
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object")

        creator_id = self._resolve_creator_agent_id(args, controller)
        creator_definition = None
        if creator_id is not None:
            creator_definition = controller.get_definition(creator_id)
            if creator_definition is None:
                raise KeyError(f"Unknown creator agent '{creator_id}'")

        capabilities_payload = args.get("capabilities")
        if capabilities_payload is None:
            capabilities = (
                creator_definition.capabilities
                if creator_definition is not None
                else CapabilityEnvelope()
            )
        elif not isinstance(capabilities_payload, dict):
            raise ValueError("capabilities must be an object")
        elif creator_definition is not None:
            capabilities = creator_definition.capabilities.derive_child(
                capabilities_payload
            )
        else:
            capabilities = CapabilityEnvelope.from_mapping(capabilities_payload)

        definition = AgentDefinition(
            agent_id=agent_id,
            name=str(args.get("name", "")).strip() or agent_id,
            adapter=adapter,
            description=str(args.get("description", "")).strip(),
            capabilities=capabilities,
            enabled=bool(args.get("enabled", True)),
            metadata=dict(metadata),
            adapter_reference=args.get("adapter_reference"),
            adapter_ref=args.get("adapter_ref"),
            profile=args.get("profile"),
            settings_ref=args.get("settings_ref"),
        )
        return definition, creator_id
    def _resolve_agent_adapter(self, controller: Any, adapter_name: str) -> Any:
        token = str(adapter_name).strip().lower()
        if not token:
            raise ValueError("Missing required parameter: adapter")
        finder = getattr(controller, "find_adapter", None)
        if callable(finder):
            adapter = finder(token)
            if adapter is not None:
                return adapter
        getter = getattr(controller, "get_active_agent", None)
        if callable(getter):
            active_agent = getter()
            if str(getattr(active_agent, "adapter", "")).strip().lower() == token:
                return active_agent
            fallback_agent = getattr(active_agent, "fallback_agent", None)
            if (
                fallback_agent is not None
                and str(getattr(fallback_agent, "adapter", "")).strip().lower() == token
            ):
                return fallback_agent
        raise ValueError(f"Unsupported agent adapter '{adapter_name}'")
    def _require_view_manager(self) -> Any:
        if self.view_manager is None:
            raise RuntimeError("View manager is unavailable")
        return self.view_manager
    def _handle_get_view_state(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        manager = self._require_view_manager()
        include_transient = bool(args.get("include_transient", True))
        payload = manager.capture_active_view_state(include_transient=include_transient)
        payload["available_views"] = manager.get_view_names()
        return payload
    def _handle_update_view_state(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        manager = self._require_view_manager()
        raw_state = args.get("state")
        if not isinstance(raw_state, dict):
            raise ValueError("Missing required parameter: state")
        manager.apply_view_state(
            raw_state,
            actor="agent",
            activate=bool(args.get("activate", True)),
            commit_template=bool(args.get("commit_template", False)),
        )
        payload = manager.capture_active_view_state(include_transient=True)
        payload["available_views"] = manager.get_view_names()
        return payload
    def _handle_list_saved_views(self, args: Dict[str, Any]) -> Dict[str, Any]:
        limit = max(1, min(100, int(args.get("limit", 20) or 20)))
        rows = self.context_store.list_saved_views(limit=None)
        items = [row.to_dict() for row in rows]
        return {"count": len(items), "views": items[:limit]}
    def _handle_save_view(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        actor_id = self._resolve_audit_actor_id("agent")
        manager = self._require_view_manager()
        raw_state = args.get("state")
        active_view = manager.get_active_view()
        if raw_state is not None and not isinstance(raw_state, dict):
            raise ValueError("state must be an object when provided")
        if raw_state is None and active_view is None:
            raise RuntimeError("No active view is available")
        persistent_state = (
            manager.normalize_persistent_state(raw_state)
            if isinstance(raw_state, dict)
            else active_view.to_persistent_dict()
        )
        if active_view is not None:
            fallback_name = active_view.name
            persistence_scope = active_view.persistence_scope()
            view_type = active_view.view_type.name
        else:
            fallback_name = str(
                persistent_state.get("name", "Workspace View") or "Workspace View"
            )
            persistence_scope = manager.get_persistence_scope()
            view_type = str(
                persistent_state.get("view_type", "PERSPECTIVE") or "PERSPECTIVE"
            )
        record = self.context_store.save_view(
            name=str(
                args.get("name", persistent_state.get("name", fallback_name))
                or fallback_name
            ).strip()
            or fallback_name,
            description=str(args.get("description", "") or ""),
            view_id=str(args.get("view_id", "")).strip() or None,
            view_type=str(persistent_state.get("view_type", view_type) or view_type),
            state=persistent_state,
            settings_snapshot=manager.get_settings_snapshot(),
            persistence_scope=persistence_scope,
            is_placeholder=False,
            provenance=ProvenanceMetadata(created_by="views.runtime", source="local"),
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        return record.to_dict()
    def _handle_apply_saved_view(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        manager = self._require_view_manager()
        view_id = str(args.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("Missing required parameter: view_id")
        record = self.context_store.get_saved_view(view_id)
        if record is None:
            raise KeyError(f"Unknown saved view: {view_id}")
        payload = dict(record.state or {})
        payload.setdefault("name", record.name)
        payload.setdefault("view_type", record.view_type or "PERSPECTIVE")
        manager.apply_view_state(
            payload,
            actor="agent",
            activate=True,
            commit_template=False,
        )
        return {
            "applied": True,
            "saved_view": record.to_dict(),
            "view_state": self._handle_get_view_state({"include_transient": True}),
        }
    def _handle_delete_saved_view(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_views")
        view_id = str(args.get("view_id", "")).strip()
        if not view_id:
            raise ValueError("Missing required parameter: view_id")
        deleted = self.context_store.delete_saved_view(
            view_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown saved view: {view_id}")
        return {"view_id": view_id, "deleted": True}
    def _handle_register_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_files")
        path_token = str(args.get("path", "")).strip()
        if not path_token:
            raise ValueError("Missing required parameter: path")
        actor_id = self._resolve_audit_actor_id("agent")
        metadata = self._coerce_file_management_payload(args)
        source_path, copy_into_files_root = self._resolve_register_file_source(
            path_token
        )
        project_root = self._project_file_root()
        if project_root is not None and not copy_into_files_root:
            try:
                rel = source_path.relative_to(project_root).as_posix()
            except ValueError:
                rel = ""
            if rel:
                return workspace_file_record(
                    project_root,
                    rel,
                    project_id=self._active_scope_project_id(),
                )
        record = self.context_store.register_file(
            source_path,
            title=str(metadata.get("title", "") or "").strip(),
            source=str(metadata.get("source", "local") or "local"),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            query_id=str(metadata.get("query_id", "")).strip() or None,
            related_vision_ids=(
                self._coerce_string_list(metadata.get("related_vision_ids"))
                if metadata.get("related_vision_ids") is not None
                else None
            ),
            source_tool_name="register_file",
            copy_into_files_root=copy_into_files_root,
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        return record.to_dict()
    def _handle_update_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_files")
        file_id = str(args.get("file_id", "")).strip()
        if not file_id:
            raise ValueError("Missing required parameter: file_id")
        path_token = str(args.get("path", "")).strip() if "path" in args else ""
        metadata = self._coerce_file_management_payload(args)
        if "path" not in args and not metadata:
            raise ValueError("Missing required parameter: path or metadata")
        if file_id.startswith(WORKSPACE_FILE_ID_PREFIX):
            project_root = self._project_file_root()
            if project_root is None:
                raise KeyError(f"Unknown file: {file_id}")
            if metadata:
                raise ValueError(
                    "Workspace file metadata is derived from disk and cannot be updated."
                )
            source = resolve_under_workspace(project_root, rel_from_file_id(file_id))
            if not source.is_file():
                raise KeyError(f"Unknown file: {file_id}")
            target = self._resolve_workspace_path(path_token)
            if target.exists() and target != source:
                raise FileExistsError(f"File already exists: {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            source.replace(target)
            return workspace_file_record(
                project_root,
                target.relative_to(project_root).as_posix(),
                project_id=self._active_scope_project_id(),
            )
        updated = self.context_store.update_file(
            file_id,
            path=self._resolve_workspace_path(path_token) if "path" in args else None,
            title=(
                str(metadata.get("title")).strip()
                if metadata.get("title") is not None
                else None
            ),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if updated is None:
            raise KeyError(f"Unknown file: {file_id}")
        return updated.to_dict()
    def _handle_delete_file(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_files")
        file_id = str(args.get("file_id", "")).strip()
        if not file_id:
            raise ValueError("Missing required parameter: file_id")
        delete_file = bool(args.get("delete_file", False))
        if file_id.startswith(WORKSPACE_FILE_ID_PREFIX):
            project_root = self._project_file_root()
            if project_root is None:
                raise KeyError(f"Unknown file: {file_id}")
            if not delete_file:
                raise ValueError(
                    "Workspace file records are derived from disk; set delete_file=true to delete one."
                )
            target = resolve_under_workspace(project_root, rel_from_file_id(file_id))
            if not target.is_file():
                raise KeyError(f"Unknown file: {file_id}")
            target.unlink()
            return {"file_id": file_id, "deleted": True, "delete_file": True}
        deleted = self.context_store.delete_file(
            file_id,
            delete_file=delete_file,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown file: {file_id}")
        return {"file_id": file_id, "deleted": True, "delete_file": delete_file}
    def _handle_list_files(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("files", args)
    def _handle_list_items(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("items", args)
    def _handle_create_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        payload = self._coerce_item_payload(args)
        if "content" not in payload:
            raise ValueError("Missing required parameter: content")
        record = self.context_store.create_item(
            kind=str(payload.get("kind", "response") or "response").strip()
            or "response",
            content=str(payload.get("content", "")),
            title=str(payload.get("title", "") or "").strip(),
            media_type=str(payload.get("media_type", "") or "").strip(),
            data_ref=str(payload.get("data_ref", "") or "").strip(),
            tags=self._coerce_string_list(payload.get("tags")),
            related_vision_ids=self._coerce_string_list(
                payload.get("related_vision_ids")
            ),
            related_tool_ids=self._coerce_string_list(payload.get("related_tool_ids")),
            session_id=str(payload.get("session_id", "") or "").strip(),
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        return record.to_dict()
    def _handle_get_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        record = self.context_store.get_item(item_id)
        if record is None:
            raise KeyError(f"Unknown item: {item_id}")
        return record.to_dict()
    def _handle_update_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        payload = self._coerce_item_payload(args)
        if not payload:
            raise ValueError("Missing required parameter: title, content, or metadata")
        updates: Dict[str, Any] = {}
        for key in ("title", "content", "kind", "media_type", "data_ref", "session_id"):
            if key in payload:
                value = payload.get(key)
                if key == "kind":
                    updates[key] = str(value or "").strip()
                elif key in {"title", "media_type", "data_ref", "session_id"}:
                    updates[key] = str(value or "").strip()
                else:
                    updates[key] = str(value or "")
        if "tags" in payload:
            updates["tags"] = self._coerce_string_list(payload.get("tags"))
        if "related_vision_ids" in payload:
            updates["related_vision_ids"] = self._coerce_string_list(
                payload.get("related_vision_ids")
            )
        if "related_tool_ids" in payload:
            updates["related_tool_ids"] = self._coerce_string_list(
                payload.get("related_tool_ids")
            )
        updated = self.context_store.update_item(
            item_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
            **updates,
        )
        if updated is None:
            raise KeyError(f"Unknown item: {item_id}")
        return updated.to_dict()
    def _handle_delete_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        deleted = self.context_store.delete_item(
            item_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown item: {item_id}")
        return {"item_id": item_id, "deleted": True}

    # ── Run CRUD handlers ───────────────────────────────────
    def _prepare_named_run_command(self, command: str) -> str:
        source = str(command or "").strip()
        if not source:
            raise ValueError("Missing required parameter: command")
        rewritten = rewrite_python_module_clis(source)
        root = self._access_scope_root()
        missing = missing_script_report(rewritten, root) or missing_script_report(
            source, root
        )
        if missing:
            raise ValueError(format_missing_script_error(missing))
        return rewritten

    def _start_named_run(
        self,
        record: Any,
        *,
        approve_setup: bool = False,
    ) -> Dict[str, Any]:
        return get_run_process_manager().start_or_get(
            run_id=str(record.run_id),
            user_id="local",
            project_id=str(self.project_id or ""),
            command=str(record.command),
            cwd=self._access_scope_root(),
            log_root=self.sandbox.root_dir / "named_runs",
            setup=str(getattr(record, "setup", "") or ""),
            on_setup=normalize_on_setup(getattr(record, "on_setup", "auto")),
            approve_setup=bool(approve_setup),
        )

    def _handle_create_run(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        name = str(args.get("name", "") or "").strip()
        command = str(args.get("command", "") or "").strip()
        if not name:
            raise ValueError("Missing required parameter: name")
        if not command:
            raise ValueError("Missing required parameter: command")
        command = self._prepare_named_run_command(command)
        setup = str(args.get("setup", "") or "").strip()
        on_setup = normalize_on_setup(args.get("on_setup"))
        record = self.context_store.create_run(
            name=name,
            command=command,
            launch_type="terminal",
            setup=setup,
            on_setup=on_setup,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        payload = record.to_dict()
        if bool(args.get("start")):
            payload["execution"] = self._start_named_run(record)
        else:
            payload["execution"] = {
                "status": "untested",
                "verified": False,
                "note": (
                    "Run saved but not started. Saved is not ready: use start_run "
                    "on this run_id, read its status/stdout/stderr, and confirm the "
                    "app actually behaves as expected before telling the user it works."
                ),
            }
        return payload

    def _handle_list_runs(self, args: Dict[str, Any]) -> Dict[str, Any]:
        limit = args.get("limit", 50)
        if not isinstance(limit, int) or limit < 1:
            limit = 50
        rows = self.context_store.list_runs(limit=min(limit, 200))
        return {
            "count": len(rows),
            "runs": [r.to_dict() for r in rows],
        }

    def _handle_update_run(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        run_id = str(args.get("run_id", "")).strip()
        if not run_id:
            raise ValueError("Missing required parameter: run_id")
        updates: Dict[str, Any] = {}
        if "name" in args and args["name"] is not None:
            updates["name"] = str(args["name"]).strip()
        if "command" in args and args["command"] is not None:
            updates["command"] = self._prepare_named_run_command(
                str(args["command"]).strip()
            )
        if "setup" in args and args["setup"] is not None:
            updates["setup"] = str(args["setup"]).strip()
        if "on_setup" in args and args["on_setup"] is not None:
            updates["on_setup"] = normalize_on_setup(args["on_setup"])
        if not updates:
            raise ValueError("At least one of name, command, setup, or on_setup must be provided")
        record = self.context_store.update_run(
            run_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
            **updates,
        )
        if record is None:
            raise KeyError(f"Unknown run: {run_id}")
        return record.to_dict()

    def _handle_delete_run(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_items")
        run_id = str(args.get("run_id", "")).strip()
        if not run_id:
            raise ValueError("Missing required parameter: run_id")
        deleted = self.context_store.delete_run(
            run_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown run: {run_id}")
        return {"run_id": run_id, "deleted": True}

    def _handle_start_run(self, args: Dict[str, Any]) -> Dict[str, Any]:
        run_id = str(args.get("run_id", "")).strip()
        if not run_id:
            raise ValueError("Missing required parameter: run_id")
        record = self.context_store.get_run(run_id)
        if record is None:
            raise KeyError(f"Unknown run: {run_id}")
        snapshot = self._start_named_run(
            record,
            approve_setup=bool(args.get("approve_setup")),
        )
        return {
            "schema": "forge_run_execute_v1",
            "run_id": run_id,
            **snapshot,
        }

    def _handle_get_run_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        run_id = str(args.get("run_id", "")).strip()
        if not run_id:
            raise ValueError("Missing required parameter: run_id")
        record = self.context_store.get_run(run_id)
        if record is None:
            raise KeyError(f"Unknown run: {run_id}")
        snapshot = get_run_process_manager().get_status(
            run_id=run_id,
            user_id="local",
            project_id=str(self.project_id or ""),
        )
        if snapshot is None:
            snapshot = {
                "status": "untested",
                "verified": False,
                "note": (
                    "This run has never been started in this Fora session. "
                    "Use start_run to launch it, then inspect this evidence."
                ),
            }
        return {
            "schema": "forge_run_status_v1",
            "run_id": run_id,
            "command": str(record.command or ""),
            **snapshot,
        }

    def _handle_list_visions(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_inventory_legacy("visions", args)
    def _handle_get_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        record = self.context_store.get_vision_record(vision_id)
        if record is None:
            raise KeyError(f"Unknown vision: {vision_id}")
        payload = record.to_dict()
        if record.source_file_id:
            payload["file_id"] = record.source_file_id
        return payload
    def _handle_create_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        metadata = self._coerce_metadata_payload(args)
        location = str(args.get("location", "")).strip()
        source_file_id = str(args.get("source_file_id", "")).strip()
        kind = str(args.get("kind", "")).strip() or None
        title = str(args.get("title", "")).strip()
        source = str(args.get("source", "local")).strip() or "local"
        query_id = str(args.get("query_id", "")).strip() or None
        parent_vision_id = str(args.get("parent_vision_id", "")).strip() or None
        tags = self._coerce_string_list(metadata.get("tags"))

        if source_file_id:
            asset = self.context_store.promote_file_to_vision(
                source_file_id,
                kind=kind,
                title=title,
                source=source,
                description=(
                    str(metadata.get("description"))
                    if metadata.get("description") is not None
                    else None
                ),
                notes=(
                    str(metadata.get("notes"))
                    if metadata.get("notes") is not None
                    else None
                ),
                tags=tags,
                role=(
                    str(metadata.get("role", "")).strip() or None
                    if metadata.get("role") is not None
                    else None
                ),
                query_id=query_id,
                parent_vision_id=parent_vision_id,
                thumbnail_ref=str(metadata.get("thumbnail_ref", "") or ""),
                favorite=(
                    bool(metadata.get("favorite"))
                    if metadata.get("favorite") is not None
                    else None
                ),
                archived=(
                    bool(metadata.get("archived"))
                    if metadata.get("archived") is not None
                    else None
                ),
                source_tool_name="create_vision",
                audit_actor="agent",
                audit_actor_id=actor_id,
            )
        else:
            if not location:
                raise ValueError(
                    "Missing required parameter: location or source_file_id"
                )
            record = None
            stored_location = location
            if not location.startswith(("http://", "https://")):
                resolved_location, copy_into_files_root = (
                    self._resolve_register_file_source(location)
                )
                stored_location = self.context_store._to_stored_location(
                    resolved_location
                )
                if resolved_location.exists():
                    if not resolved_location.is_file():
                        raise FileNotFoundError(f"File not found: {resolved_location}")
                    record = self.context_store.register_file(
                        resolved_location,
                        title=title,
                        source=source,
                        description=(
                            str(metadata.get("description"))
                            if metadata.get("description") is not None
                            else None
                        ),
                        notes=(
                            str(metadata.get("notes"))
                            if metadata.get("notes") is not None
                            else None
                        ),
                        tags=tags,
                        role=(
                            str(metadata.get("role", "")).strip() or None
                            if metadata.get("role") is not None
                            else None
                        ),
                        favorite=(
                            bool(metadata.get("favorite"))
                            if metadata.get("favorite") is not None
                            else None
                        ),
                        archived=(
                            bool(metadata.get("archived"))
                            if metadata.get("archived") is not None
                            else None
                        ),
                        query_id=query_id,
                        source_tool_name="create_vision",
                        copy_into_files_root=copy_into_files_root,
                        audit_actor="agent",
                        audit_actor_id=actor_id,
                    )
                    stored_location = record.location
                elif copy_into_files_root:
                    raise FileNotFoundError(f"File not found: {resolved_location}")

            asset = self.context_store.create_vision(
                kind=kind or "",
                title=title
                or (
                    record.title
                    if record is not None
                    else Path(stored_location).name
                ),
                source=source,
                location=stored_location,
                preview=(
                    str(metadata.get("preview"))
                    if metadata.get("preview") is not None
                    else (record.preview if record is not None else "")
                ),
                tags=tags,
                query_id=query_id,
                parent_vision_id=parent_vision_id,
                description=str(metadata.get("description", "") or ""),
                notes=str(metadata.get("notes", "") or ""),
                role=str(metadata.get("role", "reference") or "reference"),
                thumbnail_ref=str(metadata.get("thumbnail_ref", "") or ""),
                favorite=bool(metadata.get("favorite", False)),
                archived=bool(metadata.get("archived", False)),
                source_file_id=record.file_id if record is not None else None,
                source_tool_name="create_vision",
                audit_actor="agent",
                audit_actor_id=actor_id,
            )

        record = self.context_store.get_vision_record(asset.id)
        if record is None:
            raise RuntimeError(f"Failed to persist vision: {asset.id}")
        payload = record.to_dict()
        if record.source_file_id:
            payload["file_id"] = record.source_file_id
        return payload
    def _handle_delete_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        deleted = self.context_store.delete_asset(
            vision_id,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not deleted:
            raise KeyError(f"Unknown vision: {vision_id}")
        return {"vision_id": vision_id, "deleted": True}
    def _handle_favorite_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        favorite = bool(args.get("favorite", True))
        updated = self.context_store.favorite_asset(
            vision_id,
            favorite=favorite,
            audit_actor="agent",
            audit_actor_id=self._resolve_audit_actor_id("agent"),
        )
        if not updated and self.context_store.get_vision(vision_id) is None:
            raise KeyError(f"Unknown vision: {vision_id}")
        return {"vision_id": vision_id, "favorite": favorite, "updated": updated}
    def _handle_update_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        vision_id = str(args.get("vision_id", "")).strip()
        if not vision_id:
            raise ValueError("Missing required parameter: vision_id")
        metadata = self._coerce_metadata_payload(args)
        if not metadata:
            raise ValueError("Missing required parameter: metadata")
        updated = self.context_store.update_vision_metadata(
            vision_id,
            title=(
                str(metadata.get("title")).strip()
                if metadata.get("title") is not None
                else None
            ),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            preview=(
                str(metadata.get("preview"))
                if metadata.get("preview") is not None
                else None
            ),
            thumbnail_ref=(
                str(metadata.get("thumbnail_ref"))
                if metadata.get("thumbnail_ref") is not None
                else None
            ),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        if updated is None:
            raise KeyError(f"Unknown vision: {vision_id}")
        return updated.to_dict()
    def _handle_update_vision_metadata(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return self._handle_update_vision(args)
    def _handle_promote_item(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        item_id = str(args.get("item_id", "")).strip()
        if not item_id:
            raise ValueError("Missing required parameter: item_id")
        metadata = self._coerce_metadata_payload(args)
        record = self.context_store.promote_item_to_vision(
            item_id,
            kind=str(args.get("kind", "")).strip() or None,
            title=str(args.get("title", "")).strip(),
            source=str(args.get("source", "item")).strip() or "item",
            description=str(metadata.get("description", "") or ""),
            notes=str(metadata.get("notes", "") or ""),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        payload = record.to_dict()
        payload["item_id"] = item_id
        return payload
    def _handle_promote_to_vision(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_manage_visions")
        actor_id = self._resolve_audit_actor_id("agent")
        file_id = str(args.get("file_id", "")).strip()
        if not file_id:
            raise ValueError("Missing required parameter: file_id")
        metadata = self._coerce_metadata_payload(args)
        asset = self.context_store.promote_file_to_vision(
            file_id,
            kind=str(args.get("kind", "")).strip() or None,
            title=str(args.get("title", "")).strip(),
            source=str(args.get("source", "")).strip(),
            description=(
                str(metadata.get("description"))
                if metadata.get("description") is not None
                else None
            ),
            notes=(
                str(metadata.get("notes"))
                if metadata.get("notes") is not None
                else None
            ),
            tags=(
                self._coerce_string_list(metadata.get("tags"))
                if metadata.get("tags") is not None
                else None
            ),
            role=(
                str(metadata.get("role")).strip()
                if metadata.get("role") is not None
                else None
            ),
            query_id=str(args.get("query_id", "")).strip() or None,
            parent_vision_id=str(args.get("parent_vision_id", "")).strip() or None,
            thumbnail_ref=str(metadata.get("thumbnail_ref", "") or ""),
            favorite=(
                bool(metadata.get("favorite"))
                if metadata.get("favorite") is not None
                else None
            ),
            archived=(
                bool(metadata.get("archived"))
                if metadata.get("archived") is not None
                else None
            ),
            source_tool_name="promote_to_vision",
            audit_actor="agent",
            audit_actor_id=actor_id,
        )
        record = self.context_store.get_vision_record(asset.id)
        if record is None:
            raise RuntimeError(f"Failed to persist promoted vision: {asset.id}")
        payload = record.to_dict()
        payload["file_id"] = file_id
        return payload
    def _handle_set_routing(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self._check_capability("can_self_configure")
        mode = str(args.get("mode", "")).strip().lower()
        if mode and mode not in {"manual", "automatic"}:
            raise ValueError("mode must be one of: manual, automatic")
        model = str(args.get("model", "")).strip()
        task_preset = str(args.get("task_preset", "")).strip().lower()

        payload = self.settings_registry.load()
        if mode:
            SettingsRegistry.set_payload_value(payload, "plugin.router.mode", mode)

        presets = SettingsRegistry.get_payload_value(
            payload, "plugin.router.presets", {}
        )
        if task_preset:
            if not isinstance(presets, dict):
                raise ValueError("Routing presets are unavailable")
            preset_model = str(presets.get(task_preset, "")).strip()
            if not preset_model:
                raise ValueError(f"Unknown routing preset: {task_preset}")
            model = preset_model
        if model:
            SettingsRegistry.set_payload_value(
                payload, "plugin.router.active_model", model
            )

        self.settings_registry.save(payload)
        if self.agent_controller is not None and hasattr(
            self.agent_controller, "update_config"
        ):
            try:
                self.agent_controller.update_config(
                    **self.settings_registry.to_legacy(payload)
                )
            except Exception:
                pass

        current_mode = str(
            SettingsRegistry.get_payload_value(payload, "plugin.router.mode", "manual")
        )
        current_model = str(
            SettingsRegistry.get_payload_value(
                payload, "plugin.router.active_model", ""
            )
        )
        return {
            "mode": current_mode,
            "model": current_model,
            "task_preset": task_preset or None,
        }
    def _build_default_builder(self) -> Any:
        try:
            from models import Chair

            return UniversalCodeBuilder(Chair())
        except (
            ImportError,
            AttributeError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as exc:
            logger.debug("Falling back to default builder: %s", exc)
            return _FallbackBuilder()  # type: ignore[return-value]
    def _build_generated_test_code(
        self,
        description: str,
        target_metrics: List[str],
    ) -> str:
        if self.codegen_callback is not None:
            try:
                payload = self.codegen_callback(description)
                if isinstance(payload, str) and payload.strip():
                    return payload
            except (TypeError, ValueError, RuntimeError) as exc:
                logger.debug(
                    "Codegen callback failed; using fallback generated test: %s", exc
                )

        metrics = target_metrics or ["score"]
        metrics_code = "\n".join(
            [f'            "{name}": round(score, 4),' for name in metrics]
        )
        metrics_code = metrics_code or '            "score": round(score, 4),'
        return (
            "def run_test(context):\n"
            "    params = context.get('parameters', {})\n"
            "    model = context.get('model', {})\n"
            "    bbox = model.get('bbox', {})\n"
            "    width = float(bbox.get('width_mm', 100.0))\n"
            "    depth = float(bbox.get('depth_mm', 100.0))\n"
            "    height = float(bbox.get('height_mm', 100.0))\n"
            "    scale = float(params.get('scale', 1.0))\n"
            "    volume = max(1.0, width * depth * height)\n"
            "    score = min(1.0, max(0.0, (scale * 1000000.0) / volume))\n"
            "    recommendations = []\n"
            "    if score < 0.5:\n"
            "        recommendations.append('Adjust dimensions or increase scale')\n"
            "    return {\n"
            "        'metrics': {\n"
            f"{metrics_code}\n"
            "        },\n"
            "        'message': 'Generated test execution complete',\n"
            "        'recommendations': recommendations,\n"
            "    }\n"
        )
    def _strip_html(self, text: str) -> str:
        value = str(text or "")
        value = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", value)
        value = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", value)
        value = re.sub(r"(?is)<[^>]+>", " ", value)
        value = value.replace("&nbsp;", " ")
        value = value.replace("&amp;", "&")
        value = value.replace("&lt;", "<")
        value = value.replace("&gt;", ">")
        value = value.replace("&quot;", '"')
        value = re.sub(r"\s+", " ", value)
        return value.strip()
    def _load_memory_entries(self) -> List[Dict[str, Any]]:
        if not self._memory_file.exists():
            return []
        try:
            payload = json.loads(self._memory_file.read_text(encoding="utf-8"))
        except Exception:
            return []
        if not isinstance(payload, list):
            return []
        entries: List[Dict[str, Any]] = []
        for item in payload:
            if isinstance(item, dict):
                entries.append(dict(item))
        return entries
    def _save_memory_entries(self) -> None:
        self._memory_file.parent.mkdir(parents=True, exist_ok=True)
        self._memory_file.write_text(
            json.dumps(self._memory_entries[-400:], indent=2),
            encoding="utf-8",
        )
    def _load_baselines(self) -> Dict[str, Dict[str, Any]]:
        if not self._baseline_file.exists():
            return {}
        try:
            payload = json.loads(self._baseline_file.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(payload, dict):
            return {}
        baselines: Dict[str, Dict[str, Any]] = {}
        for key, value in payload.items():
            if isinstance(value, dict):
                baselines[str(key)] = dict(value)
        return baselines
    def _save_baselines(self) -> None:
        self._baseline_file.parent.mkdir(parents=True, exist_ok=True)
        self._baseline_file.write_text(
            json.dumps(self._baselines, indent=2),
            encoding="utf-8",
        )
    def _enrich_test_verification(
        self,
        result: Dict[str, Any],
        *,
        baseline_key: str,
    ) -> Dict[str, Any]:
        metrics = result.get("metrics")
        if not isinstance(metrics, dict):
            return result

        key = str(baseline_key or "test")
        baseline_metrics = self._baselines.get(key)

        if isinstance(baseline_metrics, dict):
            baseline_payload = {"metrics": baseline_metrics}
            comparison = self.verifier.baseline.compare(result, baseline_payload)
            result["baseline_comparison"] = comparison

        status_token = str(result.get("status", "")).strip().lower()
        if baseline_metrics is None and status_token in {"passed", "pass", "success"}:
            self._baselines[key] = dict(metrics)
            self._save_baselines()

        confidence = self.verifier.confidence.score(
            result,
            {"has_baseline": isinstance(baseline_metrics, dict)},
        )
        result["confidence"] = round(float(confidence), 4)
        return result
