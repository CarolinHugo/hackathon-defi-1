"""Dimensioned SVG sheets and a PDF drawn from the same primitives, in mm."""

from xml.sax.saxutils import escape

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union


class Sheet:
    width, height = 297, 420

    def __init__(self):
        self.items = []

    def text(self, x, y, value, size=3, anchor="start"):
        self.items.append(("text", x, y, str(value), size, anchor))

    def line(self, x1, y1, x2, y2):
        self.items.append(("line", x1, y1, x2, y2))

    def shape(self, polygon):
        rings = [list(polygon.exterior.coords)] + [
            list(r.coords) for r in polygon.interiors
        ]
        self.items.append(("shape", rings))

    def dimension(self, x1, y1, x2, y2, label):
        self.items.append(("dimension", label))
        self.line(x1, y1, x2, y2)
        dx, dy = x2 - x1, y2 - y1
        length = max(float(np.hypot(dx, dy)), 1e-8)
        ux, uy = dx / length, dy / length
        for x, y, sign in [(x1, y1, 1), (x2, y2, -1)]:
            for side in (-1, 1):
                self.line(
                    x, y, x + sign * ux * 2 - uy * side, y + sign * uy * 2 + ux * side
                )
        if abs(dx) > abs(dy):
            self.text((x1 + x2) / 2, y1 - 2, label, 2.8, "middle")
        else:
            self.text(x1 + 3, (y1 + y2) / 2, label, 2.8)

    def svg(self):
        result = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}mm" height="{self.height}mm" viewBox="0 0 {self.width} {self.height}"><rect width="297" height="420" fill="white"/>'
        ]
        for item in self.items:
            kind, *args = item
            if kind == "text":
                x, y, text, size, anchor = args
                result.append(
                    f'<text x="{x:.4f}" y="{y:.4f}" font-family="sans-serif" font-size="{size}" text-anchor="{anchor}" fill="#27342d">{escape(text)}</text>'
                )
            elif kind == "line":
                x1, y1, x2, y2 = args
                result.append(
                    f'<line x1="{x1:.4f}" y1="{y1:.4f}" x2="{x2:.4f}" y2="{y2:.4f}" stroke="#4b584e" stroke-width=".22"/>'
                )
            elif kind == "shape":
                path = " ".join(
                    "M" + " L".join(f"{x:.4f},{y:.4f}" for x, y in ring) + " Z"
                    for ring in args[0]
                )
                result.append(
                    f'<path d="{path}" fill="#efe4d2" fill-rule="evenodd" stroke="#4b584e" stroke-width=".3"/>'
                )
            else:
                result.append(f'<g data-dimension="{escape(args[0])}"/>')
        return "\n".join(result + ["</svg>"])

    def pdf(self, canvas):
        from reportlab.lib.units import mm
        from reportlab.lib.colors import HexColor

        canvas.setStrokeColor(HexColor("#4b584e"))
        canvas.setLineWidth(0.22 * mm)
        for item in self.items:
            kind, *args = item
            if kind == "text":
                x, y, text, size, anchor = args
                canvas.setFillColor(HexColor("#27342d"))
                canvas.setFont("Helvetica", size * mm)
                draw = {
                    "start": canvas.drawString,
                    "middle": canvas.drawCentredString,
                    "end": canvas.drawRightString,
                }[anchor]
                draw(x * mm, (self.height - y) * mm, text)
            elif kind == "line":
                x1, y1, x2, y2 = args
                canvas.line(
                    x1 * mm, (self.height - y1) * mm, x2 * mm, (self.height - y2) * mm
                )
            elif kind == "shape":
                path = canvas.beginPath()
                for ring in args[0]:
                    path.moveTo(ring[0][0] * mm, (self.height - ring[0][1]) * mm)
                    for x, y in ring[1:]:
                        path.lineTo(x * mm, (self.height - y) * mm)
                    path.close()
                canvas.setFillColor(HexColor("#efe4d2"))
                canvas.drawPath(path, stroke=1, fill=1, fillMode=0)
        canvas.showPage()


def header(sheet, title, fingerprint, page):
    sheet.text(15, 18, title, 6)
    sheet.text(
        15, 26, "Dimensions en mm - contours nominaux sans compensation outil", 3
    )
    sheet.text(15, 405, f"Géométrie {fingerprint[:16]} - page {page}", 2.8)
    sheet.text(
        282, 412, "Dessin réduit - SVG/DXF de découpe à importer à 1:1", 2.8, "end"
    )


def polygons(shape):
    if shape.geom_type == "Polygon":
        return [shape]
    return [p for p in getattr(shape, "geoms", []) if p.geom_type == "Polygon"]


