"""Test store for reusable simulation tests.

The store keeps test packages under ``user/profiles/local/state/test_store/<test_id>/`` with
two required files:

- ``manifest.json`` - metadata, inputs, compute hints, pass criteria
- ``run.py`` - python module exposing ``run_test(context)``

This module is intentionally filesystem-backed so users and agents can add tests
without touching application code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots


def _slugify(value: str) -> str:
    """Return a filesystem-safe test id."""
    text = re.sub(r"[^a-zA-Z0-9._-]+", "_", value.strip())
    text = text.strip("._-")
    return text.lower() or "test"


def _coerce_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if not text:
        return []
    return [text]


@dataclass
class TestManifest:
    """Normalized manifest data for a test package."""

    id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    category: str = "general"
    tags: List[str] = field(default_factory=list)
    model_data: str = "bbox"  # bbox | mesh
    parameters: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    compute: Dict[str, Any] = field(default_factory=dict)
    outputs: List[Dict[str, Any]] = field(default_factory=list)
    pass_criteria: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "TestManifest":
        test_id = _slugify(str(payload.get("id", "")).strip())
        if not test_id:
            raise ValueError("Manifest must include a non-empty id")

        name = str(payload.get("name", "")).strip() or test_id
        version = str(payload.get("version", "1.0.0")).strip() or "1.0.0"
        description = str(payload.get("description", "")).strip()
        category = str(payload.get("category", "general")).strip() or "general"
        tags = _coerce_list(payload.get("tags"))

        model_data = str(payload.get("model_data", "bbox")).strip().lower()
        if model_data not in {"bbox", "mesh"}:
            model_data = "bbox"

        raw_parameters = payload.get("parameters")
        parameters: Dict[str, Dict[str, Any]] = {}
        if isinstance(raw_parameters, dict):
            for key, raw_spec in raw_parameters.items():
                name_key = str(key).strip()
                if not name_key:
                    continue
                if isinstance(raw_spec, dict):
                    spec = dict(raw_spec)
                else:
                    spec = {"type": "string", "default": raw_spec}
                spec_type = str(spec.get("type", "string")).strip().lower()
                if spec_type not in {"int", "float", "choice", "bool", "string"}:
                    spec_type = "string"
                spec["type"] = spec_type
                if spec_type == "choice":
                    options = spec.get("options", [])
                    if not isinstance(options, list):
                        options = _coerce_list(options)
                    options = [str(option) for option in options]
                    if not options:
                        options = [str(spec.get("default", "option"))]
                    spec["options"] = options
                    if "default" not in spec:
                        spec["default"] = options[0]
                parameters[name_key] = spec

        compute = (
            payload.get("compute") if isinstance(payload.get("compute"), dict) else {}
        )
        compute = dict(compute)
        prefer = str(compute.get("prefer", "cpu")).strip().lower()
        compute["prefer"] = prefer if prefer in {"cpu", "gpu"} else "cpu"
        node = str(compute.get("node", "")).strip().lower()
        if not node:
            node = "xsmall" if compute["prefer"] == "gpu" else "small"
        compute["node"] = node

        outputs_raw = (
            payload.get("outputs") if isinstance(payload.get("outputs"), list) else []
        )
        outputs = [dict(item) for item in outputs_raw if isinstance(item, dict)]

        pass_criteria_raw = payload.get("pass_criteria")
        pass_criteria: List[Dict[str, Any]] = []
        if isinstance(pass_criteria_raw, list):
            pass_criteria = [
                dict(item) for item in pass_criteria_raw if isinstance(item, dict)
            ]

        return cls(
            id=test_id,
            name=name,
            version=version,
            description=description,
            category=category,
            tags=tags,
            model_data=model_data,
            parameters=parameters,
            compute=compute,
            outputs=outputs,
            pass_criteria=pass_criteria,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "category": self.category,
            "tags": list(self.tags),
            "model_data": self.model_data,
            "parameters": dict(self.parameters),
            "compute": dict(self.compute),
            "outputs": list(self.outputs),
            "pass_criteria": list(self.pass_criteria),
        }


@dataclass
class TestPackage:
    """Filesystem package for a test."""

    manifest: TestManifest
    directory: Path

    @property
    def manifest_path(self) -> Path:
        return self.directory / "manifest.json"

    @property
    def code_path(self) -> Path:
        return self.directory / "run.py"


def evaluate_pass_criteria(
    metrics: Dict[str, Any],
    pass_criteria: Iterable[Dict[str, Any]],
) -> Tuple[bool, List[Dict[str, Any]]]:
    """Evaluate test pass criteria against metric values."""

    comparators = {
        "<": lambda a, b: a < b,
        "<=": lambda a, b: a <= b,
        ">": lambda a, b: a > b,
        ">=": lambda a, b: a >= b,
        "==": lambda a, b: a == b,
        "!=": lambda a, b: a != b,
    }

    details: List[Dict[str, Any]] = []
    overall = True

    for criterion in pass_criteria:
        metric_name = str(criterion.get("metric", "")).strip()
        operator = str(criterion.get("operator", "<=")).strip()
        threshold = criterion.get("threshold")
        value = metrics.get(metric_name)

        passed = False
        error = ""
        try:
            if operator in comparators:
                passed = comparators[operator](value, threshold)
            else:
                passed = False
                error = f"Unsupported operator: {operator}"
        except Exception as exc:
            passed = False
            error = str(exc)

        details.append(
            {
                "metric": metric_name,
                "operator": operator,
                "threshold": threshold,
                "actual": value,
                "passed": bool(passed),
                "error": error,
            }
        )
        overall = overall and bool(passed)

    return overall, details


class TestStore:
    """Filesystem-backed registry for simulation tests."""

    def __init__(self, root: Optional[Path] = None, auto_seed: bool = True):
        if root is None:
            ensure_canonical_roots()
            base = USER_STATE_ROOT / "test_store"
        else:
            base = root
        self.root = Path(base)
        self.root.mkdir(parents=True, exist_ok=True)
        if auto_seed:
            self.seed_defaults()

    def seed_defaults(self):
        """Ensure default test packages exist."""
        for test_id, template in DEFAULT_TEST_TEMPLATES.items():
            directory = self.root / test_id
            manifest_path = directory / "manifest.json"
            code_path = directory / "run.py"
            if manifest_path.exists() and code_path.exists():
                continue
            directory.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(
                json.dumps(template["manifest"], indent=2),
                encoding="utf-8",
            )
            code_path.write_text(template["code"].rstrip() + "\n", encoding="utf-8")

    def list_tests(self) -> List[TestManifest]:
        manifests: List[TestManifest] = []
        for directory in sorted(
            self.root.iterdir(), key=lambda item: item.name.lower()
        ):
            if not directory.is_dir():
                continue
            manifest_path = directory / "manifest.json"
            code_path = directory / "run.py"
            if not manifest_path.exists() or not code_path.exists():
                continue
            try:
                payload = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest = TestManifest.from_dict(payload)
                manifests.append(manifest)
            except Exception:
                continue
        manifests.sort(key=lambda item: (item.category.lower(), item.name.lower()))
        return manifests

    def get_test(self, test_id: str) -> Optional[TestPackage]:
        normalized = _slugify(test_id)
        directory = self.root / normalized
        manifest_path = directory / "manifest.json"
        code_path = directory / "run.py"
        if not manifest_path.exists() or not code_path.exists():
            return None
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = TestManifest.from_dict(payload)
        except Exception:
            return None
        return TestPackage(manifest=manifest, directory=directory)

    def get_manifest(self, test_id: str) -> Optional[TestManifest]:
        package = self.get_test(test_id)
        return package.manifest if package else None

    def get_code(self, test_id: str) -> Optional[str]:
        package = self.get_test(test_id)
        if package is None:
            return None
        try:
            return package.code_path.read_text(encoding="utf-8")
        except Exception:
            return None

    def search(self, query: str) -> List[TestManifest]:
        """Search manifests by id, name, category, description, and tags."""
        needle = query.strip().lower()
        if not needle:
            return self.list_tests()
        matches: List[TestManifest] = []
        for manifest in self.list_tests():
            haystack = " ".join(
                [
                    manifest.id,
                    manifest.name,
                    manifest.category,
                    manifest.description,
                    " ".join(manifest.tags),
                ]
            ).lower()
            if needle in haystack:
                matches.append(manifest)
        return matches

    def add_test(
        self, manifest: Dict[str, Any], code: str, overwrite: bool = False
    ) -> TestPackage:
        """Add a test package to the store."""
        normalized = TestManifest.from_dict(manifest)
        directory = self.root / normalized.id
        if directory.exists() and not overwrite:
            raise FileExistsError(f"Test already exists: {normalized.id}")

        directory.mkdir(parents=True, exist_ok=True)
        (directory / "manifest.json").write_text(
            json.dumps(normalized.to_dict(), indent=2),
            encoding="utf-8",
        )
        (directory / "run.py").write_text(code.rstrip() + "\n", encoding="utf-8")
        return TestPackage(manifest=normalized, directory=directory)

    def remove_test(self, test_id: str) -> bool:
        """Remove a test package from disk."""
        package = self.get_test(test_id)
        if package is None:
            return False
        for path in sorted(package.directory.glob("**/*"), reverse=True):
            if path.is_file():
                path.unlink(missing_ok=True)
        for path in sorted(package.directory.glob("**/*"), reverse=True):
            if path.is_dir():
                try:
                    path.rmdir()
                except OSError:
                    pass
        try:
            package.directory.rmdir()
        except OSError:
            pass
        return True

    def resolve_parameter_values(
        self,
        manifest: TestManifest,
        values: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Validate and coerce parameter values according to manifest schema."""
        payload = dict(values or {})
        resolved: Dict[str, Any] = {}
        for name, spec in manifest.parameters.items():
            spec_type = str(spec.get("type", "string")).strip().lower()
            default_value = spec.get("default")
            raw = payload.get(name, default_value)

            if spec_type == "int":
                try:
                    value = int(float(raw))
                except Exception:
                    value = int(float(default_value or 0))
                min_value = spec.get("min")
                max_value = spec.get("max")
                if isinstance(min_value, (int, float)):
                    value = max(int(min_value), value)
                if isinstance(max_value, (int, float)):
                    value = min(int(max_value), value)
                resolved[name] = value
                continue

            if spec_type == "float":
                try:
                    value = float(raw)
                except Exception:
                    value = float(default_value or 0.0)
                min_value = spec.get("min")
                max_value = spec.get("max")
                if isinstance(min_value, (int, float)):
                    value = max(float(min_value), value)
                if isinstance(max_value, (int, float)):
                    value = min(float(max_value), value)
                resolved[name] = value
                continue

            if spec_type == "bool":
                if isinstance(raw, bool):
                    resolved[name] = raw
                else:
                    resolved[name] = str(raw).strip().lower() in {
                        "1",
                        "true",
                        "yes",
                        "y",
                        "on",
                    }
                continue

            if spec_type == "choice":
                options = [str(item) for item in spec.get("options", [])]
                if not options:
                    options = [str(default_value or "")]
                chosen = str(raw if raw is not None else default_value)
                if chosen not in options:
                    chosen = options[0]
                resolved[name] = chosen
                continue

            resolved[name] = str(raw if raw is not None else "")

        return resolved

    def format_catalog(self, max_tests: int = 24) -> str:
        """Build compact catalog text for agent prompts."""
        lines: List[str] = []
        tests = self.list_tests()[: max(1, max_tests)]
        for manifest in tests:
            param_tokens = []
            for name, spec in manifest.parameters.items():
                spec_type = str(spec.get("type", "string"))
                default = spec.get("default")
                param_tokens.append(f"{name}<{spec_type}>={default}")
            parameter_text = ", ".join(param_tokens) if param_tokens else "none"
            compute = f"{manifest.compute.get('prefer', 'cpu')}/{manifest.compute.get('node', 'small')}"
            lines.append(
                f"- {manifest.id}: {manifest.name} | category={manifest.category} | model_data={manifest.model_data} | compute={compute} | params={parameter_text}"
            )
        return "\n".join(lines)


