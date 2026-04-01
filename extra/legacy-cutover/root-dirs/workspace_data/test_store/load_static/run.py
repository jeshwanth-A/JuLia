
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
