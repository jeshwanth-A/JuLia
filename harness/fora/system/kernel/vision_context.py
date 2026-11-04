"""Utilities for building multimodal agent context."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


def _sniff_media_type(image_bytes: bytes) -> str:
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


class VisionContext:
    """Manages viewport capture and image payload construction."""

    def capture_viewport(self, widget: Any) -> bytes:
        """Capture a QWidget-like viewport into PNG bytes."""
        if widget is None:
            return b""

        try:
            from PySide6.QtCore import QBuffer, QIODevice
        except Exception:
            return b""

        try:
            pixmap = widget.grab()
            if pixmap.isNull():
                return b""
            image = pixmap.toImage()
            buffer = QBuffer()
            if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
                return b""
            image.save(buffer, "PNG")
            payload = bytes(buffer.data())
            buffer.close()
            return payload
        except Exception:
            return b""

    def load_image_bytes(self, paths: Iterable[Path]) -> List[bytes]:
        """Read local images and return bytes for prompt construction."""
        images: List[bytes] = []
        for path in paths:
            try:
                data = Path(path).read_bytes()
            except Exception:
                continue
            if data:
                images.append(data)
        return images

    def encode_image_for_llm(self, image_bytes: bytes) -> Dict[str, Any]:
        """Encode image bytes into an Anthropic-compatible content block."""
        encoded = base64.b64encode(image_bytes).decode("ascii")
        return {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": _sniff_media_type(image_bytes),
                "data": encoded,
            },
        }

    def build_multimodal_messages(
        self,
        text: str,
        images: List[bytes],
        viewport: Optional[bytes],
    ) -> List[Dict[str, Any]]:
        """Build user content blocks with text and image attachments."""
        blocks: List[Dict[str, Any]] = [{"type": "text", "text": text}]

        for image_bytes in images:
            if image_bytes:
                blocks.append(self.encode_image_for_llm(image_bytes))

        if viewport:
            blocks.append(self.encode_image_for_llm(viewport))

        return [{"role": "user", "content": blocks}]

    def describe_images_for_text_only(
        self,
        images: List[bytes],
        viewport: Optional[bytes],
    ) -> str:
        """Return compact textual fallback when active model cannot accept images."""
        image_count = len([blob for blob in images if blob])
        viewport_count = 1 if viewport else 0
        if image_count == 0 and viewport_count == 0:
            return ""
        return (
            f"[Multimodal context unavailable for this model: {image_count} attached "
            f"image(s), {viewport_count} viewport capture(s)]"
        )