def dimensioned_shape(sheet, shape, x, y, width, height, x_label="", y_label=""):
    a, b, c, d = shape.bounds
    scale = min(width / max(c - a, 1e-6), height / max(d - b, 1e-6))
    for polygon in polygons(shape):
        drawing = affinity.affine_transform(
            polygon, [scale, 0, 0, -scale, x - a * scale, y + d * scale]
        )
        sheet.shape(drawing)
    right, bottom = x + (c - a) * scale, y + (d - b) * scale
    sheet.line(x, bottom, x, bottom + 10)
    sheet.line(right, bottom, right, bottom + 10)
    sheet.dimension(x, bottom + 8, right, bottom + 8, f"{x_label}{c - a:.2f} mm")
    sheet.line(right, y, right + 10, y)
    sheet.line(right, bottom, right + 10, bottom)
    sheet.dimension(right + 8, y, right + 8, bottom, f"{y_label}{d - b:.2f} mm")
    return scale


def overview(data, parameters, report):
    sheet = Sheet()
    header(sheet, "Plan de contrôle du meuble retenu", data["fingerprint"], 1)
    for name, axes, x, y in [
        ("Face", (0, 2), 18, 46),
        ("Profil", (1, 2), 158, 46),
        ("Dessus", (0, 1), 18, 248),
    ]:
        triangles = []
        for part in data["parts"]:
            points = np.asarray(part["vertices"])[:, axes]
            for face in part["faces"]:
                polygon = Polygon(points[face])
                if polygon.area > 1e-5:
                    triangles.append(polygon)
        shape = unary_union(triangles)
        sheet.text(x, y - 8, name, 4)
        scale = dimensioned_shape(
            sheet, shape, x, y, 100, 145 if name != "Dessus" else 115
        )
        sheet.text(x, y - 2, f"Échelle 1:{1 / scale:.2f}", 2.6)
    dims = data["spec"]["dimensions"]
    rows = [
        "Dimensions choisies",
        f"Largeur {dims['width']:g} mm",
        f"Profondeur {dims['depth']:g} mm",
        f"Hauteur {dims['height']:g} mm",
        f"Hauteur d’assise {dims['seat_height']:g} mm",
        f"Coque {dims['shell_thickness']:g} mm / {parameters.plies} plis",
        f"Flancs {dims['frame_thickness']:g} mm",
        "",
        "Préparation atelier",
        f"Fraise {parameters.tool_diameter:g} mm - espace {parameters.gap:g} mm",
        f"Panneau {parameters.stock_width:g} x {parameters.stock_height:g} mm",
        "Ouvertures conservées sur chaque pli.",
        "Aucune rotation des pièces au placement.",
        "Vérifier le sens du fil et le cintrage.",
        "Fixations : voir assembly-guide.html.",
    ]
    for i, line in enumerate(rows):
        sheet.text(158, 244 + i * 7, line, 3.1)
    blockers = sum(i["severity"] == "blocker" for i in report["issues"])
    warnings = len(report["issues"]) - blockers
    sheet.text(
        15,
        389,
        f"Bilan de découpe : {blockers} point(s) bloquant(s), {warnings} point(s) à contrôler en FAO.",
        3.1,
    )
    sheet.text(
        15,
        396,
        "Assemblage, moule, retour élastique et résistance à valider avec l’atelier.",
        3,
    )
    return sheet


def write_plans(data, parameters, placed, report, directory):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.units import mm

    sheets = [overview(data, parameters, report)]
    (directory / "technical-plan.svg").write_text(sheets[0].svg())
    inventory = {p["part_id"]: p for p in report["parts"]}
    for start in range(0, len(placed), 4):
        sheet = Sheet()
        header(
            sheet, "Nomenclature et pièces à plat", data["fingerprint"], len(sheets) + 1
        )
        for slot, part in enumerate(placed[start : start + 4]):
            x, y = 18 + (slot % 2) * 140, 50 + (slot // 2) * 180
            item = inventory[part["part_id"]]
            label = (
                ("Pli de coque " + part["name"].split("-")[-1])
                if part["name"].startswith("shell-ply")
                else ("Flanc gauche" if part["name"] == "frame-left" else "Flanc droit")
            )
            sheet.text(x, y - 12, f"{part['part_id']} - {label}", 4)
            sheet.text(
                x,
                y - 5,
                f"Épaisseur {part['thickness_mm']:g} mm - {item['holes']} ouverture(s)",
                3,
            )
            dimensioned_shape(sheet, part["flat"], x, y, 90, 125)
            sheet.text(
                x,
                y + 149,
                f"{part['part_id']} : {item['width_mm']:.2f} x {item['height_mm']:.2f} mm",
                3,
            )
            sheet.text(
                x, y + 156, "Quantité : 1 - orientation du développé conservée", 2.8
            )
        (directory / f"part-plan-{start // 4 + 1}.svg").write_text(sheet.svg())
        sheets.append(sheet)
    canvas = Canvas(
        str(directory / "technical-plan.pdf"), pagesize=(297 * mm, 420 * mm)
    )
    canvas.setTitle("Plan de contrôle et nomenclature")
    canvas.setAuthor("Hugo Carolin")
    for sheet in sheets:
        sheet.pdf(canvas)
    canvas.save()
