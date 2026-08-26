"""
Media tool layer for vision assets.

Supports two current tool types:
- fetch: pull media from web URL
- generate: produce image cards and 3D template exports
"""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Optional
import uuid
from urllib import parse

from system.kernel.http_client import fetch_url_bytes, validate_http_url
from system.storage.context_store import ContextStore, VisionAsset


class VisionToolbox:
    """Fetch and generate media for the Visions section."""

    def __init__(self, store: ContextStore):
        self.store = store

    def fetch_from_web(self, url: str, title: Optional[str] = None) -> VisionAsset:
        """Download a remote media URL into local vision storage."""
        parsed = validate_http_url(url)
        response = fetch_url_bytes(
            parsed.geturl(),
            headers={"User-Agent": "JuLia-Vision-Toolbox/0.1"},
            timeout=20,
        )
        data = response.body
        content_type = (
            response.headers.get("Content-Type", "application/octet-stream")
            .split(";")[0]
            .strip()
        )

        suffix = Path(parsed.path).suffix.lower()
        if not suffix:
            guessed = mimetypes.guess_extension(content_type) or ""
            suffix = guessed.lower()

        if not suffix:
            suffix = ".bin"

        dest = (
            self.store.media_dir
            / f"fetched_{parse.quote_plus(parsed.netloc)}_{self._compact_id()}{suffix}"
        )
        dest.write_bytes(data)

        if not title:
            title = f"Fetched: {parsed.netloc}{parsed.path[:40]}"

        kind = "image" if content_type.startswith("image/") else "media"

        return self.store.register_existing_file(
            dest,
            kind=kind,
            source="fetch",
            title=title,
            tags=["fetch", content_type],
            role="reference",
            source_tool_name="fetch_reference",
        )

    def generate_image(self, prompt: str, title: Optional[str] = None) -> VisionAsset:
        """Generate a local concept image card from a text prompt."""
        prompt = prompt.strip() or "Untitled concept"
        if title is None:
            title = "Generated Concept Image"

        dest = self.store.media_dir / f"generated_image_{self._compact_id()}.ppm"
        self._render_prompt_card(dest, prompt)
        return self.store.register_existing_file(
            dest,
            kind="image",
            source="generate",
            title=title,
            tags=["generate", "image"],
            role="generated",
            source_tool_name="generate_image",
        )

    def generate_model(self, prompt: str, title: Optional[str] = None) -> VisionAsset:
        """Generate a 3D template export (STL + STEP + metadata)."""
        prompt = prompt.strip() or "Generic 3D concept"
        template = self._pick_template(prompt)
        if title is None:
            title = f"Generated 3D Concept ({template})"

        base_name = f"generated_model_{template.lower()}_{self._compact_id()}"
        stl_path = self.store.media_dir / f"{base_name}.stl"
        step_path = self.store.media_dir / f"{base_name}.step"
        meta_path = self.store.media_dir / f"{base_name}.json"

        try:
            from system.kernel.builder import UniversalCodeBuilder
            from models import Chair, Shelf, Table

            if template == "Table":
                model = Table()
            elif template == "Shelf":
                model = Shelf()
            else:
                model = Chair()

            builder = UniversalCodeBuilder(model)
            builder.export_stl(str(stl_path))
            builder.export_step(str(step_path))

            metadata = {
                "prompt": prompt,
                "template": template,
                "stl": stl_path.name,
                "step": step_path.name,
                "note": "Template-generated geometry. Adjust parameters in-app for refinement.",
            }
            meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

            preview = (
                f"Template: {template}\n"
                f"Prompt: {prompt}\n"
                f"Files: {stl_path.name}, {step_path.name}, {meta_path.name}"
            )
            backing_file = self.store.register_file(
                stl_path,
                title=title,
                source="generate",
                description=f"Template-generated 3D concept from prompt: {prompt}",
                notes=f"Template: {template}; companion files: {step_path.name}, {meta_path.name}",
                tags=["generate", "3d", template.lower()],
                role="export",
                source_tool_name="generate_model",
            )
            return self.store.create_vision(
                kind="model",
                title=title,
                source="generate",
                location=backing_file.location,
                preview=preview,
                tags=["generate", "3d", template.lower()],
                description=f"Template-generated 3D concept from prompt: {prompt}",
                notes=f"Companion files: {step_path.name}, {meta_path.name}",
                role="generated",
                source_file_id=backing_file.file_id,
                source_tool_name="generate_model",
            )

        except Exception as exc:
            fallback = self.store.media_dir / f"{base_name}_placeholder.txt"
            fallback.write_text(
                "3D Generation Placeholder\n\n"
                f"Prompt: {prompt}\n"
                f"Template: {template}\n"
                f"Generation error: {exc}",
                encoding="utf-8",
            )
            return self.store.register_existing_file(
                fallback,
                kind="text",
                source="generate",
                title=f"{title} (placeholder)",
                tags=["generate", "3d", "placeholder"],
                role="generated",
                source_tool_name="generate_model",
            )

    def _pick_template(self, prompt: str) -> str:
        lower = prompt.lower()
        if any(word in lower for word in ("shelf", "bookshelf", "rack")):
            return "Shelf"
        if any(word in lower for word in ("table", "desk", "workbench")):
            return "Table"
        return "Chair"

    def _render_prompt_card(self, output_path: Path, prompt: str):
        width, height = 960, 540
        prompt_hash = sum(ord(ch) for ch in prompt) % 255

        pixel_data = bytearray()
        for y in range(height):
            y_ratio = y / max(1, height - 1)
            for x in range(width):
                x_ratio = x / max(1, width - 1)
                red = int(20 + 60 * x_ratio + (prompt_hash % 30))
                green = int(40 + 90 * y_ratio + (prompt_hash % 40))
                blue = int(70 + 70 * (1.0 - x_ratio) + (prompt_hash % 20))
                pixel_data.extend((min(red, 255), min(green, 255), min(blue, 255)))

        header = f"P6\n{width} {height}\n255\n".encode("ascii")
        output_path.write_bytes(header + pixel_data)

    def _compact_id(self) -> str:
        return uuid.uuid4().hex[:10]
