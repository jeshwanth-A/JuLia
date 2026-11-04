"""Persistence layer for dynamically registered tools."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional

from system import ProvenanceMetadata
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.scope_tokens import normalize_project_scope_token


def _normalize_project_id(project_id: Optional[str]) -> Optional[str]:
    return normalize_project_scope_token(project_id)


def _tool_dir(scope_root: Path, name: str) -> Path:
    token = str(name)
    if (
        not token.strip()
        or token in {".", ".."}
        or "/" in token
        or "\\" in token
        or "\x00" in token
    ):
        raise ValueError(f"Invalid tool name: {name!r}")
    return scope_root / token


class ToolPersistence:
    """Save and load dynamic tools from the scoped dynamic-tools workspace."""

    def __init__(self, root: Optional[Path] = None, project_id: Optional[str] = None):
        ensure_canonical_roots()
        self.base_root = Path(root or USER_STATE_ROOT)
        self.project_id = _normalize_project_id(project_id)
        self.root = self._scope_root(self.project_id)
        self.root.mkdir(parents=True, exist_ok=True)

    def _scope_root(self, project_id: Optional[str]) -> Path:
        if project_id is None:
            return self.base_root / "dynamic_tools"
        return self.base_root / "projects" / project_id / "dynamic_tools"

    def _effective_project_id(self, project_id: Optional[str] = None) -> Optional[str]:
        token = _normalize_project_id(project_id)
        if token is not None:
            return token
        return self.project_id

    def save(
        self,
        tool: Any,
        handler_code: str = "",
        *,
        project_id: Optional[str] = None,
    ) -> Path:
        """Persist a dynamic tool definition and optional handler code."""
        effective_project_id = self._effective_project_id(project_id)
        tool_dir = _tool_dir(self._scope_root(effective_project_id), str(tool.name))
        tool_dir.mkdir(parents=True, exist_ok=True)

        parameters: Dict[str, Any] = {}
        for key, schema in dict(getattr(tool, "parameters", {})).items():
            parameters[str(key)] = {
                "type": getattr(schema, "type", "string"),
                "description": getattr(schema, "description", ""),
                "required": bool(getattr(schema, "required", False)),
                "enum": getattr(schema, "enum", None),
                "minimum": getattr(schema, "minimum", None),
                "maximum": getattr(schema, "maximum", None),
                "default": getattr(schema, "default", None),
            }

        output_schema = getattr(tool, "output_schema", None)
        compute = getattr(tool, "compute", None)
        payload = {
            "name": getattr(tool, "name", ""),
            "description": getattr(tool, "description", ""),
            "enabled": bool(getattr(tool, "enabled", True)),
            "category": getattr(tool, "category", "general"),
            "tool_type": getattr(tool, "tool_type", "system"),
            "interaction_type": getattr(tool, "interaction_type", "toggle"),
            "requires_model": bool(getattr(tool, "requires_model", False)),
            "source": str(getattr(tool, "source", "dynamic") or "dynamic"),
            "parameters": parameters,
            "parameter_values": dict(getattr(tool, "parameter_values", {})),
            "project_id": effective_project_id,
            "output_schema": output_schema.to_json_schema() if output_schema else None,
            "compute": compute.to_dict() if compute else None,
            "provenance": self._serialize_provenance(getattr(tool, "provenance", None)),
            "metadata": self._public_metadata(getattr(tool, "metadata", {})),
        }
        (tool_dir / "tool.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        if handler_code:
            (tool_dir / "handler.py").write_text(handler_code, encoding="utf-8")
        else:
            handler_path = tool_dir / "handler.py"
            if handler_path.exists():
                handler_path.unlink(missing_ok=True)
        return tool_dir

    def load_all(self, *, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Load all persisted dynamic tool definitions."""
        tools: List[Dict[str, Any]] = []
        root = self._scope_root(self._effective_project_id(project_id))
        if not root.exists():
            return tools
        for tool_dir in sorted(root.iterdir()):
            if not tool_dir.is_dir():
                continue
            meta_path = tool_dir / "tool.json"
            if not meta_path.exists():
                continue
            try:
                payload = json.loads(meta_path.read_text(encoding="utf-8"))
                handler_path = tool_dir / "handler.py"
                payload["handler_code"] = (
                    handler_path.read_text(encoding="utf-8")
                    if handler_path.exists()
                    else ""
                )
                tools.append(payload)
            except Exception:
                continue
        return tools

    def save_package_capability(
        self,
        *,
        package_id: str,
        capability: Dict[str, Any],
        handler_code: str = "",
        project_id: Optional[str] = None,
    ) -> Path:
        """Persist a store-installed capability using the dynamic tool format."""
        name = str(capability.get("name", "") or "").strip()
        if not name:
            raise ValueError("Capability name is required.")
        description = str(capability.get("description", "") or "").strip()
        if not description:
            raise ValueError("Capability description is required.")

        effective_project_id = self._effective_project_id(project_id)
        tool_dir = _tool_dir(self._scope_root(effective_project_id), name)
        tool_dir.mkdir(parents=True, exist_ok=True)
        schema = dict(capability.get("schema", {}) or {})
        parameters: Dict[str, Any] = {}
        properties = dict(schema.get("properties", {}) or {})
        required = {
            str(item)
            for item in list(schema.get("required", []) or [])
            if str(item).strip()
        }
        for key, property_schema in properties.items():
            if not isinstance(property_schema, dict):
                continue
            parameters[str(key)] = {
                "type": str(property_schema.get("type", "string") or "string"),
                "description": str(property_schema.get("description", "") or ""),
                "required": str(key) in required,
                "enum": property_schema.get("enum"),
                "minimum": property_schema.get("minimum"),
                "maximum": property_schema.get("maximum"),
                "default": property_schema.get("default"),
            }

        payload = {
            "name": name,
            "description": description,
            "enabled": True,
            "category": str(capability.get("category", "store") or "store"),
            "tool_type": str(capability.get("tool_type", "analysis") or "analysis"),
            "interaction_type": str(
                capability.get("interaction_type", "toggle") or "toggle"
            ),
            "requires_model": bool(capability.get("requires_model", False)),
            "source": "store_package",
            "package_id": str(package_id or "").strip(),
            "entrypoint": str(capability.get("entrypoint", "") or "").strip(),
            "module": str(capability.get("module", "") or "").strip(),
            "method": str(capability.get("method", "") or "").strip(),
            "handler": str(capability.get("handler", "") or "").strip(),
            "parameters": parameters,
            "parameter_values": {},
            "project_id": effective_project_id,
            "output_schema": dict(
                capability.get("output_schema")
                or schema.get("output")
                or {}
            )
            or None,
            "compute": dict(capability.get("compute", {}) or {}) or None,
            "provenance": ProvenanceMetadata(
                created_by="tools.runtime",
                source="store_package",
                parent_id=str(package_id or "").strip() or None,
            ).to_dict(),
            "metadata": self._public_metadata(capability.get("metadata", {})),
        }
        (tool_dir / "tool.json").write_text(
            json.dumps(payload, indent=2), encoding="utf-8"
        )
        handler_path = tool_dir / "handler.py"
        if handler_code:
            handler_path.write_text(handler_code, encoding="utf-8")
        elif handler_path.exists():
            handler_path.unlink(missing_ok=True)
        return tool_dir

    def delete(self, name: str, *, project_id: Optional[str] = None) -> bool:
        """Delete a persisted dynamic tool definition."""
        token = str(name).strip()
        if not token:
            return False
        try:
            target = _tool_dir(self._scope_root(self._effective_project_id(project_id)), token)
        except ValueError:
            return False
        if not target.exists():
            return False
        try:
            shutil.rmtree(target)
        except OSError:
            return False
        return True

    def save_secrets(
        self,
        name: str,
        secrets: Dict[str, Any],
        *,
        project_id: Optional[str] = None,
    ) -> Path:
        """Persist raw dynamic-tool secret values outside the public definition."""
        token = str(name or "").strip()
        if not token:
            raise ValueError("Tool name is required.")
        secret_payload = {
            str(key): str(value)
            for key, value in dict(secrets or {}).items()
            if str(key).strip() and value is not None
        }
        tool_dir = _tool_dir(self._scope_root(self._effective_project_id(project_id)), token)
        tool_dir.mkdir(parents=True, exist_ok=True)
        secret_path = tool_dir / "secrets.json"
        secret_path.write_text(json.dumps(secret_payload, indent=2), encoding="utf-8")
        return secret_path

    def load_secrets(
        self,
        name: str,
        *,
        project_id: Optional[str] = None,
    ) -> Dict[str, str]:
        """Load raw secret values for execution-time environment injection."""
        token = str(name or "").strip()
        if not token:
            return {}
        try:
            tool_dir = _tool_dir(self._scope_root(self._effective_project_id(project_id)), token)
        except ValueError:
            return {}
        secret_path = tool_dir / "secrets.json"
        if not secret_path.exists():
            return {}
        try:
            payload = json.loads(secret_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(payload, dict):
            return {}
        return {
            str(key): str(value)
            for key, value in payload.items()
            if str(key).strip() and value is not None
        }

    def _serialize_provenance(self, payload: Any) -> Dict[str, Any]:
        if isinstance(payload, ProvenanceMetadata):
            return payload.to_dict()
        if isinstance(payload, dict):
            return {
                "created_by": str(
                    payload.get("created_by", "tools.runtime") or "tools.runtime"
                ),
                "parent_id": payload.get("parent_id"),
                "source": str(payload.get("source", "dynamic") or "dynamic"),
                "version": str(payload.get("version", "1.0.0") or "1.0.0"),
            }
        return ProvenanceMetadata(
            created_by="tools.runtime", source="dynamic"
        ).to_dict()

    def _public_metadata(self, payload: Any) -> Dict[str, Any]:
        if not isinstance(payload, dict):
            return {}
        public = dict(payload)
        for key in (
            "secret_values",
            "secrets",
            "api_key",
            "apiKey",
            "token",
            "password",
        ):
            public.pop(key, None)
        return public
