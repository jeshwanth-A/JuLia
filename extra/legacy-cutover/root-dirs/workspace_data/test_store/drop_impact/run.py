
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
