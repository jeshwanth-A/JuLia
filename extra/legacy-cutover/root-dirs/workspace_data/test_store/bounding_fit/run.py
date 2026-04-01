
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
