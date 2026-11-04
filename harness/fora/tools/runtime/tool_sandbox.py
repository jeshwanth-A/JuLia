"""Execution scope and filesystem sandbox helpers for ToolManager."""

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
from system.kernel.project_workspace import normalize_workspace_path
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
from .tool_persistence import ToolPersistence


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




class ToolSandboxMixin:
    @contextmanager
    def execution_scope_binding(self, scope):
        previous = self._execution_scope
        self._execution_scope = scope
        try:
            yield self
        finally:
            self._execution_scope = previous
    def _active_scope_project_id(self) -> Optional[str]:
        return _normalize_project_id(self._bound_project_id) or self.project_id
    def _effective_access_scope(self) -> str:
        scope = normalize_access_scope(self._bound_access_scope)
        if scope == "project" and self._active_scope_project_id() is None:
            return "workspace"
        return scope
    def bind_project_workspace(self, root: Path | str | None) -> Optional[Path]:
        """Bind user-visible file operations to a real project directory."""

        resolved = normalize_workspace_path(root)
        self.project_workspace = resolved
        return resolved
    def _project_file_root(self) -> Optional[Path]:
        return normalize_workspace_path(getattr(self, "project_workspace", None))
    def _access_scope_root(self) -> Path:
        project_workspace = self._project_file_root()
        if project_workspace is not None:
            return project_workspace
        if self._effective_access_scope() == "project":
            project_id = self._active_scope_project_id()
            if project_id:
                base_root = Path(getattr(self.context_store, "root", self.working_dir))
                return (base_root / "projects" / project_id).resolve()
        return self.working_dir.resolve()
    @contextmanager
    def access_scope_binding(
        self,
        *,
        access_scope: Optional[str] = None,
        project_id: Optional[str] = None,
    ):
        previous_scope = self._bound_access_scope
        previous_project_id = self._bound_project_id
        previous_project_settings = dict(self._bound_project_settings or {})
        previous_budget_policy = dict(self._bound_budget_policy or {})
        previous_runtime_settings = {
            "budget_limit": float(self.cost_controller.config.session_budget_usd),
            "auto_approve_under": float(
                self.cost_controller.config.auto_approve_under_usd
            ),
            "ask_user_over": float(self.cost_controller.config.ask_user_over_usd),
        }
        try:
            normalized_project_id = _normalize_project_id(project_id)
            self._bound_access_scope = normalize_access_scope(access_scope)
            self._bound_project_id = normalized_project_id
            self._bound_project_settings = {}
            self._bound_budget_policy = {}
            if self._bound_project_id:
                owner_id = self.persistence.find_project_owner(self._bound_project_id)
                if owner_id:
                    try:
                        self._bound_project_settings = (
                            self.persistence.get_marketplace_project_settings(
                                owner_id,
                                self._bound_project_id,
                            )
                        )
                    except Exception:
                        self._bound_project_settings = {}
                    try:
                        self._bound_budget_policy = self.persistence.get_project_budget_policy(
                            owner_id,
                            self._bound_project_id,
                        )
                    except Exception:
                        self._bound_budget_policy = {}
            hard_cap_usd = max(
                0.0,
                float(self._bound_budget_policy.get("hard_cap_cents", 0) or 0) / 100.0,
            )
            warning_usd = max(
                0.0,
                float(self._bound_budget_policy.get("spend_warning_cents", 0) or 0)
                / 100.0,
            )
            runtime_updates: Dict[str, float] = {}
            if hard_cap_usd > 0.0:
                runtime_updates["budget_limit"] = hard_cap_usd
            if warning_usd > 0.0:
                runtime_updates["ask_user_over"] = min(
                    previous_runtime_settings["ask_user_over"],
                    warning_usd,
                )
            if runtime_updates:
                self.apply_runtime_settings(**runtime_updates)
            yield self
        finally:
            # Put the scope back first: if restoring the budget raises, the
            # project binding must still not leak into the next turn.
            self._bound_access_scope = previous_scope
            self._bound_project_id = previous_project_id
            self._bound_project_settings = previous_project_settings
            self._bound_budget_policy = previous_budget_policy
            self.apply_runtime_settings(**previous_runtime_settings)
    def _resolve_workspace_path(self, raw_path: str) -> Path:
        token = str(raw_path or "").strip()
        if not token:
            raise ValueError("path must not be blank")
        scope_root = self._access_scope_root()
        scope_label = self._effective_access_scope()
        path = Path(token).expanduser()
        resolved = (
            path.resolve() if path.is_absolute() else (scope_root / path).resolve()
        )
        if not _is_relative_to(resolved, scope_root):
            raise PermissionError(
                f"Path '{resolved}' is outside the active {scope_label} scope boundary '{scope_root}'."
            )
        return resolved
    def _resolve_register_file_source(self, raw_path: str) -> tuple[Path, bool]:
        token = str(raw_path or "").strip()
        if not token:
            raise ValueError("path must not be blank")

        candidate = Path(token).expanduser()
        try:
            return self._resolve_workspace_path(token), False
        except PermissionError as exc:
            if not candidate.is_absolute() or self._effective_access_scope() != "project":
                raise

            resolved = candidate.resolve()
            workspace_root = self.working_dir.resolve()
            if not _is_relative_to(resolved, workspace_root):
                raise exc
            return resolved, True
