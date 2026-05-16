from __future__ import annotations

import os
import uuid

from fastapi.testclient import TestClient

from dev.backend.main import app
import dev.backend.routers.opencode_runtime as opencode_runtime_router
from tools.runtime.tool_authority import (
    KERNEL_BOUNDARY_DECISIONS,
    KERNEL_PRIMITIVE_FORGE_OWNER_BY_ID,
    OPENCODE_KERNEL_BOUNDARY_BY_ID,
    OPENCODE_KERNEL_PRIMITIVES,
    kernel_primitive_boundaries,
    kernel_primitive_boundary,
    resolve_tool_authority_metadata,
)


client = TestClient(app)


def _auth_headers(prefix: str = "tool-authority-phase4") -> dict[str, str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "password123",
            "name": "Tool Authority Phase 4",
        },
    )
    assert signup.status_code == 200, signup.text
    token = str(signup.json().get("access_token", "")).strip()
    assert token
    return {"Authorization": f"Bearer {token}"}


class _Tool:
    source = "opencode"
    is_dynamic = False

    def __init__(self, name: str) -> None:
        self.name = name


def test_phase4_kernel_boundary_covers_every_local_opencode_primitive() -> None:
    assert set(OPENCODE_KERNEL_BOUNDARY_BY_ID) == set(OPENCODE_KERNEL_PRIMITIVES)
    assert len(kernel_primitive_boundaries()) == len(OPENCODE_KERNEL_PRIMITIVES)

    for primitive_id, boundary in OPENCODE_KERNEL_BOUNDARY_BY_ID.items():
        assert boundary.primitive_id == primitive_id
        assert boundary.decision in KERNEL_BOUNDARY_DECISIONS
        assert boundary.product_path
        assert boundary.bridge_status
        assert kernel_primitive_boundary(primitive_id) == boundary


def test_phase4_file_shell_patch_and_web_ownership_is_explicit() -> None:
    expected_owners = {
        "read": ("file_read", "read_file"),
        "write": ("file_write", "write_file"),
        "edit": ("file_edit", "/api/runtime/files/{file_id}/content"),
        "grep": ("file_search", "list_files_v2"),
        "glob": ("file_search", "list_files_v2"),
        "bash": ("shell", "run_script"),
        "apply_patch": ("file_patch", "/api/runtime/files/{file_id}/content"),
        "webfetch": ("web_fetch", "read_url"),
        "websearch": ("web_search", "web_search"),
        "codesearch": ("code_search", "list_files_v2"),
    }

    for primitive_id, (behavior_area, forge_owner) in expected_owners.items():
        boundary = OPENCODE_KERNEL_BOUNDARY_BY_ID[primitive_id]
        assert boundary.behavior_area == behavior_area
        assert boundary.forge_owner == forge_owner
        assert boundary.decision == "defer"


def test_phase4_kernel_primitives_resolve_as_hidden_internal_metadata() -> None:
    for primitive_id in sorted(OPENCODE_KERNEL_PRIMITIVES):
        metadata = resolve_tool_authority_metadata(_Tool(primitive_id))

        assert metadata.authority_class == "kernel_primitive"
        assert metadata.ui_visibility == "hidden"
        assert metadata.prompt_visibility == "hidden"
        assert metadata.risk_level == "internal"
        assert metadata.source_owner == "opencode_kernel"
        assert metadata.replacement_target == KERNEL_PRIMITIVE_FORGE_OWNER_BY_ID.get(
            primitive_id
        )


def test_phase4_backend_proxy_hides_kernel_primitive_tool_ids(monkeypatch) -> None:
    headers = _auth_headers("tool-authority-phase4-ids")
    scope_response = client.get("/api/runtime/opencode/scope", headers=headers)
    assert scope_response.status_code == 200, scope_response.text
    directory = str(scope_response.json().get("directory", "")).strip()
    assert directory

    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        text = '["read","custom_project_macro","Apply_Patch","websearch"]'
        content = text.encode("utf-8")
        headers = {"content-type": "application/json"}

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["params"] = list(kwargs.get("params") or [])
        return _Response()

    monkeypatch.setattr(opencode_runtime_router, "_ensure_engine", lambda: None)
    monkeypatch.setattr(opencode_runtime_router.requests, "request", fake_request)

    response = client.get(
        "/api/runtime/opencode/experimental/tool/ids?directory=C:/attacker",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json() == ["custom_project_macro"]
    assert captured["method"] == "GET"
    assert str(captured["url"]).endswith("/experimental/tool/ids")
    assert captured["params"] == [("directory", directory)]


def test_phase4_backend_proxy_hides_kernel_primitive_tool_schemas(monkeypatch) -> None:
    headers = _auth_headers("tool-authority-phase4-schemas")
    scope_response = client.get("/api/runtime/opencode/scope", headers=headers)
    assert scope_response.status_code == 200, scope_response.text
    directory = str(scope_response.json().get("directory", "")).strip()
    assert directory

    captured: dict[str, object] = {}

    class _Response:
        status_code = 200
        text = (
            '[{"id":"read","description":"Raw read"},'
            '{"id":"project_macro","description":"Scoped macro"},'
            '{"id":"bash","description":"Raw shell"}]'
        )
        content = text.encode("utf-8")
        headers = {"content-type": "application/json"}

    def fake_request(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["params"] = list(kwargs.get("params") or [])
        return _Response()

    monkeypatch.setattr(opencode_runtime_router, "_ensure_engine", lambda: None)
    monkeypatch.setattr(opencode_runtime_router.requests, "request", fake_request)

    response = client.get(
        "/api/runtime/opencode/experimental/tool?provider=openai&model=gpt-5",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json() == [
        {"id": "project_macro", "description": "Scoped macro"}
    ]
    assert captured["method"] == "GET"
    assert str(captured["url"]).endswith("/experimental/tool")
    assert captured["params"] == [
        ("provider", "openai"),
        ("model", "gpt-5"),
        ("directory", directory),
    ]
