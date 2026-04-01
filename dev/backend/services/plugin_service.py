"""Package management services with plugin-compatible aliases."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List

from dev.backend.runtime import get_runtime
from dev.backend.services.persistence_service import PersistenceService

from JuLia.system.packages.plugin_manifest import PluginManifest
from JuLia.system.kernel.utils import safe_json_load_file


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _marketplace_metadata(manifest: Any) -> Dict[str, Any]:
    defaults = {
        "price_cents": 0,
        "currency": "usd",
        "download_url": "",
        "uploaded_by": "",
        "uploaded_at": "",
        "signature_sha256": "",
        "compatibility": {},
    }

    manifest_path = getattr(manifest, "path", None)
    if not isinstance(manifest_path, Path) or not manifest_path.exists():
        return defaults

    raw = safe_json_load_file(manifest_path, {}, expected_type=dict)
    if not isinstance(raw, dict):
        return defaults

    marketplace = raw.get("marketplace")
    if not isinstance(marketplace, dict):
        marketplace = {}

    price_raw = marketplace.get("price_cents", raw.get("price_cents", 0))
    try:
        price_cents = max(0, int(price_raw))
    except (TypeError, ValueError):
        price_cents = 0

    currency = (
        str(marketplace.get("currency", raw.get("currency", "usd"))).strip().lower()
        or "usd"
    )
    download_url = str(
        marketplace.get("download_url", raw.get("download_url", ""))
    ).strip()
    uploaded_by = str(marketplace.get("uploaded_by", raw.get("author", ""))).strip()
    uploaded_at = str(marketplace.get("uploaded_at", "")).strip()
    signature_sha256 = (
        str(marketplace.get("signature_sha256", raw.get("signature_sha256", "")))
        .strip()
        .lower()
    )
    compatibility = marketplace.get("compatibility", raw.get("compatibility", {}))
    if not isinstance(compatibility, dict):
        compatibility = {}

    return {
        "price_cents": price_cents,
        "currency": currency,
        "download_url": download_url,
        "uploaded_by": uploaded_by,
        "uploaded_at": uploaded_at,
        "signature_sha256": signature_sha256,
        "compatibility": compatibility,
    }


def _plugin_payload(
    manifest: Any,
    enabled: set[str],
    loaded: set[str],
    *,
    source: str = "installed",
) -> Dict[str, Any]:
    payload = manifest.to_dict()
    payload.update(_marketplace_metadata(manifest))
    payload["installed"] = True
    payload["enabled"] = manifest.id in enabled
    payload["loaded"] = manifest.id in loaded
    payload["source"] = source
    return payload


def _truthy_env(name: str) -> bool:
    return str(os.getenv(name, "")).strip().lower() in {"1", "true", "yes", "on"}


def _csv_env(name: str) -> set[str]:
    raw = str(os.getenv(name, "")).strip()
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


def _version_tuple(raw: str) -> tuple[int, ...]:
    token = str(raw).strip().lstrip("v")
    if not token:
        return (0,)
    parts = []
    for item in token.split("."):
        match = re.match(r"^(\d+)", item.strip())
        parts.append(int(match.group(1)) if match else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _is_compatible(compatibility: Dict[str, Any]) -> bool:
    app_version = _version_tuple(os.getenv("JULIA_APP_VERSION", "0.1.0"))
    minimum = str(compatibility.get("min_julia_version", "")).strip()
    maximum = str(compatibility.get("max_julia_version", "")).strip()
    if minimum and app_version < _version_tuple(minimum):
        return False
    if maximum and app_version > _version_tuple(maximum):
        return False
    return True


def _entry_digest(manifest: Any) -> str:
    entry_path = getattr(manifest, "entry_path", None)
    if not isinstance(entry_path, Path) or not entry_path.exists():
        return ""
    return hashlib.sha256(entry_path.read_bytes()).hexdigest()


def _rollback_root(runtime: Any) -> Path:
    target = runtime.workspace_root / "plugin_rollbacks"
    target.mkdir(parents=True, exist_ok=True)
    return target


def _snapshot_plugin(runtime: Any, manifest: Any) -> Dict[str, Any]:
    plugin_dir = runtime.plugin_manager.plugin_root / manifest.id
    if not plugin_dir.exists() or not plugin_dir.is_dir():
        raise FileNotFoundError(
            f"Plugin directory not found for snapshot: {manifest.id}"
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    version = str(getattr(manifest, "version", "0.0.0")).strip() or "0.0.0"
    target = _rollback_root(runtime) / manifest.id / f"{stamp}-{version}"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(plugin_dir, target, dirs_exist_ok=False)
    return {"backup_path": str(target), "version": version, "created_at": stamp}


def _sync_agent_settings(runtime: Any) -> None:
    payload = runtime.settings_registry.load()
    runtime.agent_manager.update_config(**runtime.settings_registry.to_legacy(payload))


class PluginService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()

    def _enforce_plugin_policy(self, manifest: Any) -> None:
        plugin_id = str(getattr(manifest, "id", "")).strip()
        author = str(getattr(manifest, "author", "")).strip()
        metadata = _marketplace_metadata(manifest)

        allowlist = _csv_env("JULIA_PLUGIN_ALLOWLIST")
        if allowlist and plugin_id not in allowlist:
            raise PermissionError(
                f"Plugin '{plugin_id}' is not in JULIA_PLUGIN_ALLOWLIST."
            )

        trusted_authors = _csv_env("JULIA_PLUGIN_TRUSTED_AUTHORS")
        if trusted_authors and author and author not in trusted_authors:
            raise PermissionError(
                f"Plugin '{plugin_id}' author '{author}' is not trusted."
            )

        compatibility = metadata.get("compatibility")
        if (
            isinstance(compatibility, dict)
            and compatibility
            and not _is_compatible(compatibility)
        ):
            raise ValueError(
                f"Plugin '{plugin_id}' is not compatible with JULIA_APP_VERSION."
            )

        if _truthy_env("JULIA_PLUGIN_ENFORCE_SIGNATURES"):
            expected = str(metadata.get("signature_sha256", "")).strip().lower()
            actual = _entry_digest(manifest)
            if not expected:
                raise PermissionError(
                    f"Plugin '{plugin_id}' missing signature_sha256 metadata."
                )
            if expected != actual:
                raise PermissionError(f"Plugin '{plugin_id}' signature mismatch.")

    def list_plugins(self) -> Dict[str, Any]:
        runtime = get_runtime()
        with runtime.lock:
            runtime.plugin_manager.discover()
            installed = runtime.plugin_manager.list_installed()
            enabled_ids = {item.id for item in runtime.plugin_manager.list_enabled()}
            loaded_ids = set(runtime.plugin_manager.list_loaded())
            return {
                "plugins": [
                    _plugin_payload(manifest, enabled_ids, loaded_ids)
                    for manifest in installed
                ]
            }

    def get_plugin(self, plugin_id: str) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(plugin_id).strip()
        with runtime.lock:
            runtime.plugin_manager.discover()
            manifest = runtime.plugin_manager.get_manifest(token)
            enabled_ids = {item.id for item in runtime.plugin_manager.list_enabled()}
            loaded_ids = set(runtime.plugin_manager.list_loaded())
            return _plugin_payload(manifest, enabled_ids, loaded_ids)

    def install_plugin(self, plugin_id: str) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            runtime.plugin_manager.discover()
            installed_ids = {
                item.id for item in runtime.plugin_manager.list_installed()
            }
            if token not in installed_ids:
                source = runtime.packages_available_root / token
                if not source.exists() or not source.is_dir():
                    raise KeyError(
                        f"Plugin '{token}' not found in available marketplace."
                    )
                manifest = PluginManifest.from_file(source / "plugin.json")
                self._enforce_plugin_policy(manifest)
                runtime.plugin_manager.install(source)
            else:
                manifest = runtime.plugin_manager.get_manifest(token)
                self._enforce_plugin_policy(manifest)
            runtime.plugin_manager.enable(token)
            runtime.plugin_manager.load(token)
            runtime.plugin_manager.discover()
            _sync_agent_settings(runtime)
            return self.get_plugin(token)

    def uninstall_plugin(self, plugin_id: str) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            runtime.plugin_manager.discover()
            manifest = runtime.plugin_manager.get_manifest(token)
            if not bool(getattr(manifest, "removable", True)):
                raise RuntimeError(f"Plugin '{token}' is not removable.")
            backup = _snapshot_plugin(runtime, manifest)
            runtime.plugin_manager.disable(token)
            runtime.plugin_manager.unload(token)

            target = runtime.plugin_manager.plugin_root / token
            if target.exists() and target.is_dir():
                shutil.rmtree(target)

            runtime.plugin_manager.discover()
            _sync_agent_settings(runtime)
            return {"plugin_id": token, "uninstalled": True, "rollback": backup}

    def enable_plugin(self, plugin_id: str) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            runtime.plugin_manager.discover()
            self._enforce_plugin_policy(runtime.plugin_manager.get_manifest(token))
            runtime.plugin_manager.enable(token)
            runtime.plugin_manager.load(token)
            _sync_agent_settings(runtime)
            return self.get_plugin(token)

    def disable_plugin(self, plugin_id: str) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            runtime.plugin_manager.disable(token)
            runtime.plugin_manager.unload(token)
            _sync_agent_settings(runtime)
            return self.get_plugin(token)

    def marketplace(self, page: int = 1, per_page: int = 20) -> Dict[str, Any]:
        runtime = get_runtime()
        metadata_rows = self.persistence.list_plugin_marketplace()
        metadata_map = {
            str(item.get("plugin_id", "")).strip(): dict(item) for item in metadata_rows
        }
        with runtime.lock:
            runtime.plugin_manager.discover()
            installed = {
                item.id: item for item in runtime.plugin_manager.list_installed()
            }
            enabled_ids = {item.id for item in runtime.plugin_manager.list_enabled()}
            loaded_ids = set(runtime.plugin_manager.list_loaded())

            available_root = runtime.packages_available_root
            marketplace_items: List[Dict[str, Any]] = []

            for manifest in installed.values():
                payload = _plugin_payload(
                    manifest,
                    enabled_ids,
                    loaded_ids,
                    source="installed",
                )
                persisted = metadata_map.get(manifest.id)
                if persisted:
                    payload.update(
                        {
                            "price_cents": persisted.get(
                                "price_cents", payload["price_cents"]
                            ),
                            "currency": persisted.get("currency", payload["currency"]),
                            "download_url": persisted.get(
                                "download_url", payload["download_url"]
                            ),
                            "uploaded_by": persisted.get(
                                "uploaded_by", payload["uploaded_by"]
                            ),
                            "uploaded_at": persisted.get(
                                "uploaded_at", payload["uploaded_at"]
                            ),
                            "signature_sha256": persisted.get(
                                "signature_sha256", payload.get("signature_sha256", "")
                            ),
                            "compatibility": persisted.get(
                                "compatibility", payload.get("compatibility", {})
                            ),
                        }
                    )
                marketplace_items.append(payload)

            for manifest_path in sorted(available_root.glob("*/plugin.json")):
                try:
                    manifest = PluginManifest.from_file(manifest_path)
                except (OSError, ValueError):
                    continue
                if manifest.id in installed:
                    continue
                payload = _plugin_payload(manifest, set(), set(), source="available")
                persisted = metadata_map.get(manifest.id)
                if persisted:
                    payload.update(
                        {
                            "price_cents": persisted.get(
                                "price_cents", payload["price_cents"]
                            ),
                            "currency": persisted.get("currency", payload["currency"]),
                            "download_url": persisted.get(
                                "download_url", payload["download_url"]
                            ),
                            "uploaded_by": persisted.get(
                                "uploaded_by", payload["uploaded_by"]
                            ),
                            "uploaded_at": persisted.get(
                                "uploaded_at", payload["uploaded_at"]
                            ),
                            "signature_sha256": persisted.get(
                                "signature_sha256", payload.get("signature_sha256", "")
                            ),
                            "compatibility": persisted.get(
                                "compatibility", payload.get("compatibility", {})
                            ),
                        }
                    )
                payload["installed"] = False
                payload["enabled"] = False
                payload["loaded"] = False
                marketplace_items.append(payload)

            total = len(marketplace_items)
            page = max(1, int(page))
            per_page = max(1, min(100, int(per_page)))
            start = (page - 1) * per_page
            end = start + per_page

            return {
                "page": page,
                "per_page": per_page,
                "total": total,
                "items": marketplace_items[start:end],
            }

    def upload_plugin(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        runtime = get_runtime()
        actor = str(user_id).strip()
        if not actor:
            raise ValueError("user_id is required.")
        if not isinstance(payload, dict):
            raise ValueError("payload must be an object.")

        try:
            price_cents = max(0, int(payload.get("price_cents", 0)))
        except (TypeError, ValueError) as exc:
            raise ValueError("price_cents must be an integer >= 0.") from exc

        manifest_payload: Dict[str, Any] = {
            "id": str(payload.get("id", "")).strip(),
            "name": str(payload.get("name", "")).strip(),
            "version": str(payload.get("version", "0.1.0")).strip() or "0.1.0",
            "description": str(payload.get("description", "")).strip(),
            "type": str(payload.get("type", "tool")).strip().lower() or "tool",
            "author": str(payload.get("author", actor)).strip() or actor,
            "entry": str(payload.get("entry", "main.py")).strip() or "main.py",
            "auto_install": False,
            "removable": True,
            "requires": list(payload.get("requires", []))
            if isinstance(payload.get("requires", []), list)
            else [],
            "python_requires": list(payload.get("python_requires", []))
            if isinstance(payload.get("python_requires", []), list)
            else [],
            "settings": dict(payload.get("settings", {}))
            if isinstance(payload.get("settings", {}), dict)
            else {},
            "hooks": dict(payload.get("hooks", {}))
            if isinstance(payload.get("hooks", {}), dict)
            else {},
            "overrides": dict(payload.get("overrides", {}))
            if isinstance(payload.get("overrides", {}), dict)
            else {},
            "icon": str(payload.get("icon", "")).strip(),
            "price_cents": price_cents,
            "currency": str(payload.get("currency", "usd")).strip().lower() or "usd",
            "download_url": str(payload.get("download_url", "")).strip(),
            "marketplace": {
                "price_cents": price_cents,
                "currency": str(payload.get("currency", "usd")).strip().lower()
                or "usd",
                "download_url": str(payload.get("download_url", "")).strip(),
                "uploaded_by": actor,
                "uploaded_at": _utc_now(),
                "signature_sha256": "",
                "compatibility": dict(payload.get("compatibility", {}))
                if isinstance(payload.get("compatibility", {}), dict)
                else {"min_julia_version": "0.1.0"},
            },
        }

        manifest = PluginManifest.from_dict(manifest_payload)

        with runtime.lock:
            available_root = runtime.packages_available_root
            available_root.mkdir(parents=True, exist_ok=True)
            target = available_root / manifest.id
            if target.exists():
                raise RuntimeError(
                    f"Plugin '{manifest.id}' already exists in marketplace."
                )
            target.mkdir(parents=True, exist_ok=False)

            manifest_path = target / "plugin.json"
            manifest_path.write_text(
                json.dumps(manifest_payload, indent=2),
                encoding="utf-8",
            )

            if manifest.type != "preset":
                entry_path = target / manifest.entry
                entry_path.parent.mkdir(parents=True, exist_ok=True)
                entry_path.write_text(
                    '"""Generated marketplace plugin scaffold."""\n\n'
                    "def register(registry):\n"
                    "    return None\n\n"
                    "def unregister(registry):\n"
                    "    return None\n",
                    encoding="utf-8",
                )

            created_manifest = PluginManifest.from_file(manifest_path)
            signature = _entry_digest(created_manifest)
            if signature:
                raw = safe_json_load_file(manifest_path, {}, expected_type=dict)
                marketplace = raw.get("marketplace")
                if not isinstance(marketplace, dict):
                    marketplace = {}
                marketplace["signature_sha256"] = signature
                raw["marketplace"] = marketplace
                manifest_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
                created_manifest = PluginManifest.from_file(manifest_path)

            marketplace_payload = _marketplace_metadata(created_manifest)
            self.persistence.upsert_plugin_marketplace_item(
                created_manifest.id,
                marketplace_payload,
            )
            plugin_payload = _plugin_payload(
                created_manifest,
                set(),
                set(),
                source="available",
            )
            plugin_payload["installed"] = False
            plugin_payload["enabled"] = False
            plugin_payload["loaded"] = False
            return plugin_payload

    def rollback_plugin(
        self, plugin_id: str, version: str | None = None
    ) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(plugin_id).strip()
        requested = str(version or "").strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            backup_root = _rollback_root(runtime) / token
            if not backup_root.exists():
                raise KeyError(f"No rollback snapshots available for plugin '{token}'.")
            candidates = [item for item in backup_root.iterdir() if item.is_dir()]
            if requested:
                candidates = [
                    item for item in candidates if item.name.endswith(f"-{requested}")
                ]
            if not candidates:
                raise KeyError(f"No rollback snapshot found for plugin '{token}'.")
            candidates.sort(key=lambda item: item.name, reverse=True)
            source = candidates[0]

            runtime.plugin_manager.disable(token)
            runtime.plugin_manager.unload(token)
            target = runtime.plugin_manager.plugin_root / token
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(source, target)
            runtime.plugin_manager.discover()
            runtime.plugin_manager.enable(token)
            runtime.plugin_manager.load(token)
            _sync_agent_settings(runtime)
            restored = self.get_plugin(token)
            restored["rollback_source"] = str(source)
            return restored

    def apply_preset(self, preset_id: str) -> Dict[str, Any]:
        runtime = get_runtime()
        token = str(preset_id).strip()
        if not token:
            raise ValueError("preset_id is required.")

        with runtime.lock:
            success = runtime.plugin_manager.apply_preset(token)
            if not success:
                raise KeyError(f"Unknown preset '{token}'")
            _sync_agent_settings(runtime)
            return {"preset_id": token, "applied": True}


class PackageService(PluginService):
    """Canonical package service (inherits plugin-compatible behavior)."""

