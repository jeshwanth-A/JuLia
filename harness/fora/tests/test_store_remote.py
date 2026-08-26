from __future__ import annotations

import io
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import zipfile

import pytest

from system.store.store_client import SecurityError, StoreClient, StorePackage


def _seed_local_package(root: Path, package_id: str, *, license_token: str = "free") -> Path:
    package_dir = root / "tools" / package_id
    package_dir.mkdir(parents=True, exist_ok=True)
    (package_dir / "manifest.json").write_text(
        json.dumps(
            {
                "id": package_id,
                "name": package_id,
                "version": "1.0.0",
                "category": "tools",
                "description": f"{package_id} package",
                "license": license_token,
            }
        ),
        encoding="utf-8",
    )
    (package_dir / "payload.txt").write_text("hello", encoding="utf-8")
    return package_dir


def test_store_local_round_trip_search_and_install(tmp_path) -> None:
    root = tmp_path / "store"
    install_root = tmp_path / "installed"
    _seed_local_package(root, "local-pkg")

    client = StoreClient(root=root, install_root=install_root)
    client.refresh_registry(include_remote=False)
    results = client.search("local-pkg", category="tools")
    assert any(item.package_id == "local-pkg" for item in results)

    installed = client.install("local-pkg")
    assert installed.success is True
    assert (install_root / "tools" / "local-pkg" / "payload.txt").exists()


