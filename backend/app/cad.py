import json
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from xml.sax.saxutils import escape

from build123d import (
    Align,
    Circle,
    Color,
    Compound,
    ExportDXF,
    ExportSVG,
    Plane,
    Polygon,
    Pos,
    Rectangle,
    Unit,
    extrude,
    fillet,
    export_gltf,
    export_step,
)
from pydantic import Field, model_validator

from .schemas import Input


class ChairParameters(Input):
    template: Literal["panel-chair-v1"]
    height: float = Field(gt=0)
    width: float = Field(gt=0)
    depth: float = Field(gt=0)
    thickness: float = Field(gt=0)
    seatHeight: float = Field(gt=0)
    railWidth: float = Field(gt=0)
    screwDiameter: float = Field(default=0, ge=0)
    clearance: float = Field(default=0, ge=0)
    toolDiameter: float = Field(gt=0)
    stockWidth: float = Field(gt=0)
    stockHeight: float = Field(gt=0)
    assembly: Literal["screws", "manual"]

    @model_validator(mode="after")
    def valid_geometry(self):
        t, r = self.thickness, self.railWidth
        if not 3 * t < self.seatHeight < self.height - 2 * t:
            raise ValueError(
                "La hauteur d’assise doit laisser de la place aux pieds et au dossier."
            )
        if t * 4 >= min(self.width, self.depth) or not 2 * t < r < min(
            self.depth / 2, self.seatHeight / 2, self.height - self.seatHeight
        ):
            raise ValueError(
                "L’épaisseur et la largeur des montants sont incompatibles avec les dimensions de la chaise."
            )
        if self.toolDiameter >= min(r - 2 * t, self.depth - 2 * r):
            raise ValueError(
                "La fraise est trop grande pour les angles rentrants de ce gabarit."
            )
        if self.assembly == "screws" and (
            self.screwDiameter <= 0 or self.screwDiameter + self.clearance >= t
        ):
            raise ValueError(
                "Le diamètre de passage des vis doit être inférieur à l’épaisseur."
            )
        if self.assembly == "screws":
            positions = drill_positions(self)
            diameter = self.screwDiameter + self.clearance
            if any(
                math.dist(a, b) <= diameter
                for i, a in enumerate(positions)
                for b in positions[i + 1 :]
            ):
                raise ValueError(
                    "Les perçages se touchent ou se chevauchent. Augmentez l’espace entre leurs centres."
                )
        return self


@dataclass
class ChairPart:
    name: str
    flat: object
    solid: object


def side_points(p):
    d, h, s, r = p.depth, p.height, p.seatHeight, p.railWidth
    return [
        (0, 0),
        (r, 0),
        (r, s - r),
        (d - r, s - r),
        (d - r, 0),
        (d, 0),
        (d, h),
        (d - r, h),
        (d - r, s),
        (0, s),
    ]


def drill_positions(p):
    if p.assembly != "screws":
        return []
    return [
        (p.railWidth / 2, p.seatHeight - p.thickness / 2),
        (p.depth - p.railWidth / 2, p.seatHeight - p.thickness / 2),
        (p.depth - p.thickness / 2, p.seatHeight + p.railWidth / 2),
        (p.depth - p.thickness / 2, p.height - p.railWidth / 2),
        (p.thickness / 2, p.seatHeight - p.railWidth / 2),
    ]


