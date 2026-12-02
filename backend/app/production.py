"""Manufacturing artifacts derived only from the validated source geometry."""

import json
import shutil
from pathlib import Path
from typing import Literal
from xml.sax.saxutils import escape

import ezdxf
import numpy as np
import trimesh
from pydantic import Field, model_validator
from shapely import affinity
from shapely.geometry import Polygon

from .schemas import Input


class ProductionParameters(Input):
    stock_width: float = Field(gt=0, le=10000)
    stock_height: float = Field(gt=0, le=10000)
    tool_diameter: float = Field(gt=0, le=100)
    gap: float = Field(gt=0)
    bending: Literal["laminated"]
    plies: int = Field(ge=2, le=20)
    assembly_notes: str = Field(min_length=12, max_length=2000)

    @model_validator(mode="after")
    def cutter_fits_gap(self):
        if self.gap < self.tool_diameter:
            raise ValueError(
                "L’espace entre pièces doit être au moins égal au diamètre de la fraise."
            )
        return self


def place_parts(parts, parameters):
    margin = max(10, parameters.tool_diameter)
    gap = parameters.gap
    groups = {}
    for index, part in enumerate(parts, 1):
        # Share one nominal stock key through placement, checking and export.
        # Remove arithmetic noise far below the mesh's micrometre precision.
        key = f"{part['thickness_mm']:.12g}"
        part = {**part, "part_id": f"P{index:02d}", "stock_key": key}
        groups.setdefault(key, []).append(part)
    placed = []
    for thickness, items in groups.items():
        x = y = margin
        row_height = 0
        for part in sorted(
            items,
            key=lambda p: (
                Polygon(p["outline"]).bounds[3] - Polygon(p["outline"]).bounds[1]
            ),
            reverse=True,
        ):
            flat = Polygon(part["outline"], part["holes"])
            a, b, c, d = flat.bounds
            w, h = c - a, d - b
            if (
                w + 2 * margin > parameters.stock_width
                or h + 2 * margin > parameters.stock_height
            ):
                raise ValueError(f"La pièce {part['name']} dépasse le panneau choisi.")
            if x + w > parameters.stock_width - margin:
                x, y, row_height = margin, y + row_height + gap, 0
            if y + h > parameters.stock_height - margin:
                raise ValueError(
                    f"Le panneau de {thickness} mm est trop petit pour toutes ses pièces."
                )
            placed.append(
                {
                    **part,
                    "flat": affinity.translate(flat, x - a, y - b),
                    "placement": {"x_mm": x, "y_mm": y, "width_mm": w, "height_mm": h},
                }
            )
            x += w + gap
            row_height = max(row_height, h)
    return placed


def points(ring):
    return " ".join(f"{x:.5f},{y:.5f}" for x, y in ring.coords)


