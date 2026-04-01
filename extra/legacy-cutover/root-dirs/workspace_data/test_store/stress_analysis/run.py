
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
