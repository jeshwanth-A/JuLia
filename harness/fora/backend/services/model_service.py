"""Model CRUD and export services."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict

import numpy as np

from harness.fora.backend.runtime import get_runtime
from system.kernel.utils import resolve_safe_path


class ModelService:
    @staticmethod
    def _runtime(*, user_id: str | None = None) -> Any:
        token = str(user_id or "").strip()
        return get_runtime(user_id=token or None)

    @staticmethod
    def _serialize_info(model_id: str, builder: Any) -> Dict[str, Any]:
        params_payload: Dict[str, Any] = {}
        for name, param in builder.get_params().items():
            params_payload[name] = {
                "value": float(getattr(param, "value", 0.0)),
                "min": float(param.min)
                if isinstance(param.min, (int, float))
                else None,
                "max": float(param.max)
                if isinstance(param.max, (int, float))
                else None,
                "unit": str(getattr(param, "unit", "")),
                "description": str(getattr(param, "description", "")),
            }

        (xmin, ymin, zmin), (xmax, ymax, zmax) = builder.get_bounding_box()
        sx, sy, sz = builder.get_size()

        material_name = "Unknown"
        model = getattr(builder, "model", None)
        material = getattr(model, "material", None)
        if material is not None and hasattr(material, "name"):
            material_name = str(material.name)

        return {
            "id": model_id,
            "model": type(model).__name__ if model is not None else "Unknown",
            "material": material_name,
            "parameters": params_payload,
            "bounding_box": {
                "min": [float(xmin), float(ymin), float(zmin)],
                "max": [float(xmax), float(ymax), float(zmax)],
                "size": [float(sx), float(sy), float(sz)],
            },
        }

    @staticmethod
    def _mesh_payload(builder: Any, tolerance: float = 0.1) -> Dict[str, Any]:
        if hasattr(builder, "to_mesh_data"):
            payload = builder.to_mesh_data(tolerance=tolerance)
            if isinstance(payload, dict):
                return payload

        if not hasattr(builder, "to_mesh"):
            return {"vertices": [], "normals": [], "faces": []}

        vertices, faces = builder.to_mesh(tolerance=tolerance)
        vertices_array = np.asarray(vertices, dtype=float)
        faces_array = np.asarray(faces, dtype=np.int64)
        normals = np.zeros_like(vertices_array, dtype=float)

        if len(faces_array) and len(vertices_array):
            triangles = vertices_array[faces_array]
            face_normals = np.cross(
                triangles[:, 1] - triangles[:, 0],
                triangles[:, 2] - triangles[:, 0],
            )
            lengths = np.linalg.norm(face_normals, axis=1)
            valid = lengths > 1e-12
            face_normals[valid] = face_normals[valid] / lengths[valid, None]

            np.add.at(normals, faces_array.reshape(-1), np.repeat(face_normals, 3, axis=0))

            normal_lengths = np.linalg.norm(normals, axis=1)
            valid_normals = normal_lengths > 1e-12
            normals[valid_normals] = (
                normals[valid_normals] / normal_lengths[valid_normals, None]
            )

        return {
            "vertices": vertices_array.reshape(-1).astype(float).tolist(),
            "normals": normals.reshape(-1).astype(float).tolist(),
            "faces": faces_array.reshape(-1).astype(int).tolist(),
        }

    def list_models(self, *, user_id: str | None = None) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            return {"models": runtime.list_models()}

    def get_model(self, model_id: str, *, user_id: str | None = None) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            builder = runtime.activate_model(model_id)
            return self._serialize_info(runtime.active_model_id, builder)

    def get_mesh(
        self,
        model_id: str,
        tolerance: float = 0.1,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            builder = runtime.activate_model(model_id)
            return self._mesh_payload(builder, tolerance=tolerance)

    def update_params(
        self,
        model_id: str,
        params: Dict[str, Any],
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        if not isinstance(params, dict) or not params:
            raise ValueError("params payload is required.")

        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            builder = runtime.activate_model(model_id)
            for name, value in params.items():
                try:
                    numeric = float(value)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid numeric value for '{name}'") from exc
                if not math.isfinite(numeric):
                    raise ValueError(f"Non-finite value for '{name}'")
                builder.set_param(str(name), numeric)
            runtime.mark_model_dirty()
            return self._serialize_info(runtime.active_model_id, builder)

    def export_model(
        self,
        model_id: str,
        export_format: str,
        filename: str | None = None,
        *,
        user_id: str | None = None,
    ) -> Dict[str, Any]:
        token = str(export_format).strip().lower()
        if token not in {"step", "stl", "obj", "gltf"}:
            raise ValueError("format must be one of: step, stl, obj, gltf")

        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            builder = runtime.activate_model(model_id)
            safe_name = filename.strip() if isinstance(filename, str) else ""
            if not safe_name:
                safe_name = f"{runtime.active_model_id}.{token}"
            if "." not in safe_name:
                safe_name = f"{safe_name}.{token}"

            base_name = Path(safe_name).name
            if base_name in ("", ".", "..") or "\x00" in base_name:
                raise ValueError("Invalid export filename")
            target = runtime.exports_root / base_name
            if token == "step":
                builder.export_step(str(target))
            elif token == "stl":
                builder.export_stl(str(target))
            elif token == "obj":
                builder.export_obj(str(target))
            elif hasattr(builder, "export_gltf"):
                builder.export_gltf(str(target))
            else:
                payload = self._mesh_payload(builder)
                target.write_text(
                    json.dumps(
                        {
                            "asset": {"version": "2.0", "generator": "Forge"},
                            "scene": 0,
                            "scenes": [{"nodes": [0]}],
                            "nodes": [{"mesh": 0}],
                            "meshes": [{"name": runtime.active_model_id}],
                            "extras": {"mesh_data": payload},
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )

            return {
                "model_id": runtime.active_model_id,
                "format": token,
                "download_url": f"/api/models/{runtime.active_model_id}/exports/{target.name}",
            }

    def resolve_export_file(
        self,
        model_id: str,
        file_name: str,
        *,
        user_id: str | None = None,
    ) -> Path:
        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            runtime.activate_model(model_id)
            candidate = resolve_safe_path(runtime.exports_root, file_name)
            if not candidate.exists() or not candidate.is_file():
                raise FileNotFoundError(f"Export not found: {file_name}")
            return candidate

    def snapshot(self, model_id: str, *, user_id: str | None = None) -> Dict[str, Any]:
        runtime = self._runtime(user_id=user_id)
        with runtime.lock:
            builder = runtime.activate_model(model_id)
            info = self._serialize_info(runtime.active_model_id, builder)
            return {
                "model_id": runtime.active_model_id,
                "status": "not_implemented",
                "message": "Server-side snapshot rendering is not configured in this build.",
                "model_info": info,
            }
