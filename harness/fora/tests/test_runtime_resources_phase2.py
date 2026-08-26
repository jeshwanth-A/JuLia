from __future__ import annotations

import base64
import os
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from harness.fora.backend.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_client_cookies() -> None:
    client.cookies.clear()


def _auth_context(prefix: str) -> tuple[dict[str, str], str]:
    os.environ["JULIA_AUTH_MODE"] = "mock"
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123", "name": "Runtime Resource User"},
    )
    assert signup.status_code == 200
    payload = signup.json()
    token = str(payload.get("access_token", "")).strip()
    user_id = str((payload.get("user") or {}).get("id", "")).strip()
    assert token
    assert user_id
    return {"Authorization": f"Bearer {token}"}, user_id


def _create_project(headers: dict[str, str], name: str) -> str:
    response = client.post("/api/projects", headers=headers, json={"name": name})
    assert response.status_code == 200
    project_id = str((response.json().get("project") or {}).get("id", "")).strip()
    assert project_id
    return project_id


def _create_runtime_file(
    headers: dict[str, str],
    *,
    filename: str,
    project_id: str,
    content: str | None = None,
    content_base64: str | None = None,
    media_type: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "filename": filename,
        "project_id": project_id,
        "source": "runtime_resource_phase2_test",
    }
    if content is not None:
        payload["content"] = content
    if content_base64 is not None:
        payload["content_base64"] = content_base64
    if media_type is not None:
        payload["media_type"] = media_type
    response = client.post("/api/runtime/files", headers=headers, json=payload)
    assert response.status_code == 200, response.text
    return dict(response.json())


