"""Format conversion graph used for test and tool compatibility."""

from __future__ import annotations

import base64
import csv
from collections import deque
import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from system.kernel.sandbox import SandboxManager
from .script_forge import ScriptForge


AdapterHandler = Callable[[Any], Any]


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


class FormatAdapter:
    """Converts between data formats and forges fallback adapters when needed."""

    ADAPTERS = {
        ("step", "mesh"): "_step_to_mesh",
        ("stp", "mesh"): "_step_to_mesh",
        ("mesh", "bbox"): "_mesh_to_bbox",
        ("mesh", "json"): "_mesh_to_json",
        ("json", "mesh"): "_json_to_mesh",
        ("csv", "json"): "_csv_to_json",
        ("json", "csv"): "_json_to_csv",
        ("image", "base64"): "_image_to_base64",
    }

    def __init__(
        self,
        script_forge: Optional[ScriptForge] = None,
        sandbox: Optional[SandboxManager] = None,
    ):
        self.sandbox = sandbox or SandboxManager()
        self.script_forge = script_forge or ScriptForge(self.sandbox)
        self._custom_adapters: Dict[Tuple[str, str], AdapterHandler] = {}

    def register_adapter(
        self, source_format: str, target_format: str, handler: AdapterHandler
    ) -> None:
        source = self._normalize_format(source_format)
        target = self._normalize_format(target_format)
        self._custom_adapters[(source, target)] = handler

    def adapt(self, data: Any, source_format: str, target_format: str) -> Any:
        """Adapt data between formats using built-ins or generated fallback scripts."""
        source = self._normalize_format(source_format)
        target = self._normalize_format(target_format)
        if source == target:
            return data

        chain = self._find_chain(source, target)
        if chain:
            return self._run_chain(data, chain)
        return self._forge_adapter(data, source, target)

    def adapt_file(
        self,
        source_path: Path,
        target_format: str,
        *,
        target_path: Optional[Path] = None,
    ) -> Path:
        """Adapt one file and write the converted result to disk."""
        src = Path(source_path).expanduser().resolve()
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Source file does not exist: {src}")

        source_format = self._normalize_format(src.suffix.lstrip("."))
        target = self._normalize_format(target_format)
        converted = self.adapt(src, source_format, target)

        if target_path is None:
            extension = "txt" if target == "base64" else target
            target_path = src.with_suffix(f".{extension}")

        destination = Path(target_path).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)

        if isinstance(converted, Path):
            if converted != destination:
                shutil.copyfile(converted, destination)
            return destination

        if isinstance(converted, bytes):
            destination.write_bytes(converted)
            return destination

        if target == "csv":
            if isinstance(converted, str):
                destination.write_text(converted, encoding="utf-8")
                return destination
            if isinstance(converted, list):
                self._write_csv_rows(destination, converted)
                return destination

        if target in {"json", "mesh", "bbox"}:
            destination.write_text(json.dumps(converted, indent=2), encoding="utf-8")
            return destination

        destination.write_text(str(converted), encoding="utf-8")
        return destination

    def _find_chain(self, source: str, target: str) -> List[Tuple[str, str]]:
        """BFS through adapter graph to find a conversion path."""
        if source == target:
            return []

        edges = set(self.ADAPTERS.keys()) | set(self._custom_adapters.keys())
        graph: Dict[str, List[str]] = {}
        for left, right in edges:
            graph.setdefault(left, []).append(right)

        queue = deque([source])
        parents: Dict[str, Optional[str]] = {source: None}
        while queue:
            current = queue.popleft()
            for nxt in graph.get(current, []):
                if nxt in parents:
                    continue
                parents[nxt] = current
                if nxt == target:
                    queue.clear()
                    break
                queue.append(nxt)

        if target not in parents:
            return []

        nodes = [target]
        while nodes[-1] != source:
            parent = parents.get(nodes[-1])
            if parent is None:
                return []
            nodes.append(parent)
        nodes.reverse()

        return [(nodes[i], nodes[i + 1]) for i in range(len(nodes) - 1)]

    def _run_chain(self, data: Any, chain: List[Tuple[str, str]]) -> Any:
        current = data
        for source, target in chain:
            handler = self._resolve_handler(source, target)
            if handler is None:
                raise RuntimeError(f"Missing adapter handler: {source} -> {target}")
            current = handler(current)
        return current

    def _resolve_handler(self, source: str, target: str) -> Optional[AdapterHandler]:
        custom = self._custom_adapters.get((source, target))
        if custom is not None:
            return custom

        method_name = self.ADAPTERS.get((source, target))
        if not method_name:
            return None
        handler = getattr(self, method_name, None)
        if callable(handler):
            return handler
        return None

    def _forge_adapter(self, data: Any, source: str, target: str) -> Any:
        """Use ScriptForge to generate a one-time conversion script."""
        goal = f"Convert {source} data to {target} format and emit JSON result"
        context: Dict[str, Any] = {"source_format": source, "target_format": target}
        allowed_paths: List[Path] = [Path.cwd()]
        if isinstance(data, Path):
            context["source_path"] = str(data)
            allowed_paths.append(data.parent)
        elif isinstance(data, (str, int, float, bool)):
            context["input_value"] = data
        else:
            try:
                context["input_json"] = json.loads(json.dumps(data))
            except Exception:
                context["input_repr"] = str(data)

        result = self.script_forge.forge_and_run(
            goal=goal,
            context=context,
            language="python",
            timeout_seconds=30,
            max_memory_mb=256,
            allowed_paths=allowed_paths,
            network_enabled=False,
        )
        if result.success and result.result is not None:
            return result.result
        raise RuntimeError(
            "Could not adapt format and dynamic fallback failed: "
            + (result.stderr.strip() or "unknown error")
        )

    def _csv_to_json(self, data: Any) -> Any:
        if isinstance(data, Path):
            rows = self._read_csv_rows(data)
            return rows
        if isinstance(data, str):
            as_path = Path(data)
            if as_path.exists() and as_path.is_file():
                rows = self._read_csv_rows(as_path)
                return rows
            lines = [line for line in data.splitlines() if line.strip()]
            reader = csv.DictReader(lines)
            return [dict(row) for row in reader]
        raise ValueError("csv -> json requires a Path or CSV text")

    def _json_to_csv(self, data: Any) -> str:
        rows = self._coerce_json_rows(data)
        if not rows:
            return ""
        fieldnames: List[str] = []
        for row in rows:
            for key in row.keys():
                token = str(key)
                if token not in fieldnames:
                    fieldnames.append(token)

        output_lines: List[str] = []
        output_lines.append(
            ",".join(self._escape_csv_value(field) for field in fieldnames)
        )
        for row in rows:
            output_lines.append(
                ",".join(
                    self._escape_csv_value(row.get(field, "")) for field in fieldnames
                )
            )
        return "\n".join(output_lines) + "\n"

    def _image_to_base64(self, data: Any) -> str:
        if isinstance(data, Path):
            payload = data.read_bytes()
            return base64.b64encode(payload).decode("ascii")
        if isinstance(data, bytes):
            return base64.b64encode(data).decode("ascii")
        if isinstance(data, str):
            maybe_path = Path(data)
            if maybe_path.exists() and maybe_path.is_file():
                payload = maybe_path.read_bytes()
                return base64.b64encode(payload).decode("ascii")
        raise ValueError("image -> base64 requires image bytes or path")

    def _mesh_to_bbox(self, data: Any) -> Dict[str, Any]:
        if isinstance(data, Path):
            payload = json.loads(data.read_text(encoding="utf-8"))
        else:
            payload = data

        if not isinstance(payload, dict):
            raise ValueError("mesh -> bbox expects a mesh dictionary")

        vertices = payload.get("vertices")
        if not isinstance(vertices, list) or not vertices:
            return {
                "xmin": 0.0,
                "ymin": 0.0,
                "zmin": 0.0,
                "xmax": 0.0,
                "ymax": 0.0,
                "zmax": 0.0,
                "width": 0.0,
                "depth": 0.0,
                "height": 0.0,
            }

        xs: List[float] = []
        ys: List[float] = []
        zs: List[float] = []
        for row in vertices:
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                continue
            try:
                xs.append(float(row[0]))
                ys.append(float(row[1]))
                zs.append(float(row[2]))
            except Exception:
                continue
        if not xs:
            raise ValueError("Mesh vertices are empty or invalid")

        xmin = min(xs)
        ymin = min(ys)
        zmin = min(zs)
        xmax = max(xs)
        ymax = max(ys)
        zmax = max(zs)
        return {
            "xmin": xmin,
            "ymin": ymin,
            "zmin": zmin,
            "xmax": xmax,
            "ymax": ymax,
            "zmax": zmax,
            "width": xmax - xmin,
            "depth": ymax - ymin,
            "height": zmax - zmin,
        }

    def _mesh_to_json(self, data: Any) -> Any:
        if isinstance(data, Path):
            payload = json.loads(data.read_text(encoding="utf-8"))
        else:
            payload = data
        return payload

    def _json_to_mesh(self, data: Any) -> Dict[str, Any]:
        if isinstance(data, Path):
            payload = json.loads(data.read_text(encoding="utf-8"))
        elif isinstance(data, str):
            payload = json.loads(data)
        else:
            payload = data

        if not isinstance(payload, dict):
            raise ValueError("json -> mesh expects a mesh dictionary")
        payload = dict(payload)
        payload.setdefault("vertices", [])
        payload.setdefault("faces", [])
        payload.setdefault("vertex_count", len(payload["vertices"]))
        payload.setdefault("face_count", len(payload["faces"]))
        return payload

    def _step_to_mesh(self, data: Any) -> Dict[str, Any]:
        source_path: Optional[Path] = None
        if isinstance(data, Path):
            source_path = data
        elif isinstance(data, str):
            maybe_path = Path(data)
            if maybe_path.exists() and maybe_path.is_file():
                source_path = maybe_path

        if source_path is None:
            raise ValueError("step -> mesh requires a STEP file path")

        try:
            import cadquery as cq
        except Exception as exc:
            raise RuntimeError(
                "The cadquery library is required for STEP → mesh conversion"
            ) from exc

        imported = cq.importers.importStep(str(source_path))
        shape = imported.val() if hasattr(imported, "val") else imported
        tessellate = getattr(shape, "tessellate", None)
        if not callable(tessellate):
            raise RuntimeError("STEP object does not support tessellation")

        vertices_raw, faces_raw = tessellate(0.5)
        if len(vertices_raw) > 5000 or len(faces_raw) > 5000:
            raise ValueError("STEP mesh exceeds the 5000 vertex/face limit")
        vertices: List[List[float]] = []
        remap: Dict[int, int] = {}
        for index, item in enumerate(vertices_raw):
            coords = self._point_to_xyz(item)
            if coords is not None:
                remap[index] = len(vertices)
                vertices.append(coords)

        faces: List[List[int]] = []
        for item in faces_raw:
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                try:
                    corners = [int(item[0]), int(item[1]), int(item[2])]
                except Exception:
                    continue
                if all(corner in remap for corner in corners):
                    faces.append([remap[corner] for corner in corners])

        return {
            "source_path": str(source_path),
            "vertices": vertices,
            "faces": faces,
            "vertex_count": len(vertices),
            "face_count": len(faces),
        }

    def _coerce_json_rows(self, data: Any) -> List[Dict[str, Any]]:
        payload = data
        if isinstance(data, Path):
            payload = json.loads(data.read_text(encoding="utf-8"))
        elif isinstance(data, str):
            maybe_path = Path(data)
            if maybe_path.exists() and maybe_path.is_file():
                payload = json.loads(maybe_path.read_text(encoding="utf-8"))
            else:
                payload = json.loads(data)

        if isinstance(payload, dict):
            return [payload]
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        raise ValueError("json -> csv expects a JSON object or list of objects")

    def _read_csv_rows(self, path: Path) -> List[Dict[str, Any]]:
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as handle:
            reader = csv.DictReader(handle)
            return [dict(row) for row in reader]

    def _write_csv_rows(self, path: Path, rows: List[Dict[str, Any]]) -> None:
        fieldnames: List[str] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            for key in row.keys():
                token = str(key)
                if token not in fieldnames:
                    fieldnames.append(token)

        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow(row if isinstance(row, dict) else {})

    def _escape_csv_value(self, value: Any) -> str:
        text = "" if value is None else str(value)
        if text[:1] in ("=", "+", "@", "\t", "\r") or (text[:1] == "-" and not _is_number(text)):
            text = "'" + text
        if any(token in text for token in [",", "\n", "\r", '"']):
            return '"' + text.replace('"', '""') + '"'
        return text

    def _point_to_xyz(self, point: Any) -> Optional[List[float]]:
        if point is None:
            return None
        if isinstance(point, (list, tuple)) and len(point) >= 3:
            try:
                return [float(point[0]), float(point[1]), float(point[2])]
            except Exception:
                return None
        to_tuple = getattr(point, "toTuple", None)
        if callable(to_tuple):
            try:
                values = to_tuple()
                return [float(values[0]), float(values[1]), float(values[2])]
            except Exception:
                return None
        x_get = getattr(point, "X", None)
        y_get = getattr(point, "Y", None)
        z_get = getattr(point, "Z", None)
        if callable(x_get) and callable(y_get) and callable(z_get):
            try:
                return [float(x_get()), float(y_get()), float(z_get())]
            except Exception:
                return None
        return None

    def _normalize_format(self, token: str) -> str:
        value = str(token or "").strip().lower().lstrip(".")
        aliases = {
            "jpg": "image",
            "jpeg": "image",
            "png": "image",
            "gif": "image",
            "bmp": "image",
            "webp": "image",
            "obj": "mesh",
            "stl": "mesh",
        }
        return aliases.get(value, value)
