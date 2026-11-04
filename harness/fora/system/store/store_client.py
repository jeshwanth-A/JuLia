"""Local store client for searching and installing tools/tests/plugins."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
import zipfile

from system.kernel.http_client import (
    HttpRequestError,
    download_url_to_file,
    fetch_url_bytes,
)
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots


class SecurityError(RuntimeError):
    """Raised when downloaded store package verification fails."""


_WINDOWS_DRIVE_SEGMENT = re.compile(r"^[A-Za-z]:$")


def _safe_archive_member_path(extract_root: Path, member_name: str) -> Path:
    normalized = str(member_name or "").replace("\\", "/").strip()
    if not normalized:
        raise SecurityError("Archive contains an empty member path.")

    relative = PurePosixPath(normalized)
    if relative.is_absolute():
        raise SecurityError(
            f"Archive member '{member_name}' uses an absolute path."
        )
    if relative.parts and _WINDOWS_DRIVE_SEGMENT.match(relative.parts[0]):
        raise SecurityError(
            f"Archive member '{member_name}' uses a drive-qualified path."
        )
    if any(part in {"", ".", ".."} for part in relative.parts):
        raise SecurityError(
            f"Archive member '{member_name}' contains unsafe path traversal."
        )

    root = extract_root.resolve()
    target = (root / Path(*relative.parts)).resolve()
    if target != root and root not in target.parents:
        raise SecurityError(
            f"Archive member '{member_name}' resolves outside the extraction root."
        )
    return target


@dataclass
class StorePackage:
    package_id: str
    name: str
    version: str
    category: str
    package_type: str
    description: str
    license: str = "free"
    cost: str = "free"
    path: str = ""
    download_url: str = ""
    signature_sha256: str = ""
    capabilities: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "package_id": self.package_id,
            "name": self.name,
            "version": self.version,
            "category": self.category,
            "package_type": self.package_type,
            "description": self.description,
            "license": self.license,
            "cost": self.cost,
            "path": self.path,
            "download_url": self.download_url,
            "signature_sha256": self.signature_sha256,
            "capabilities": [dict(item) for item in self.capabilities],
        }


@dataclass
class Suggestion:
    package_id: str
    name: str
    description: str
    reason: str
    cost: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "package_id": self.package_id,
            "name": self.name,
            "description": self.description,
            "reason": self.reason,
            "cost": self.cost,
        }


@dataclass
class InstallResult:
    success: bool
    package_id: str
    path: str
    message: str
    installed_new: bool
    capabilities: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": bool(self.success),
            "package_id": self.package_id,
            "path": self.path,
            "message": self.message,
            "installed_new": bool(self.installed_new),
            "capabilities": [dict(item) for item in self.capabilities],
        }


class StoreClient:
    """Filesystem-backed store interface with suggestion heuristics."""

    PACKAGE_TYPES = ("tools", "tests", "plugins")

    def __init__(
        self,
        root: Optional[Path] = None,
        *,
        install_root: Optional[Path] = None,
        subscribed_packages: Optional[List[str]] = None,
    ):
        ensure_canonical_roots()
        workspace = USER_STATE_ROOT
        self.root = Path(root or (workspace / "store"))
        self.install_root = Path(install_root or (workspace / "store_installed"))
        self.registry_path = self.root / "registry.json"
        self.remote_url = str(os.getenv("JULIA_STORE_REGISTRY_URL", "")).strip()
        self.subscriptions_path = self.root.parent / "subscriptions.json"
        self.subscribed_packages = self._load_subscriptions()
        if subscribed_packages:
            self.subscribed_packages.update(
                str(item).strip() for item in subscribed_packages if str(item).strip()
            )

        self._ensure_layout()
        self._registry_cache: Optional[List[StorePackage]] = None

    def search(self, query: str, category: str = "all") -> List[StorePackage]:
        """Search store packages by free-text query and category filter."""
        needle = str(query or "").strip().lower()
        category_token = str(category or "all").strip().lower()
        packages = self._load_registry()

        filtered: List[StorePackage] = []
        for package in packages:
            if category_token not in {"", "all"}:
                if (
                    package.package_type != category_token
                    and package.category != category_token
                ):
                    continue

            if not needle:
                filtered.append(package)
                continue

            haystack = " ".join(
                [
                    package.package_id,
                    package.name,
                    package.category,
                    package.package_type,
                    package.description,
                ]
            ).lower()
            if needle in haystack:
                filtered.append(package)

        return filtered

    def suggest(self, goal: str) -> List[Suggestion]:
        """Suggest relevant store packages for a free-text goal."""
        query = " ".join(str(goal or "").split())
        if not query:
            return []

        hits = self.search(query)
        if not hits:
            goal_lower = query.lower()
            fallback_query = ""
            if any(token in goal_lower for token in ("thermal", "heat")):
                fallback_query = "thermal"
            elif any(
                token in goal_lower for token in ("stress", "fatigue", "structural")
            ):
                fallback_query = "structural"
            elif any(token in goal_lower for token in ("render", "image", "photo")):
                fallback_query = "render"
            elif any(token in goal_lower for token in ("optimize", "mesh", "geometry")):
                fallback_query = "3d"
            if fallback_query:
                hits = self.search(fallback_query)

        suggestions: List[Suggestion] = []
        for package in hits[:6]:
            suggestions.append(
                Suggestion(
                    package_id=package.package_id,
                    name=package.name,
                    description=package.description,
                    reason=f"Matches goal: {query}",
                    cost=package.cost,
                )
            )
        return suggestions

    def install(self, package_id: str) -> InstallResult:
        """Install a package from local store mirror into installed directory."""
        package = self._find_package(package_id)
        if package is None:
            return InstallResult(
                success=False,
                package_id=str(package_id),
                path="",
                message=f"Package not found: {package_id}",
                installed_new=False,
            )

        if not self.is_subscribed(package.package_id):
            return InstallResult(
                success=False,
                package_id=package.package_id,
                path="",
                message="Package requires subscription access",
                installed_new=False,
            )

        source_dir = Path(package.path) if package.path else None
        if (
            source_dir is None or not source_dir.exists() or not source_dir.is_dir()
        ) and package.download_url:
            try:
                source_dir = self._download_and_verify(package)
            except Exception as exc:
                return InstallResult(
                    success=False,
                    package_id=package.package_id,
                    path="",
                    message=f"Download failed: {exc}",
                    installed_new=False,
                )

        if source_dir is None or not source_dir.exists() or not source_dir.is_dir():
            return InstallResult(
                success=False,
                package_id=package.package_id,
                path="",
                message="Package source unavailable",
                installed_new=False,
            )

        if package.package_type not in self.PACKAGE_TYPES or not re.match(
            r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$", package.package_id
        ) or ".." in package.package_id:
            return InstallResult(
                success=False,
                package_id=package.package_id,
                path="",
                message="Package type or id is invalid",
                installed_new=False,
            )

        destination = self.install_root / package.package_type / package.package_id
        destination.parent.mkdir(parents=True, exist_ok=True)
        installed_new = not destination.exists()

        if destination.exists():
            shutil.rmtree(destination, ignore_errors=True)
        shutil.copytree(source_dir, destination)

        manifest_path = destination / "manifest.json"
        if manifest_path.exists():
            try:
                payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                self._validate_manifest(payload)
                package.capabilities = self._normalize_capabilities(
                    payload.get("capabilities", [])
                )
            except Exception as exc:
                shutil.rmtree(destination, ignore_errors=True)
                return InstallResult(
                    success=False,
                    package_id=package.package_id,
                    path=str(destination),
                    message=f"Manifest validation failed: {exc}",
                    installed_new=installed_new,
                )

        return InstallResult(
            success=True,
            package_id=package.package_id,
            path=str(destination),
            message="Installed",
            installed_new=installed_new,
            capabilities=[dict(item) for item in package.capabilities],
        )

    def is_subscribed(self, package_id: str) -> bool:
        """Return True if package is free or explicitly subscribed."""
        package = self._find_package(package_id)
        if package is None:
            return False
        license_token = package.license.strip().lower()
        if license_token in {"", "free", "open", "opensource", "agent-generated"}:
            return True
        return package.package_id in self.subscribed_packages

    def refresh_registry(self, include_remote: bool = True) -> List[StorePackage]:
        """Re-index filesystem packages and persist registry.json."""
        packages = self._scan_local_packages()
        if include_remote:
            remote = self._fetch_remote_registry()
            local_ids = {package.package_id for package in packages}
            for package in remote:
                if package.package_id not in local_ids:
                    packages.append(package)
        self._persist_registry(packages)
        return packages

    def discover_capabilities(self, package_id: str) -> List[Dict[str, Any]]:
        package = self._find_package(package_id)
        if package is None:
            return []
        if package.capabilities:
            return [dict(item) for item in package.capabilities]
        source_dir = Path(package.path) if package.path else None
        if source_dir is None or not source_dir.exists():
            installed_dir = self.install_root / package.package_type / package.package_id
            if installed_dir.exists():
                source_dir = installed_dir
        if source_dir is None or not source_dir.exists():
            return []
        manifest_path = source_dir / "manifest.json"
        if not manifest_path.exists():
            return []
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        capabilities = self._normalize_capabilities(payload.get("capabilities", []))
        package.capabilities = [dict(item) for item in capabilities]
        return capabilities

    def list_installed_capabilities(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for package_type in self.PACKAGE_TYPES:
            base = self.install_root / package_type
            if not base.exists() or not base.is_dir():
                continue
            for directory in sorted(base.iterdir(), key=lambda item: item.name.lower()):
                if not directory.is_dir():
                    continue
                manifest_path = directory / "manifest.json"
                if not manifest_path.exists():
                    continue
                try:
                    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                package_id = str(payload.get("id") or payload.get("name") or directory.name).strip()
                capabilities = self._normalize_capabilities(payload.get("capabilities", []))
                if not package_id or not capabilities:
                    continue
                rows.append(
                    {
                        "package_id": package_id,
                        "package_type": package_type,
                        "path": str(directory.resolve()),
                        "capabilities": capabilities,
                    }
                )
        return rows

    def _ensure_layout(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.install_root.mkdir(parents=True, exist_ok=True)
        for package_type in self.PACKAGE_TYPES:
            (self.root / package_type).mkdir(parents=True, exist_ok=True)
            (self.install_root / package_type).mkdir(parents=True, exist_ok=True)

        if not self.registry_path.exists():
            self.refresh_registry()

    def _normalize_capabilities(self, capabilities: object) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        if not isinstance(capabilities, list):
            return items
        for raw in capabilities:
            if not isinstance(raw, dict):
                continue
            capability_type = str(
                raw.get("type") or raw.get("kind") or "tool"
            ).strip().lower()
            if capability_type != "tool":
                continue
            name = str(raw.get("name", "") or "").strip()
            description = str(raw.get("description", "") or "").strip()
            if not name or not description:
                continue
            record = {
                "type": "tool",
                "name": name,
                "description": description,
                "schema": dict(raw.get("schema", {}) or {}),
                "entrypoint": str(raw.get("entrypoint", "") or "").strip(),
                "module": str(raw.get("module", "") or "").strip(),
                "method": str(raw.get("method", "") or "").strip(),
                "handler": str(raw.get("handler", "") or "").strip(),
                "package_id": str(raw.get("package_id", "") or "").strip(),
            }
            items.append(record)
        return items

    def _scan_local_packages(self) -> List[StorePackage]:
        packages: List[StorePackage] = []
        for package_type in self.PACKAGE_TYPES:
            base = self.root / package_type
            if not base.exists() or not base.is_dir():
                continue
            for directory in sorted(base.iterdir(), key=lambda item: item.name.lower()):
                if not directory.is_dir():
                    continue
                manifest_path = directory / "manifest.json"
                payload: Dict[str, Any] = {}
                if manifest_path.exists():
                    try:
                        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                    except Exception:
                        payload = {}

                package_id = str(
                    payload.get("id") or payload.get("name") or directory.name
                )
                package_name = str(payload.get("name") or directory.name)
                package = StorePackage(
                    package_id=package_id.strip(),
                    name=package_name.strip() or directory.name,
                    version=str(payload.get("version", "1.0.0")),
                    category=str(payload.get("category", package_type.rstrip("s"))),
                    package_type=package_type,
                    description=str(payload.get("description", "")),
                    license=str(payload.get("license", "free")),
                    cost=str(payload.get("cost", payload.get("license", "free"))),
                    path=str(directory.resolve()),
                    download_url=str(payload.get("download_url", "")),
                    signature_sha256=str(payload.get("signature_sha256", "")),
                    capabilities=self._normalize_capabilities(payload.get("capabilities", [])),
                )
                packages.append(package)
        return packages

    def _persist_registry(self, packages: List[StorePackage]) -> None:
        self.registry_path.write_text(
            json.dumps({"packages": [item.to_dict() for item in packages]}, indent=2),
            encoding="utf-8",
        )
        self._registry_cache = list(packages)

    def _fetch_remote_registry(self) -> List[StorePackage]:
        """Fetch package index from remote store API."""
        if not self.remote_url:
            return []
        try:
            url = f"{self.remote_url.rstrip('/')}/registry.json"
            payload = json.loads(fetch_url_bytes(url, timeout=15).body.decode("utf-8"))
        except (HttpRequestError, OSError, ValueError, json.JSONDecodeError):
            return []

        packages: List[StorePackage] = []
        for item in payload.get("packages", []):
            if not isinstance(item, dict):
                continue
            packages.append(
                StorePackage(
                    package_id=str(item.get("package_id", "")).strip(),
                    name=str(item.get("name", "")).strip(),
                    version=str(item.get("version", "1.0.0")),
                    category=str(item.get("category", "general")),
                    package_type=str(item.get("package_type", "tools")),
                    description=str(item.get("description", "")),
                    license=str(item.get("license", "free")),
                    cost=str(item.get("cost", "free")),
                    path="",
                    download_url=str(item.get("download_url", "")),
                    signature_sha256=str(item.get("signature_sha256", "")),
                    capabilities=self._normalize_capabilities(item.get("capabilities", [])),
                )
            )
        return packages

    def _load_registry(self) -> List[StorePackage]:
        if self._registry_cache is not None:
            return list(self._registry_cache)

        try:
            payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except Exception:
            payload = {}

        packages: List[StorePackage] = []
        raw_items = payload.get("packages")
        if isinstance(raw_items, list):
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                try:
                    packages.append(
                        StorePackage(
                            package_id=str(
                                item.get("package_id")
                                or item.get("id")
                                or item.get("name")
                                or ""
                            ).strip(),
                            name=str(item.get("name", "")).strip(),
                            version=str(item.get("version", "1.0.0")),
                            category=str(item.get("category", "general")),
                            package_type=str(item.get("package_type", "tools")),
                            description=str(item.get("description", "")),
                            license=str(item.get("license", "free")),
                            cost=str(item.get("cost", "free")),
                            path=str(item.get("path", "")),
                            download_url=str(item.get("download_url", "")),
                            signature_sha256=str(item.get("signature_sha256", "")),
                            capabilities=self._normalize_capabilities(
                                item.get("capabilities", [])
                            ),
                        )
                    )
                except Exception:
                    continue

        if not packages:
            packages = self.refresh_registry()
        self._registry_cache = list(packages)
        return packages

    def _find_package(self, package_id: str) -> Optional[StorePackage]:
        token = str(package_id or "").strip().lower()
        if not token:
            return None
        for package in self._load_registry():
            if package.package_id.lower() == token:
                return package
        return None

    def _download_and_verify(self, package: StorePackage) -> Path:
        """Download and verify a remote package archive and return extracted path."""
        if not package.download_url:
            raise ValueError("Missing download_url")

        tmp_dir = Path(tempfile.mkdtemp(prefix="store_dl_"))
        parsed = urlparse(package.download_url)
        archive_name = Path(parsed.path).name or "package.archive"
        archive_path = tmp_dir / archive_name

        download_url_to_file(package.download_url, archive_path, timeout=30)

        if package.signature_sha256:
            digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
            expected = package.signature_sha256.strip().lower()
            if digest != expected:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                raise SecurityError(
                    f"SHA-256 mismatch for {package.package_id}: expected {expected}, got {digest}"
                )

        extract_dir = tmp_dir / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        try:
            name_lower = archive_path.name.lower()
            if archive_path.suffix.lower() == ".zip" or name_lower.endswith(".zip"):
                self._extract_zip_archive(archive_path, extract_dir)
            elif (
                archive_path.suffix.lower() in {".gz", ".tgz"}
                or ".tar" in name_lower
                or name_lower.endswith(".tar.gz")
            ):
                self._extract_tar_archive(archive_path, extract_dir)
            else:
                raise ValueError(f"Unsupported archive format: {archive_path.name}")

            subdirs = [item for item in extract_dir.iterdir() if item.is_dir()]
            if len(subdirs) == 1:
                return subdirs[0]
            return extract_dir
        except Exception:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise

    def _extract_zip_archive(self, archive_path: Path, extract_dir: Path) -> None:
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                target = _safe_archive_member_path(extract_dir, member.filename)
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member, "r") as source, target.open("wb") as dest:
                    shutil.copyfileobj(source, dest)
                mode = (member.external_attr >> 16) & 0o777
                if mode:
                    try:
                        target.chmod(mode)
                    except OSError:
                        pass

    def _extract_tar_archive(self, archive_path: Path, extract_dir: Path) -> None:
        with tarfile.open(archive_path) as archive:
            for member in archive.getmembers():
                target = _safe_archive_member_path(extract_dir, member.name)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if member.issym() or member.islnk():
                    raise SecurityError(
                        f"Archive member '{member.name}' uses an unsupported link entry."
                    )
                if not member.isreg():
                    raise SecurityError(
                        f"Archive member '{member.name}' uses an unsupported file type."
                    )
                source = archive.extractfile(member)
                if source is None:
                    raise SecurityError(
                        f"Archive member '{member.name}' could not be read."
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
                with source, target.open("wb") as dest:
                    shutil.copyfileobj(source, dest)
                mode = int(member.mode) & 0o777
                if mode:
                    try:
                        target.chmod(mode)
                    except OSError:
                        pass

    def _load_subscriptions(self) -> set[str]:
        if self.subscriptions_path.exists():
            try:
                payload = json.loads(
                    self.subscriptions_path.read_text(encoding="utf-8")
                )
                items = payload.get("subscribed", [])
                if isinstance(items, list):
                    return {str(item).strip() for item in items if str(item).strip()}
            except Exception:
                return set()
        return set()

    def _save_subscriptions(self) -> None:
        self.subscriptions_path.parent.mkdir(parents=True, exist_ok=True)
        self.subscriptions_path.write_text(
            json.dumps({"subscribed": sorted(self.subscribed_packages)}, indent=2),
            encoding="utf-8",
        )

    def activate_subscription(self, package_id: str, license_key: str = "") -> bool:
        _ = license_key
        token = str(package_id).strip()
        if not token:
            return False
        self.subscribed_packages.add(token)
        self._save_subscriptions()
        return True

    def deactivate_subscription(self, package_id: str) -> bool:
        token = str(package_id).strip()
        if not token:
            return False
        self.subscribed_packages.discard(token)
        self._save_subscriptions()
        return True

    def _validate_manifest(self, payload: Dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise ValueError("Manifest is not a JSON object")
        name = str(payload.get("name", "")).strip()
        version = str(payload.get("version", "")).strip()
        if not name:
            raise ValueError("Manifest must include 'name'")
        if not version:
            raise ValueError("Manifest must include 'version'")
        capabilities = payload.get("capabilities", [])
        if capabilities is not None and capabilities != []:
            if not isinstance(capabilities, list):
                raise ValueError("Manifest 'capabilities' must be a list when provided")
            for capability in capabilities:
                if not isinstance(capability, dict):
                    raise ValueError("Manifest capabilities must be objects")
                capability_type = str(
                    capability.get("type") or capability.get("kind") or "tool"
                ).strip().lower()
                if capability_type != "tool":
                    raise ValueError("Only 'tool' capabilities are supported")
                if not str(capability.get("name", "")).strip():
                    raise ValueError("Capability entries must include 'name'")
                if not str(capability.get("description", "")).strip():
                    raise ValueError("Capability entries must include 'description'")
