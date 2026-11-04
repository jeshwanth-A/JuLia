"""Figma WebSocket bridge router for live browser canvas edits and annotations."""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import threading
import uuid
from typing import Any, Dict, Optional, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

router = APIRouter(
    prefix="/api/figma/bridge",
    tags=["figma"],
)


class FigmaBridgeManager:
    _instance: Optional["FigmaBridgeManager"] = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._active_connections: Set[WebSocket] = set()
        self._pending_requests: Dict[str, asyncio.Future[Dict[str, Any]]] = {}
        self._latest_selection: Dict[str, Any] = {}
        self._latest_file_key: str = ""
        self._latest_file_info: Dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self._send_lock = asyncio.Lock()
        # Event loop that owns the plugin WebSockets (FastAPI/uvicorn loop).
        # Tool handlers run in a thread pool and must hop back onto this loop.
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    @classmethod
    def get_instance(cls) -> "FigmaBridgeManager":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = FigmaBridgeManager()
            return cls._instance

    @property
    def is_connected(self) -> bool:
        return len(self._active_connections) > 0

    @property
    def latest_selection(self) -> Dict[str, Any]:
        return self._latest_selection

    @property
    def latest_file_key(self) -> str:
        return self._latest_file_key

    @property
    def latest_file_info(self) -> Dict[str, Any]:
        return self._latest_file_info

    def _ingest_file_info(self, data: Any) -> None:
        if not isinstance(data, dict):
            return
        raw = data.get("file_key") or data.get("fileKey") or ""
        key = str(raw).strip()
        if not key:
            return
        self._latest_file_key = key
        info = {
            "file_key": key,
            "file_name": str(data.get("file_name") or data.get("fileName") or "").strip(),
            "page_id": str(data.get("page_id") or data.get("pageId") or "").strip(),
            "page_name": str(data.get("page_name") or data.get("pageName") or "").strip(),
        }
        self._latest_file_info = {k: v for k, v in info.items() if v}

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._loop = asyncio.get_running_loop()
        async with self._lock:
            self._active_connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._active_connections.discard(websocket)
            empty = not self._active_connections
        if not empty:
            return
        self._loop = None
        # Cancel pending requests only when the last plugin socket is gone.
        for req_id, future in list(self._pending_requests.items()):
            if not future.done():
                future.cancel()
            self._pending_requests.pop(req_id, None)
        self._latest_selection = {}
        self._latest_file_key = ""
        self._latest_file_info = {}

    async def handle_message(self, data: str) -> None:
        if len(data.encode("utf-8")) > 1_000_000:
            return
        try:
            payload = json.loads(data)
        except Exception:
            return
        if not isinstance(payload, dict):
            return

        msg_type = payload.get("type")
        if msg_type == "hello":
            self._ingest_file_info(payload.get("data", {}))
        elif msg_type == "selection_update":
            data = payload.get("data", {})
            self._latest_selection = data if isinstance(data, dict) else {}
            self._ingest_file_info(self._latest_selection)
        elif msg_type == "response":
            result = payload.get("result", {})
            self._ingest_file_info(result)
            req_id = payload.get("id")
            if isinstance(req_id, str) and req_id:
                future = self._pending_requests.pop(req_id, None)
                if future is not None and not future.done():
                    if "error" in payload and payload["error"] is not None:
                        future.set_exception(RuntimeError(str(payload["error"])))
                    else:
                        future.set_result(result if isinstance(result, dict) else {})

    async def send_command(
        self,
        command: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 15.0,
    ) -> Dict[str, Any]:
        if not self._active_connections:
            raise RuntimeError(
                "Figma plugin is not connected. Please open your Figma file in the browser and start the 'Fora Bridge' plugin."
            )

        req_id = str(uuid.uuid4())
        payload = {
            "id": req_id,
            "command": command,
            "params": params or {},
        }

        loop = asyncio.get_running_loop()
        future: asyncio.Future[Dict[str, Any]] = loop.create_future()
        self._pending_requests[req_id] = future

        message_text = json.dumps(payload)
        # Send to all connected sockets (broadcast to active tab)
        async with self._lock:
            targets = list(self._active_connections)
        if not targets:
            self._pending_requests.pop(req_id, None)
            raise RuntimeError(
                "Figma plugin is not connected. Please open your Figma file in the browser and start the 'Fora Bridge' plugin."
            )
        async with self._send_lock:
            results = await asyncio.gather(
                *(asyncio.wait_for(ws.send_text(message_text), timeout=2.0) for ws in targets),
                return_exceptions=True,
            )
        failed = [
            ws
            for ws, result in zip(targets, results)
            if isinstance(result, BaseException)
        ]
        if failed:
            for ws in failed:
                await self.disconnect(ws)
        if len(failed) == len(targets):
            self._pending_requests.pop(req_id, None)
            raise RuntimeError("Figma plugin connection failed")

        try:
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending_requests.pop(req_id, None)
            raise TimeoutError(f"Figma plugin did not respond to '{command}' within {timeout}s.")
        except asyncio.CancelledError:
            self._pending_requests.pop(req_id, None)
            raise
        except Exception as exc:
            self._pending_requests.pop(req_id, None)
            raise exc

    def send_command_sync(
        self,
        command: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 15.0,
    ) -> Dict[str, Any]:
        """Synchronous wrapper for tool handlers running in a thread pool.

        Must schedule onto the loop that accepted the plugin WebSocket.
        A fresh ``asyncio.run()`` loop cannot send on that socket, and the
        plugin reply would never wake the waiter (15s timeout after a
        successful canvas draw).
        """
        loop = self._loop
        if loop is None or loop.is_closed():
            raise RuntimeError(
                "Figma plugin is not connected. Please open your Figma file in the browser and start the 'Fora Bridge' plugin."
            )
        future = asyncio.run_coroutine_threadsafe(
            self.send_command(command, params, timeout=timeout),
            loop,
        )
        try:
            return future.result(timeout=timeout + 2.0)
        except concurrent.futures.CancelledError as exc:
            raise RuntimeError("Figma plugin disconnected during request") from exc
        except concurrent.futures.TimeoutError as exc:
            future.cancel()
            raise TimeoutError(
                f"Figma plugin did not respond to '{command}' within {timeout}s."
            ) from exc


@router.websocket("/ws")
async def figma_bridge_ws(websocket: WebSocket) -> None:
    manager = FigmaBridgeManager.get_instance()
    await manager.connect(websocket)
    try:
        while True:
            text = await websocket.receive_text()
            await manager.handle_message(text)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        await manager.disconnect(websocket)


@router.get("/status")
def get_figma_bridge_status() -> Dict[str, Any]:
    manager = FigmaBridgeManager.get_instance()
    return {
        "connected": manager.is_connected,
        "connections_count": len(manager._active_connections),
        "latest_file_key": manager.latest_file_key,
        "latest_file_info": manager.latest_file_info,
        "latest_selection": manager.latest_selection,
    }