DEFAULT_TEST_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "load_static": {
        "manifest": {
            "id": "load_static",
            "name": "Static Load Test",
            "version": "1.0.0",
            "description": "Estimate stress and deflection under a static load.",
            "category": "structural",
            "tags": ["load", "stress", "deflection"],
            "model_data": "bbox",
            "parameters": {
                "load_kg": {
                    "type": "float",
                    "default": 100,
                    "min": 1,
                    "max": 1000,
                    "unit": "kg",
                    "description": "Applied static load",
                    "step": 1,
                },
                "load_point": {
                    "type": "choice",
                    "default": "center_top",
                    "options": ["center_top", "edge", "corner"],
                    "description": "Load application point",
                },
            },
            "compute": {"prefer": "cpu", "node": "small", "estimated_seconds": 20},
            "outputs": [
                {"name": "max_stress_mpa", "type": "float", "unit": "MPa"},
                {"name": "max_deflection_mm", "type": "float", "unit": "mm"},
                {"name": "safety_factor", "type": "float"},
            ],
            "pass_criteria": [
                {"metric": "max_stress_mpa", "operator": "<=", "threshold": 40},
                {"metric": "safety_factor", "operator": ">=", "threshold": 2.0},
            ],
        },
        "code": """
import math


def run_test(context):
    params = context.get("parameters", {})
    bbox = context.get("model", {}).get("bbox", {})
    material = context.get("model", {}).get("material", {})

    width_mm = float(bbox.get("width_mm", 400.0))
    depth_mm = float(bbox.get("depth_mm", 400.0))
    height_mm = float(bbox.get("height_mm", 600.0))
    load_kg = float(params.get("load_kg", 100.0))
    load_point = str(params.get("load_point", "center_top"))

    area_m2 = max(0.01, (width_mm / 1000.0) * (depth_mm / 1000.0))
    force_n = load_kg * 9.81

    concentration = {
        "center_top": 1.0,
        "edge": 1.25,
        "corner": 1.5,
    }.get(load_point, 1.0)

    stress_pa = (force_n / area_m2) * concentration
    max_stress_mpa = stress_pa / 1_000_000.0

    youngs_gpa = float(material.get("youngs_modulus", 10.0))
    yield_strength_mpa = float(material.get("yield_strength", 40.0))
    stiffness = max(1.0, youngs_gpa * 1_000_000_000.0)

    span_m = max(width_mm, depth_mm) / 1000.0
    thickness_m = max(0.015, min(width_mm, depth_mm, height_mm) / 1000.0 * 0.06)
    inertia = max(1e-8, (span_m * thickness_m ** 3) / 12.0)
    deflection_m = (force_n * span_m ** 3) / (48.0 * stiffness * inertia)
    max_deflection_mm = deflection_m * 1000.0

    safety_factor = yield_strength_mpa / max(0.0001, max_stress_mpa)

    message = "Static load estimate complete"
    recommendations = []
    if safety_factor < 2.0:
        recommendations.append("Increase section thickness or switch to stronger material")
    if max_deflection_mm > 5.0:
        recommendations.append("Add reinforcement to reduce deflection")

    return {
        "metrics": {
            "max_stress_mpa": round(max_stress_mpa, 4),
            "max_deflection_mm": round(max_deflection_mm, 4),
            "safety_factor": round(safety_factor, 4),
        },
        "message": message,
        "recommendations": recommendations,
    }
""",
    },
    "stability_tilt": {
        "manifest": {
            "id": "stability_tilt",
            "name": "Stability Tilt Test",
            "version": "1.0.0",
            "description": "Estimate tip-over risk at a tilt angle.",
            "category": "stability",
            "tags": ["stability", "tilt", "center-of-mass"],
            "model_data": "bbox",
            "parameters": {
                "tilt_angle_deg": {
                    "type": "float",
                    "default": 15,
                    "min": 0,
                    "max": 60,
                    "unit": "deg",
                    "description": "Applied tilt angle",
                    "step": 1,
                },
                "direction": {
                    "type": "choice",
                    "default": "forward",
                    "options": ["forward", "backward", "left", "right"],
                    "description": "Tilt direction",
                },
            },
            "compute": {"prefer": "cpu", "node": "micro", "estimated_seconds": 12},
            "outputs": [
                {"name": "critical_angle_deg", "type": "float", "unit": "deg"},
                {"name": "stability_score", "type": "float"},
                {"name": "tip_over", "type": "bool"},
            ],
            "pass_criteria": [
                {"metric": "tip_over", "operator": "==", "threshold": False},
                {"metric": "stability_score", "operator": ">=", "threshold": 1.0},
            ],
        },
        "code": """
import math


def run_test(context):
    params = context.get("parameters", {})
    bbox = context.get("model", {}).get("bbox", {})

    width_mm = max(1.0, float(bbox.get("width_mm", 400.0)))
    depth_mm = max(1.0, float(bbox.get("depth_mm", 400.0)))
    height_mm = max(1.0, float(bbox.get("height_mm", 600.0)))

    direction = str(params.get("direction", "forward"))
    tilt_angle_deg = float(params.get("tilt_angle_deg", 15.0))

    support_mm = depth_mm if direction in {"forward", "backward"} else width_mm
    critical_angle_deg = math.degrees(math.atan((support_mm / 2.0) / (height_mm / 2.0)))

    stability_score = critical_angle_deg / max(0.001, tilt_angle_deg)
    tip_over = tilt_angle_deg > critical_angle_deg

    recommendations = []
    if tip_over:
        recommendations.append("Increase base footprint or lower center of mass")

    return {
        "metrics": {
            "critical_angle_deg": round(critical_angle_deg, 4),
            "stability_score": round(stability_score, 4),
            "tip_over": bool(tip_over),
        },
        "message": "Tilt stability estimate complete",
        "recommendations": recommendations,
    }
""",
    },
    "stress_analysis": {
        "manifest": {
            "id": "stress_analysis",
            "name": "Mesh Stress Scan",
            "version": "1.0.0",
            "description": "Compute a coarse stress index from mesh complexity and load.",
            "category": "stress",
            "tags": ["stress", "mesh", "analysis"],
            "model_data": "mesh",
            "parameters": {
                "load_kg": {
                    "type": "float",
                    "default": 120,
                    "min": 1,
                    "max": 1000,
                    "unit": "kg",
                    "description": "Equivalent applied load",
                },
                "safety_target": {
                    "type": "float",
                    "default": 2.0,
                    "min": 1,
                    "max": 6,
                    "description": "Desired safety factor",
                },
            },
            "compute": {"prefer": "gpu", "node": "xsmall", "estimated_seconds": 35},
            "outputs": [
                {"name": "stress_index", "type": "float"},
                {"name": "max_stress_mpa", "type": "float", "unit": "MPa"},
                {"name": "safety_factor", "type": "float"},
            ],
            "pass_criteria": [
                {"metric": "safety_factor", "operator": ">=", "threshold": 2.0},
                {"metric": "max_stress_mpa", "operator": "<=", "threshold": 80.0},
            ],
        },
        "code": """
import math


def run_test(context):
    params = context.get("parameters", {})
    mesh = context.get("model", {}).get("mesh", {})
    bbox = context.get("model", {}).get("bbox", {})
    material = context.get("model", {}).get("material", {})

    load_kg = float(params.get("load_kg", 120.0))

    vertices = mesh.get("vertices", [])
    faces = mesh.get("faces", [])
    vertex_count = max(1, int(mesh.get("vertex_count", len(vertices))))
    face_count = max(1, int(mesh.get("face_count", len(faces))))

    width_m = max(0.05, float(bbox.get("width_mm", 400.0)) / 1000.0)
    depth_m = max(0.05, float(bbox.get("depth_mm", 400.0)) / 1000.0)
    area_m2 = width_m * depth_m

    complexity = math.log10(vertex_count + face_count + 10)
    force_n = load_kg * 9.81
    stress_pa = (force_n / area_m2) * (1.0 + complexity * 0.12)
    max_stress_mpa = stress_pa / 1_000_000.0

    yield_strength_mpa = float(material.get("yield_strength", 40.0))
    safety_factor = yield_strength_mpa / max(0.0001, max_stress_mpa)
    stress_index = (max_stress_mpa / max(1.0, yield_strength_mpa)) * 100.0

    recommendations = []
    if safety_factor < 2.0:
        recommendations.append("Refine geometry at high-curvature or thin regions")

    return {
        "metrics": {
            "stress_index": round(stress_index, 4),
            "max_stress_mpa": round(max_stress_mpa, 4),
            "safety_factor": round(safety_factor, 4),
        },
        "message": "Mesh stress scan complete",
        "recommendations": recommendations,
    }
""",
    },
    "drop_impact": {
        "manifest": {
            "id": "drop_impact",
            "name": "Drop Impact Test",
            "version": "1.0.0",
            "description": "Estimate impact force and damage risk from a drop.",
            "category": "impact",
            "tags": ["drop", "impact", "safety"],
            "model_data": "bbox",
            "parameters": {
                "drop_height_m": {
                    "type": "float",
                    "default": 0.3,
                    "min": 0.05,
                    "max": 3.0,
                    "unit": "m",
                    "description": "Drop height",
                    "step": 0.05,
                },
                "mass_kg": {
                    "type": "float",
                    "default": 20,
                    "min": 0.5,
                    "max": 500,
                    "unit": "kg",
                    "description": "Equivalent object mass",
                },
                "surface": {
                    "type": "choice",
                    "default": "wood",
                    "options": ["wood", "concrete", "rubber"],
                    "description": "Impact surface",
                },
            },
            "compute": {"prefer": "cpu", "node": "small", "estimated_seconds": 14},
            "outputs": [
                {"name": "impact_force_n", "type": "float", "unit": "N"},
                {"name": "impact_stress_mpa", "type": "float", "unit": "MPa"},
                {"name": "survival_margin", "type": "float"},
            ],
            "pass_criteria": [
                {"metric": "survival_margin", "operator": ">=", "threshold": 1.0},
            ],
        },
        "code": """
def run_test(context):
    params = context.get("parameters", {})
    bbox = context.get("model", {}).get("bbox", {})
    material = context.get("model", {}).get("material", {})

    drop_height_m = float(params.get("drop_height_m", 0.3))
    mass_kg = float(params.get("mass_kg", 20.0))
    surface = str(params.get("surface", "wood"))

    restitution = {
        "concrete": 0.015,
        "wood": 0.03,
        "rubber": 0.08,
    }.get(surface, 0.03)

    width_m = max(0.05, float(bbox.get("width_mm", 400.0)) / 1000.0)
    depth_m = max(0.05, float(bbox.get("depth_mm", 400.0)) / 1000.0)
    contact_m2 = max(0.0025, width_m * depth_m * 0.15)

    impact_velocity = (2.0 * 9.81 * drop_height_m) ** 0.5
    stopping_distance = max(0.001, restitution * max(width_m, depth_m))
    impact_force_n = (mass_kg * impact_velocity ** 2) / (2.0 * stopping_distance)
    impact_stress_mpa = (impact_force_n / contact_m2) / 1_000_000.0

    yield_strength_mpa = float(material.get("yield_strength", 40.0))
    survival_margin = yield_strength_mpa / max(0.0001, impact_stress_mpa)

    recommendations = []
    if survival_margin < 1.0:
        recommendations.append("Use cushioning or reduce drop height")
        recommendations.append("Increase impact-bearing thickness")

    return {
        "metrics": {
            "impact_force_n": round(impact_force_n, 4),
            "impact_stress_mpa": round(impact_stress_mpa, 4),
            "survival_margin": round(survival_margin, 4),
        },
        "message": "Drop impact estimate complete",
        "recommendations": recommendations,
    }
""",
    },
    "bounding_fit": {
        "manifest": {
            "id": "bounding_fit",
            "name": "Bounding Fit Test",
            "version": "1.0.0",
            "description": "Check if model fits inside a target envelope.",
            "category": "dimensional",
            "tags": ["fit", "clearance", "dimensions"],
            "model_data": "bbox",
            "parameters": {
                "max_width_cm": {
                    "type": "float",
                    "default": 120,
                    "min": 1,
                    "max": 1000,
                    "unit": "cm",
                    "description": "Maximum allowed width",
                },
                "max_depth_cm": {
                    "type": "float",
                    "default": 80,
                    "min": 1,
                    "max": 1000,
                    "unit": "cm",
                    "description": "Maximum allowed depth",
                },
                "max_height_cm": {
                    "type": "float",
                    "default": 100,
                    "min": 1,
                    "max": 1000,
                    "unit": "cm",
                    "description": "Maximum allowed height",
                },
            },
            "compute": {"prefer": "cpu", "node": "micro", "estimated_seconds": 8},
            "outputs": [
                {"name": "fits", "type": "bool"},
                {"name": "utilization_percent", "type": "float", "unit": "%"},
            ],
            "pass_criteria": [
                {"metric": "fits", "operator": "==", "threshold": True},
            ],
        },
        "code": """
def run_test(context):
    params = context.get("parameters", {})
    bbox = context.get("model", {}).get("bbox", {})

    width_cm = float(bbox.get("width_mm", 0.0)) / 10.0
    depth_cm = float(bbox.get("depth_mm", 0.0)) / 10.0
    height_cm = float(bbox.get("height_mm", 0.0)) / 10.0

    max_width = float(params.get("max_width_cm", 120.0))
    max_depth = float(params.get("max_depth_cm", 80.0))
    max_height = float(params.get("max_height_cm", 100.0))

    fits = width_cm <= max_width and depth_cm <= max_depth and height_cm <= max_height

    width_use = width_cm / max(0.001, max_width)
    depth_use = depth_cm / max(0.001, max_depth)
    height_use = height_cm / max(0.001, max_height)
    utilization_percent = max(width_use, depth_use, height_use) * 100.0

    recommendations = []
    if not fits:
        recommendations.append("Scale model down or increase enclosure limits")

    return {
        "metrics": {
            "fits": bool(fits),
            "utilization_percent": round(utilization_percent, 4),
        },
        "message": "Bounding fit check complete",
        "recommendations": recommendations,
    }
""",
    },
}
