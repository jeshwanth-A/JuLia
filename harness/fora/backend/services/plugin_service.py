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
from urllib.parse import urlparse
import uuid

from harness.fora.backend.runtime import get_runtime, list_cached_runtimes
from harness.fora.backend.services.auth_service import grant_user_role
from harness.fora.backend.services.persistence_service import PersistenceService

from system.packages.plugin_manifest import PluginManifest
from system.kernel.utils import safe_json_load_file

_SAFE_EXTERNAL_URL_SCHEMES = {"http", "https"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _normalize_external_url(
    value: Any,
    *,
    field_name: str = "download_url",
    strict: bool = False,
) -> str:
    token = str(value or "").strip()
    if not token:
        return ""
    parsed = urlparse(token)
    if parsed.scheme.lower() in _SAFE_EXTERNAL_URL_SCHEMES and parsed.netloc:
        return token
    if strict:
        raise ValueError(f"{field_name} must be an http or https URL.")
    return ""


def _resolve_plugin_entry_path(package_root: Path, entry: str) -> Path:
    root = package_root.resolve()
    target = (root / Path(str(entry))).resolve()
    if target == root or root not in target.parents:
        raise ValueError("Plugin entry must stay inside the package directory.")
    return target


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
    download_url = _normalize_external_url(
        marketplace.get("download_url", raw.get("download_url", ""))
    )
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


def _sync_plugin_load_on_cached_runtimes(
    origin: Any,
    plugin_id: str,
    *,
    enabled: bool,
) -> None:
    token = str(plugin_id).strip()
    if not token:
        return
    origin_user = getattr(origin, "user_id", None)
    for runtime in list_cached_runtimes():
        if runtime is origin:
            continue
        runtime_user = getattr(runtime, "user_id", None)
        if origin_user is not None and runtime_user not in {origin_user, None}:
            continue
        try:
            with runtime.lock:
                manager = runtime.plugin_manager
                manager.discover()
                if enabled:
                    manager.load(token)
                else:
                    manager.unload(token)
                _sync_agent_settings(runtime)
        except Exception:
            continue


class PluginService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()

    def _runtime(self, user_id: str | None = None) -> Any:
        token = str(user_id).strip()
        try:
            return get_runtime(user_id=token or None)
        except TypeError as exc:
            detail = str(exc)
            if "unexpected keyword" not in detail and "positional argument" not in detail:
                raise
            return get_runtime()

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

    def list_plugins(self, *, user_id: str | None = None) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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

    def get_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
        token = str(plugin_id).strip()
        with runtime.lock:
            runtime.plugin_manager.discover()
            manifest = runtime.plugin_manager.get_manifest(token)
            enabled_ids = {item.id for item in runtime.plugin_manager.list_enabled()}
            loaded_ids = set(runtime.plugin_manager.list_loaded())
            return _plugin_payload(manifest, enabled_ids, loaded_ids)

    def install_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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
            _sync_plugin_load_on_cached_runtimes(runtime, token, enabled=True)
            return self.get_plugin(token, user_id=user_id)

    def uninstall_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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
            _sync_plugin_load_on_cached_runtimes(runtime, token, enabled=False)
            return {"plugin_id": token, "uninstalled": True, "rollback": backup}

    def enable_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            runtime.plugin_manager.discover()
            self._enforce_plugin_policy(runtime.plugin_manager.get_manifest(token))
            runtime.plugin_manager.enable(token)
            runtime.plugin_manager.load(token)
            _sync_agent_settings(runtime)
            _sync_plugin_load_on_cached_runtimes(runtime, token, enabled=True)
            return self.get_plugin(token, user_id=user_id)

    def disable_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        with runtime.lock:
            runtime.plugin_manager.disable(token)
            runtime.plugin_manager.unload(token)
            _sync_agent_settings(runtime)
            _sync_plugin_load_on_cached_runtimes(runtime, token, enabled=False)
            return self.get_plugin(token, user_id=user_id)

    def marketplace(
        self,
        page: int = 1,
        per_page: int = 20,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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

        download_url = _normalize_external_url(
            payload.get("download_url", ""),
            strict=True,
        )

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
            "download_url": download_url,
            "marketplace": {
                "price_cents": price_cents,
                "currency": str(payload.get("currency", "usd")).strip().lower()
                or "usd",
                "download_url": download_url,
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
                entry_path = _resolve_plugin_entry_path(target, manifest.entry)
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
        self,
        plugin_id: str,
        version: str | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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
            restored = self.get_plugin(token, user_id=user_id)
            restored["rollback_source"] = str(source)
            return restored

    def apply_preset(
        self,
        preset_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id)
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
    """Canonical package service with marketplace compatibility helpers."""

    def _draft_submission(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        submission = metadata.get("submission")
        if isinstance(submission, dict):
            return dict(submission)
        return {
            "id": "",
            "status": "draft",
            "appeal_state": "",
            "submitted_at": "",
            "reviewed_at": "",
            "reason": "",
            "decisions": [],
        }

    def _policy_report(self, seller_user_id: str) -> Dict[str, Any]:
        seller_token = str(seller_user_id).strip()
        if not seller_token:
            return {
                "submission_allowed": False,
                "blockers": [{"code": "seller_missing", "message": "Seller is required."}],
            }
        seller_profile = self.persistence.upsert_seller_profile(seller_token, {})
        seller_id = str(seller_profile.get("id", "")).strip()
        stripe_account = self.persistence.get_seller_stripe_account(seller_id)
        onboarding_status = (
            str(stripe_account.get("onboarding_status", "")).strip().lower()
        )
        blockers: List[Dict[str, Any]] = []
        if onboarding_status != "active":
            blockers.append(
                {
                    "code": "seller_onboarding",
                    "message": "Seller onboarding must be active before submission.",
                }
            )
        return {"submission_allowed": not blockers, "blockers": blockers}

    def _risk_summary(self) -> List[Dict[str, Any]]:
        return [
            {
                "code": "new_listing_review",
                "severity": "medium",
                "message": "New listing requires moderation review.",
            }
        ]

    def _find_marketplace_item(
        self,
        plugin_id: str,
        *,
        viewer_user_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(plugin_id).strip()
        for item in self._catalog_listings(viewer_user_id=viewer_user_id):
            if str(item.get("id", "")).strip() == token:
                return dict(item)
        raise KeyError(f"Plugin '{token}' not found in marketplace.")

    def _all_marketplace_items(
        self,
        *,
        viewer_user_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        seen_ids: set[str] = set()
        page = 1
        per_page = 100
        total = 0
        while True:
            payload = super().marketplace(
                page=page,
                per_page=per_page,
                user_id=viewer_user_id,
            )
            total = max(total, int(payload.get("total", 0) or 0))
            page_items = [
                dict(item)
                for item in payload.get("items", [])
                if isinstance(item, dict)
            ]
            if not page_items:
                break
            for item in page_items:
                item_id = str(item.get("id", item.get("plugin_id", ""))).strip()
                if item_id and item_id in seen_ids:
                    continue
                if item_id:
                    seen_ids.add(item_id)
                items.append(item)
            if len(items) >= total:
                break
            page += 1
        return items

    def _catalog_listings(
        self,
        *,
        viewer_user_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        items = [
            self._enrich_listing(dict(item), viewer_user_id=viewer_user_id)
            for item in self._all_marketplace_items(viewer_user_id=viewer_user_id)
        ]
        known_ids = {
            str(item.get("id", item.get("plugin_id", ""))).strip() for item in items
        }
        for metadata in self.persistence.list_plugin_marketplace():
            plugin_id = str(metadata.get("plugin_id", "")).strip()
            if not plugin_id or plugin_id in known_ids:
                continue
            items.append(
                self._enrich_listing(
                    {
                        "id": plugin_id,
                        "plugin_id": plugin_id,
                        "name": str(metadata.get("name", plugin_id)).strip() or plugin_id,
                        "description": str(metadata.get("description", "")).strip(),
                        "version": str(metadata.get("version", "0.1.0")).strip()
                        or "0.1.0",
                        "author": str(
                            metadata.get("author", metadata.get("uploaded_by", ""))
                        ).strip(),
                        "type": str(metadata.get("type", "tool")).strip() or "tool",
                        "entry": str(metadata.get("entry", "main.py")).strip()
                        or "main.py",
                        "installed": False,
                        "enabled": False,
                        "loaded": False,
                        "source": "available",
                    },
                    viewer_user_id=viewer_user_id,
                )
            )
            known_ids.add(plugin_id)
        return items

    def _enrich_listing(
        self,
        listing: Dict[str, Any],
        *,
        viewer_user_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(listing.get("id", listing.get("plugin_id", ""))).strip()
        metadata = self.persistence.get_plugin_marketplace_item(token)
        seller_user_id = str(metadata.get("seller_user_id", "")).strip()
        price_cents = int(metadata.get("price_cents", listing.get("price_cents", 0)) or 0)
        submission = self._draft_submission(metadata)
        review_summary = metadata.get("review_summary")
        if not isinstance(review_summary, dict):
            review_summary = {"count": 0, "average_rating": None}
        viewer_token = str(viewer_user_id or "").strip()
        has_access = bool(
            seller_user_id
            and viewer_token
            and seller_user_id == viewer_token
        )
        if not has_access:
            has_access = price_cents <= 0 or (
                bool(viewer_token)
                and self.persistence.has_active_entitlement(viewer_token, token)
            )
        approval_state = (
            str(metadata.get("approval_state", "draft")).strip().lower() or "draft"
        )
        version_history = metadata.get("version_history")
        versions = version_history if isinstance(version_history, list) else []
        return {
            **listing,
            "id": token,
            "plugin_id": token,
            "price_cents": price_cents,
            "currency": str(metadata.get("currency", listing.get("currency", "usd"))).strip().lower() or "usd",
            "download_url": _normalize_external_url(
                metadata.get("download_url", listing.get("download_url", ""))
            ),
            "uploaded_by": str(metadata.get("uploaded_by", listing.get("uploaded_by", ""))).strip(),
            "uploaded_at": str(metadata.get("uploaded_at", listing.get("uploaded_at", ""))).strip(),
            "signature_sha256": str(
                metadata.get("signature_sha256", listing.get("signature_sha256", ""))
            ).strip().lower(),
            "compatibility": dict(metadata.get("compatibility", listing.get("compatibility", {})))
            if isinstance(metadata.get("compatibility", listing.get("compatibility", {})), dict)
            else {},
            "visibility": str(metadata.get("visibility", "private")).strip().lower()
            or "private",
            "approval_state": approval_state,
            "seller_user_id": seller_user_id,
            "seller_display_name": str(
                metadata.get("seller_display_name", metadata.get("uploaded_by", ""))
            ).strip(),
            "finance_state": dict(metadata.get("finance_state", {}))
            if isinstance(metadata.get("finance_state"), dict)
            else {"platform_fee_bps": 500},
            "moderation_state": dict(metadata.get("moderation_state", {}))
            if isinstance(metadata.get("moderation_state"), dict)
            else {"state": "draft"},
            "submission": submission,
            "version_history": [dict(item) for item in versions if isinstance(item, dict)],
            "review_summary": review_summary,
            "requires_purchase": price_cents > 0,
            "has_access": has_access,
            "policy_report": self._policy_report(seller_user_id),
            "trust_signals": {
                "approval_badge": approval_state == "published",
                "approval_state": approval_state,
                "latest_submission_status": str(
                    submission.get("status", "draft")
                ).strip()
                or "draft",
                "version_history_count": len(versions),
                "seller_identity": {
                    "display_name": str(
                        metadata.get(
                            "seller_display_name",
                            metadata.get("uploaded_by", ""),
                        )
                    ).strip()
                },
                "review_count": int(review_summary.get("count", 0) or 0),
            },
        }

    def marketplace(
        self,
        page: int = 1,
        per_page: int = 20,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        items = self._catalog_listings(viewer_user_id=user_id)
        total = len(items)
        page_value = max(1, int(page))
        per_page_value = max(1, min(100, int(per_page)))
        start = (page_value - 1) * per_page_value
        end = start + per_page_value
        return {
            "page": page_value,
            "per_page": per_page_value,
            "total": total,
            "items": items[start:end],
        }

    def get_plugin(
        self,
        plugin_id: str,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(plugin_id).strip()
        try:
            listing = self._find_marketplace_item(
                token,
                viewer_user_id=user_id,
            )
        except KeyError:
            metadata = self.persistence.get_plugin_marketplace_item(token)
            if not str(metadata.get("plugin_id", "")).strip():
                raise
            listing = {
                "id": token,
                "plugin_id": token,
                "name": str(metadata.get("name", token)).strip() or token,
                "description": str(metadata.get("description", "")).strip(),
                "version": str(metadata.get("version", "0.1.0")).strip()
                or "0.1.0",
                "author": str(
                    metadata.get("author", metadata.get("uploaded_by", ""))
                ).strip(),
                "type": str(metadata.get("type", "tool")).strip() or "tool",
                "entry": str(metadata.get("entry", "main.py")).strip() or "main.py",
                "installed": False,
                "enabled": False,
                "loaded": False,
                "source": "available",
            }
        return self._enrich_listing(listing, viewer_user_id=user_id)

    def upload_plugin(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        grant_user_role(user_id, "seller")
        package = super().upload_plugin(user_id, payload)
        account_profile = self.persistence.get_marketplace_user_profile(user_id)
        seller_profile = self.persistence.upsert_seller_profile(
            user_id,
            {
                "display_name": str(
                    account_profile.get("display_name", "")
                ).strip(),
            },
        )
        seller_display_name = str(
            seller_profile.get("display_name", payload.get("author", user_id))
        ).strip() or str(user_id).strip()
        metadata = self.persistence.get_plugin_marketplace_item(package["id"])
        updated = self.persistence.upsert_plugin_marketplace_item(
            package["id"],
            {
                **metadata,
                "name": str(package.get("name", "")).strip(),
                "description": str(package.get("description", "")).strip(),
                "version": str(package.get("version", "")).strip(),
                "type": str(package.get("type", "")).strip(),
                "entry": str(package.get("entry", "")).strip(),
                "author": str(package.get("author", "")).strip(),
                "seller_user_id": str(user_id).strip(),
                "seller_display_name": seller_display_name,
                "visibility": "private",
                "approval_state": "draft",
                "finance_state": {"platform_fee_bps": 500},
                "moderation_state": {"state": "draft"},
                "submission": self._draft_submission(metadata),
                "review_summary": {"count": 0, "average_rating": None},
                "version_history": [
                    {
                        "semver": str(package.get("version", "0.1.0")).strip()
                        or "0.1.0",
                        "created_at": _utc_now(),
                    }
                ],
            },
        )
        return self._enrich_listing({**package, **updated}, viewer_user_id=user_id)

    def list_seller_plugins(
        self,
        *,
        user_id: str,
        status: str | None = None,
    ) -> Dict[str, Any]:
        expected_status = str(status or "").strip().lower()
        items = [
            item
            for item in self._catalog_listings(viewer_user_id=user_id)
            if str(item.get("seller_user_id", "")).strip() == str(user_id).strip()
        ]
        if expected_status:
            items = [
                item
                for item in items
                if str(item.get("approval_state", "")).strip().lower() == expected_status
                or str(item.get("submission", {}).get("status", "")).strip().lower()
                == expected_status
            ]
        return {"total": len(items), "items": items}

    def update_plugin_listing(
        self,
        listing_id: str,
        *,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        listing = self.get_plugin(listing_id)
        if str(listing.get("seller_user_id", "")).strip() != str(user_id).strip():
            raise PermissionError("Listing does not belong to the current seller.")
        metadata = self.persistence.get_plugin_marketplace_item(listing_id)
        allowed_changes: Dict[str, Any] = {}
        for key in ("description", "icon", "price_cents", "currency", "download_url"):
            if key in changes:
                if key == "download_url":
                    allowed_changes[key] = _normalize_external_url(
                        changes[key],
                        strict=True,
                    )
                else:
                    allowed_changes[key] = changes[key]
        updated = self.persistence.upsert_plugin_marketplace_item(
            listing_id,
            {**metadata, **allowed_changes},
        )
        package = self._enrich_listing({**listing, **updated}, viewer_user_id=user_id)
        return {"package": package, "submission": dict(package.get("submission", {}))}

    def create_plugin_version(
        self,
        listing_id: str,
        *,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        listing = self.get_plugin(listing_id)
        if str(listing.get("seller_user_id", "")).strip() != str(user_id).strip():
            raise PermissionError("Listing does not belong to the current seller.")
        metadata = self.persistence.get_plugin_marketplace_item(listing_id)
        history = metadata.get("version_history")
        versions = [dict(item) for item in history if isinstance(item, dict)] if isinstance(history, list) else []
        version = {
            "id": f"version-{uuid.uuid4().hex[:12]}",
            "semver": str(payload.get("version", "")).strip(),
            "changelog": str(payload.get("changelog", "")).strip(),
            "download_url": _normalize_external_url(
                payload.get("download_url", ""),
                strict=True,
            ),
            "file_size_bytes": int(payload.get("file_size_bytes", 0) or 0),
            "compatibility": dict(payload.get("compatibility", {}))
            if isinstance(payload.get("compatibility"), dict)
            else {},
            "created_at": _utc_now(),
        }
        versions.insert(0, version)
        updated = self.persistence.upsert_plugin_marketplace_item(
            listing_id,
            {**metadata, "version_history": versions},
        )
        package = self._enrich_listing({**listing, **updated}, viewer_user_id=user_id)
        return {
            "package": package,
            "version": version,
            "submission": dict(package.get("submission", {})),
        }

    def submit_plugin_for_review(
        self,
        listing_id: str,
        *,
        user_id: str,
    ) -> Dict[str, Any]:
        listing = self.get_plugin(listing_id)
        if str(listing.get("seller_user_id", "")).strip() != str(user_id).strip():
            raise PermissionError("Listing does not belong to the current seller.")
        policy_report = self._policy_report(user_id)
        if not policy_report.get("submission_allowed", False):
            raise ValueError("Seller onboarding must be active before submission.")
        submission = self.persistence.upsert_package_submission(
            listing_id,
            {
                "plugin_id": listing_id,
                "seller_user_id": user_id,
                "status": "submitted",
                "appeal_state": "",
                "submitted_at": _utc_now(),
                "reason": "",
                "decisions": [],
            },
        )
        metadata = self.persistence.get_plugin_marketplace_item(listing_id)
        self.persistence.upsert_plugin_marketplace_item(
            listing_id,
            {
                **metadata,
                "approval_state": "under_review",
                "moderation_state": {"state": "submitted"},
                "submission": submission,
            },
        )
        package = self.get_plugin(listing_id)
        self.persistence.append_marketplace_notification_event(
            {
                "audience_type": "admin",
                "audience_id": "",
                "event_type": "submission_received",
                "title": "Listing submitted for review",
                "body": f"Listing '{listing_id}' is ready for moderation.",
                "severity": "info",
                "related_type": "package_submission",
                "related_id": str(submission.get("id", "")).strip(),
            }
        )
        return {
            "package": package,
            "submission": submission,
            "policy_report": policy_report,
        }

    def list_pending_submissions(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        del user_id
        if not is_admin:
            raise PermissionError("Admin access is required.")
        rows = [
            row
            for row in self.persistence.list_package_submissions(limit=500)
            if str(row.get("status", "")).strip().lower() in {"submitted", "under_review"}
        ]
        items = []
        for row in rows:
            plugin_id = str(row.get("plugin_id", "")).strip()
            if not plugin_id:
                continue
            items.append(
                {
                    "id": str(row.get("id", "")).strip(),
                    "plugin_id": plugin_id,
                    "submission": row,
                    "package": self.get_plugin(plugin_id),
                    "risk_summary": self._risk_summary(),
                }
            )
        total = len(items)
        page_value = max(1, int(page))
        per_page_value = max(1, min(100, int(per_page)))
        start = (page_value - 1) * per_page_value
        end = start + per_page_value
        return {
            "page": page_value,
            "per_page": per_page_value,
            "total": total,
            "items": items[start:end],
        }

    def review_package_submission(
        self,
        submission_id: str,
        decision: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        if not is_admin:
            raise PermissionError("Admin access is required.")
        submission = self.persistence.get_package_submission(submission_id)
        decision_token = str(decision).strip().lower()
        if decision_token not in {"approved", "rejected", "needs_changes"}:
            raise ValueError("decision must be approved, rejected, or needs_changes.")
        plugin_id = str(submission.get("plugin_id", "")).strip()
        metadata = self.persistence.get_plugin_marketplace_item(plugin_id)
        decisions = [
            dict(item)
            for item in (
                submission.get("decisions")
                if isinstance(submission.get("decisions"), list)
                else []
            )
        ]
        decision_record = {
            "decision": decision_token,
            "reason": str(reason).strip(),
            "reviewed_by": str(user_id).strip(),
            "reviewed_at": _utc_now(),
        }
        decisions.append(decision_record)
        status = {
            "approved": "published",
            "rejected": "rejected",
            "needs_changes": "needs_changes",
        }[decision_token]
        reviewed_submission = self.persistence.upsert_package_submission(
            plugin_id,
            {
                **submission,
                "id": submission_id,
                "status": status,
                "reason": str(reason).strip(),
                "reviewed_at": decision_record["reviewed_at"],
                "decisions": decisions,
            },
        )
        approval_state = "published" if decision_token == "approved" else status
        visibility = "public" if decision_token == "approved" else "private"
        moderation_state = {
            "state": "approved" if decision_token == "approved" else decision_token
        }
        self.persistence.upsert_plugin_marketplace_item(
            plugin_id,
            {
                **metadata,
                "approval_state": approval_state,
                "visibility": visibility,
                "moderation_state": moderation_state,
                "submission": reviewed_submission,
            },
        )
        package = self.get_plugin(plugin_id)
        seller_user_id = str(package.get("seller_user_id", "")).strip()
        if seller_user_id:
            self.persistence.append_marketplace_notification_event(
                {
                    "audience_type": "seller",
                    "audience_id": seller_user_id,
                    "event_type": "submission_reviewed",
                    "title": "Listing review complete",
                    "body": f"Listing '{plugin_id}' review decision: {decision_token}.",
                    "severity": "info" if decision_token == "approved" else "warning",
                    "related_type": "package_submission",
                    "related_id": submission_id,
                }
            )
        return {
            "package": package,
            "submission": reviewed_submission,
            "decision": decision_record,
        }

    def get_plugin_moderation_feedback(
        self,
        listing_id: str,
        *,
        user_id: str,
    ) -> Dict[str, Any]:
        package = self.get_plugin(listing_id)
        if str(package.get("seller_user_id", "")).strip() != str(user_id).strip():
            raise PermissionError("Listing does not belong to the current seller.")
        submission = self._draft_submission(package)
        decisions = [
            dict(item)
            for item in (
                submission.get("decisions")
                if isinstance(submission.get("decisions"), list)
                else []
            )
        ]
        return {"package": package, "submission": submission, "decisions": decisions}

    def request_plugin_appeal(
        self,
        listing_id: str,
        *,
        user_id: str,
        reason: str = "",
    ) -> Dict[str, Any]:
        package = self.get_plugin(listing_id)
        if str(package.get("seller_user_id", "")).strip() != str(user_id).strip():
            raise PermissionError("Listing does not belong to the current seller.")
        submission = self.persistence.upsert_package_submission(
            listing_id,
            {
                **self._draft_submission(package),
                "plugin_id": listing_id,
                "seller_user_id": user_id,
                "appeal_state": "requested",
                "reason": str(reason).strip(),
            },
        )
        metadata = self.persistence.get_plugin_marketplace_item(listing_id)
        self.persistence.upsert_plugin_marketplace_item(
            listing_id,
            {**metadata, "submission": submission},
        )
        return {"package": self.get_plugin(listing_id), "submission": submission}

    def _update_review_summary(self, plugin_id: str) -> Dict[str, Any]:
        metadata = self.persistence.get_plugin_marketplace_item(plugin_id)
        visible_reviews = self.persistence.list_marketplace_reviews(
            plugin_id,
            include_hidden=False,
            limit=500,
        )
        review_count = len(visible_reviews)
        average_rating = None
        if visible_reviews:
            average_rating = round(
                sum(int(row.get("rating", 0) or 0) for row in visible_reviews)
                / review_count,
                2,
            )
        return self.persistence.upsert_plugin_marketplace_item(
            plugin_id,
            {
                **metadata,
                "review_summary": {
                    "count": review_count,
                    "average_rating": average_rating,
                },
            },
        )

    def list_plugin_reviews(
        self,
        plugin_id: str,
        *,
        include_hidden: bool = False,
    ) -> Dict[str, Any]:
        rows = self.persistence.list_marketplace_reviews(
            plugin_id,
            include_hidden=include_hidden,
            limit=500,
        )
        return {"total": len(rows), "items": rows}

    def submit_review(
        self,
        user_id: str,
        package_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        package = self.get_plugin(package_id)
        if str(package.get("approval_state", "")).strip().lower() != "published":
            raise PermissionError("Package is not currently approved for reviews.")
        order_id = str(payload.get("order_id", "")).strip()
        if not order_id:
            raise ValueError("order_id is required.")
        order = self.persistence.get_marketplace_order(order_id)
        if str(order.get("buyer_user_id", "")).strip() != str(user_id).strip():
            raise PermissionError("Order does not belong to the current buyer.")
        if str(order.get("plugin_id", "")).strip() != str(package_id).strip():
            raise ValueError("order_id does not match the requested package.")
        if str(order.get("status", "")).strip().lower() != "completed":
            raise PermissionError("Only completed purchases can be reviewed.")
        if not self.persistence.has_active_entitlement(user_id, package_id):
            raise PermissionError("An active entitlement is required before reviewing.")
        review = self.persistence.upsert_marketplace_review(
            f"review-{uuid.uuid4().hex[:12]}",
            {
                "plugin_id": package_id,
                "order_id": order_id,
                "buyer_user_id": user_id,
                "rating": int(payload.get("rating", 0) or 0),
                "title": str(payload.get("title", "")).strip(),
                "body": str(payload.get("body", "")).strip(),
                "moderation_state": "visible",
            },
        )
        self._update_review_summary(package_id)
        return {"package": self.get_plugin(package_id), "review": review}

    def report_review(
        self,
        user_id: str,
        review_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        review = self.persistence.get_marketplace_review(review_id)
        report = self.persistence.upsert_review_report(
            f"review-report-{uuid.uuid4().hex[:12]}",
            {
                "review_id": review_id,
                "reporter_user_id": user_id,
                "reason": str(payload.get("reason", "")).strip(),
                "status": "open",
            },
        )
        updated_review = self.persistence.upsert_marketplace_review(
            review_id,
            {**review, "moderation_state": "flagged"},
        )
        self._update_review_summary(str(review.get("plugin_id", "")).strip())
        return {"review": updated_review, "report": report}

    def list_review_reports(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]:
        del user_id
        if not is_admin:
            raise PermissionError("Admin access is required.")
        rows = self.persistence.list_review_reports(status=status, limit=500)
        page_value = max(1, int(page))
        per_page_value = max(1, min(100, int(per_page)))
        start = (page_value - 1) * per_page_value
        end = start + per_page_value
        items = []
        for row in rows[start:end]:
            review_id = str(row.get("review_id", "")).strip()
            try:
                review = self.persistence.get_marketplace_review(review_id)
            except KeyError:
                review = {}
            items.append({"report": row, "review": review})
        return {
            "page": page_value,
            "per_page": per_page_value,
            "total": len(rows),
            "items": items,
        }

    def moderate_plugin_review(
        self,
        review_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        del user_id
        if not is_admin:
            raise PermissionError("Admin access is required.")
        action_token = str(action).strip().lower()
        if action_token not in {"hide", "restore", "dismiss"}:
            raise ValueError("Unsupported review moderation action.")
        review = self.persistence.get_marketplace_review(review_id)
        if action_token == "hide":
            moderation_state = "hidden"
        else:
            moderation_state = "visible"
        updated_review = self.persistence.upsert_marketplace_review(
            review_id,
            {**review, "moderation_state": moderation_state},
        )
        reports = []
        for row in self.persistence.list_review_reports(limit=500):
            if str(row.get("review_id", "")).strip() != str(review_id).strip():
                continue
            reports.append(
                self.persistence.upsert_review_report(
                    str(row.get("id", "")).strip(),
                    {
                        **row,
                        "status": "resolved",
                        "resolution_reason": str(reason).strip(),
                    },
                )
            )
        self._update_review_summary(str(review.get("plugin_id", "")).strip())
        return {"review": updated_review, "reports": reports}

    def moderate_plugin_listing(
        self,
        plugin_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        del user_id, reason
        if not is_admin:
            raise PermissionError("Admin access is required.")
        action_token = str(action).strip().lower()
        if action_token not in {"suspend", "reinstate", "delist", "takedown"}:
            raise ValueError("Unsupported moderation action.")
        metadata = self.persistence.get_plugin_marketplace_item(plugin_id)
        approval_state = {
            "suspend": "suspended",
            "reinstate": "published",
            "delist": "delisted",
            "takedown": "takedown",
        }[action_token]
        visibility = "public" if action_token == "reinstate" else "private"
        self.persistence.upsert_plugin_marketplace_item(
            plugin_id,
            {
                **metadata,
                "approval_state": approval_state,
                "visibility": visibility,
                "moderation_state": {"state": action_token},
            },
        )
        return {"package": self.get_plugin(plugin_id)}

    def manage_seller(
        self,
        seller_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        del user_id, reason
        if not is_admin:
            raise PermissionError("Admin access is required.")
        seller = self.persistence.get_seller_profile(seller_id)
        state = {
            "approve": "approved",
            "suspend": "suspended",
            "reinstate": "approved",
        }.get(str(action).strip().lower())
        if state is None:
            raise ValueError("Unsupported seller management action.")
        return {
            "seller_profile": self.persistence.upsert_seller_profile(
                seller_id,
                {**seller, "approval_state": state},
            )
        }
