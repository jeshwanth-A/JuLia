from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
import asyncio
import json
import threading
from pathlib import Path
from typing import Any, Dict, List

from harness.fora.tools.runtime.tool_manager import ToolManager
from harness.fora.backend.routers.figma_bridge import FigmaBridgeManager


def _load_figma_seed_module():
    main_path = Path(__file__).resolve().parents[1] / "system" / "packages" / "seed" / "figma" / "main.py"
    assert main_path.exists()
    spec = spec_from_file_location("figma_seed_main", main_path)
    assert spec is not None and spec.loader is not None
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_figma_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "system" / "packages" / "seed" / "figma" / "plugin.json"
    assert manifest_path.exists()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["id"] == "figma"
    assert data["name"] == "Figma"
    assert data["type"] == "tool"
    assert "token" in [f["key"] for f in data["settings"]["schema"]]


def test_figma_url_and_node_parsing() -> None:
    figma_module = _load_figma_seed_module()
    assert figma_module._extract_file_key("https://www.figma.com/design/AbCdEf12345/My-Design-File?node-id=1-2") == "AbCdEf12345"
    assert figma_module._extract_file_key("https://www.figma.com/file/XyZ987/Legacy-Link") == "XyZ987"
    assert figma_module._extract_file_key("direct_key_123") == "direct_key_123"

    assert figma_module._extract_node_ids("1-2") == "1:2"
    assert figma_module._extract_node_ids("https://figma.com/design/abc/test?node-id=10-20&t=xyz") == "10:20"
    assert figma_module._extract_node_ids("10:20,30:40") == "10:20,30:40"


class _EmptySettings:
    settings_registry = None
    plugin_manager = None


def test_bridge_hello_and_selection_store_file_key() -> None:
    FigmaBridgeManager._instance = None
    manager = FigmaBridgeManager.get_instance()
    asyncio.run(
        manager.handle_message(
            json.dumps(
                {
                    "type": "hello",
                    "data": {"file_key": "LiveFileKey99", "file_name": "Cute House"},
                }
            )
        )
    )
    assert manager.latest_file_key == "LiveFileKey99"
    assert manager.latest_file_info.get("file_name") == "Cute House"

    asyncio.run(
        manager.handle_message(
            json.dumps(
                {
                    "type": "selection_update",
                    "data": {"file_key": "OtherKey", "count": 0, "items": []},
                }
            )
        )
    )
    assert manager.latest_file_key == "OtherKey"
    FigmaBridgeManager._instance = None


def test_resolve_file_key_prefers_args_then_live_then_default() -> None:
    figma_module = _load_figma_seed_module()
    FigmaBridgeManager._instance = None
    manager = FigmaBridgeManager.get_instance()
    manager._latest_file_key = "LiveAbc"

    assert figma_module._resolve_file_key(
        {"file_key": "https://www.figma.com/design/ExplicitKey/X"},
        _EmptySettings(),
    ) == "ExplicitKey"
    assert figma_module._resolve_file_key({}, _EmptySettings()) == "LiveAbc"

    manager._latest_file_key = ""
    manager._latest_selection = {}

    class _DefaultSettings:
        class settings_registry:
            @staticmethod
            def get(key: str, default: Any = "") -> Any:
                if key.endswith("default_file_key"):
                    return "https://www.figma.com/design/DefaultKey/House"
                return default

        plugin_manager = None

    assert figma_module._resolve_file_key({}, _DefaultSettings()) == "DefaultKey"
    FigmaBridgeManager._instance = None


def test_comment_tools_describe_rest_not_canvas() -> None:
    figma_module = _load_figma_seed_module()
    tool_mgr = ToolManager(register_builtin=False)
    figma_module.register(tool_mgr)
    comments = tool_mgr.get_tool_definition("figma_get_comments")
    assert comments is not None
    desc = comments.description
    assert "Comment Tool" in desc
    assert "not canvas layers" in desc.lower() or "not canvas" in desc.lower()
    assert "NEVER ask" in desc
    status = tool_mgr.get_tool_definition("figma_status")
    assert status is not None
    figma_module.unregister(tool_mgr)


def test_figma_plugin_tool_registration() -> None:
    figma_module = _load_figma_seed_module()
    tool_mgr = ToolManager(register_builtin=False)
    figma_module.register(tool_mgr)

    expected_tools = [
        "figma_status",
        # Live canvas edit & inspection tools
        "figma_get_selection",
        "figma_edit_node",
        "figma_create_frame",
        "figma_create_text",
        "figma_create_shape",
        "figma_delete_node",
        "figma_execute_code",
        # Cloud REST tools
        "figma_get_me",
        "figma_get_file",
        "figma_get_file_nodes",
        "figma_get_images",
        "figma_get_image_fills",
        "figma_get_comments",
        "figma_post_comment",
        "figma_get_components",
        "figma_get_styles",
    ]

    registered = tool_mgr.list_tools()
    registered_names = [t["name"] if isinstance(t, dict) else t.name for t in registered]

    for tool_name in expected_tools:
        assert tool_name in registered_names

    # Test clean unregistration
    figma_module.unregister(tool_mgr)
    remaining_names = [t["name"] if isinstance(t, dict) else t.name for t in tool_mgr.list_tools()]
    for tool_name in expected_tools:
        assert tool_name not in remaining_names


class _FakeWs:
    def __init__(self) -> None:
        self.sent: List[str] = []

    async def send_text(self, text: str) -> None:
        self.sent.append(text)


def test_send_command_sync_uses_websocket_loop_not_asyncio_run() -> None:
    """Tool threads must hop to the FastAPI loop or the plugin reply is dropped."""
    FigmaBridgeManager._instance = None
    manager = FigmaBridgeManager.get_instance()
    fake = _FakeWs()
    ready = threading.Event()
    stop: Dict[str, Any] = {"loop": None}

    async def _owner() -> None:
        manager._loop = asyncio.get_running_loop()
        manager._active_connections.add(fake)  # type: ignore[arg-type]
        ready.set()
        while stop.get("keep", True):
            await asyncio.sleep(0.01)

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        stop["loop"] = loop
        asyncio.set_event_loop(loop)
        loop.run_until_complete(_owner())

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(2.0)

    def _reply() -> None:
        for _ in range(200):
            if fake.sent:
                payload = json.loads(fake.sent[-1])
                asyncio.run_coroutine_threadsafe(
                    manager.handle_message(
                        json.dumps(
                            {
                                "type": "response",
                                "id": payload["id"],
                                "result": {"success": True, "node": {"name": "House"}},
                            }
                        )
                    ),
                    stop["loop"],
                )
                return
            threading.Event().wait(0.01)

    replier = threading.Thread(target=_reply, daemon=True)
    replier.start()
    result = manager.send_command_sync("create_frame", {"name": "Cute House"}, timeout=3.0)
    assert result.get("success") is True
    assert result.get("node", {}).get("name") == "House"
    stop["keep"] = False
    owner_loop = stop.get("loop")
    if owner_loop is not None:
        owner_loop.call_soon_threadsafe(owner_loop.stop)
    thread.join(timeout=2.0)
    FigmaBridgeManager._instance = None
