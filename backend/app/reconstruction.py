"""Reviewable, source-dependent adjustments for the existing construction."""

import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import Polygon

from .source_geometry import (
    SourceGeometry,
    build_source_model,
    frame_polygon,
    validate_contacts,
)


def _sections(model):
    shell = model.parts[0].mesh
    result = []
    for frame in model.parts[1:]:
        xmin, xmax = frame.mesh.bounds[:, 0]
        for x in np.linspace(xmin + 0.01, xmax - 0.01, 3):
            section = shell.section(plane_origin=[x, 0, 0], plane_normal=[1, 0, 0])
            cross = Polygon()
            if section is not None:
                for path in section.discrete:
                    polygon = Polygon(np.asarray(path)[:, 1:])
                    if polygon.is_valid:
                        cross = cross.symmetric_difference(polygon)
            result.append((frame.name, float(x), cross))
    return result


def quality_report(spec, model=None):
    model = model or build_source_model(spec)
    sections = _sections(model)
    contacts = []
    for frame in model.parts[1:]:
        samples = []
        for name, x, section in sections:
            if name != frame.name:
                continue
            samples.append(
                {
                    "x_mm": round(x, 3),
                    "gap_mm": float(section.distance(frame.flat))
                    if not section.is_empty
                    else None,
                    "overlap_mm2": float(section.intersection(frame.flat).area),
                }
            )
        finite = [
            sample["gap_mm"] for sample in samples if sample["gap_mm"] is not None
        ]
        gap = min(finite) if finite else None
        overlap = max(sample["overlap_mm2"] for sample in samples)
        contacts.append(
            {
                "part": frame.name,
                "gap_mm": gap,
                "overlap_mm2": overlap,
                "pass": gap is not None and gap <= 1 and overlap <= 0.5,
                "samples": samples,
            }
        )
    dimensions = []
    extents = model.bounds[1] - model.bounds[0]
    actuals = {
        "width": extents[0],
        "depth": extents[1],
        "height": extents[2],
        "seat_height": float(
            model.profile[:, 1].min() + spec.dimensions.shell_thickness / 2
        ),
    }
    for key, actual in actuals.items():
        requested = getattr(spec.dimensions, key)
        error = float(actual - requested)
        dimensions.append(
            {
                "key": key,
                "requested_mm": requested,
                "actual_mm": round(float(actual), 3),
                "error_mm": round(error, 3),
                "pass": abs(error) <= 1,
            }
        )
    closed = all(part.mesh.is_volume for part in model.parts)
    return {
        "ready": closed
        and all(c["pass"] for c in contacts)
        and all(d["pass"] for d in dimensions),
        "closed_parts": sum(part.mesh.is_volume for part in model.parts),
        "part_count": len(model.parts),
        "opening_count": len(model.parts[0].flat.interiors),
        "dimensions": dimensions,
        "contacts": contacts,
    }


def propose_reconstruction(spec):
    original = spec.model_dump()
    result = {
        "ready": False,
        "spec": original,
        "changes": [],
        "reason": "Les appuis demandent un ajustement.",
    }
    try:
        model = build_source_model(spec)
        baseline = quality_report(spec, model)
        result["before"] = baseline
        if baseline["ready"]:
            return {
                **result,
                "ready": True,
                "quality": baseline,
                "reason": "La forme et ses appuis sont déjà cohérents.",
            }
        sections = _sections(model)
        if any(section.is_empty for _, _, section in sections):
            return {
                **result,
                "quality": baseline,
                "reason": "Le retrait choisi place un flanc hors de la coque. Ajustez le retrait ou le plan d’assise.",
            }
        source = np.asarray(spec.traces["frame_path"])
        span = np.ptp(
            np.asarray([p for points in spec.traces.values() for p in points]), axis=0
        )[1]
        movement = span * 0.08
        lower = np.maximum(-movement, -source[1:-1, 1] + 1e-7)
        upper = np.minimum(movement, 1 - source[1:-1, 1] - 1e-7)

        def candidate(delta):
            path = source.copy()
            path[1:-1, 1] += delta
            return SourceGeometry.model_validate(
                {
                    **original,
                    "traces": {**original["traces"], "frame_path": path.tolist()},
                }
            )

        def residual(delta):
            try:
                flat = frame_polygon(candidate(delta))
                errors = []
                for _, _, section in sections:
                    overlap = section.intersection(flat)
                    signed = (
                        section.distance(flat)
                        if overlap.area < 1e-9
                        else -2 * overlap.area / max(overlap.length, 1e-6)
                    )
                    errors.append((signed - 0.15) * 10)
                return np.r_[
                    errors,
                    delta / movement * 0.02,
                    np.diff(delta, n=2) / movement * 0.01,
                ]
            except ValueError:
                return np.r_[
                    np.ones(len(sections)) * 1000,
                    delta / movement * 0.02,
                    np.diff(delta, n=2) / movement * 0.01,
                ]

        best = None
        # Contact penalties have local minima near curved rail corners. Try a
        # few bounded initial offsets, all derived from the same source path.
        for start in (0, 0.35, -0.35, 0.7):
            initial = np.clip(
                np.full(len(source) - 2, movement * start), lower + 1e-8, upper - 1e-8
            )
            fit = least_squares(
                residual,
                initial,
                bounds=(lower, upper),
                x_scale=movement,
                max_nfev=100,
                ftol=1e-9,
                xtol=1e-9,
                gtol=1e-7,
            )
            try:
                adjusted = candidate(fit.x)
                fitted = build_source_model(adjusted)
                quality = quality_report(adjusted, fitted)
            except ValueError:
                continue
            score = fit.cost
            if best is None or quality["ready"] or score < best[0]:
                best = (score, adjusted, fitted, quality)
            if quality["ready"]:
                break
        if best is None:
            return {
                **result,
                "quality": baseline,
                "reason": "Le chemin proposé ne donne pas un flanc fermé. Ajustez les repères du piètement.",
            }
        _, adjusted, fitted, quality = best
        result.update(spec=adjusted.model_dump(), quality=quality)
        for i, (before, after) in enumerate(zip(source, adjusted.traces["frame_path"])):
            distance = float(np.linalg.norm(np.asarray(after) - before))
            if distance > 1e-6:
                result["changes"].append(
                    {
                        "group": "frame_path",
                        "point": i,
                        "before": before.tolist(),
                        "after": list(after),
                        "distance_source": distance,
                    }
                )
        if quality["ready"]:
            validate_contacts(fitted)
            result.update(
                ready=True,
                reason="Appuis ajustés sous la coque. Comparez le tracé proposé au dessin avant de l’utiliser.",
            )
        else:
            result["reason"] = (
                "Les appuis ne peuvent pas être ajustés dans cette marge. Contrôlez le retrait, le plan d’assise et le chemin du flanc."
            )
        return result
    except ValueError as error:
        return {**result, "reason": str(error)}
