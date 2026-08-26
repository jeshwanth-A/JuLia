"""Tool governance, capabilities, confirmation, and audit contracts."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from .core import ProvenanceMetadata, RUNTIME_SCHEMA_NAMES_V1, resolve_storage_ownership


PHASE1_CRUD_MATRIX_V1: Dict[str, Dict[str, Any]] = {
    "agents": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "agents",
        "user_api": {
            "list": "/api/agent/lifecycle",
            "create": "/api/agent/register",
            "update": "/api/agent/{agent_id}",
            "delete": "/api/agent/{agent_id}",
            "enable": "/api/agent/enable",
            "disable": "/api/agent/disable",
            "switch": "/api/agent/switch",
        },
        "agent_tool_surface": [
            "spawn_agent",
            "list_agents",
            "disable_agent",
            "delete_agent",
        ],
        "authority": "JuLia runtime",
    },
    "tools": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "tools",
        "user_api": {
            "list": "/api/tools",
            "create": "/api/tools",
            "update": "/api/tools/{tool_id}",
            "delete": "/api/tools/{tool_id}",
        },
        "agent_tool_surface": [
            "register_tool",
            "update_tool",
            "delete_tool",
            "toggle_tool",
        ],
        "authority": "JuLia tool manager",
    },
    "saved_views": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "saved_views",
        "user_api": {
            "list": "/api/runtime/views",
            "create": "/api/runtime/views",
            "read": "/api/runtime/views/{view_id}",
            "update": "/api/runtime/views/{view_id}",
            "delete": "/api/runtime/views/{view_id}",
            "apply": "/api/runtime/views/{view_id}/apply",
        },
        "agent_tool_surface": [
            "list_saved_views",
            "save_view",
            "apply_saved_view",
            "delete_saved_view",
        ],
        "authority": "JuLia view/runtime backbone",
    },
    "files": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "files",
        "user_api": {
            "list": "/api/runtime/files",
            "read": "/api/runtime/files/{file_id}",
            "update": "/api/runtime/files/{file_id}",
            "delete": "/api/runtime/files/{file_id}",
            "promote": "/api/runtime/files/{file_id}/promote-to-vision",
        },
        "agent_tool_surface": [
            "list_files",
            "register_file",
            "update_file",
            "delete_file",
        ],
        "authority": "JuLia runtime backbone",
    },
    "items": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "items",
        "user_api": {
            "list": "/api/items",
            "create": "/api/items",
            "delete": "/api/items/{item_id}",
        },
        "agent_tool_surface": [
            "list_items",
            "create_item",
            "update_item",
            "delete_item",
            "promote_item",
        ],
        "authority": "JuLia context store",
    },
    "visions": {
        "schema": RUNTIME_SCHEMA_NAMES_V1["crud_matrix"],
        "resource": "visions",
        "user_api": {
            "list": "/api/visions",
            "create": "/api/visions",
            "read": "/api/visions/{vision_id}",
            "update": "/api/visions/{vision_id}",
            "delete": "/api/visions/{vision_id}",
            "promote": "/api/visions/promote",
        },
        "agent_tool_surface": [
            "list_visions",
            "get_vision",
            "create_vision",
            "update_vision",
            "promote_item",
        ],
        "authority": "JuLia context store",
    },
}


PHASE1_OWNERSHIP_RULES_V1: Dict[str, Any] = {
    "schema": RUNTIME_SCHEMA_NAMES_V1["ownership_rules"],
    "platform_authority": "JuLia",
    "user_driven_crud": {
        "description": "User/API clients create and mutate runtime objects only through JuLia-owned backend routes.",
        "enforcement": ["permissions", "auditability", "durable persistence"],
    },
    "agent_driven_crud": {
        "description": "Agents use JuLia-managed tools and services; they never bypass the backend authority boundary.",
        "enforcement": [
            "capability inheritance",
            "same storage layer",
            "same API semantics",
        ],
    },
    "secret_settings": {
        "description": "Secret-bearing adapter settings are stored by reference and never returned raw to browsers.",
        "browser_contract": ["settings_ref", "schema metadata", "secret field hints"],
    },
}

@dataclass(frozen=True)
class CapabilityEnvelope:
    """Capability contract used for system and agent permission boundaries."""

    can_toggle_tools: bool = True
    can_change_settings: bool = True
    can_manage_plugins: bool = True
    can_manage_visions: bool = True
    can_manage_store: bool = True
    can_self_configure: bool = True
    can_register_tools: bool = True
    can_manage_agents: bool = True
    can_manage_files: bool = True
    can_manage_items: bool = True
    can_manage_views: bool = True
    custom: Dict[str, bool] = field(default_factory=dict)

    _KNOWN_KEYS = (
        "can_toggle_tools",
        "can_change_settings",
        "can_manage_plugins",
        "can_manage_visions",
        "can_manage_store",
        "can_self_configure",
        "can_register_tools",
        "can_manage_agents",
        "can_manage_files",
        "can_manage_items",
        "can_manage_views",
    )

    def to_dict(self, *, include_custom: bool = True) -> Dict[str, bool]:
        payload: Dict[str, bool] = {
            "can_toggle_tools": bool(self.can_toggle_tools),
            "can_change_settings": bool(self.can_change_settings),
            "can_manage_plugins": bool(self.can_manage_plugins),
            "can_manage_visions": bool(self.can_manage_visions),
            "can_manage_store": bool(self.can_manage_store),
            "can_self_configure": bool(self.can_self_configure),
            "can_register_tools": bool(self.can_register_tools),
            "can_manage_agents": bool(self.can_manage_agents),
            "can_manage_files": bool(self.can_manage_files),
            "can_manage_items": bool(self.can_manage_items),
            "can_manage_views": bool(self.can_manage_views),
        }
        if include_custom:
            payload.update({str(k): bool(v) for k, v in self.custom.items() if str(k)})
        return payload

    @classmethod
    def from_mapping(
        cls,
        payload: Optional[Mapping[str, Any]],
    ) -> "CapabilityEnvelope":
        source = payload or {}
        known: Dict[str, bool] = {
            key: bool(source.get(key, True)) for key in cls._KNOWN_KEYS
        }
        custom: Dict[str, bool] = {}
        for raw_key, raw_value in source.items():
            key = str(raw_key).strip()
            if not key or key in cls._KNOWN_KEYS:
                continue
            custom[key] = bool(raw_value)
        return cls(**known, custom=custom)

    def allows(self, capability: str) -> bool:
        key = str(capability).strip()
        if not key:
            return False
        if key in self._KNOWN_KEYS:
            return bool(getattr(self, key))
        return bool(self.custom.get(key, False))

    def contains(self, other: "CapabilityEnvelope") -> bool:
        for key, value in other.to_dict(include_custom=True).items():
            if value and not self.allows(key):
                return False
        return True

    def derive_child(
        self,
        requested: Optional[Mapping[str, Any]] = None,
    ) -> "CapabilityEnvelope":
        if not requested:
            return self

        merged = self.to_dict(include_custom=True)
        for raw_key, raw_value in requested.items():
            key = str(raw_key).strip()
            if not key:
                continue
            desired = bool(raw_value)
            if desired and not self.allows(key):
                raise ValueError(
                    f"Child capability '{key}' cannot exceed creator envelope"
                )
            merged[key] = desired
        return CapabilityEnvelope.from_mapping(merged)


def enforce_capability_inheritance(
    parent: CapabilityEnvelope,
    child: CapabilityEnvelope,
) -> None:
    """Validate that a child envelope does not exceed parent permissions."""
    if not parent.contains(child):
        raise ValueError("Child capability envelope cannot exceed creator permissions")

DEFAULT_SYSTEM_POLICY: Dict[str, Any] = {
    "tool_confirmation": "tiered",
    "routing_mode": "manual",
    "sandbox": {
        "allow_network_default": False,
        "timeout_seconds": 30,
        "memory_mb": 512,
    },
}

@dataclass(frozen=True)
class SystemDefinition:
    """Canonical system ownership contract for runtime infrastructure."""

    system_id: str = "julia.system"
    capabilities: CapabilityEnvelope = field(default_factory=CapabilityEnvelope)
    policy: Dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_SYSTEM_POLICY))
    storage_ownership: Dict[str, str] = field(default_factory=resolve_storage_ownership)
    provenance: ProvenanceMetadata = field(default_factory=ProvenanceMetadata)

    def to_dict(self) -> Dict[str, Any]:
        policy = dict(self.policy)
        sandbox = policy.get("sandbox")
        if isinstance(sandbox, dict):
            policy["sandbox"] = dict(sandbox)
        return {
            "system_id": self.system_id,
            "capabilities": self.capabilities.to_dict(include_custom=True),
            "policy": policy,
            "storage_ownership": resolve_storage_ownership(
                storage_ownership=self.storage_ownership
            ),
            "provenance": self.provenance.to_dict(),
        }

@dataclass(frozen=True)
class ConfirmationRule:
    """Single confirmation/risk policy rule."""

    surface: str
    scope: str
    confirmation_rule: str
    risk_level: str = "routine"
    blocked_reason: str = ""

    def to_dict(self) -> Dict[str, str]:
        return {
            "surface": self.surface,
            "scope": self.scope,
            "confirmation_rule": self.confirmation_rule,
            "risk_level": self.risk_level,
            "blocked_reason": self.blocked_reason,
        }


@dataclass(frozen=True)
class ConfirmationPolicyRecord:
    """Stable confirmation/risk policy contract."""

    policy_id: str = "julia.runtime.default"
    mode: str = "tiered"
    auto_approve_under_usd: float = 0.0
    ask_user_over_usd: float = 0.0
    rules: List[ConfirmationRule] = field(default_factory=list)
    destructive_boundary_requires_confirmation: bool = True
    network_default: bool = False
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.policy")
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"],
            "policy_id": self.policy_id,
            "mode": self.mode,
            "auto_approve_under_usd": float(self.auto_approve_under_usd),
            "ask_user_over_usd": float(self.ask_user_over_usd),
            "rules": [rule.to_dict() for rule in self.rules],
            "destructive_boundary_requires_confirmation": bool(
                self.destructive_boundary_requires_confirmation
            ),
            "network_default": bool(self.network_default),
            "provenance": self.provenance.to_dict(),
        }


@dataclass(frozen=True)
class CapabilityMatrixRecord:
    """Stable capability matrix with explicit layer separation."""

    actor: str = "julia"
    surface: str = "react_runtime"
    tool_mode: str = "function_calling"
    permissions: Dict[str, Any] = field(default_factory=dict)
    tool_exposure: Dict[str, Any] = field(default_factory=dict)
    backend_api_exposure: Dict[str, Any] = field(default_factory=dict)
    ui_exposure: Dict[str, Any] = field(default_factory=dict)
    current_availability: Dict[str, Any] = field(default_factory=dict)
    storage_roots: Dict[str, str] = field(default_factory=resolve_storage_ownership)
    output_truth_contract: Dict[str, bool] = field(
        default_factory=lambda: {
            "requires_durable_write_or_metadata_commit": True,
            "requires_machine_readable_record": True,
            "requires_storage_reference": True,
            "requires_output_type": True,
            "requires_action_log_entry": True,
        }
    )
    contract_metadata: Dict[str, Any] = field(
        default_factory=lambda: {
            "crud_matrix": deepcopy(PHASE1_CRUD_MATRIX_V1),
            "ownership_rules": deepcopy(PHASE1_OWNERSHIP_RULES_V1),
        }
    )
    confirmation_policy_schema: str = field(
        default_factory=lambda: RUNTIME_SCHEMA_NAMES_V1["confirmation_policy"]
    )
    provenance: ProvenanceMetadata = field(
        default_factory=lambda: ProvenanceMetadata(created_by="system.capability")
    )

    def to_dict(self) -> Dict[str, Any]:
        storage_roots = resolve_storage_ownership(storage_ownership=self.storage_roots)
        scope: Dict[str, Any] = {
            "tool_mode": self.tool_mode,
            "storage_roots": storage_roots,
        }
        enabled_tools = self.tool_exposure.get("enabled_tools")
        if isinstance(enabled_tools, list):
            scope["enabled_tools"] = list(enabled_tools)
        capability_toggles = self.permissions.get("agent_capabilities", {})
        permission_defaults = self.permissions.get("tool_permission_defaults", {})
        return {
            "schema": RUNTIME_SCHEMA_NAMES_V1["capability_matrix"],
            "actor": self.actor,
            "surface": self.surface,
            "scope": scope,
            "permissions": dict(self.permissions),
            "capability_toggles": dict(capability_toggles)
            if isinstance(capability_toggles, dict)
            else {},
            "tool_exposure": dict(self.tool_exposure),
            "permission_defaults": dict(permission_defaults)
            if isinstance(permission_defaults, dict)
            else {},
            "backend_api_exposure": dict(self.backend_api_exposure),
            "ui_exposure": dict(self.ui_exposure),
            "current_availability": dict(self.current_availability),
            "storage_roots": storage_roots,
            "output_truth_contract": dict(self.output_truth_contract),
            "contract_metadata": dict(self.contract_metadata),
            "confirmation_policy_schema": self.confirmation_policy_schema,
            "provenance": self.provenance.to_dict(),
        }

@dataclass(frozen=True)
class RouteCandidateRecord:
    route_id: str
    label: str = ""
    allowed: bool = True
    configured: bool = True
    locality: str = "local"
    is_external: bool = False
    cost_hint: str = ""
    privacy_hint: str = ""
    tool_names: list[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "route_id": str(self.route_id or "").strip(),
            "label": str(self.label or "").strip(),
            "allowed": bool(self.allowed),
            "configured": bool(self.configured),
            "locality": str(self.locality or "local"),
            "is_external": bool(self.is_external),
            "cost_hint": str(self.cost_hint or ""),
            "privacy_hint": str(self.privacy_hint or ""),
            "tool_names": [
                str(item).strip() for item in self.tool_names if str(item).strip()
            ],
            "metadata": dict(self.metadata),
        }


__all__ = [
    "CapabilityEnvelope",
    "CapabilityMatrixRecord",
    "ConfirmationPolicyRecord",
    "ConfirmationRule",
    "DEFAULT_SYSTEM_POLICY",
    "PHASE1_CRUD_MATRIX_V1",
    "PHASE1_OWNERSHIP_RULES_V1",
    "RouteCandidateRecord",
    "SystemDefinition",
    "enforce_capability_inheritance",
]
