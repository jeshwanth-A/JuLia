"""Compute bridge for running tests through camber_server.

This module packages test code + model snapshot into a self-contained Python
script, ships it to Camber (CPU/GPU), and parses structured results from logs.
"""

from __future__ import annotations

from dataclasses import dataclass
import base64
import json
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from system.kernel.custom_code_execution_policy import require_custom_code_execution
from system.storage.test_store import TestManifest, TestStore


RESULT_PREFIX = "JULIA_RESULT:"
LEGACY_RESULT_PREFIX = "VFORGE_RESULT:"


@dataclass
class ComputeTarget:
    """Normalized compute target."""

    prefer: str = "cpu"  # cpu | gpu
    node: str = "small"


class ComputeBridge:
    """Bridge between JuLia tests and Camber cloud execution."""

    def __init__(self, test_store: Optional[TestStore] = None):
        self.test_store = test_store or TestStore()
        self._camber_client = None
        self.last_error = ""

    # ---------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------
    def run_store_test(
        self,
        test_id: str,
        parameter_values: Optional[Dict[str, Any]] = None,
        model_source: Any = "chair",
        compute_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run a test package from the filesystem store."""
        package = self.test_store.get_test(test_id)
        if package is None:
            return {
                "status": "error",
                "message": f"Test not found: {test_id}",
                "metrics": {},
                "criteria_results": [],
                "recommendations": [],
            }

        manifest = package.manifest
        code = self.test_store.get_code(manifest.id)
        if not code:
            return {
                "status": "error",
                "message": f"Missing run.py for test: {manifest.id}",
                "metrics": {},
                "criteria_results": [],
                "recommendations": [],
            }

        parameters = self.test_store.resolve_parameter_values(
            manifest, parameter_values
        )
        try:
            model_payload = self._build_model_payload(model_source, manifest.model_data)
        except Exception as exc:
            return {
                "status": "error",
                "message": f"Could not prepare model payload: {exc}",
                "metrics": {},
                "criteria_results": [],
                "recommendations": [],
            }
        target = self._compute_target(manifest.compute, compute_override)

        context = {
            "test_id": manifest.id,
            "test_name": manifest.name,
            "parameters": parameters,
            "model": model_payload,
            "pass_criteria": manifest.pass_criteria,
            "outputs": manifest.outputs,
        }
        return self._execute_remote(code=code, context=context, target=target)

    def run_custom_test(
        self,
        name: str,
        code: str,
        parameter_values: Optional[Dict[str, Any]] = None,
        model_source: Any = "chair",
        model_data: str = "bbox",
        pass_criteria: Optional[List[Dict[str, Any]]] = None,
        compute_override: Optional[str] = None,
        trusted_execution: bool = False,
    ) -> Dict[str, Any]:
        """Run ad-hoc user/agent provided test code."""
        require_custom_code_execution(
            source="system.compute_bridge.run_custom_test",
            trusted_execution=trusted_execution,
        )
        model_mode = str(model_data).strip().lower()
        if model_mode not in {"bbox", "mesh"}:
            model_mode = "bbox"

        manifest = TestManifest(
            id="custom_test",
            name=name or "Custom Test",
            model_data=model_mode,
            parameters={},
            compute={"prefer": "cpu", "node": "small"},
            pass_criteria=list(pass_criteria or []),
        )
        try:
            model_payload = self._build_model_payload(model_source, model_mode)
        except Exception as exc:
            return {
                "status": "error",
                "message": f"Could not prepare model payload: {exc}",
                "metrics": {},
                "criteria_results": [],
                "recommendations": [],
            }
        target = self._compute_target(manifest.compute, compute_override)

        context = {
            "test_id": "custom_test",
            "test_name": manifest.name,
            "parameters": dict(parameter_values or {}),
            "model": model_payload,
            "pass_criteria": manifest.pass_criteria,
            "outputs": [],
        }
        return self._execute_remote(code=code, context=context, target=target)

    def available(self) -> bool:
        """Return True when Camber client can be imported and health endpoint responds."""
        try:
            client = self._get_camber_client()
            health = client.health()
            return bool(health and health.get("status") == "healthy")
        except Exception as exc:
            self.last_error = str(exc)
            return False

    # ---------------------------------------------------------------------
    # Remote execution
    # ---------------------------------------------------------------------
    def _execute_remote(
        self,
        *,
        code: str,
        context: Dict[str, Any],
        target: ComputeTarget,
    ) -> Dict[str, Any]:
        script = self._build_harness_script(code=code, context=context)
        try:
            client = self._get_camber_client()
            if target.prefer == "gpu":
                response = client.run_gpu(script, size=target.node, wait=True)
            else:
                response = client.run_cpu(script, size=target.node, wait=True)
        except Exception as exc:
            self.last_error = str(exc)
            return {
                "status": "error",
                "message": f"Compute execution failed: {exc}",
                "metrics": {},
                "criteria_results": [],
                "recommendations": [],
                "compute": {"prefer": target.prefer, "node": target.node},
            }

        logs = str(response.get("logs") or "")
        parsed = self._extract_result_from_logs(logs)
        if parsed is None:
            status = "error"
            message = "Remote test finished without structured result marker"
            if not response.get("success", True):
                message = str(response.get("error") or message)
            return {
                "status": status,
                "message": message,
                "metrics": {},
                "criteria_results": [],
                "recommendations": [],
                "raw_logs": logs,
                "job_id": response.get("job_id"),
                "duration_seconds": response.get("total_time"),
                "compute": {"prefer": target.prefer, "node": target.node},
            }

        parsed["raw_logs"] = logs
        parsed["job_id"] = response.get("job_id")
        parsed["duration_seconds"] = response.get("total_time")
        parsed["compute"] = {"prefer": target.prefer, "node": target.node}
        return parsed

    def _build_harness_script(self, *, code: str, context: Dict[str, Any]) -> str:
        code_payload = base64.b64encode(code.encode("utf-8")).decode("ascii")
        context_payload = base64.b64encode(json.dumps(context).encode("utf-8")).decode(
            "ascii"
        )

        return f'''import base64\nimport json\nimport traceback\n\nRESULT_PREFIX = "{RESULT_PREFIX}"\n\n\ndef _evaluate(pass_criteria, metrics):\n    comparators = {{\n        "<": lambda a, b: a < b,\n        "<=": lambda a, b: a <= b,\n        ">": lambda a, b: a > b,\n        ">=": lambda a, b: a >= b,\n        "==": lambda a, b: a == b,\n        "!=": lambda a, b: a != b,\n    }}\n    details = []\n    overall = True\n    for criterion in pass_criteria or []:\n        metric = str(criterion.get("metric", ""))\n        operator = str(criterion.get("operator", "<=")).strip()\n        threshold = criterion.get("threshold")\n        actual = metrics.get(metric)\n        error = ""\n        passed = False\n        try:\n            if operator in comparators:\n                passed = bool(comparators[operator](actual, threshold))\n            else:\n                error = f"Unsupported operator: {{operator}}"\n        except Exception as exc:\n            error = str(exc)\n            passed = False\n        details.append({{\n            "metric": metric,\n            "operator": operator,\n            "threshold": threshold,\n            "actual": actual,\n            "passed": passed,\n            "error": error,\n        }})\n        overall = overall and passed\n    return overall, details\n\n\ndef _emit(payload):\n    print(RESULT_PREFIX + json.dumps(payload))\n\n\ntry:\n    context = json.loads(base64.b64decode("{context_payload}").decode("utf-8"))\n    test_code = base64.b64decode("{code_payload}").decode("utf-8")\n    scope = {{}}\n    exec(test_code, scope)\n    if "run_test" not in scope:\n        raise RuntimeError("Test code must define run_test(context)")\n\n    raw = scope["run_test"](context)\n    if not isinstance(raw, dict):\n        raw = {{"metrics": {{}}, "message": "run_test returned non-dict payload"}}\n\n    metrics = raw.get("metrics") if isinstance(raw.get("metrics"), dict) else {{}}\n    recommendations = raw.get("recommendations")\n    if not isinstance(recommendations, list):\n        recommendations = []\n\n    passed, details = _evaluate(context.get("pass_criteria", []), metrics)\n    status = "passed" if passed else "failed"\n    if not context.get("pass_criteria"):\n        status = str(raw.get("status", "passed")).strip().lower() or "passed"\n\n    payload = {{\n        "status": status,\n        "message": str(raw.get("message", "Test executed")),\n        "metrics": metrics,\n        "criteria_results": details,\n        "recommendations": recommendations,\n        "artifacts": raw.get("artifacts", {{}}),\n    }}\n    _emit(payload)\nexcept BaseException as exc:\n    _emit({{\n        "status": "error",\n        "message": f"{{type(exc).__name__}}: {{exc}}",\n        "metrics": {{}},\n        "criteria_results": [],\n        "recommendations": [],\n        "traceback": traceback.format_exc(),\n    }})\n'''

    def _extract_result_from_logs(self, logs: str) -> Optional[Dict[str, Any]]:
        prefixes = (RESULT_PREFIX, LEGACY_RESULT_PREFIX)
        for line in reversed(logs.splitlines()):
            payload = ""
            for prefix in prefixes:
                marker_index = line.find(prefix)
                if marker_index < 0:
                    continue
                payload = line[marker_index + len(prefix) :].strip()
                break
            if not payload:
                continue
            try:
                data = json.loads(payload)
                if isinstance(data, dict):
                    return data
            except Exception:
                continue
        return None

    # ---------------------------------------------------------------------
    # Model snapshot
    # ---------------------------------------------------------------------
    def _build_model_payload(
        self, model_source: Any, model_data: str
    ) -> Dict[str, Any]:
        mode = str(model_data).strip().lower()
        if mode not in {"bbox", "mesh"}:
            mode = "bbox"

        model, source_label = self._resolve_model_source(model_source)
        bbox = self._bbox_from_model(model)
        material = self._material_payload(model)

        payload: Dict[str, Any] = {
            "source": source_label,
            "bbox": bbox,
            "material": material,
        }

        if mode == "mesh":
            payload["mesh"] = self._mesh_from_model(model)

        return payload

    def _resolve_model_source(self, model_source: Any) -> Tuple[Any, str]:
        if model_source is None:
            model = self._build_builtin_model("chair")
            return model, "builtin:chair"

        if isinstance(model_source, str):
            token = model_source.strip().lower()
            if token in {"chair", "table", "shelf"}:
                model = self._build_builtin_model(token)
                return model, f"builtin:{token}"
            maybe_path = Path(model_source)
            if maybe_path.exists() and maybe_path.is_file():
                return maybe_path, f"file:{maybe_path.name}"

        if isinstance(model_source, Path):
            if model_source.exists() and model_source.is_file():
                return model_source, f"file:{model_source.name}"

        return model_source, "model:object"

    def _build_builtin_model(self, name: str):
        from ..models import Chair, Shelf, Table

        token = name.strip().lower()
        if token == "table":
            return Table()
        if token == "shelf":
            return Shelf()
        return Chair()

    def _bbox_from_model(self, model_source: Any) -> Dict[str, float]:
        if isinstance(model_source, Path):
            vertices, _faces, _vcount, _fcount = self._mesh_from_file(model_source)
            return self._bbox_from_vertices(vertices)

        if hasattr(model_source, "to_mesh") or hasattr(model_source, "get_solid"):
            from .builder import UniversalCodeBuilder

            builder = UniversalCodeBuilder(model_source)
            (xmin, ymin, zmin), (xmax, ymax, zmax) = builder.get_bounding_box()
            return {
                "xmin_mm": float(xmin),
                "ymin_mm": float(ymin),
                "zmin_mm": float(zmin),
                "xmax_mm": float(xmax),
                "ymax_mm": float(ymax),
                "zmax_mm": float(zmax),
                "width_mm": float(xmax - xmin),
                "depth_mm": float(ymax - ymin),
                "height_mm": float(zmax - zmin),
            }

        return {
            "xmin_mm": 0.0,
            "ymin_mm": 0.0,
            "zmin_mm": 0.0,
            "xmax_mm": 100.0,
            "ymax_mm": 100.0,
            "zmax_mm": 100.0,
            "width_mm": 100.0,
            "depth_mm": 100.0,
            "height_mm": 100.0,
        }

    def _mesh_from_model(self, model_source: Any) -> Dict[str, Any]:
        if isinstance(model_source, Path):
            vertices, faces, vertex_count, face_count = self._mesh_from_file(
                model_source
            )
            return {
                "vertex_count": vertex_count,
                "face_count": face_count,
                "vertices": vertices,
                "faces": faces,
            }

        if hasattr(model_source, "to_mesh") or hasattr(model_source, "get_solid"):
            from .builder import UniversalCodeBuilder

            builder = UniversalCodeBuilder(model_source)
            vertices, faces = builder.to_mesh(tolerance=1.0)
            sampled_vertices = [
                [float(item[0]), float(item[1]), float(item[2])]
                for item in vertices[:5000]
            ]
            sampled_faces = [
                [int(item[0]), int(item[1]), int(item[2])] for item in faces[:5000]
            ]
            return {
                "vertex_count": int(len(vertices)),
                "face_count": int(len(faces)),
                "vertices": sampled_vertices,
                "faces": sampled_faces,
            }

        return {"vertex_count": 0, "face_count": 0, "vertices": [], "faces": []}

    def _mesh_from_file(
        self,
        file_path: Path,
    ) -> Tuple[List[List[float]], List[List[int]], int, int]:
        suffix = file_path.suffix.lower()
        if suffix == ".obj":
            return self._parse_obj(file_path)
        if suffix == ".stl":
            return self._parse_stl(file_path)
        raise ValueError(f"Unsupported model file format: {file_path.suffix}")

    def _parse_obj(
        self,
        file_path: Path,
    ) -> Tuple[List[List[float]], List[List[int]], int, int]:
        vertices: List[List[float]] = []
        faces: List[List[int]] = []
        full_vertex_count = 0
        full_face_count = 0

        with file_path.open("r", encoding="utf-8", errors="ignore") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("v "):
                    parts = line.split()
                    if len(parts) >= 4:
                        x = float(parts[1])
                        y = float(parts[2])
                        z = float(parts[3])
                        if len(vertices) < 5000:
                            vertices.append([x, y, z])
                        full_vertex_count += 1
                    continue

                if line.startswith("f "):
                    parts = line.split()[1:]
                    indices: List[int] = []
                    for token in parts:
                        head = token.split("/")[0]
                        if not head:
                            continue
                        idx = int(head)
                        if idx < 0:
                            idx = full_vertex_count + idx
                        else:
                            idx = idx - 1
                        indices.append(idx)

                    if len(indices) >= 3:
                        for i in range(1, len(indices) - 1):
                            tri = [indices[0], indices[i], indices[i + 1]]
                            if len(faces) < 5000:
                                faces.append([int(tri[0]), int(tri[1]), int(tri[2])])
                            full_face_count += 1

        return vertices, faces, full_vertex_count, full_face_count

    def _parse_stl(
        self,
        file_path: Path,
    ) -> Tuple[List[List[float]], List[List[int]], int, int]:
        payload = file_path.read_bytes()
        if payload[:5].lower() == b"solid" and b"facet" in payload[:2048].lower():
            return self._parse_ascii_stl(payload.decode("utf-8", errors="ignore"))
        return self._parse_binary_stl(payload)

    def _parse_ascii_stl(
        self,
        text: str,
    ) -> Tuple[List[List[float]], List[List[int]], int, int]:
        vertices: List[List[float]] = []
        faces: List[List[int]] = []
        tri_vertices: List[List[float]] = []
        vertex_count = 0
        face_count = 0

        for raw in text.splitlines():
            line = raw.strip()
            if not line.startswith("vertex "):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            x = float(parts[1])
            y = float(parts[2])
            z = float(parts[3])
            tri_vertices.append([x, y, z])
            vertex_count += 1

            if len(tri_vertices) == 3:
                if len(vertices) + 3 <= 5000:
                    base = len(vertices)
                    vertices.extend(tri_vertices)
                    if len(faces) < 5000:
                        faces.append([base, base + 1, base + 2])
                face_count += 1
                tri_vertices = []

        return vertices, faces, vertex_count, face_count

    def _parse_binary_stl(
        self,
        payload: bytes,
    ) -> Tuple[List[List[float]], List[List[int]], int, int]:
        if len(payload) < 84:
            return [], [], 0, 0

        tri_count = int(struct.unpack_from("<I", payload, 80)[0])
        offset = 84
        vertices: List[List[float]] = []
        faces: List[List[int]] = []
        vertex_count = 0
        face_count = 0

        for _ in range(tri_count):
            if offset + 50 > len(payload):
                break
            chunk = struct.unpack_from("<12fH", payload, offset)
            p1 = [float(chunk[3]), float(chunk[4]), float(chunk[5])]
            p2 = [float(chunk[6]), float(chunk[7]), float(chunk[8])]
            p3 = [float(chunk[9]), float(chunk[10]), float(chunk[11])]

            if len(vertices) + 3 <= 5000:
                base = len(vertices)
                vertices.extend([p1, p2, p3])
                if len(faces) < 5000:
                    faces.append([base, base + 1, base + 2])

            vertex_count += 3
            face_count += 1
            offset += 50

        return vertices, faces, vertex_count, face_count

    def _bbox_from_vertices(self, vertices: List[List[float]]) -> Dict[str, float]:
        if not vertices:
            return {
                "xmin_mm": 0.0,
                "ymin_mm": 0.0,
                "zmin_mm": 0.0,
                "xmax_mm": 100.0,
                "ymax_mm": 100.0,
                "zmax_mm": 100.0,
                "width_mm": 100.0,
                "depth_mm": 100.0,
                "height_mm": 100.0,
            }

        xs = [point[0] for point in vertices]
        ys = [point[1] for point in vertices]
        zs = [point[2] for point in vertices]
        xmin = min(xs)
        ymin = min(ys)
        zmin = min(zs)
        xmax = max(xs)
        ymax = max(ys)
        zmax = max(zs)
        return {
            "xmin_mm": float(xmin),
            "ymin_mm": float(ymin),
            "zmin_mm": float(zmin),
            "xmax_mm": float(xmax),
            "ymax_mm": float(ymax),
            "zmax_mm": float(zmax),
            "width_mm": float(xmax - xmin),
            "depth_mm": float(ymax - ymin),
            "height_mm": float(zmax - zmin),
        }

    def _material_payload(self, model_source: Any) -> Dict[str, Any]:
        material = getattr(model_source, "material", None)
        props = getattr(material, "props", None)
        if props is not None:
            return {
                "name": str(getattr(props, "name", "Unknown")),
                "density": float(getattr(props, "density", 700.0)),
                "youngs_modulus": float(getattr(props, "youngs_modulus", 10.0)),
                "yield_strength": float(getattr(props, "yield_strength", 40.0)),
                "thermal_conductivity": float(
                    getattr(props, "thermal_conductivity", 0.2)
                ),
            }
        return {
            "name": "Unknown",
            "density": 700.0,
            "youngs_modulus": 10.0,
            "yield_strength": 40.0,
            "thermal_conductivity": 0.2,
        }

    # ---------------------------------------------------------------------
    # Camber client integration
    # ---------------------------------------------------------------------
    def _compute_target(
        self,
        compute_config: Optional[Dict[str, Any]],
        compute_override: Optional[str],
    ) -> ComputeTarget:
        if compute_override:
            token = compute_override.strip().lower()
            if "/" in token:
                prefer, node = token.split("/", 1)
                prefer = prefer.strip().lower()
                node = node.strip().lower()
                if prefer in {"cpu", "gpu"} and node:
                    return ComputeTarget(prefer=prefer, node=node)

        config = dict(compute_config or {})
        prefer = str(config.get("prefer", "cpu")).strip().lower()
        if prefer not in {"cpu", "gpu"}:
            prefer = "cpu"
        node = str(config.get("node", "")).strip().lower()
        if not node:
            node = "xsmall" if prefer == "gpu" else "small"
        return ComputeTarget(prefer=prefer, node=node)

    def _get_camber_client(self):
        if self._camber_client is not None:
            return self._camber_client

        self._ensure_tools_path()
        try:
            from Tools.camber_server.client import CamberClient
        except Exception as exc:
            raise RuntimeError(
                "Could not import Tools.camber_server.client.CamberClient"
            ) from exc

        self._camber_client = CamberClient()
        return self._camber_client

    def _ensure_tools_path(self):
        roots = [
            Path(__file__).resolve().parents[3],
            Path(__file__).resolve().parents[2],
            Path.cwd(),
        ]
        for root in roots:
            candidate = root / "Tools" / "camber_server" / "client.py"
            if candidate.exists():
                root_str = str(root)
                if root_str not in sys.path:
                    sys.path.append(root_str)
                return
