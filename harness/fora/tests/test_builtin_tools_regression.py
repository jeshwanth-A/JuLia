from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from system.storage.context_store import ContextStore
from system.store.store_client import InstallResult, StorePackage
from tools.runtime.tool_manager import ToolManager


LEGACY_TOOL_NAMES = [
    "read_file",
    "write_file",
    "run_script",
    "install_package",
    "web_search",
    "read_url",
    "memory_store",
    "format_adapter",
    "search_store",
    "install_store_package",
    "set_parameter",
    "get_model_info",
    "run_test",
    "run_custom_test",
    "search_tests",
    "generate_test_code",
    "fetch_reference",
    "generate_model",
    "generate_image",
    "export_model",
    "capture_viewport",
    "register_vision_tool",
    "suggest_parameter_fix",
    "suggest_param_fix",
]


class _HttpPayload:
    def __init__(self, body: str, content_type: str = "text/html"):
        self.body = body.encode("utf-8")
        self.headers = {"Content-Type": content_type}


class _Asset:
    def __init__(self, name: str):
        self.id = f"vision_{name}"
        self.title = name
        self.location = f"/tmp/{name}"
        self.preview = "preview"


class _Manifest:
    def __init__(self, test_id: str):
        self.id = test_id
        self.name = "Generated"

    def to_dict(self):
        return {"id": self.id, "name": self.name}


class _Package:
    def __init__(self, test_id: str):
        self.manifest = _Manifest(test_id)


def test_legacy_tools_have_output_schemas(tmp_path) -> None:
    manager = ToolManager(working_dir=tmp_path)
    for name in LEGACY_TOOL_NAMES:
        tool = manager.registry[name]
        assert tool.output_schema is not None
        schema = tool.output_schema.to_json_schema()
        assert isinstance(schema.get("type"), str)
        assert schema["type"]