def build_chair(p: ChairParameters):
    t, w, d, h, s, r = (
        p.thickness,
        p.width,
        p.depth,
        p.height,
        p.seatHeight,
        p.railWidth,
    )
    profile = Polygon(*side_points(p), align=None)
    corners = [
        v
        for v in profile.vertices()
        if abs(v.Y - (s - r)) < 1e-6
        or (abs(v.X - (d - r)) < 1e-6 and abs(v.Y - s) < 1e-6)
    ]
    profile = fillet(corners, radius=p.toolDiameter / 2)
    for y, z in drill_positions(p):
        profile = profile - Pos(y, z) * Circle((p.screwDiameter + p.clearance) / 2)
    inner = w - 2 * t
    seat_flat = Rectangle(inner, d - t, align=(Align.MIN, Align.MIN))
    back_flat = Rectangle(inner, h - s, align=(Align.MIN, Align.MIN))
    brace_flat = Rectangle(inner, r - t, align=(Align.MIN, Align.MIN))
    left = Plane.YZ.location * extrude(profile, amount=t)
    right = Pos(w - t, 0, 0) * (Plane.YZ.location * extrude(profile, amount=t))
    seat = Pos(t, 0, s - t) * extrude(seat_flat, amount=t)
    # XZ has normal -Y. Extrude toward the front of the chair from the rear face.
    back = Pos(t, d, s) * (Plane.XZ.location * extrude(back_flat, amount=t))
    brace = Pos(t, t, s - r) * (Plane.XZ.location * extrude(brace_flat, amount=t))
    parts = [
        ChairPart("side-left", profile, left),
        ChairPart("side-right", profile, right),
        ChairPart("seat", seat_flat, seat),
        ChairPart("back", back_flat, back),
        ChairPart("front-brace", brace_flat, brace),
    ]
    for part in parts:
        part.solid.label = part.name
        part.solid.color = Color("burlywood")
        if not part.solid.is_valid:
            raise ValueError(f"Géométrie invalide pour {part.name}.")
    return Compound(
        label="Parametric panel chair", children=[p.solid for p in parts]
    ), parts


def layout_parts(parts, p):
    margin = max(10, p.toolDiameter)
    gap = max(12, p.toolDiameter * 2 + p.clearance)
    x, y, row_height = margin, margin, 0
    placed = []
    for part in sorted(
        parts, key=lambda part: part.flat.bounding_box().size.Y, reverse=True
    ):
        bounds = part.flat.bounding_box()
        width, height = bounds.size.X, bounds.size.Y
        if width + 2 * margin > p.stockWidth or height + 2 * margin > p.stockHeight:
            raise ValueError(
                "Une pièce dépasse le panneau choisi. Augmentez ses dimensions."
            )
        if x + width > p.stockWidth - margin:
            x, y, row_height = margin, y + row_height + gap, 0
        if y + height > p.stockHeight - margin:
            raise ValueError(
                "Le panneau est trop petit pour toutes les pièces. Choisissez un panneau plus grand."
            )
        flat = Pos(x - bounds.min.X, y - bounds.min.Y) * part.flat
        placed.append(
            (part, flat, {"x_mm": x, "y_mm": y, "width_mm": width, "height_mm": height})
        )
        x += width + gap
        row_height = max(row_height, height)
    return placed


def technical_plan(p, parts):
    scale = min(160 / p.height, 110 / p.width, 110 / p.depth)
    t, w, d, h, s = p.thickness, p.width, p.depth, p.height, p.seatHeight
    number = lambda n: f"{n:g}"
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="420mm" viewBox="0 0 297 420"><rect width="297" height="420" fill="white"/><g fill="#242824" font-family="sans-serif">',
        '<text x="18" y="18" font-size="7">Chaise en panneaux · plan de contrôle</text>',
        '<text x="18" y="27" font-size="3.5">Gabarit paramétrique indépendant du croquis Atto · unités mm</text>',
    ]

    # Dimensioned orthographic control views. Exact routed contours are separate.
    def rect(x, y, width, height):
        return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="none" stroke="#343d38" stroke-width="0.35"/>'

    x, y = 20, 45
    lines.extend(
        [
            f'<text x="{x}" y="{y - 6}" font-size="4">Face · {number(w)} × {number(h)}</text>',
            rect(x, y, t * scale, h * scale),
            rect(x + (w - t) * scale, y, t * scale, h * scale),
            rect(x + t * scale, y, (w - 2 * t) * scale, (h - s) * scale),
            rect(x + t * scale, y + (h - s) * scale, (w - 2 * t) * scale, t * scale),
            rect(
                x + t * scale,
                y + (h - s + t) * scale,
                (w - 2 * t) * scale,
                (p.railWidth - t) * scale,
            ),
        ]
    )
    x = 165
    points = " ".join(
        f"{x + a * scale},{y + (h - b) * scale}" for a, b in side_points(p)
    )
    lines.extend(
        [
            f'<text x="{x}" y="{y - 6}" font-size="4">Profil · {number(d)} × {number(h)}</text>',
            f'<polygon points="{points}" fill="none" stroke="#343d38" stroke-width="0.35"/>',
        ]
    )
    lines.extend(
        [
            f'<text x="20" y="238" font-size="4">Dessus · {number(w)} × {number(d)}</text>',
            rect(20, 245, w * scale, d * scale),
        ]
    )
    rows = [
        "Nomenclature · 5 pièces",
        f"Panneau {number(p.stockWidth)} × {number(p.stockHeight)}",
        f"Épaisseur {number(t)} mm",
        f"Assise à {number(s)} mm",
        f"Montants {number(p.railWidth)} mm",
        f"Fraise Ø {number(p.toolDiameter)} mm",
        f"Assemblage {'vissé' if p.assembly == 'screws' else 'à définir'}",
    ]
    rows += [f"{part.name} · 1 pièce" for part in parts]
    if p.assembly == "screws":
        rows += [
            f"5 perçages par flanc Ø {number(p.screwDiameter + p.clearance)}",
            "Perçages à réaliser avec outil dédié",
            "Avant-trous sur chants à préparer au montage",
        ]
    for i, line in enumerate(rows):
        lines.append(
            f'<text x="155" y="{246 + i * 6}" font-size="3.3">{escape(line)}</text>'
        )
    lines.extend(
        [
            '<text x="18" y="385" font-size="3.5">Contrôler matériau, sens du fil, assemblages et résistance avant fabrication.</text>',
            '<text x="18" y="392" font-size="3.5">Contours nominaux à préparer en FAO. Compensation outil et trajectoires à définir.</text>',
            '<text x="18" y="399" font-size="3.5">Les angles rentrants du flanc ont un rayon égal au rayon de la fraise.</text>',
            "</g></svg>",
        ]
    )
    return "\n".join(lines)


