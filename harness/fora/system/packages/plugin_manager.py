"""Kernel plugin manager for JuLia."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List, Optional

from system.kernel.logging import get_logger, log_event
from system.kernel.paths import (
    PACKAGES_INSTALLED_ROOT,
    USER_STATE_ROOT,
    ensure_canonical_roots,
)
from system.kernel.version import is_newer
from ..kernel.event_bus import EventBus
from .plugin_manifest import PluginManifest
from ..registries import (
    CardRegistry,
    LoopRegistry,
    MemoryRegistry,
    ModelRegistry,
    ProviderRegistry,
    RouterRegistry,
    ToolRegistry,
)
from ..settings.settings_registry import SettingsRegistry
from tools.runtime.tool_manager import ToolManager

logger = get_logger(__name__)

_PLUGIN_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_PIP_REQUIREMENT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*(\[[A-Za-z0-9,._\-]+\])?[A-Za-z0-9.*+!_<>=~,]*")


def _is_truthy_env(name: str) -> bool:
    token = str(os.getenv(name, "")).strip().lower()
    return token in {"1", "true", "yes", "on"}


class PluginManager:
    """Discovers, loads, and manages all plugin types."""

    def __init__(
        self,
        *,
        plugin_root: Optional[Path] = None,
        tool_manager: Optional[ToolManager] = None,
        settings_path: Optional[Path] = None,
        event_bus: Optional[EventBus] = None,
    ):
        ensure_canonical_roots()
        self.plugin_root = (
            Path(plugin_root)
            if plugin_root is not None
            else PACKAGES_INSTALLED_ROOT
        )
        self.plugin_root.mkdir(parents=True, exist_ok=True)

        self.settings_registry = SettingsRegistry(settings_path)
        self.event_bus = event_bus or EventBus()

        self.tool_registry = ToolRegistry(
            tool_manager or ToolManager(register_builtin=False)
        )
        self.model_registry = ModelRegistry()
        self.memory_registry = MemoryRegistry()
        self.router_registry = RouterRegistry()
        self.card_registry = CardRegistry()
        self.loop_registry = LoopRegistry()
        self.provider_registry = ProviderRegistry()

        self._manifests: Dict[str, PluginManifest] = {}
        self._loaded_modules: Dict[str, Any] = {}
        self.last_errors: Dict[str, str] = {}

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------
    def _seed_packages(self) -> None:
        try:
            from system.kernel.paths import PACKAGES_SEED_ROOT
            if not PACKAGES_SEED_ROOT.exists() or not PACKAGES_SEED_ROOT.is_dir():
                return
            for plugin_dir in sorted(PACKAGES_SEED_ROOT.iterdir()):
                if plugin_dir.is_dir() and (plugin_dir / "plugin.json").exists():
                    try:
                        target_dir = self.plugin_root / plugin_dir.name
                        target_manifest = target_dir / "plugin.json"
                        seed_manifest = plugin_dir / "plugin.json"
                        target_dir.mkdir(parents=True, exist_ok=True)
                        if not target_manifest.exists() or seed_manifest.stat().st_mtime > target_manifest.stat().st_mtime:
                            shutil.copy2(seed_manifest, target_manifest)
                        seed_main = plugin_dir / "main.py"
                        if seed_main.exists():
                            target_main = target_dir / "main.py"
                            if not target_main.exists() or seed_main.stat().st_mtime > target_main.stat().st_mtime:
                                shutil.copy2(seed_main, target_main)
                    except Exception as exc:
                        log_event(logger, "plugin_seed_failed", plugin_id=plugin_dir.name, error=str(exc))
            for seed_manifest in sorted(PACKAGES_SEED_ROOT.glob("*.plugin.json")):
                plugin_id = seed_manifest.name[:-len(".plugin.json")]
                try:
                    target_dir = self.plugin_root / plugin_id
                    target_manifest = target_dir / "plugin.json"
                    seed_main = PACKAGES_SEED_ROOT / f"{plugin_id}.main.py"
                    target_dir.mkdir(parents=True, exist_ok=True)
                    if not target_manifest.exists() or seed_manifest.stat().st_mtime > target_manifest.stat().st_mtime:
                        shutil.copy2(seed_manifest, target_manifest)
                    if seed_main.exists():
                        target_main = target_dir / "main.py"
                        if not target_main.exists() or seed_main.stat().st_mtime > target_main.stat().st_mtime:
                            shutil.copy2(seed_main, target_main)
                except Exception as exc:
                    log_event(logger, "plugin_seed_failed", plugin_id=plugin_id, error=str(exc))
        except Exception as exc:
            log_event(logger, "plugin_seed_failed", error=str(exc))

    def discover(self, root: Optional[Path] = None) -> List[PluginManifest]:
        if root is None and self.plugin_root == PACKAGES_INSTALLED_ROOT:
            self._seed_packages()
        search_root = Path(root) if root is not None else self.plugin_root
        search_root.mkdir(parents=True, exist_ok=True)

        manifests: Dict[str, PluginManifest] = {}
        for manifest_path in sorted(search_root.glob("*/plugin.json")):
            try:
                manifest = PluginManifest.from_file(manifest_path)
            except Exception as exc:
                self.last_errors[str(manifest_path)] = str(exc)
                log_event(
                    logger,
                    "plugin_manifest_parse_failed",
                    manifest_path=str(manifest_path),
                    error=str(exc),
                )
                continue
            manifests[manifest.id] = manifest

        if root is None or search_root == self.plugin_root:
            self._manifests = manifests
        return sorted(manifests.values(), key=lambda item: item.id)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def install(self, plugin_path: Path) -> bool:
        source = Path(plugin_path)
        if not source.exists() or not source.is_dir():
            raise FileNotFoundError(f"Plugin folder not found: {source}")
        manifest_path = source / "plugin.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"plugin.json missing in {source}")

        manifest = PluginManifest.from_file(manifest_path)
        target = self._plugin_dir(manifest.id)
        staging = target.with_name(f"{target.name}.staging")
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(source, staging)
        try:
            if target.exists():
                existing_manifest = PluginManifest.from_file(target / "plugin.json")
                if not is_newer(manifest.version, existing_manifest.version):
                    raise ValueError(
                        f"Installed version {existing_manifest.version} is same or newer "
                        f"than candidate {manifest.version}"
                    )
                backup = self._create_rollback(manifest.id, target)
                self.unload(manifest.id)
                shutil.rmtree(target)
                try:
                    os.replace(staging, target)
                except Exception:
                    shutil.copytree(backup, target)
                    raise
            else:
                os.replace(staging, target)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        self.discover()
        return True

    def uninstall(self, plugin_id: str) -> bool:
        """Fully uninstall a plugin: unload, backup, delete from disk."""
        token = str(plugin_id).strip()
        manifest = self._manifests.get(token)
        if manifest is None:
            self.discover()
            manifest = self._manifests.get(token)
        if manifest is None:
            raise KeyError(f"Unknown plugin: {token}")
        if not manifest.removable:
            raise RuntimeError(f"Plugin '{token}' is marked as non-removable")

        target = self._plugin_dir(token)
        self.unload(token)
        if target.exists():
            self._create_rollback(token, target)
            shutil.rmtree(target)
        self.disable(token)
        self.discover()
        return True

    def _plugin_dir(self, plugin_id: str) -> Path:
        token = str(plugin_id).strip()
        if not _PLUGIN_ID_RE.fullmatch(token):
            raise ValueError(f"Invalid plugin id: {token!r}")
        target = self.plugin_root / token
        if target.resolve().parent != self.plugin_root.resolve():
            raise ValueError(f"Invalid plugin id: {token!r}")
        return target

    def _create_rollback(self, plugin_id: str, source: Path) -> Path:
        """Backup a plugin to user/profiles/local/state/plugin_rollbacks."""
        rollback_root = USER_STATE_ROOT / "plugin_rollbacks"
        manifest = self._manifests.get(plugin_id)
        version = manifest.version if manifest is not None else "unknown"
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        backup_dir = rollback_root / plugin_id / f"{timestamp}-{version}"
        backup_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, backup_dir)
        return backup_dir

    def rollback(self, plugin_id: str) -> bool:
        """Restore a plugin from the latest rollback backup."""
        token = str(plugin_id).strip()
        if not token or Path(token).name != token or token in {".", ".."}:
            raise ValueError(f"Invalid plugin id: {token!r}")
        rollback_root = USER_STATE_ROOT / "plugin_rollbacks" / token
        if not rollback_root.exists():
            raise FileNotFoundError(f"No rollbacks found for {token}")
        backups = sorted(
            rollback_root.iterdir(), key=lambda item: item.name, reverse=True
        )
        if not backups:
            raise FileNotFoundError(f"No rollback backups for {token}")

        latest = backups[0]
        target = self._plugin_dir(token)
        self.unload(token)
        if target.exists():
            self._create_rollback(token, target)
            shutil.rmtree(target)
        shutil.copytree(latest, target)
        self.discover()
        return self.load(token)

    def effective_enabled_ids(self, *, persist: bool = False) -> List[str]:
        """Enabled plugins, plus new ``auto_install`` seeds not on the disabled list.

        ``plugins.enabled`` is written once on first boot. Later seed plugins
        (github, figma, sentry) must still turn on unless the user disabled them.
        """
        if not self._manifests:
            self.discover()
        payload = self.settings_registry.load()
        enabled = SettingsRegistry.get_payload_value(payload, "plugins.enabled", [])
        disabled = SettingsRegistry.get_payload_value(payload, "plugins.disabled", [])
        if not isinstance(enabled, list):
            enabled = []
        if not isinstance(disabled, list):
            disabled = []
        enabled_ids = [str(item).strip() for item in enabled if str(item).strip()]
        disabled_ids = {str(item).strip() for item in disabled if str(item).strip()}
        changed = False
        for manifest in self._manifests.values():
            token = str(manifest.id).strip()
            if not token or token in disabled_ids:
                continue
            if manifest.auto_install and token not in enabled_ids:
                enabled_ids.append(token)
                changed = True
        if persist and changed:
            SettingsRegistry.set_payload_value(payload, "plugins.enabled", enabled_ids)
            self.settings_registry.save(payload)
        return [token for token in enabled_ids if token not in disabled_ids]

    def load_enabled_plugins(self) -> List[str]:
        if not self._manifests:
            self.discover()

        enabled_ids = self.effective_enabled_ids(persist=True)

        loaded: List[str] = []
        for plugin_id in enabled_ids:
            if self.load(plugin_id):
                loaded.append(plugin_id)
        return loaded

    def load(self, plugin_id: str, *, _loading: Optional[set[str]] = None) -> bool:
        token = str(plugin_id).strip()
        if not token:
            return False
        loading = _loading if _loading is not None else set()
        if token in loading:
            self.last_errors[token] = "Circular plugin dependency detected"
            return False
        loading.add(token)
        try:
            if token in self._loaded_modules:
                self.last_errors.pop(token, None)
                return True
            manifest = self._manifests.get(token)
            if manifest is None:
                self.discover()
                manifest = self._manifests.get(token)
                if manifest is None:
                    self.last_errors[token] = "Plugin not installed"
                    return False

            for dependency in manifest.requires:
                if not self.load(dependency, _loading=loading):
                    dependency_error = str(self.last_errors.get(dependency, "")).strip()
                    if "Circular plugin dependency detected" in dependency_error:
                        self.last_errors[token] = dependency_error
                    else:
                        self.last_errors[token] = (
                            f"Dependency failed to load: {dependency}"
                        )
                    return False

            if manifest.type == "preset":
                return True

            if manifest.trust == "system":
                pass
            elif manifest.trust == "trusted":
                if not _is_truthy_env("JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION"):
                    self.last_errors[token] = (
                        "Trusted plugin requires JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION=1"
                    )
                    return False
            else:
                if not _is_truthy_env("JULIA_ALLOW_UNSAFE_PLUGIN_EXECUTION"):
                    self.last_errors[token] = "Plugin execution disabled"
                    return False

            if manifest.python_requires:
                manager = getattr(self.tool_registry, "manager", None)
                if manager is None:
                    self.last_errors[token] = (
                        "Tool manager unavailable for python_requires"
                    )
                    return False
                for package_name in manifest.python_requires:
                    if not _PIP_REQUIREMENT_RE.fullmatch(str(package_name).strip()):
                        self.last_errors[token] = (
                            f"Invalid python requirement: {package_name!r}"
                        )
                        return False
                    try:
                        result = manager._handle_install_package(
                            {
                                "name": package_name,
                                "manager": "pip",
                            }
                        )
                    except Exception as exc:
                        self.last_errors[token] = (
                            f"Failed to install {package_name}: {exc}"
                        )
                        return False
                    if not bool(result.get("success", False)):
                        detail = str(
                            result.get("stderr")
                            or result.get("message")
                            or result.get("error")
                            or "unknown error"
                        )
                        self.last_errors[token] = (
                            f"Failed to install {package_name}: {detail}"
                        )
                        return False

            entry_path = manifest.entry_path
            if not entry_path.exists() or not entry_path.is_file():
                self.last_errors[token] = f"Entry not found: {entry_path}"
                return False

            module_name = f"julia_plugin_{manifest.id}_{hashlib.sha256(str(entry_path).encode()).hexdigest()[:16]}"
            registry = self._registry_for_type(manifest.type)
            if registry is None:
                self.last_errors[token] = f"Unsupported plugin type: {manifest.type}"
                return False

            module = None
            try:
                spec = spec_from_file_location(module_name, str(entry_path))
                if spec is None or spec.loader is None:
                    self.last_errors[token] = "Could not build module spec"
                    return False
                module = module_from_spec(spec)
                spec.loader.exec_module(module)
                register = getattr(module, "register", None)
                if not callable(register):
                    self.last_errors[token] = "Plugin entry missing register(...)"
                    return False
                register(registry)
                self._loaded_modules[token] = module
            except Exception as exc:
                unregister = getattr(module, "unregister", None)
                if module is not None and callable(unregister):
                    try:
                        unregister(registry)
                    except Exception:
                        pass
                self.last_errors[token] = str(exc)
                log_event(
                    logger,
                    "plugin_load_failed",
                    plugin_id=token,
                    plugin_type=manifest.type,
                    error=str(exc),
                )
                return False
            self.last_errors.pop(token, None)
            log_event(
                logger,
                "plugin_loaded",
                plugin_id=token,
                plugin_type=manifest.type,
            )
            try:
                self.event_bus.emit(
                    "on_plugin_loaded", plugin_id=token, plugin_type=manifest.type
                )
            except Exception as exc:
                log_event(
                    logger,
                    "plugin_loaded_listener_failed",
                    plugin_id=token,
                    error=str(exc),
                )
            return True
        finally:
            loading.discard(token)

    def unload(self, plugin_id: str) -> bool:
        token = str(plugin_id).strip()
        module = self._loaded_modules.get(token)
        if module is None:
            return True

        manifest = self._manifests.get(token)
        if manifest is None:
            self._loaded_modules.pop(token, None)
            return True

        registry = self._registry_for_type(manifest.type)
        if registry is None:
            self._loaded_modules.pop(token, None)
            return True

        unregister = getattr(module, "unregister", None)
        try:
            if callable(unregister):
                unregister(registry)
            self._loaded_modules.pop(token, None)
            log_event(
                logger,
                "plugin_unloaded",
                plugin_id=token,
                plugin_type=manifest.type,
            )
            self.event_bus.emit(
                "on_plugin_unloaded", plugin_id=token, plugin_type=manifest.type
            )
            return True
        except Exception as exc:
            self.last_errors[token] = str(exc)
            log_event(
                logger,
                "plugin_unload_failed",
                plugin_id=token,
                plugin_type=manifest.type,
                error=str(exc),
            )
            return False

    def reload(self, plugin_id: str) -> bool:
        if not self.unload(plugin_id):
            return False
        return self.load(plugin_id)

    def enable(self, plugin_id: str) -> None:
        token = str(plugin_id).strip()
        if not token:
            return
        payload = self.settings_registry.load()
        enabled = SettingsRegistry.get_payload_value(payload, "plugins.enabled", [])
        disabled = SettingsRegistry.get_payload_value(payload, "plugins.disabled", [])
        enabled_items = [str(item).strip() for item in enabled if str(item).strip()]
        disabled_items = [str(item).strip() for item in disabled if str(item).strip()]
        if token not in enabled_items:
            enabled_items.append(token)
        disabled_items = [item for item in disabled_items if item != token]
        SettingsRegistry.set_payload_value(payload, "plugins.enabled", enabled_items)
        SettingsRegistry.set_payload_value(payload, "plugins.disabled", disabled_items)
        self.settings_registry.save(payload)

    def disable(self, plugin_id: str) -> None:
        token = str(plugin_id).strip()
        if not token:
            return
        payload = self.settings_registry.load()
        enabled = SettingsRegistry.get_payload_value(payload, "plugins.enabled", [])
        disabled = SettingsRegistry.get_payload_value(payload, "plugins.disabled", [])
        enabled_items = [str(item).strip() for item in enabled if str(item).strip()]
        disabled_items = [str(item).strip() for item in disabled if str(item).strip()]
        enabled_items = [item for item in enabled_items if item != token]
        if token not in disabled_items:
            disabled_items.append(token)
        SettingsRegistry.set_payload_value(payload, "plugins.enabled", enabled_items)
        SettingsRegistry.set_payload_value(payload, "plugins.disabled", disabled_items)
        self.settings_registry.save(payload)
        self.unload(token)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def list_installed(self) -> List[PluginManifest]:
        if not self._manifests:
            self.discover()
        return sorted(self._manifests.values(), key=lambda item: item.id)

    def list_enabled(self) -> List[PluginManifest]:
        enabled_ids = set(self.effective_enabled_ids(persist=False))
        return [item for item in self.list_installed() if item.id in enabled_ids]

    def list_loaded(self) -> List[str]:
        return sorted(self._loaded_modules.keys())

    def list_by_type(self, plugin_type: str) -> List[PluginManifest]:
        token = str(plugin_type).strip().lower()
        return [item for item in self.list_installed() if item.type == token]

    def get_manifest(self, plugin_id: str) -> PluginManifest:
        token = str(plugin_id).strip()
        manifest = self._manifests.get(token)
        if manifest is None:
            self.discover()
            manifest = self._manifests.get(token)
        if manifest is None:
            raise KeyError(f"Unknown plugin: {token}")
        return manifest

    def get_settings_schema(self) -> List[Dict[str, Any]]:
        schemas: List[Dict[str, Any]] = []
        for manifest in self.list_installed():
            settings = manifest.settings if isinstance(manifest.settings, dict) else {}
            namespace = str(settings.get("namespace", "")).strip()
            raw_schema = settings.get("schema")
            if not namespace or not isinstance(raw_schema, list) or not raw_schema:
                continue

            resolved_schema: List[Dict[str, Any]] = []
            for item in raw_schema:
                if not isinstance(item, dict):
                    continue
                spec = dict(item)
                choices_from = str(spec.get("choices_from", "")).strip()
                if choices_from:
                    spec["choices"] = self._resolve_dynamic_choices(choices_from)
                resolved_schema.append(spec)

            schemas.append(
                {
                    "plugin_id": manifest.id,
                    "plugin_name": manifest.name,
                    "plugin_type": manifest.type,
                    "namespace": namespace,
                    "schema": resolved_schema,
                }
            )
        return schemas

    def get_setting(self, key: str, default: Any = None) -> Any:
        payload = self.settings_registry.load()
        return SettingsRegistry.get_payload_value(payload, key, default)

    def set_setting(self, key: str, value: Any) -> None:
        payload = self.settings_registry.load()
        SettingsRegistry.set_payload_value(payload, key, value)
        self.settings_registry.save(payload)
        self.event_bus.emit(
            "on_settings_changed",
            key=key,
            value=self.settings_registry.redact_for_logging(value, key),
        )

    def apply_preset(self, preset_id: str) -> bool:
        token = str(preset_id).strip()
        manifest = self._manifests.get(token)
        if manifest is None:
            self.discover()
            manifest = self._manifests.get(token)
        if manifest is None or manifest.type != "preset":
            return False

        payload = self.settings_registry.load()
        payload = self.settings_registry.apply_overrides(payload, manifest.overrides)
        SettingsRegistry.set_payload_value(payload, "plugins.active_preset", token)
        self.settings_registry.save(payload)
        self.event_bus.emit(
            "on_settings_changed", key="plugins.active_preset", value=token
        )
        return True

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _registry_for_type(self, plugin_type: str):
        mapping = {
            "tool": self.tool_registry,
            "model": self.model_registry,
            "memory": self.memory_registry,
            "router": self.router_registry,
            "card": self.card_registry,
            "loop": self.loop_registry,
            "provider": self.provider_registry,
        }
        return mapping.get(plugin_type)

    def _resolve_dynamic_choices(self, token: str) -> List[str]:
        mapping = {
            "registered_tools": self.tool_registry.list_names,
            "registered_models": self.model_registry.list_names,
            "registered_memories": self.memory_registry.list_names,
            "registered_routers": self.router_registry.list_names,
            "registered_cards": self.card_registry.list_names,
            "registered_loops": self.loop_registry.list_names,
            "registered_providers": self.provider_registry.list_names,
            "registered_provider_models": self._list_registered_provider_models,
        }
        resolver = mapping.get(str(token).strip())
        if resolver is None:
            return []
        try:
            values = resolver()
        except Exception:
            return []
        return [str(item) for item in values if str(item).strip()]

    def _list_registered_provider_models(self) -> List[str]:
        models: List[str] = []
        for _provider_id, provider_cls in self.provider_registry.items():
            candidate_items: List[Any] = []

            provider_instance = None
            try:
                provider_instance = provider_cls()
            except Exception:
                provider_instance = None

            if provider_instance is not None and hasattr(
                provider_instance, "list_models"
            ):
                try:
                    listed = provider_instance.list_models()
                    if isinstance(listed, list):
                        candidate_items = listed
                except Exception:
                    candidate_items = []
            elif hasattr(provider_cls, "models"):
                raw_models = getattr(provider_cls, "models")
                if isinstance(raw_models, list):
                    candidate_items = raw_models

            for item in candidate_items:
                token = str(item).strip()
                if token and token not in models:
                    models.append(token)

        return sorted(models)