def test_legacy_tools_execute_with_type_coercion_and_mocks(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = ToolManager(
        working_dir=tmp_path,
        context_store=ContextStore(root=tmp_path),
    )
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    # Filesystem
    input_file = tmp_path / "input.txt"
    input_file.write_text("hello", encoding="utf-8")

    # External process / network / adapters
    monkeypatch.setattr(
        "tools.runtime.tool_manager.subprocess.run",
        lambda command, **_kwargs: subprocess.CompletedProcess(
            args=command, returncode=0, stdout="ok", stderr=""
        ),
    )
    monkeypatch.setattr(
        manager.format_adapter,
        "adapt_file",
        lambda source, _fmt, target_path=None: target_path
        or (Path(source).with_suffix(".json")),
    )

    def _fetch_url(url: str, **_kwargs):
        if "duckduckgo.com" in url:
            return _HttpPayload(
                '<a class="result__a" href="https://example.com">Example</a>'
                '<div class="result__snippet">Snippet</div>'
            )
        return _HttpPayload("<html><body>Page content</body></html>")

    monkeypatch.setattr("tools.runtime.tool_manager.fetch_url_bytes", _fetch_url)
    monkeypatch.setattr(
        manager.store_client,
        "search",
        lambda query, category="all": [
            StorePackage(
                package_id="pkg",
                name="Pkg",
                version="1.0.0",
                category=category,
                package_type="tools",
                description=query,
                path=str(tmp_path),
            )
        ],
    )
    monkeypatch.setattr(
        manager.store_client,
        "install",
        lambda package_id: InstallResult(
            success=True,
            package_id=package_id,
            path=str(tmp_path / package_id),
            message="Installed",
            installed_new=True,
        ),
    )
    monkeypatch.setattr(
        manager.compute_bridge,
        "run_store_test",
        lambda **_kwargs: {"status": "passed", "metrics": {"score": 1.0}},
    )
    monkeypatch.setattr(
        manager.compute_bridge,
        "run_custom_test",
        lambda **_kwargs: {"status": "passed", "metrics": {"score": 1.0}},
    )
    monkeypatch.setattr(
        manager.test_store,
        "search",
        lambda _query: [],
    )
    monkeypatch.setattr(
        manager.test_store,
        "add_test",
        lambda manifest, code, overwrite=False: _Package(
            manifest.get("id", "generated")
        ),  # noqa: ARG001
    )
    monkeypatch.setattr(
        manager.vision_toolbox, "fetch_from_web", lambda _url: _Asset("ref")
    )
    monkeypatch.setattr(
        manager.vision_toolbox,
        "generate_model",
        lambda _p, title=None: _Asset(title or "model"),
    )
    monkeypatch.setattr(
        manager.vision_toolbox,
        "generate_image",
        lambda _p, title=None: _Asset(title or "image"),
    )
    manager.set_viewport_capturer(lambda: b"png-bytes")

    # Execute legacy tools
    manager.execute("read_file", {"path": str(input_file)})
    write_result = manager.execute(
        "write_file",
        {"path": str(tmp_path / "out.txt"), "content": "x"},
    )
    script_result = manager.execute(
        "run_script",
        {"code": "print('ok')", "language": "python"},
    )
    manager.execute("install_package", {"name": "example_pkg", "manager": "auto"})
    manager.execute("web_search", {"query": "example"})
    manager.execute("read_url", {"url": "https://example.com"})
    manager.execute("memory_store", {"text": "memo"})
    manager.execute(
        "format_adapter",
        {"source_path": str(input_file), "target_format": "json"},
    )
    manager.execute("search_store", {"query": "pkg", "category": "tools"})
    manager.execute("install_store_package", {"package_id": "pkg"})
    manager.execute("set_parameter", {"name": "seat_width", "value": "50"})
    manager.execute("get_model_info", {})
    manager.execute("run_test", {"test_id": "t1"})
    manager.execute(
        "run_custom_test", {"code": "def run_test(context):\n    return {'score': 1.0}"}
    )
    manager.execute("search_tests", {"query": "none"})
    manager.execute("generate_test_code", {"description": "generate a quick test"})
    fetch_result = manager.execute(
        "fetch_reference",
        {"url": "https://example.com/ref.png"},
    )
    manager.execute("generate_model", {"prompt": "chair"})
    image_result = manager.execute("generate_image", {"prompt": "chair"})
    export_result = manager.execute("export_model", {"format": "stl"})
    manager.execute("capture_viewport", {})
    manager.execute(
        "register_vision_tool",
        {
            "name": "legacy_dynamic",
            "description": "Legacy dynamic tool",
            "parameters": {"side": {"type": "string", "enum": ["left", "right"]}},
            "defaults": {"side": "left"},
            "interaction_type": "choose",
        },
    )
    manager.execute("suggest_parameter_fix", {"test_result": {"criteria_results": []}})
    manager.execute("suggest_param_fix", {"test_result": {"criteria_results": []}})

    result = manager.execute("legacy_dynamic", {"side": "right"})
    assert result["status"] == "ok"
    assert manager.registry["legacy_dynamic"].parameter_values["side"] == "left"
    assert write_result["file_id"]
    assert write_result["_truth"]["durable_write"] is True
    assert write_result["_truth"]["file_id"] == write_result["file_id"]
    assert write_result["_action_log"]["action_id"]
    assert script_result["_truth"]["output_type"] == "execution_result"
    assert fetch_result["_truth"]["action_log_id"]
    assert image_result["_truth"]["machine_recorded"] is True
    assert export_result["file_id"]
    assert export_result["_truth"]["durable_write"] is True
    logged_names = {
        row.tool_name for row in manager.context_store.list_action_logs(limit=50)
    }
    assert {
        "write_file",
        "run_script",
        "fetch_reference",
        "generate_image",
        "export_model",
    } <= logged_names


def test_install_store_package_registers_dynamic_capabilities(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("JULIA_ENABLE_UNSAFE_LOCAL_SANDBOX", "1")
    manager = ToolManager(
        working_dir=tmp_path,
        context_store=ContextStore(root=tmp_path),
    )
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    package_root = tmp_path / "store_pkg"
    package_root.mkdir(parents=True, exist_ok=True)
    (package_root / "handler.py").write_text(
        "def run(args):\n    return {'status': 'ok', 'echo': args.get('value')}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        manager.store_client,
        "install",
        lambda package_id: InstallResult(
            success=True,
            package_id=package_id,
            path=str(package_root),
            message="Installed",
            installed_new=True,
            capabilities=[
                {
                    "type": "tool",
                    "name": "store_echo",
                    "description": "Echo a value from the installed package.",
                    "entrypoint": "handler.py",
                    "handler": "run",
                    "schema": {
                        "type": "object",
                        "properties": {
                            "value": {"type": "string", "description": "Value to echo"}
                        },
                        "required": ["value"],
                    },
                }
            ],
        ),
    )

    result = manager.execute("install_store_package", {"package_id": "pkg-demo"})
    assert result["registered_tools"][0]["name"] == "store_echo"
    assert manager.registry["store_echo"].source == "store_package"

    tool_result = manager.execute("store_echo", {"value": "hello"})
    assert tool_result["echo"] == "hello"


def test_web_search_accepts_provider_style_search_action(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    def _fetch_url(url: str, **_kwargs):
        assert "duckduckgo.com" in url
        assert "example+query" in url
        return _HttpPayload(
            '<a class="result__a" href="https://example.com">Example</a>'
            '<div class="result__snippet">Snippet</div>'
        )

    monkeypatch.setattr("tools.runtime.tool_manager.fetch_url_bytes", _fetch_url)

    result = manager.execute(
        "web_search",
        {
            "action": {
                "type": "search",
                "query": "example query",
                "numResults": 3,
            }
        },
    )

    assert result["query"] == "example query"
    assert len(result["results"]) == 1
    assert result["results"][0]["url"] == "https://example.com"
    assert result["source"] == "duckduckgo_html"


def test_web_search_prefers_html_endpoint_and_decodes_uddg(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    seen: list[str] = []

    def _fetch_url(url: str, **kwargs):
        seen.append(url)
        headers = kwargs.get("headers") or {}
        assert "Mozilla" in str(headers.get("User-Agent", ""))
        assert url.startswith("https://html.duckduckgo.com/html/")
        return _HttpPayload(
            '<a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage">'
            "Example Title</a>"
            '<div class="result__snippet">Example snippet</div>'
        )

    monkeypatch.setattr("tools.runtime.tool_manager.fetch_url_bytes", _fetch_url)

    result = manager.execute(
        "web_search",
        {"query": "decode me", "max_results": 3},
    )

    assert seen and "html.duckduckgo.com" in seen[0]
    assert result["count"] == 1
    assert result["results"][0]["url"] == "https://example.com/page"
    assert result["results"][0]["title"] == "Example Title"
    assert "Example snippet" in result["results"][0]["snippet"]


def test_web_search_falls_back_to_lite_when_html_blocked(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    def _fetch_url(url: str, **_kwargs):
        if "html.duckduckgo.com" in url:
            return _HttpPayload(
                "<html><body>Please complete the following challenge</body></html>"
            )
        if "lite.duckduckgo.com" in url:
            return _HttpPayload(
                '<a class="result-link" href="https://example.org/lite">Lite Hit</a>'
                '<td class="result-snippet">From lite</td>'
            )
        return _HttpPayload("<html><body>empty</body></html>")

    monkeypatch.setattr("tools.runtime.tool_manager.fetch_url_bytes", _fetch_url)

    result = manager.execute("web_search", {"query": "fallback path"})
    assert result["source"] == "duckduckgo_lite"
    assert result["results"][0]["url"] == "https://example.org/lite"
    assert result["results"][0]["title"] == "Lite Hit"


def test_web_search_raises_when_all_providers_blocked(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})

    def _fetch_url(url: str, **_kwargs):
        return _HttpPayload(
            "<html><body class='anomaly-modal'>unusual traffic captcha</body></html>"
        )

    monkeypatch.setattr("tools.runtime.tool_manager.fetch_url_bytes", _fetch_url)

    with pytest.raises(RuntimeError, match="web_search returned no results"):
        manager.execute("web_search", {"query": "blocked everywhere"})


def test_update_focus_instructions_carries_goals_and_work_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    captured = {}

    class _StubFocusService:
        def maybe_update_instructions(
            self, user_id, project_id, *, session_id=None, **kwargs
        ):
            captured["user_id"] = user_id
            captured["project_id"] = project_id
            captured["session_id"] = session_id
            captured.update(kwargs)
            return {"updated": ["project_goals", "work_state"]}

    from harness.fora.backend.services import focus_service as focus_service_module

    monkeypatch.setattr(focus_service_module, "FocusService", _StubFocusService)

    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    result = manager.execute(
        "update_focus_instructions",
        {
            "_focus_user_id": "user-1",
            "_focus_project_id": "proj-1",
            "_focus_session_id": "sess-1",
            "project_goals": "Ship the goals pipe end to end.",
            "work_state": "Left off at the tool layer.",
        },
    )

    assert captured == {
        "user_id": "user-1",
        "project_id": "proj-1",
        "session_id": "sess-1",
        "focus_instructions": None,
        "project_instructions": None,
        "project_goals": "Ship the goals pipe end to end.",
        "work_state": "Left off at the tool layer.",
    }
    assert result["updated"] == ["project_goals", "work_state"]


def test_update_focus_instructions_message_reports_goals_only_update(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    class _StubFocusService:
        def maybe_update_instructions(
            self, user_id, project_id, *, session_id=None, **kwargs
        ):
            return {"updated": ["project_goals"]}

    from harness.fora.backend.services import focus_service as focus_service_module

    monkeypatch.setattr(focus_service_module, "FocusService", _StubFocusService)

    manager = ToolManager(working_dir=tmp_path)
    manager.settings_registry.set("plugin.tools.permissions", {"*": "allow"})
    result = manager.execute(
        "update_focus_instructions",
        {
            "_focus_user_id": "user-1",
            "_focus_project_id": "proj-1",
            "project_goals": "Narrowed to one tractable slice.",
        },
    )

    assert result["message"] == "Project goals updated."
