"""Checks and inventory for nominal contours before CAM preparation."""

import csv
import json

from shapely.geometry import Polygon, box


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
            cavity = Polygon(ring).buffer(-radius)
            if cavity.is_empty:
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
    for thickness in sorted({p["thickness_mm"] for p in placed}):
        parts = [p for p in placed if p["thickness_mm"] == thickness]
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
                "thickness_mm": thickness,
                "parts_count": len(parts),
                "utilization_percent": round(
                    sum(p["flat"].area for p in parts) / stock.area * 100, 2
                ),
                "min_clearance_mm": round(min(clearances), 5) if clearances else None,
            }
        )
    return {
        "version": 1,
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
