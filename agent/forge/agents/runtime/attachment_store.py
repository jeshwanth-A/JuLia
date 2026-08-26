"""Persistence for agent attachment definitions and active selection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from ..contracts import AgentDefinition

try:
    from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
except ModuleNotFoundError:  # pragma: no cover - package import fallback
    from JuLia.system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots


def _optional_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    token = str(value).strip()
    return token or None


def _definition_storage_payload(definition: AgentDefinition) -> Dict[str, Any]:
    capabilities = definition.capabilities.to_dict(include_custom=True)
    return {
        "agent_id": str(definition.agent_id),
        "name": str(definition.name),
        "adapter": str(definition.adapter),
        "description": str(definition.description),
        "capabilities": dict(capabilities),
        "enabled": bool(definition.enabled),
        "metadata": dict(definition.metadata),
        "provenance": definition.provenance.to_dict(),
        "adapter_reference": definition.adapter_reference.to_dict(),
        "status": str(definition.status or ""),
        "health": dict(definition.health),
    }


def _migrate_legacy_definition_payload(raw: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(raw)
    adapter = str(payload.get("adapter", "")).strip().lower()
    agent_id = str(payload.get("agent_id", "")).strip()
    if adapter != "opencode":
        return payload

    payload["adapter"] = "fallback"
    if agent_id == "agent.opencode":
        payload["agent_id"] = "agent.fallback"
        payload["name"] = "Fallback"
        payload["description"] = "Transparent fallback adapter backed by ReAct"

    adapter_reference = payload.get("adapter_reference")
    if isinstance(adapter_reference, dict):
        migrated_reference = dict(adapter_reference)
        migrated_reference["adapter"] = "fallback"
        payload["adapter_reference"] = migrated_reference

    health = payload.get("health")
    if isinstance(health, dict):
        migrated_health = dict(health)
        details = migrated_health.get("details")
        if isinstance(details, dict):
            migrated_details = dict(details)
            migrated_details["adapter"] = "fallback"
            migrated_details["backing_adapter"] = "react"
            migrated_health["details"] = migrated_details
        payload["health"] = migrated_health
    return payload


class AgentAttachmentStore:
    """Persist registered agent definitions under the active JuLia profile."""

    def __init__(self, root: Optional[Path] = None) -> None:
        ensure_canonical_roots()
        self.base_root = Path(root) if root is not None else USER_STATE_ROOT
        self.root = self.base_root / "agents"
        self.file_path = self.root / "registry.json"
        self.root.mkdir(parents=True, exist_ok=True)

    def exists(self) -> bool:
        return self.file_path.exists()

    def load(self) -> Dict[str, Any]:
        default_payload = {
            "version": 1,
            "active_agent_id": None,
            "agents": [],
        }
        if not self.file_path.exists():
            return dict(default_payload)
        try:
            payload = json.loads(self.file_path.read_text(encoding="utf-8"))
        except Exception:
            return dict(default_payload)
        if not isinstance(payload, dict):
            return dict(default_payload)
        agents = payload.get("agents")
        return {
            "version": 1,
            "active_agent_id": (
                "agent.fallback"
                if _optional_text(payload.get("active_agent_id")) == "agent.opencode"
                else _optional_text(payload.get("active_agent_id"))
            ),
            "agents": list(agents) if isinstance(agents, list) else [],
        }

    def save(
        self,
        *,
        definitions: Iterable[AgentDefinition],
        active_agent_id: Optional[str],
    ) -> Path:
        payload = {
            "version": 1,
            "active_agent_id": _optional_text(active_agent_id),
            "agents": [
                _definition_storage_payload(definition) for definition in definitions
            ],
        }
        self.root.mkdir(parents=True, exist_ok=True)
        self.file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return self.file_path

    def load_definitions(self) -> List[AgentDefinition]:
        rows: List[AgentDefinition] = []
        for raw in self.load().get("agents", []):
            if not isinstance(raw, dict):
                continue
            try:
                rows.append(AgentDefinition(**_migrate_legacy_definition_payload(raw)))
            except Exception:
                continue
        return rows


__all__ = ["AgentAttachmentStore"]
