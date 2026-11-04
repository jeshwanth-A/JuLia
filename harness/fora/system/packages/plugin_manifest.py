"""Plugin manifest model and validation helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
import re
from typing import Any, Dict, List, Optional

from system.kernel.utils import safe_json_loads


PLUGIN_TYPES = {
    "tool",
    "model",
    "memory",
    "router",
    "card",
    "loop",
    "preset",
    "provider",
}

SETTING_TYPES = {
    "bool",
    "int",
    "float",
    "string",
    "secret",
    "choice",
    "multi_choice",
    "color",
    "path",
}

PLUGIN_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
WINDOWS_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


def validate_plugin_entry_path(value: str) -> str:
    """Return a normalized package-relative entry path."""
    token = str(value or "main.py").strip() or "main.py"
    normalized = token.replace("\\", "/")
    raw_parts = normalized.split("/")
    invalid_parts = {"", ".", ".."}
    if (
        WINDOWS_DRIVE_PATTERN.match(normalized)
        or normalized.startswith("/")
        or normalized.endswith("/")
        or any(part in invalid_parts for part in raw_parts)
    ):
        raise ValueError(
            "entry must be a relative file path inside the plugin directory"
        )
    candidate = PurePosixPath(normalized)
    return "/".join(candidate.parts)


@dataclass
class PluginManifest:
    """Parsed plugin.json manifest."""

    id: str
    name: str
    version: str
    description: str
    type: str
    author: str = ""
    entry: str = "main.py"
    auto_install: bool = False
    removable: bool = True
    trust: str = "sandboxed"
    requires: List[str] = field(default_factory=list)
    python_requires: List[str] = field(default_factory=list)
    settings: Dict[str, Any] = field(default_factory=dict)
    marketplace: Dict[str, Any] = field(default_factory=dict)
    hooks: Dict[str, bool] = field(default_factory=dict)
    overrides: Dict[str, Any] = field(default_factory=dict)
    icon: str = ""
    path: Optional[Path] = None

    @property
    def plugin_dir(self) -> Path:
        if self.path is None:
            return Path(".")
        return self.path.parent

    @property
    def entry_path(self) -> Path:
        base = self.plugin_dir.resolve()
        target = (base / self.entry).resolve()
        if not target.is_relative_to(base):
            raise ValueError("entry escapes plugin directory")
        return target

    @classmethod
    def from_file(cls, path: Path) -> "PluginManifest":
        manifest_path = Path(path)
        try:
            raw = manifest_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"Unable to read manifest: {manifest_path}") from exc
        payload = safe_json_loads(raw, None, expected_type=dict)
        if payload is None:
            raise ValueError(f"Manifest '{manifest_path}' must be a valid JSON object")
        return cls.from_dict(payload, path=manifest_path)

    @classmethod
    def from_dict(
        cls,
        payload: Dict[str, Any],
        *,
        path: Optional[Path] = None,
    ) -> "PluginManifest":
        if not isinstance(payload, dict):
            raise ValueError("Manifest payload must be an object")

        plugin_id = str(payload.get("id", "")).strip()
        plugin_name = str(payload.get("name", "")).strip()
        plugin_version = str(payload.get("version", "")).strip()
        plugin_description = str(payload.get("description", "")).strip()
        plugin_type = str(payload.get("type", "")).strip().lower()
        raw_plugin_entry = payload.get("entry", "main.py")
        if raw_plugin_entry is None:
            raw_plugin_entry = "main.py"
        if not isinstance(raw_plugin_entry, str):
            raise ValueError(f"Manifest '{plugin_id}' entry must be a string")
        raw_plugin_entry = raw_plugin_entry.strip() or "main.py"

        if not plugin_id:
            raise ValueError("Manifest requires 'id'")
        if not PLUGIN_ID_PATTERN.fullmatch(plugin_id):
            raise ValueError(
                f"Invalid plugin id '{plugin_id}'. Expected kebab-case token."
            )
        if not plugin_name:
            raise ValueError(f"Manifest '{plugin_id}' requires 'name'")
        if not plugin_version:
            raise ValueError(f"Manifest '{plugin_id}' requires 'version'")
        if not plugin_description:
            raise ValueError(f"Manifest '{plugin_id}' requires 'description'")
        if plugin_type not in PLUGIN_TYPES:
            raise ValueError(
                f"Manifest '{plugin_id}' has unsupported type '{plugin_type}'"
            )
        try:
            plugin_entry = validate_plugin_entry_path(raw_plugin_entry)
        except ValueError as exc:
            raise ValueError(f"Manifest '{plugin_id}' has invalid entry: {exc}") from exc

        requires = payload.get("requires", [])
        python_requires = payload.get("python_requires", [])
        settings = payload.get("settings", {})
        marketplace = payload.get("marketplace", {})
        hooks = payload.get("hooks", {})
        overrides = payload.get("overrides", {})
        trust = str(payload.get("trust", "sandboxed")).strip().lower()
        if trust not in {"sandboxed", "trusted", "system"}:
            trust = "sandboxed"

        if not isinstance(requires, list):
            raise ValueError(f"Manifest '{plugin_id}' field 'requires' must be a list")
        if not isinstance(python_requires, list):
            raise ValueError(
                f"Manifest '{plugin_id}' field 'python_requires' must be a list"
            )
        if settings is None:
            settings = {}
        if marketplace is None:
            marketplace = {}
        if hooks is None:
            hooks = {}
        if not isinstance(settings, dict):
            raise ValueError(
                f"Manifest '{plugin_id}' field 'settings' must be an object"
            )
        if not isinstance(marketplace, dict):
            raise ValueError(
                f"Manifest '{plugin_id}' field 'marketplace' must be an object"
            )
        if not isinstance(hooks, dict):
            raise ValueError(f"Manifest '{plugin_id}' field 'hooks' must be an object")
        if not isinstance(overrides, dict):
            raise ValueError(
                f"Manifest '{plugin_id}' field 'overrides' must be an object"
            )

        schema_items = settings.get("schema", [])
        if schema_items is None:
            schema_items = []
        if not isinstance(schema_items, list):
            raise ValueError(f"Manifest '{plugin_id}' settings.schema must be an array")
        for item in schema_items:
            if not isinstance(item, dict):
                raise ValueError(
                    f"Manifest '{plugin_id}' settings.schema entries must be objects"
                )
            key = str(item.get("key", "")).strip()
            setting_type = str(item.get("type", "")).strip().lower()
            if not key:
                raise ValueError(
                    f"Manifest '{plugin_id}' has settings.schema entry without key"
                )
            if setting_type not in SETTING_TYPES:
                raise ValueError(
                    f"Manifest '{plugin_id}' setting '{key}' has unsupported type '{setting_type}'"
                )

        namespace = str(settings.get("namespace", "")).strip()
        if schema_items and not namespace:
            raise ValueError(
                f"Manifest '{plugin_id}' has settings.schema but missing settings.namespace"
            )

        hooks_out: Dict[str, bool] = {}
        for k, v in hooks.items():
            if not isinstance(v, bool):
                raise ValueError(f"Manifest '{plugin_id}' hook '{k}' must be a boolean")
            hooks_out[str(k)] = v

        return cls(
            id=plugin_id,
            name=plugin_name,
            version=plugin_version,
            description=plugin_description,
            type=plugin_type,
            author=str(payload.get("author", "")).strip(),
            entry=plugin_entry,
            auto_install=bool(payload.get("auto_install", False)),
            removable=bool(payload.get("removable", True)),
            trust=trust,
            requires=[str(item).strip() for item in requires if str(item).strip()],
            python_requires=[
                str(item).strip() for item in python_requires if str(item).strip()
            ],
            settings=settings,
            marketplace=marketplace,
            hooks=hooks_out,
            overrides=overrides,
            icon=str(payload.get("icon", "")).strip(),
            path=Path(path) if path is not None else None,
        )

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "author": self.author,
            "type": self.type,
            "entry": self.entry,
            "auto_install": self.auto_install,
            "removable": self.removable,
            "trust": self.trust,
            "requires": list(self.requires),
            "python_requires": list(self.python_requires),
            "settings": self.settings,
            "hooks": self.hooks,
        }
        if self.marketplace:
            payload["marketplace"] = self.marketplace
        if self.overrides:
            payload["overrides"] = self.overrides
        if self.icon:
            payload["icon"] = self.icon
        return payload
