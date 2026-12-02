"""Checks and inventory for nominal contours before CAM preparation."""

import csv
import json

import numpy as np
from shapely import maximum_inscribed_circle
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union


def narrow_slot_span(hole, diameter):
    """Find sustained opposed sides, rather than a local corner left by a tool."""
    points = np.asarray(hole.simplify(1e-5, preserve_topology=True).exterior.coords)
    segments = []
    for a, b in zip(points[:-1], points[1:]):
        length = np.linalg.norm(b - a)
        if length > 1e-8:
            segments.append((a, b, (b - a) / length, length))
    medial = []
    inside = hole.buffer(1e-6)
    for i, (a, b, u, length) in enumerate(segments):
        for j in range(i + 2, len(segments)):
            if i == 0 and j == len(segments) - 1:
                continue
            c, d, v, _ = segments[j]
            dot = u @ v
            if dot > -0.985:
                continue
            lo, hi = sorted(((c - a) @ u, (d - a) @ u))
            lo, hi = max(0, lo), min(length, hi)
            if hi - lo < diameter * 0.05:
                continue
            centers = []
            for t in (lo, (lo + hi) / 2, hi):
                first = a + t * u
                second = c + v * ((first - c) @ u / dot)
                if np.linalg.norm(
                    second - first
                ) >= diameter - 1e-6 or not inside.covers(LineString([first, second])):
                    break
                centers.append((first + second) / 2)
            if len(centers) == 3:
                medial.append(LineString(centers))
    if not medial:
        return 0
    padding = diameter * 0.02
    corridors = unary_union([line.buffer(padding) for line in medial])
    groups = [corridors] if corridors.geom_type == "Polygon" else list(corridors.geoms)
    span = max(
        float(np.hypot(p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1]))
        - 2 * padding
        for p in groups
    )
    return span if span >= diameter else 0


def manufacturing_report(placed, parameters):
    radius = parameters.tool_diameter / 2
    issues, inventory, sheets = [], [], []

    def issue(severity, code, part, message, **values):
        issues.append(
            {
                "severity": severity,
                "code": code,
                "part_id": part["part_id"],
                "message": message,
                **values,
            }
        )

    stock = box(0, 0, parameters.stock_width, parameters.stock_height)
    for part in placed:
        flat = part["flat"]
        label = part["part_id"]
        a, b, c, d = flat.bounds
        inventory.append(
            {
                "part_id": label,
                "name": part["name"],
                "thickness_mm": part["thickness_mm"],
                "width_mm": round(c - a, 5),
                "height_mm": round(d - b, 5),
                "area_mm2": round(flat.area, 5),
                "holes": len(flat.interiors),
            }
        )
        if not flat.is_valid or flat.is_empty or flat.area <= 0:
            issue(
                "blocker",
                "invalid_contour",
                part,
                f"{label} : le contour est croisé ou vide.",
            )
            continue
        if not stock.buffer(1e-6).covers(flat.buffer(radius)):
            issue(
                "blocker",
                "stock_bounds",
                part,
                f"{label} : le passage de la fraise dépasse le panneau.",
            )
        inaccessible = False
        for index, ring in enumerate(flat.interiors, 1):
            hole = Polygon(ring)
            # GEOS can return a tiny inverted offset after a convex hole has
            # vanished. Require a real circular-tool clearance witness first.
            clearance = maximum_inscribed_circle(hole, tolerance=0.0001).length
            cavity = hole.buffer(-radius)
            if clearance < radius - 1e-6 or cavity.is_empty:
                inaccessible = True
                issue(
                    "blocker",
                    "inaccessible_hole",
                    part,
                    f"{label} : ouverture {index} trop étroite pour la fraise de {parameters.tool_diameter:g} mm.",
                )
            elif cavity.geom_type != "Polygon":
                inaccessible = True
                issue(
                    "blocker",
                    "disconnected_hole",
                    part,
                    f"{label} : le passage de l’ouverture {index} est trop étroit pour cette fraise.",
                )
            else:
                slot = narrow_slot_span(hole, parameters.tool_diameter)
                if slot:
                    inaccessible = True
                    issue(
                        "blocker",
                        "narrow_hole_slot",
                        part,
                        f"{label} : un passage de l’ouverture {index} reste plus étroit que la fraise sur environ {slot:.2f} mm.",
                    )
        if not inaccessible:
            # Closing the solid estimates the material left in inside corners
            # by a circular cutter. This is diagnostic; never alter CUT paths.
            reachable = flat.buffer(radius).buffer(-radius)
            deviation = flat.boundary.hausdorff_distance(reachable.boundary)
            if deviation > 0.25:
                issue(
                    "warning",
                    "internal_radius",
                    part,
                    f"{label} : rayons intérieurs à contrôler en FAO (écart estimé {deviation:.2f} mm).",
                    deviation_mm=round(deviation, 3),
                )
    for key in sorted({p["stock_key"] for p in placed}, key=float):
        parts = [p for p in placed if p["stock_key"] == key]
        clearances = []
        for i, first in enumerate(parts):
            for second in parts[i + 1 :]:
                clearance = first["flat"].distance(second["flat"])
                clearances.append(clearance)
                if clearance < parameters.gap - 1e-6:
                    issue(
                        "blocker",
                        "part_clearance",
                        first,
                        f"{first['part_id']} / {second['part_id']} : espace inférieur aux {parameters.gap:g} mm choisis.",
                    )
        sheets.append(
            {
                "thickness_mm": float(key),
                "parts_count": len(parts),
                "utilization_percent": round(
                    sum(p["flat"].area for p in parts) / stock.area * 100, 2
                ),
                "min_clearance_mm": round(min(clearances), 5) if clearances else None,
            }
        )
    return {
        "version": 2,
        "ready": not any(i["severity"] == "blocker" for i in issues),
        "tool_diameter_mm": parameters.tool_diameter,
        "gap_mm": parameters.gap,
        "radius_warning_threshold_mm": 0.25,
        "parts_count": len(placed),
        "parts": inventory,
        "sheets": sheets,
        "issues": issues,
    }


def write_manufacturing_files(report, directory):
    (directory / "manufacturing-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2)
    )
    with (directory / "cut-list.csv").open("w", newline="", encoding="utf-8") as file:
        fields = [
            "part_id",
            "name",
            "thickness_mm",
            "width_mm",
            "height_mm",
            "area_mm2",
            "holes",
        ]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["parts"])