def vectors(placed, p, directory):
    for key in sorted({part["stock_key"] for part in placed}, key=float):
        label = f"{key}mm"
        doc = ezdxf.new("R2010")
        doc.units = 4
        for layer, color in [("CUT", 1), ("STOCK", 8), ("LABELS", 7)]:
            doc.layers.new(layer, dxfattribs={"color": color})
        space = doc.modelspace()
        space.add_lwpolyline(
            [
                (0, 0),
                (p.stock_width, 0),
                (p.stock_width, p.stock_height),
                (0, p.stock_height),
            ],
            close=True,
            dxfattribs={"layer": "STOCK"},
        )
        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{p.stock_width}mm" height="{p.stock_height}mm" viewBox="0 0 {p.stock_width} {p.stock_height}"><title>Contours nominaux · panneau {label}</title><g id="STOCK" fill="none" stroke="#aaa" stroke-width="0.3"><rect width="{p.stock_width}" height="{p.stock_height}"/></g><g id="CUT" transform="translate(0 {p.stock_height}) scale(1 -1)" fill="none" stroke="#c33" stroke-width="0.3">'
        ]
        labels = []
        for part in placed:
            if part["stock_key"] != key:
                continue
            flat = part["flat"]
            svg.append(
                f'<g id="{part["name"]}" data-part-id="{part["part_id"]}"><title>{part["part_id"]} · {escape(part["name"])}</title>'
            )
            anchor = flat.representative_point()
            space.add_text(
                part["part_id"],
                dxfattribs={
                    "layer": "LABELS",
                    "height": 4,
                    "insert": (anchor.x, anchor.y),
                },
            )
            labels.append(
                f'<text x="{anchor.x:.4f}" y="{p.stock_height - anchor.y:.4f}" font-family="sans-serif" font-size="16" fill="#27342d">{part["part_id"]}</text>'
            )
            for ring in [flat.exterior, *flat.interiors]:
                svg.append(f'<polygon points="{points(ring)}"/>')
                space.add_lwpolyline(
                    list(ring.coords)[:-1], close=True, dxfattribs={"layer": "CUT"}
                )
            svg.append("</g>")
        svg.append("</g></svg>")
        content = "\n".join(svg)
        (directory / f"cutting-{label}.svg").write_text(content)
        bounds = np.asarray(
            [part["flat"].bounds for part in placed if part["stock_key"] == key]
        )
        padding = max(12, p.tool_diameter * 2)
        x0 = max(0, bounds[:, 0].min() - padding)
        y0 = max(0, p.stock_height - bounds[:, 3].max() - padding)
        x1 = min(p.stock_width, bounds[:, 2].max() + padding)
        y1 = min(p.stock_height, p.stock_height - bounds[:, 1].min() + padding)
        (directory / f"cutting-{label}-preview.svg").write_text(
            content.replace(
                f'width="{p.stock_width}mm" height="{p.stock_height}mm" viewBox="0 0 {p.stock_width} {p.stock_height}"',
                f'width="{x1 - x0}mm" height="{y1 - y0}mm" viewBox="{x0} {y0} {x1 - x0} {y1 - y0}"',
                1,
            )
            .replace("</svg>", '<g id="LABELS">' + "".join(labels) + "</g></svg>")
            .replace('stroke-width="0.3"', 'stroke-width="1"')
            .replace("<polygon ", '<polygon vector-effect="non-scaling-stroke" ')
        )
        doc.saveas(directory / f"cutting-{label}.dxf")


