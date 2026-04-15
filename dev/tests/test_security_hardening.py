from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from dev.backend.services import auth_service as auth_module
from dev.backend.services.auth_service import AuthService
from system.packages.plugin_manager import PluginManager
from system.kernel.sandbox import SandboxManager
from tools.runtime.tool_manager import ToolManager

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "dev" / "backend").exists():
    ROOT = ROOT.parent


@pytest.fixture(autouse=True)
def _reset_auth(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("JULIA_AUTH_MODE", "mock")
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(tmp_path / "auth-state.json"))
    auth_module._USERS_BY_EMAIL.clear()
    auth_module._SESSIONS.clear()
    auth_module._REFRESH_SESSIONS.clear()
    auth_module._PASSWORD_RESET_TOKENS.clear()


def test_password_reset_does_not_return_token() -> None:
    service = AuthService()
    service.signup("secure-reset@example.com", "password123", "Secure Reset User")

    payload = service.request_password_reset("secure-reset@example.com")

    assert payload["sent"] is True
    assert "reset_token" not in payload


def test_password_reset_revokes_existing_sessions() -> None:
    service = AuthService()
    signup = service.signup(
        "secure-session-reset@example.com", "password123", "Secure Reset User"
    )
    access_token = str(signup["access_token"])
    refresh_token = str(signup["refresh_token"])
    reset_payload = service.request_password_reset("secure-session-reset@example.com")

    reset_token = next(iter(auth_module._PASSWORD_RESET_TOKENS.keys()))
    result = service.reset_password(reset_token, "new-password123")

    assert reset_payload["sent"] is True
    assert result["updated"] is True
    with pytest.raises(PermissionError, match="Invalid or expired token"):
        service.current_user(f"Bearer {access_token}")
    with pytest.raises(PermissionError, match="Invalid or expired token"):
        service.refresh(refresh_token)


def test_auth_state_is_not_persisted_to_local_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    state_file = tmp_path / "auth-state.json"
    monkeypatch.setenv("JULIA_AUTH_STATE_FILE", str(state_file))

    service = AuthService()
    service.signup("no-file@example.com", "password123", "No File User")

    assert state_file.exists() is False


def test_sandbox_execution_disabled_without_explicit_opt_in(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.delenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", raising=False)
    sandbox = SandboxManager(root_dir=tmp_path)

    result = sandbox.execute("print('unsafe')", language="python")

    assert result.exit_code == 126
    assert "disabled by default" in result.stderr


def test_install_package_accepts_scoped_npm_packages(monkeypatch, tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)

    def fake_run(command, **_kwargs):
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="ok",
            stderr="",
        )

    monkeypatch.setattr("tools.runtime.tool_manager.subprocess.run", fake_run)

    result = manager._handle_install_package({"name": "@scope/pkg", "manager": "auto"})

    assert result["success"] is True
    assert result["manager"] == "npm"


def test_read_url_rejects_non_http_scheme(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path, register_builtin=False)

    with pytest.raises(ValueError, match="Only http/https URLs are supported"):
        manager._handle_read_url({"url": "file:///etc/passwd"})


def test_plugin_manager_detects_dependency_cycles(tmp_path) -> None:
    plugin_root = tmp_path / "plugins"
    plugin_root.mkdir()

    alpha = plugin_root / "alpha"
    alpha.mkdir()
    (alpha / "plugin.json").write_text(
        json.dumps(
            {
                "id": "alpha",
                "name": "Alpha",
                "version": "0.1.0",
                "description": "Alpha preset",
                "type": "preset",
                "requires": ["beta"],
            }
        ),
        encoding="utf-8",
    )

    beta = plugin_root / "beta"
    beta.mkdir()
    (beta / "plugin.json").write_text(
        json.dumps(
            {
                "id": "beta",
                "name": "Beta",
                "version": "0.1.0",
                "description": "Beta preset",
                "type": "preset",
                "requires": ["alpha"],
            }
        ),
        encoding="utf-8",
    )

    manager = PluginManager(plugin_root=plugin_root)
    manager.discover()

    assert manager.load("alpha") is False
    assert "Circular plugin dependency detected" in manager.last_errors.get("alpha", "")


def test_frontend_and_engine_images_run_as_unprivileged_users() -> None:
    frontend = (ROOT / "dev" / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    engine = (ROOT / "dev" / "engine" / "Dockerfile").read_text(encoding="utf-8")

    assert "USER julia" in frontend
    assert "USER julia" in engine
    assert "npm ci --omit=dev" in frontend
    assert "bun install --frozen-lockfile --production" in engine


def test_web_and_engine_compose_drop_extra_runtime_privileges() -> None:
    for path in ("docker-compose.yml", "docker-compose.prod.yml"):
        text = (ROOT / path).read_text(encoding="utf-8")
        assert "cap_drop:" in text
        assert "no-new-privileges:true" in text
        assert "read_only: true" in text
