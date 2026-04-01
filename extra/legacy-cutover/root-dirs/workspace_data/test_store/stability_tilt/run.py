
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