def test_store_remote_registry_fetch_merge_and_install(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    root = tmp_path / "store"
    install_root = tmp_path / "installed"
    _seed_local_package(root, "local-only")

    remote_source = tmp_path / "remote-source"
    remote_source.mkdir(parents=True, exist_ok=True)
    (remote_source / "manifest.json").write_text(
        json.dumps({"name": "remote-package", "version": "1.0.0"}), encoding="utf-8"
    )
    (remote_source / "payload.txt").write_text("remote", encoding="utf-8")

    remote_payload = {
        "packages": [
            {
                "package_id": "remote-package",
                "name": "Remote Package",
                "version": "1.0.0",
                "category": "tools",
                "package_type": "tools",
                "description": "Remote package",
                "license": "free",
                "cost": "free",
                "download_url": "https://example.invalid/remote.zip",
                "signature_sha256": "",
            }
        ]
    }

    class _Response:
        def __init__(self, body: bytes):
            self.body = body
            self.headers = {}

    monkeypatch.setenv("JULIA_STORE_REGISTRY_URL", "https://store.example")
    monkeypatch.setattr(
        "system.store.store_client.fetch_url_bytes",
        lambda *_a, **_k: _Response(json.dumps(remote_payload).encode("utf-8")),
    )

    client = StoreClient(root=root, install_root=install_root)
    monkeypatch.setattr(client, "_download_and_verify", lambda _pkg: remote_source)
    merged = client.refresh_registry(include_remote=True)
    merged_ids = {item.package_id for item in merged}
    assert "local-only" in merged_ids
    assert "remote-package" in merged_ids

    installed = client.install("remote-package")
    assert installed.success is True
    assert (install_root / "tools" / "remote-package" / "payload.txt").exists()


def test_download_signature_verification_valid_and_tampered(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    root = tmp_path / "store"
    install_root = tmp_path / "installed"
    client = StoreClient(root=root, install_root=install_root)

    archive_path = tmp_path / "sample.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("package/manifest.json", json.dumps({"name": "pkg"}))
        archive.writestr("package/payload.txt", "ok")
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()

    def _download_url_to_file(_url: str, destination: str | Path, **_kwargs):
        shutil.copy2(archive_path, destination)

    monkeypatch.setattr(
        "system.store.store_client.download_url_to_file",
        _download_url_to_file,
    )
    package = StorePackage(
        package_id="signed",
        name="Signed",
        version="1.0.0",
        category="tools",
        package_type="tools",
        description="signed",
        path="",
        download_url="https://example.invalid/sample.zip",
        signature_sha256=digest,
    )
    extracted = client._download_and_verify(package)
    assert extracted.exists()

    tampered = StorePackage(
        package_id="signed",
        name="Signed",
        version="1.0.0",
        category="tools",
        package_type="tools",
        description="signed",
        path="",
        download_url="https://example.invalid/sample.zip",
        signature_sha256="deadbeef",
    )
    with pytest.raises(SecurityError):
        client._download_and_verify(tampered)


def test_download_rejects_non_http_urls(tmp_path) -> None:
    client = StoreClient(root=tmp_path / "store", install_root=tmp_path / "installed")
    package = StorePackage(
        package_id="signed",
        name="Signed",
        version="1.0.0",
        category="tools",
        package_type="tools",
        description="signed",
        path="",
        download_url="file:///tmp/sample.zip",
    )

    with pytest.raises(ValueError, match="Only http/https URLs are supported"):
        client._download_and_verify(package)


@pytest.mark.parametrize(
    ("archive_name", "archive_writer"),
    [
        (
            "sample.zip",
            lambda archive_path: _write_zip_archive(
                archive_path, {"../outside.txt": "escape"}
            ),
        ),
        (
            "sample.tar.gz",
            lambda archive_path: _write_tar_archive(
                archive_path, {"../outside.txt": "escape"}
            ),
        ),
    ],
)
def test_download_rejects_archive_path_traversal(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    archive_name: str,
    archive_writer,
) -> None:
    root = tmp_path / "store"
    install_root = tmp_path / "installed"
    client = StoreClient(root=root, install_root=install_root)

    archive_path = tmp_path / archive_name
    archive_writer(archive_path)

    controlled_tmp_dir = tmp_path / "download-root"
    controlled_tmp_dir.mkdir(parents=True, exist_ok=True)
    escaped_target = controlled_tmp_dir / "outside.txt"

    monkeypatch.setattr(
        "system.store.store_client.tempfile.mkdtemp",
        lambda **_kwargs: str(controlled_tmp_dir),
    )
    monkeypatch.setattr(
        "system.store.store_client.download_url_to_file",
        lambda _url, destination, **_kwargs: shutil.copy2(archive_path, destination),
    )

    package = StorePackage(
        package_id="escape",
        name="Escape",
        version="1.0.0",
        category="tools",
        package_type="tools",
        description="escape",
        path="",
        download_url=f"https://example.invalid/{archive_name}",
    )

    with pytest.raises(SecurityError, match="unsafe|absolute|drive-qualified"):
        client._download_and_verify(package)

    assert escaped_target.exists() is False


def test_download_rejects_tar_symlink_members(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client = StoreClient(root=tmp_path / "store", install_root=tmp_path / "installed")
    archive_path = tmp_path / "sample.tar.gz"
    _write_tar_archive(
        archive_path,
        {"package/manifest.json": json.dumps({"name": "pkg"})},
        symlink_name="package/link.txt",
        symlink_target="../outside.txt",
    )

    controlled_tmp_dir = tmp_path / "download-symlink"
    controlled_tmp_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(
        "system.store.store_client.tempfile.mkdtemp",
        lambda **_kwargs: str(controlled_tmp_dir),
    )
    monkeypatch.setattr(
        "system.store.store_client.download_url_to_file",
        lambda _url, destination, **_kwargs: shutil.copy2(archive_path, destination),
    )

    package = StorePackage(
        package_id="symlink",
        name="Symlink",
        version="1.0.0",
        category="tools",
        package_type="tools",
        description="symlink",
        path="",
        download_url="https://example.invalid/sample.tar.gz",
    )

    with pytest.raises(SecurityError, match="unsupported link entry"):
        client._download_and_verify(package)


def test_subscription_gate_for_paid_packages(tmp_path) -> None:
    root = tmp_path / "store"
    install_root = tmp_path / "installed"
    _seed_local_package(root, "paid-package", license_token="paid")

    client = StoreClient(root=root, install_root=install_root)
    client.refresh_registry(include_remote=False)
    denied = client.install("paid-package")
    assert denied.success is False
    assert "subscription" in denied.message.lower()

    assert client.activate_subscription("paid-package") is True
    installed = client.install("paid-package")
    assert installed.success is True


def _write_zip_archive(archive_path: Path, members: dict[str, str]) -> None:
    with zipfile.ZipFile(archive_path, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)


def _write_tar_archive(
    archive_path: Path,
    members: dict[str, str],
    *,
    symlink_name: str | None = None,
    symlink_target: str | None = None,
) -> None:
    with tarfile.open(archive_path, "w:gz") as archive:
        for name, content in members.items():
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        if symlink_name and symlink_target:
            link = tarfile.TarInfo(name=symlink_name)
            link.type = tarfile.SYMTYPE
            link.linkname = symlink_target
            archive.addfile(link)