def test_file_content_preview_update_and_binary_edit_rejection() -> None:
    headers, _user_id = _auth_context("runtime-resource-content")
    alpha_project = _create_project(headers, "Runtime Resource Alpha")
    beta_project = _create_project(headers, "Runtime Resource Beta")
    text_file = _create_runtime_file(
        headers,
        filename="phase2-notes.py",
        content='print("old")\n',
        project_id=alpha_project,
    )

    content_response = client.get(
        f"/api/runtime/files/{text_file['file_id']}/content",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert content_response.status_code == 200
    content_payload = content_response.json()
    assert content_payload["schema"] == "runtime_file_content_v1"
    assert content_payload["content"].replace("\r\n", "\n") == 'print("old")\n'
    assert content_payload["encoding"] == "utf-8"
    assert content_payload["editable"] is True
    assert content_payload["file"]["project_id"] == alpha_project

    preview_response = client.get(
        f"/api/runtime/files/{text_file['file_id']}/preview",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert preview_response.status_code == 200
    preview_payload = preview_response.json()
    assert preview_payload["schema"] == "runtime_file_preview_v1"
    assert preview_payload["preview_kind"] == "code"
    assert preview_payload["editable"] is True
    assert 'print("old")' in preview_payload["text_excerpt"]

    update_response = client.put(
        f"/api/runtime/files/{text_file['file_id']}/content",
        headers=headers,
        json={"project_id": alpha_project, "content": 'print("new")\n'},
    )
    assert update_response.status_code == 200
    update_payload = update_response.json()
    assert update_payload["content"].replace("\r\n", "\n") == 'print("new")\n'
    assert update_payload["file"]["preview"] == 'print("new")'
    assert update_payload["file"]["size_bytes"] == len(update_payload["content"].encode("utf-8"))

    image_file = _create_runtime_file(
        headers,
        filename="phase2-image.png",
        content_base64=base64.b64encode(b"\x89PNG\r\n\x1a\n").decode("ascii"),
        project_id=alpha_project,
    )
    image_preview = client.get(
        f"/api/runtime/files/{image_file['file_id']}/preview",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert image_preview.status_code == 200
    assert image_preview.json()["preview_kind"] == "image"

    image_content = client.get(
        f"/api/runtime/files/{image_file['file_id']}/content",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert image_content.status_code == 200
    assert image_content.json()["content"] is None
    assert image_content.json()["error"]["code"] == "unsupported_media_type"

    rejected_edit = client.put(
        f"/api/runtime/files/{image_file['file_id']}/content",
        headers=headers,
        json={"project_id": alpha_project, "content": "not a png"},
    )
    assert rejected_edit.status_code == 415
    assert rejected_edit.json()["detail"]["code"] == "unsupported_media_type"

    wrong_project_delete = client.delete(
        f"/api/runtime/files/{text_file['file_id']}",
        headers=headers,
        params={"project_id": beta_project, "delete_file": "true"},
    )
    assert wrong_project_delete.status_code == 404


def test_file_download_returns_raw_bytes_for_text_and_binary() -> None:
    headers, _user_id = _auth_context("runtime-resource-download")
    alpha_project = _create_project(headers, "Runtime Download Alpha")
    beta_project = _create_project(headers, "Runtime Download Beta")
    png_bytes = b"\x89PNG\r\n\x1a\n"
    text_file = _create_runtime_file(
        headers,
        filename="notes.py",
        content='print("download")\n',
        project_id=alpha_project,
    )
    image_file = _create_runtime_file(
        headers,
        filename="icon.png",
        content_base64=base64.b64encode(png_bytes).decode("ascii"),
        project_id=alpha_project,
    )

    text_download = client.get(
        f"/api/runtime/files/{text_file['file_id']}/download",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert text_download.status_code == 200
    assert text_download.content.replace(b"\r\n", b"\n") == b'print("download")\n'
    assert "notes.py" in (text_download.headers.get("content-disposition") or "")

    image_download = client.get(
        f"/api/runtime/files/{image_file['file_id']}/download",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert image_download.status_code == 200
    assert image_download.content == png_bytes
    assert "icon.png" in (image_download.headers.get("content-disposition") or "")

    wrong_project = client.get(
        f"/api/runtime/files/{text_file['file_id']}/download",
        headers=headers,
        params={"project_id": beta_project},
    )
    assert wrong_project.status_code == 404

    missing = client.get(
        "/api/runtime/files/missing-file/download",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert missing.status_code == 404


def test_runnable_files_list_and_run_are_project_scoped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    headers, _user_id = _auth_context("runtime-runnable-files")
    alpha_project = _create_project(headers, "Runnable Alpha")
    beta_project = _create_project(headers, "Runnable Beta")
    alpha_file = _create_runtime_file(
        headers,
        filename="phase2-runner.py",
        content='print("phase2 runnable ok")\n',
        project_id=alpha_project,
    )
    html_file = _create_runtime_file(
        headers,
        filename="phase2-page.html",
        content="<h1>phase2 html ok</h1>\n",
        media_type="text/html",
        project_id=alpha_project,
    )
    beta_file = _create_runtime_file(
        headers,
        filename="phase2-runner-beta.py",
        content='print("wrong project")\n',
        project_id=beta_project,
    )

    list_response = client.get(
        "/api/runtime/runnable-files",
        headers=headers,
        params={"project_id": alpha_project},
    )
    assert list_response.status_code == 200
    payload = list_response.json()
    assert payload["schema"] == "runtime_runnable_files_v1"
    runnable_ids = {item["runnable_file_id"] for item in payload["runnable_files"]}
    assert alpha_file["file_id"] in runnable_ids
    assert html_file["file_id"] in runnable_ids
    assert beta_file["file_id"] not in runnable_ids
    alpha_record = next(
        item for item in payload["runnable_files"] if item["file_id"] == alpha_file["file_id"]
    )
    assert alpha_record["extension"] == ".py"
    assert alpha_record["runner"] == "python"
    assert alpha_record["source_editable"] is True
    html_record = next(
        item for item in payload["runnable_files"] if item["file_id"] == html_file["file_id"]
    )
    assert html_record["extension"] == ".html"
    assert html_record["runner"] == "html"
    assert html_record["run_requires_confirmation"] is False

    run_response = client.post(
        f"/api/runtime/runnable-files/{alpha_file['file_id']}/run",
        headers=headers,
        json={"project_id": alpha_project, "timeout_seconds": 30},
    )
    assert run_response.status_code == 200, run_response.text
    run_payload = run_response.json()
    assert run_payload["schema"] == "runtime_runnable_file_run_v1"
    assert run_payload["status"] == "completed"
    assert run_payload["exit_code"] == 0
    assert "phase2 runnable ok" in run_payload["stdout"]
    assert run_payload["action_log_id"]

    html_run_response = client.post(
        f"/api/runtime/runnable-files/{html_file['file_id']}/run",
        headers=headers,
        json={"project_id": alpha_project, "timeout_seconds": 30},
    )
    assert html_run_response.status_code == 200, html_run_response.text
    html_run_payload = html_run_response.json()
    assert html_run_payload["status"] == "completed"
    assert html_run_payload["exit_code"] == 0
    assert "HTML preview is ready" in html_run_payload["stdout"]
    assert html_run_payload["action_log_id"] is None

    wrong_project_run = client.post(
        f"/api/runtime/runnable-files/{alpha_file['file_id']}/run",
        headers=headers,
        json={"project_id": beta_project, "timeout_seconds": 30},
    )
    assert wrong_project_run.status_code == 404
