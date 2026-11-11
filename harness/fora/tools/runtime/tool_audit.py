"""Tool execution audit logging and output truth helpers."""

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
from system.kernel.audit import (
    is_sensitive_field,
    sanitize_sensitive_data,
    summarize_for_audit,
)
from system.kernel.query_scope import normalize_access_scope
from system.kernel.scope_tokens import normalize_project_scope_token
from system.kernel.script_forge import ScriptForge
from system.kernel.verification import ResultVerifier
from system.kernel.cost_controller import CostConfig, CostController
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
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




# Bookkeeping keys the executor adds to a dict result. They belong in the
# audit records (action log, truth records, cost ledger), not in what the
# agent reads: on every call they cost tokens and say nothing about the work.
AUDIT_RESULT_KEYS = ("_cost", "_action_log", "_truth")


def agent_view_of_tool_result(result: Any) -> Any:
    """The copy of a tool result sent to the agent: audit keys removed."""
    if not isinstance(result, dict) or not any(key in result for key in AUDIT_RESULT_KEYS):
        return result
    return {key: value for key, value in result.items() if key not in AUDIT_RESULT_KEYS}


class ToolAuditMixin:
    def _normalize_audit_actor(self, actor: str) -> str:
        token = str(actor or "user").strip().lower()
        if token in {"agent", "system"}:
            return token
        return "user"
    def _resolve_audit_actor_id(
        self,
        actor: str,
        *,
        preferred_agent_id: Optional[str] = None,
    ) -> Optional[str]:
        actor_token = self._normalize_audit_actor(actor)
        if actor_token != "agent":
            return None
        explicit = str(preferred_agent_id or "").strip()
        if explicit:
            return explicit
        controller = self.agent_controller
        getter = getattr(controller, "get_active_agent_id", None)
        if callable(getter):
            resolved = getter()
            token = str(resolved or "").strip()
            return token or None
        return None
    def _audit_identity(
        self,
        actor: str = "user",
        *,
        preferred_agent_id: Optional[str] = None,
    ) -> tuple[str, Optional[str]]:
        actor_token = self._normalize_audit_actor(actor)
        actor_id = self._resolve_audit_actor_id(
            actor_token,
            preferred_agent_id=preferred_agent_id,
        )
        return actor_token, actor_id
    def _audit_tool_crud(
        self,
        *,
        operation: str,
        before: Dict[str, Any] | None = None,
        after: Dict[str, Any] | None = None,
        actor: str = "user",
        actor_id: Optional[str] = None,
    ) -> None:
        resource = dict(after or before or {})
        resource_id = str(resource.get("id") or resource.get("name") or "").strip()
        actor_token = self._normalize_audit_actor(actor)
        audit_actor_id = self._resolve_audit_actor_id(
            actor_token,
            preferred_agent_id=actor_id,
        )
        self.context_store.create_action_log(
            action_type="runtime_crud",
            status="succeeded",
            tool_name=f"tools.{operation}",
            input_summary={
                "resource": "tools",
                "operation": operation,
                "resource_id": resource_id,
                "actor": actor_token,
                "actor_id": audit_actor_id,
            },
            input_payload={
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            output={
                "resource": "tools",
                "operation": operation,
                "resource_id": resource_id,
                "actor": actor_token,
                "actor_id": audit_actor_id,
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            provenance=ProvenanceMetadata(
                created_by="tools.runtime",
                parent_id=audit_actor_id,
                source=actor_token,
            ),
        )
    def _summarize_for_log(self, value: Any, *, key: str = "", depth: int = 0) -> Any:
        return summarize_for_audit(
            sanitize_sensitive_data(value),
            key=key,
            depth=depth,
        )
    def _sensitive_payload_values(self, value: Any, *, key: str = "") -> List[str]:
        if isinstance(value, dict):
            values: List[str] = []
            for raw_key, raw_value in value.items():
                token = str(raw_key)
                if is_sensitive_field(token):
                    values.extend(self._string_values(raw_value))
                    continue
                values.extend(self._sensitive_payload_values(raw_value, key=token))
            return values
        if isinstance(value, list):
            values: List[str] = []
            for item in value:
                values.extend(self._sensitive_payload_values(item, key=key))
            return values
        return []
    def _string_values(self, value: Any) -> List[str]:
        if isinstance(value, str):
            token = value.strip()
            return [token] if token else []
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return [str(value)]
        if isinstance(value, dict):
            values: List[str] = []
            for item in value.values():
                values.extend(self._string_values(item))
            return values
        if isinstance(value, list):
            values: List[str] = []
            for item in value:
                values.extend(self._string_values(item))
            return values
        return []
    def _redact_error_for_log(self, error: str, payload: Dict[str, Any]) -> str:
        text = str(error or "")
        if not text:
            return ""
        for value in sorted(
            set(self._sensitive_payload_values(payload)),
            key=len,
            reverse=True,
        ):
            if value:
                text = text.replace(value, "<redacted>")
        return text
    def _build_output_truth(self, tool: ToolDefinition, result: Any) -> Dict[str, Any]:
        output_type = (
            str(tool.output_schema.type).strip()
            if tool.output_schema is not None and str(tool.output_schema.type).strip()
            else "object"
        )
        truth: Dict[str, Any] = {
            "output_type": output_type,
            "durable_write": False,
            "storage_ref": "",
            "record_refs": [],
        }

        if tool.name == "write_file":
            truth["output_type"] = "file"
        elif tool.name == "run_script":
            truth["output_type"] = "execution_result"
        elif tool.name in {"fetch_reference", "generate_image"}:
            truth["output_type"] = "vision"
        elif tool.name in {"generate_model", "export_model"}:
            truth["output_type"] = "model_3d"

        if not isinstance(result, dict):
            return truth

        path_token = str(result.get("path", "")).strip()
        if path_token:
            truth["storage_ref"] = path_token
            truth["durable_write"] = Path(path_token).exists()
        location_token = str(result.get("location", "")).strip()
        if location_token and not truth["storage_ref"]:
            truth["storage_ref"] = location_token

        file_id = str(result.get("file_id", "")).strip()
        if file_id:
            truth["file_id"] = file_id
            file_record = self.context_store.get_file_record(file_id)
            if file_record is not None:
                truth["record_refs"].append(file_record.storage_ref)
                if not truth["storage_ref"]:
                    truth["storage_ref"] = file_record.location
                resolved_file = self.context_store.resolve_file_location(file_record)
                truth["durable_write"] = bool(
                    resolved_file is not None and resolved_file.exists()
                )
                if truth["output_type"] == "object":
                    truth["output_type"] = "file"

        vision_id = str(result.get("vision_id", "")).strip()
        if vision_id:
            truth["vision_id"] = vision_id
            asset = self.context_store.get_vision(vision_id)
            vision_record = self.context_store.get_vision_record(vision_id)
            if vision_record is not None:
                truth["record_refs"].append(vision_record.storage_ref)
                if not truth["storage_ref"]:
                    truth["storage_ref"] = vision_record.location
                truth["output_type"] = (
                    str(vision_record.kind).strip() or truth["output_type"]
                )
            if asset is not None:
                resolved_path = self.context_store.resolve_location(asset)
                truth["durable_write"] = bool(
                    resolved_path is not None and resolved_path.exists()
                )

        return truth
    def _record_tool_execution(
        self,
        *,
        tool: ToolDefinition,
        payload: Dict[str, Any],
        estimate: Any,
        approval_reason: str,
        status: str,
        result: Any,
        error: str,
        approval_required: bool | None = None,
    ) -> Any:
        truth = self._build_output_truth(tool, result)
        truth["machine_recorded"] = True
        cost_payload = estimate.to_dict() if hasattr(estimate, "to_dict") else {}
        budget_snapshot = self.cost_controller.snapshot()
        cost_payload["approval_reason"] = approval_reason
        cost_payload["budget_snapshot"] = budget_snapshot
        needs_approval = (
            approval_required
            if approval_required is not None
            else status == "blocked" and "confirmation" in approval_reason.lower()
        )
        status_token = (
            "pending_confirmation" if status == "blocked" and needs_approval else status
        )
        confirmation_policy = self.get_confirmation_policy()
        actor_token, actor_id = self._audit_identity("agent")
        sanitized_payload = sanitize_sensitive_data(payload)
        input_summary = self._summarize_for_log(sanitized_payload)
        sanitized_error = self._redact_error_for_log(error, payload)
        if isinstance(input_summary, dict):
            input_summary.setdefault("actor", actor_token)
            input_summary.setdefault("actor_id", actor_id)
        action_log = self.context_store.create_action_log(
            action_type="tool_execution",
            status=status_token,
            tool_name=tool.name,
            input_summary=input_summary,
                input_payload=deepcopy(sanitized_payload),
            output={
                **truth,
                "actor": actor_token,
                "actor_id": actor_id,
                "result_preview": self._summarize_for_log(result),
            },
            error=sanitized_error,
            cost=cost_payload,
            confirmation={
                "schema": confirmation_policy["schema"],
                "policy_id": confirmation_policy["policy_id"],
                "mode": confirmation_policy["mode"],
                "approval_reason": approval_reason,
            },
            budget_snapshot=budget_snapshot,
            risk={
                "estimated_usd": cost_payload.get("estimated_usd"),
                "needs_user_confirmation": needs_approval,
            },
            approval_request={
                "required": needs_approval,
                "approval_state": "pending" if needs_approval else "not_required",
                "reason": approval_reason,
                "tool_name": tool.name,
            },
            provenance=ProvenanceMetadata(
                created_by="tools.runtime",
                parent_id=actor_id,
                source=str(getattr(tool, "source", "builtin") or "builtin"),
            ),
        )
        if status != "succeeded" or not isinstance(result, dict):
            return result

        truth["action_log_id"] = action_log.action_id
        truth["action_log_ref"] = action_log.storage_ref
        payload_result = dict(result)
        payload_result["_action_log"] = {
            "action_id": action_log.action_id,
            "storage_ref": action_log.storage_ref,
            "status": action_log.status,
        }
        payload_result["_truth"] = truth
        return payload_result
    def _attach_cost_metadata(
        self,
        result: Any,
        estimate: Any,
        approval_reason: str,
    ) -> Any:
        if not isinstance(result, dict):
            return result
        payload = estimate.to_dict() if hasattr(estimate, "to_dict") else {}
        payload["approval_reason"] = approval_reason
        payload["budget_snapshot"] = self.cost_controller.snapshot()
        result["_cost"] = payload
        return result