def generate_cad(p: ChairParameters, directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    model, parts = build_chair(p)
    placed = layout_parts(parts, p)
    export_step(model, directory / "chair.step", unit=Unit.MM)
    export_gltf(model, directory / "chair.glb", binary=True, unit=Unit.MM)
    svg = ExportSVG(unit=Unit.MM, margin=0, line_weight=0.2)
    svg.add_layer("CUT", line_color="red", fill_color=None)
    svg.add_layer("DRILL", line_color="blue", fill_color=None)
    svg.add_layer("STOCK", line_color="gray", fill_color=None)
    dxf = ExportDXF(unit=Unit.MM)
    dxf.add_layer("CUT")
    dxf.add_layer("DRILL")
    dxf.add_layer("STOCK")
    stock = (
        Rectangle(p.stockWidth, p.stockHeight, align=(Align.MIN, Align.MIN))
        .faces()[0]
        .outer_wire()
    )
    svg.add_shape(stock, layer="STOCK")
    dxf.add_shape(stock, layer="STOCK")
    for part, flat, _ in placed:
        face = flat.faces()[0]
        svg.add_shape(face.outer_wire(), layer="CUT")
        dxf.add_shape(face.outer_wire(), layer="CUT")
        for hole in face.inner_wires():
            svg.add_shape(hole, layer="DRILL")
            dxf.add_shape(hole, layer="DRILL")
    svg.write(directory / "cutting.svg")
    preview = ET.parse(directory / "cutting.svg")
    for element in preview.iter():
        if element.tag.endswith(("path", "polyline", "line", "circle")):
            element.set("vector-effect", "non-scaling-stroke")
            element.set("stroke-width", "1")
    preview.write(directory / "cutting-preview.svg", encoding="unicode")
    dxf.write(directory / "cutting.dxf")
    metadata = {
        "template": "Chaise en panneaux droits, gabarit paramétrique de prototype",
        "units": "mm",
        "parameters": p.model_dump(),
        "parts": [
            {"name": part.name, "quantity": 1, **layout} for part, _, layout in placed
        ],
        "side_drills_y_z_mm": drill_positions(p),
        "assumptions": [
            "Gabarit indépendant de la coque courbe Atto",
            "Résistance et assemblage à contrôler par le designer",
            "Sens du fil à vérifier",
            "Contours nominaux, compensation et parcours à préparer en FAO",
            "Calque DRILL à percer avec un outil adapté",
            "Avant-trous sur chants et quincaillerie à définir au montage",
        ],
    }
    (directory / "parameters.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2)
    )
    (directory / "technical-plan.svg").write_text(technical_plan(p, parts))
    return {
        "files": [
            "chair.step",
            "chair.glb",
            "cutting.svg",
            "cutting-preview.svg",
            "cutting.dxf",
            "parameters.json",
            "technical-plan.svg",
        ],
        "metadata": metadata,
    }
