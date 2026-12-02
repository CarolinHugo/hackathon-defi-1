"""One editable source trace feeds the product views and manufacturing geometry."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import trimesh
from pydantic import Field, model_validator
from scipy.interpolate import PchipInterpolator
from shapely.geometry import LineString, Polygon, box
from shapely import affinity

from .schemas import Input

GROUPS = {
    "back_quad": 4,
    "back_outline": 6,
    "hole_outline": 0,
    "seat_quad": 4,
    "seat_outline": 6,
    "frame_quad": 4,
    "shell_profile": 4,
    "frame_path": 4,
}


class GeometryDimensions(Input):
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    depth: float = Field(gt=0)
    seat_height: float = Field(gt=0)
    shell_thickness: float = Field(gt=0)
    frame_thickness: float = Field(gt=0)
    frame_width: float = Field(gt=0)
    frame_inset: float = Field(ge=0)

    @model_validator(mode="after")
    def dimensions_fit(self):
        if self.height <= self.seat_height + self.shell_thickness * 3:
            raise ValueError("La hauteur totale doit laisser la place au dossier.")
        if (
            self.frame_width >= min(self.depth / 3, self.seat_height / 3)
            or self.shell_thickness >= self.seat_height / 8
        ):
            raise ValueError(
                "L’épaisseur de coque ou la largeur du piètement est incompatible avec l’encombrement."
            )
        if 2 * (self.frame_inset + self.frame_thickness) >= self.width:
            raise ValueError(
                "Les deux flancs doivent rester à l’intérieur de la largeur de la chaise."
            )
        return self


class SourceGeometry(Input):
    source_asset_id: str
    traces: dict[str, list[tuple[float, float]]]
    dimensions: GeometryDimensions


def geometry_fingerprint(spec):
    return hashlib.sha256(
        json.dumps(spec.model_dump(), sort_keys=True).encode()
    ).hexdigest()


def validate_traces(traces):
    if set(traces) != set(GROUPS):
        raise ValueError(
            "Complétez les contours de coque, le profil et le chemin du piètement sur le croquis."
        )
    for key, minimum in GROUPS.items():
        points = np.asarray(traces[key], dtype=float)
        if key == "hole_outline" and len(points) == 0:
            continue
        required = 4 if key.endswith("_quad") else max(3, minimum)
        if (
            len(points) < required
            or len(points) > 64
            or points.shape[1:] != (2,)
            or not np.isfinite(points).all()
            or np.any(points < 0)
            or np.any(points > 1)
        ):
            raise ValueError(
                f"Tracé {key} invalide. Placez les points dans le croquis."
            )
        if key.endswith("_quad") and len(points) != 4:
            raise ValueError("Un plan de perspective possède exactement quatre coins.")
        if key.endswith(("_quad", "_outline")):
            polygon = Polygon(points)
            if not polygon.is_valid or polygon.area < 0.00001:
                raise ValueError(f"Le contour {key} est croisé ou trop petit.")
        elif np.min(np.linalg.norm(np.diff(points, axis=0), axis=1)) < 0.00001:
            raise ValueError("Deux points successifs du profil se confondent.")


def projective(points, source, target):
    rows, values = [], []
    for (x, y), (u, v) in zip(source, target):
        rows.extend(
            ([x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y])
        )
        values.extend((u, v))
    try:
        h = np.append(np.linalg.solve(np.asarray(rows), np.asarray(values)), 1).reshape(
            3, 3
        )
    except np.linalg.LinAlgError:
        raise ValueError(
            "Les quatre coins du plan de perspective sont dégénérés."
        ) from None
    homogeneous = np.column_stack((points, np.ones(len(points)))) @ h.T
    if np.any(np.abs(homogeneous[:, 2]) < 1e-6):
        raise ValueError("Le tracé traverse l’horizon du plan de perspective.")
    return homogeneous[:, :2] / homogeneous[:, 2, None]


def smooth_path(points, count=96):
    points = np.asarray(points, dtype=float)
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if np.any(steps < 0.001):
        raise ValueError("Le profil contient des points confondus.")
    time = np.concatenate(([0], np.cumsum(steps)))
    return PchipInterpolator(time, points, axis=0)(np.linspace(0, time[-1], count))


def side_coordinates(points, source, target):
    # Freehand perspective is not an exact projective plane. An affine fit avoids
    # sending the tall backrest toward the horizon outside the four leg markers.
    coefficients, _, rank, _ = np.linalg.lstsq(
        np.column_stack((source, np.ones(4))), target, rcond=None
    )
    if rank < 3:
        raise ValueError("Les repères du flanc sont alignés.")
    return np.column_stack((points, np.ones(len(points)))) @ coefficients


@dataclass
class SourcePart:
    name: str
    mesh: trimesh.Trimesh
    flat: Polygon
    thickness: float


@dataclass
class SourceModel:
    parts: list[SourcePart]
    profile: np.ndarray
    arc_lengths: np.ndarray

    @property
    def bounds(self):
        bounds = np.asarray([part.mesh.bounds for part in self.parts])
        return np.asarray([bounds[:, 0].min(axis=0), bounds[:, 1].max(axis=0)])


def interval(polygon, value, width):
    lo, hi = polygon.bounds[1], polygon.bounds[3]
    value = np.clip(value, lo + 1e-7, hi - 1e-7)
    line = polygon.intersection(LineString([(-width * 2, value), (width * 2, value)]))
    if line.geom_type == "MultiLineString":
        sections = sorted(line.geoms, key=lambda section: section.length, reverse=True)
        # Ignore tiny isolated pen-stroke spurs, never bridge separate body sections.
        if sum(section.length for section in sections[1:]) <= width * 0.05:
            line = sections[0]
    if line.is_empty or line.geom_type != "LineString":
        raise ValueError(
            "Le contour doit décrire une coque continue, sans branches latérales."
        )
    return line.bounds[0], line.bounds[2]


def bend_flat_polygon(flat, profile, arcs, thickness):
    """Triangulate longitudinal strips before bending, retaining the drawn opening."""
    vertices, faces, lookup = [], [], {}

    def vertex(point):
        key = tuple(np.round(point, 6))
        if key not in lookup:
            lookup[key] = len(vertices)
            vertices.append(key)
        return lookup[key]

    for a, b in zip(arcs[:-1], arcs[1:]):
        strip = flat.intersection(box(flat.bounds[0] - 1, a, flat.bounds[2] + 1, b))
        polygons = (
            [strip]
            if strip.geom_type == "Polygon"
            else list(getattr(strip, "geoms", []))
        )
        for polygon in polygons:
            if polygon.geom_type != "Polygon" or polygon.area < 1e-7:
                continue
            uv, triangles = trimesh.creation.triangulate_polygon(
                polygon, engine="earcut"
            )
            indices = [vertex(point) for point in uv]
            faces.extend([[indices[i] for i in tri] for tri in triangles])
    if not faces:
        raise ValueError("La coque tracée ne contient pas de surface exploitable.")
    uv = np.asarray(vertices)
    tangent = np.gradient(profile, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    y = np.interp(uv[:, 1], arcs, profile[:, 0])
    z = np.interp(uv[:, 1], arcs, profile[:, 1])
    ny = np.interp(uv[:, 1], arcs, normal[:, 0])
    nz = np.interp(uv[:, 1], arcs, normal[:, 1])
    top = np.column_stack((uv[:, 0], y + ny * thickness / 2, z + nz * thickness / 2))
    bottom = np.column_stack((uv[:, 0], y - ny * thickness / 2, z - nz * thickness / 2))
    n = len(uv)
    triangles = list(faces) + [[c + n, b + n, a + n] for a, b, c in faces]
    edges = {}
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            key = tuple(sorted((u, v)))
            edges.setdefault(key, []).append((u, v))
    for values in edges.values():
        if len(values) == 1:
            a, b = values[0]
            triangles.extend(([a, a + n, b + n], [a, b + n, b]))
    mesh = trimesh.Trimesh(
        vertices=np.vstack((top, bottom)), faces=triangles, process=True
    )
    mesh.fix_normals(multibody=True)
    if not mesh.is_watertight or mesh.volume <= 0:
        raise ValueError(
            "Le tracé produit une coque ouverte. Corrigez le contour et l’ouverture."
        )
    return mesh


def frame_polygon(spec):
    d, t = spec.dimensions, spec.traces
    margin = d.frame_width / 2
    frame_top = d.seat_height - d.shell_thickness - d.frame_width / 2
    frame_plane = [
        [margin, frame_top],
        [d.depth - margin, frame_top],
        [d.depth - margin, 0],
        [margin, 0],
    ]
    path = smooth_path(
        side_coordinates(t["frame_path"], t["frame_quad"], frame_plane), count=64
    )
    path[:, 0] = margin + (path[:, 0] - path[:, 0].min()) / max(
        np.ptp(path[:, 0]), 1
    ) * (d.depth - 2 * margin)
    path[:, 1] -= np.linspace(path[0, 1], path[-1, 1], len(path))
    frame_flat = (
        LineString(path)
        .buffer(d.frame_width / 2, cap_style="round", join_style="round")
        .intersection(box(-d.depth, 0, d.depth * 2, d.height))
        .simplify(0.05, preserve_topology=True)
    )
    if frame_flat.geom_type != "Polygon" or not frame_flat.is_valid:
        raise ValueError("Le chemin du piètement doit donner un flanc continu.")
    return frame_flat


def build_source_model(spec: SourceGeometry):
    validate_traces(spec.traces)
    d, t = spec.dimensions, spec.traces
    margin = d.frame_width / 2
    plane = [
        [margin, d.seat_height],
        [d.depth - margin, d.seat_height],
        [d.depth - margin, 0],
        [margin, 0],
    ]
    raw_profile = side_coordinates(t["shell_profile"], t["frame_quad"], plane)
    raw_profile[:, 0] = margin + (raw_profile[:, 0] - raw_profile[:, 0].min()) / max(
        np.ptp(raw_profile[:, 0]), 1
    ) * (d.depth - 2 * margin)
    bottom, top = raw_profile[:, 1].min(), raw_profile[:, 1].max()
    if top - bottom < 1:
        raise ValueError(
            "Tracez le profil depuis l’avant de l’assise jusqu’au sommet du dossier."
        )
    raw_profile[:, 1] = (
        (raw_profile[:, 1] - bottom)
        / (top - bottom)
        * (d.height - d.seat_height + d.shell_thickness / 2)
        + d.seat_height
        - d.shell_thickness / 2
    )
    profile = smooth_path(raw_profile)
    base = d.seat_height - d.shell_thickness / 2
    for _ in range(3):
        tangents = np.gradient(profile, axis=0)
        tangents /= np.linalg.norm(tangents, axis=1)[:, None]
        envelope_top = np.max(
            profile[:, 1] + np.abs(tangents[:, 0]) * d.shell_thickness / 2
        )
        profile[:, 1] = base + (profile[:, 1] - base) * (d.height - base) / (
            envelope_top - base
        )
    tangent = np.gradient(profile, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normals = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    section = Polygon(
        np.vstack(
            (
                profile + normals * d.shell_thickness / 2,
                (profile - normals * d.shell_thickness / 2)[::-1],
            )
        )
    )
    if not section.is_valid:
        raise ValueError(
            "Le profil et son épaisseur se croisent au cintrage. Adoucissez la courbe ou réduisez l’épaisseur."
        )
    strip = LineString(profile).buffer(d.shell_thickness / 2)
    if not strip.is_valid or not LineString(profile).is_simple:
        raise ValueError("Le profil de coque se croise.")
    arcs = np.concatenate(
        ([0], np.cumsum(np.linalg.norm(np.diff(profile, axis=0), axis=1)))
    )
    indices = np.flatnonzero(
        (np.arange(len(profile)) > np.argmin(profile[:, 1]))
        & (profile[:, 1] > d.seat_height + (d.height - d.seat_height) * 0.025)
    )
    if not len(indices) or indices[0] < 2:
        raise ValueError(
            "Le profil doit décrire l’assise avant de remonter dans le dossier."
        )
    bend = int(indices[0])
    if np.min(np.diff(profile[bend:, 1])) < -0.001:
        raise ValueError(
            "Le profil du dossier doit monter sans se replier sur lui-même."
        )
    back_target = [
        [-d.width / 2, 1],
        [d.width / 2, 1],
        [d.width / 2, 0],
        [-d.width / 2, 0],
    ]
    back = Polygon(projective(t["back_outline"], t["back_quad"], back_target))
    seat = Polygon(
        projective(
            t["seat_outline"],
            t["seat_quad"],
            [[-d.width / 2, 0], [d.width / 2, 0], [d.width / 2, 1], [-d.width / 2, 1]],
        )
    )
    if not back.is_valid or not seat.is_valid:
        raise ValueError(
            "Le contour de coque est invalide après redressement de perspective."
        )
    left, right = [], []
    relative_z = (profile[bend:, 1] - profile[bend, 1]) / (
        profile[-1, 1] - profile[bend, 1]
    )
    for i, arc in enumerate(arcs):
        fraction = (
            arc / arcs[bend]
            if i <= bend
            else (profile[i, 1] - profile[bend, 1])
            / (profile[-1, 1] - profile[bend, 1])
        )
        a, b = interval(seat if i <= bend else back, fraction, d.width)
        left.append((a, arc))
        right.append((b, arc))
    widths = np.asarray([b[0] - a[0] for a, b in zip(left, right)])
    if (
        min(widths[max(1, bend - 3) : min(len(widths) - 1, bend + 4)])
        < max(widths) * 0.05
    ):
        raise ValueError(
            "Le raccord assise–dossier s’effondre. Ajustez les coins des plans sur leur jonction commune."
        )
    holes = []
    if t["hole_outline"]:
        hole = Polygon(projective(t["hole_outline"], t["back_quad"], back_target))
        if not hole.is_valid or not back.contains(hole):
            raise ValueError(
                "L’ouverture doit rester à l’intérieur du contour de dossier."
            )
        holes = [
            [
                (x, float(np.interp(z, relative_z, arcs[bend:])))
                for x, z in hole.exterior.coords[:-1]
            ]
        ]
    flat = Polygon(left + right[::-1], holes=holes)
    if not flat.is_valid or flat.area <= 0:
        raise ValueError(
            "Les contours d’assise et de dossier ne forment pas une coque continue."
        )
    xmin, _, xmax, _ = flat.bounds
    center_x = (xmin + xmax) / 2
    flat = affinity.translate(
        affinity.scale(
            flat, xfact=d.width / (xmax - xmin), yfact=1, origin=(center_x, 0)
        ),
        xoff=-center_x,
    )
    shell = bend_flat_polygon(flat, profile, arcs, d.shell_thickness)
    frame_flat = frame_polygon(spec)
    frame = trimesh.creation.extrude_polygon(
        frame_flat, d.frame_thickness, engine="earcut"
    )
    frame.vertices = frame.vertices[:, [2, 0, 1]]
    frame.fix_normals()
    if not frame.is_watertight or frame.volume <= 0:
        raise ValueError(
            "Le tracé du piètement produit un volume ouvert. Corrigez son chemin."
        )
    parts = [SourcePart("shell", shell, flat, d.shell_thickness)]
    for name, x in (
        ("frame-left", -d.width / 2 + d.frame_inset),
        ("frame-right", d.width / 2 - d.frame_inset - d.frame_thickness),
    ):
        mesh = frame.copy()
        mesh.apply_translation([x, 0, 0])
        parts.append(SourcePart(name, mesh, frame_flat, d.frame_thickness))
    return SourceModel(parts, profile, arcs)


def validate_contacts(model):
    shell = model.parts[0].mesh
    for part in model.parts[1:]:
        xmin, xmax = part.mesh.bounds[:, 0]
        gaps = []
        for x in np.linspace(xmin + 0.01, xmax - 0.01, 3):
            section = shell.section(plane_origin=[x, 0, 0], plane_normal=[1, 0, 0])
            if section is None:
                gaps.append(float("inf"))
                continue
            cross = Polygon()
            for path in section.discrete:
                polygon = Polygon(np.asarray(path)[:, 1:])
                if polygon.is_valid:
                    cross = cross.symmetric_difference(polygon)
            if cross.intersection(part.flat).area > 0.5:
                raise ValueError(
                    f"Le flanc {part.name} traverse la coque. Ajustez le chemin, le profil ou le retrait avant validation."
                )
            gaps.append(
                cross.distance(part.flat) if not cross.is_empty else float("inf")
            )
        if min(gaps) > 1:
            raise ValueError(
                f"Le flanc {part.name} est séparé de la coque de {min(gaps):.1f} mm. Ajustez le profil ou le retrait avant validation."
            )
    return True


def write_geometry(spec: SourceGeometry, directory: Path):
    from .reconstruction import quality_report

    directory.mkdir(parents=True, exist_ok=True)
    model = build_source_model(spec)
    fingerprint = geometry_fingerprint(spec)
    data = {
        "source_asset_id": spec.source_asset_id,
        "fingerprint": fingerprint,
        "units": "mm",
        "spec": spec.model_dump(),
        "profile_y_z_mm": model.profile.tolist(),
        "profile_arc_mm": model.arc_lengths.tolist(),
        "parts": [
            {
                "name": p.name,
                "vertices": p.mesh.vertices.tolist(),
                "faces": p.mesh.faces.tolist(),
                "thickness_mm": p.thickness,
                "outline": list(p.flat.exterior.coords),
                "holes": [list(r.coords) for r in p.flat.interiors],
            }
            for p in model.parts
        ],
    }
    (directory / "mesh.json").write_text(json.dumps(data))
    (directory / "geometry.json").write_text(json.dumps(spec.model_dump(), indent=2))
    scene = trimesh.Scene()
    rotation = trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0])
    for p in model.parts:
        mesh = p.mesh.copy()
        mesh.apply_scale(0.001)
        mesh.apply_transform(rotation)
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                baseColorFactor=[196, 160, 107, 255],
                roughnessFactor=0.42,
                metallicFactor=0,
            )
        )
        scene.add_geometry(mesh, node_name=p.name, geom_name=p.name)
    (directory / "model.glb").write_bytes(scene.export(file_type="glb"))
    quality = quality_report(spec, model)
    (directory / "quality.json").write_text(json.dumps(quality, indent=2))
    return {
        "fingerprint": fingerprint,
        "bounds_mm": model.bounds.tolist(),
        "quality": quality,
        "files": ["model.glb", "mesh.json", "geometry.json", "quality.json"],
    }