def generate_production(
    mesh_path: Path,
    parameters: ProductionParameters,
    directory: Path,
    visible_dimensions=None,
    model_path=None,
):
    directory.mkdir(parents=True, exist_ok=True)
    data = json.loads(mesh_path.read_text())
    d = data["spec"]["dimensions"]
    from .source_geometry import SourceGeometry, build_source_model, validate_contacts

    validate_contacts(build_source_model(SourceGeometry.model_validate(data["spec"])))
    profile = np.asarray(data["profile_y_z_mm"])
    arcs = np.asarray(data["profile_arc_mm"])
    tangent = np.gradient(profile, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normals = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    cutting_parts = []
    for part in data["parts"]:
        count = parameters.plies if part["name"] == "shell" else 1
        for index in range(count):
            offset = (
                -d["shell_thickness"] / 2
                + (index + 0.5) * d["shell_thickness"] / parameters.plies
                if count > 1
                else 0
            )
            layer_profile = profile + normals * offset
            layer_arcs = np.r_[
                0, np.cumsum(np.linalg.norm(np.diff(layer_profile, axis=0), axis=1))
            ]

            def develop(ring):
                return [(x, float(np.interp(s, arcs, layer_arcs))) for x, s in ring]

            cutting_parts.append(
                {
                    **part,
                    "outline": develop(part["outline"])
                    if count > 1
                    else part["outline"],
                    "holes": [develop(hole) for hole in part["holes"]]
                    if count > 1
                    else part["holes"],
                    "ply_center_offset_mm": offset,
                    "name": f"{part['name']}-ply-{index + 1}"
                    if count > 1
                    else part["name"],
                    "thickness_mm": d["shell_thickness"] / parameters.plies
                    if count > 1
                    else part["thickness_mm"],
                }
            )
    placed = place_parts(cutting_parts, parameters)
    from .manufacturing import manufacturing_report, write_manufacturing_files

    report = manufacturing_report(placed, parameters)
    report["geometry_fingerprint"] = data["fingerprint"]
    write_manufacturing_files(report, directory)
    vectors(placed, parameters, directory)
    shutil.copyfile(
        model_path or mesh_path.parent / "model.glb", directory / "model.glb"
    )
    solids = []
    from build123d import Wire, Face, Shell, Solid, Compound, export_step

    for part in data["parts"]:
        mesh = trimesh.Trimesh(
            vertices=part["vertices"], faces=part["faces"], process=False
        )
        if not mesh.is_volume:
            raise ValueError("Un volume du modèle n’est pas fermé.")
        mesh.export(directory / (part["name"] + ".stl"))
        faces = [
            Face(Wire.make_polygon([part["vertices"][i] for i in tri]))
            for tri in part["faces"]
        ]
        solid = Solid(Shell(faces), label=part["name"])
        if not solid.is_valid:
            raise ValueError("Conversion STEP invalide pour " + part["name"])
        solids.append(solid)
    export_step(Compound(children=solids), directory / "model.step")
    bounds = np.asarray([v for part in data["parts"] for v in part["vertices"]])
    actual = (bounds.max(axis=0) - bounds.min(axis=0)).tolist()
    metadata = {
        "source_asset_id": data["source_asset_id"],
        "geometry_fingerprint": data["fingerprint"],
        "units": "mm",
        "dimensions": d,
        "actual_bounds_width_depth_height_mm": actual,
        "construction": parameters.model_dump(),
        "visible_dimensions": visible_dimensions or [],
        "dimension_origin": "User-entered or explicitly adopted; no inferred sketch dimensions.",
        "parts": [
            {
                "part_id": part["part_id"],
                "stock_key": part["stock_key"],
                "name": part["name"],
                "thickness_mm": part["thickness_mm"],
                "ply_center_offset_mm": part["ply_center_offset_mm"],
                **part["placement"],
            }
            for part in placed
        ],
        "profile_y_z_mm": data["profile_y_z_mm"],
        "manufacturing": report,
        "limitations": [
            "STEP is a faceted solid of the same mesh, not a smooth NURBS model.",
            "Singly curved shell; each lamination ply is developed on its own centerline. Springback and glue thickness must be calibrated in the workshop.",
            "Nominal CUT contours. No G-code, tool compensation, automatic drilling or structural certification.",
        ],
    }
    (directory / "parameters.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2)
    )
    from .production_plans import write_plans

    write_plans(data, parameters, placed, report, directory)
    guide = f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Guide d’assemblage</title><style>body{{font:16px system-ui;max-width:850px;margin:50px auto;line-height:1.6;padding:20px}}h1{{font-size:30px}}pre{{white-space:pre-wrap}}</style><h1>Du tracé au montage</h1><p>Modèle lié au croquis {escape(data["source_asset_id"])}. Empreinte : {data["fingerprint"]}.</p><ol><li>Contrôler le modèle STEP/GLB et le plan coté, le matériau, le fil du bois et les rayons de la fraise. Faire une simulation FAO et un essai à échelle réduite.</li><li>Découper {parameters.plies} plis repérés de coque, développés chacun à leur rayon, de {d["shell_thickness"] / parameters.plies:g} mm et les deux flancs de {d["frame_thickness"]:g} mm. Les ouvertures sont incluses dans le calque CUT. Aucune compensation outil n’est appliquée.</li><li>Préparer le moule de cintrage d’après le profil Y/Z fourni dans parameters.json. Vérifier la capacité de cintrage des plis, le rayon minimal et la colle avec l’atelier. Lameller-coller la coque jusqu’à {d["shell_thickness"]:g} mm selon le procédé retenu ; calibrer le retour élastique sur un essai.</li><li>Mettre la coque et les flancs en position à l’aide du modèle 3D. Vérifier les contacts, l’assise, l’équerrage, puis préparer les fixations selon votre choix ci-dessous. Les emplacements de perçage restent à définir en atelier.</li><li>Monter à blanc, vérifier les appuis et les jeux, finir le bois et contrôler la stabilité ainsi que la résistance avant usage.</li></ol><h2>Assemblage choisi</h2><pre>{escape(parameters.assembly_notes)}</pre><p>Le STEP contient les mêmes volumes facettés que les rendus. Les contours sont nominaux, sans parcours machine.</p></html>"""
    (directory / "assembly-guide.html").write_text(guide)
    return {
        "files": sorted(p.name for p in directory.iterdir()),
        "metadata": metadata,
        "source_geometry_fingerprint": data["fingerprint"],
    }
