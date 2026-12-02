import json

import pytest
import trimesh
from fastapi.testclient import TestClient

from app.main import create_app
from app.source_geometry import (
    SourceGeometry,
    build_source_model,
    geometry_fingerprint,
    write_geometry,
)
from test_generation import project_with_sketch


TRACES = {
    "back_quad": [[0.05, 0.05], [0.45, 0.05], [0.45, 0.45], [0.05, 0.45]],
    "back_outline": [
        [0.1, 0.05],
        [0.4, 0.05],
        [0.45, 0.1],
        [0.45, 0.4],
        [0.4, 0.45],
        [0.1, 0.45],
        [0.05, 0.4],
        [0.05, 0.1],
    ],
    "hole_outline": [
        [0.19, 0.40],
        [0.19, 0.34],
        [0.22, 0.30],
        [0.28, 0.30],
        [0.31, 0.34],
        [0.31, 0.40],
    ],
    "seat_quad": [[0.05, 0.50], [0.45, 0.50], [0.45, 0.75], [0.05, 0.75]],
    "seat_outline": [
        [0.1, 0.5],
        [0.4, 0.5],
        [0.45, 0.55],
        [0.45, 0.70],
        [0.4, 0.75],
        [0.1, 0.75],
        [0.05, 0.70],
        [0.05, 0.55],
    ],
    "frame_quad": [[0.55, 0.50], [0.95, 0.50], [0.95, 0.95], [0.55, 0.95]],
    "shell_profile": [
        [0.55, 0.49],
        [0.75, 0.49],
        [0.86, 0.47],
        [0.90, 0.40],
        [0.93, 0.2],
        [0.93, 0.05],
    ],
    "frame_path": [
        [0.55, 0.95],
        [0.58, 0.54],
        [0.62, 0.5],
        [0.88, 0.5],
        [0.92, 0.54],
        [0.95, 0.95],
    ],
}
DIMENSIONS = {
    "width": 500,
    "height": 800,
    "depth": 450,
    "seat_height": 450,
    "shell_thickness": 9,
    "frame_thickness": 18,
    "frame_width": 32,
    "frame_inset": 12,
}


def spec(source="drawing"):
    return SourceGeometry(source_asset_id=source, traces=TRACES, dimensions=DIMENSIONS)


def test_closed_source_model_preserves_opening_and_has_three_independent_parts():
    model = build_source_model(spec())
    assert {p.name for p in model.parts} == {"shell", "frame-left", "frame-right"}
    assert all(p.mesh.is_watertight and p.mesh.volume > 0 for p in model.parts)
    shell = next(p for p in model.parts if p.name == "shell")
    assert len(shell.flat.interiors) == 1
    assert shell.mesh.euler_number == 0
    assert model.bounds[1][2] == pytest.approx(800, abs=1)
    assert model.bounds[1][0] - model.bounds[0][0] == pytest.approx(500, abs=1)


def test_changing_traced_opening_changes_mesh_instead_of_using_template():
    original = spec()
    solid_back = SourceGeometry.model_validate(
        {**original.model_dump(), "traces": {**TRACES, "hole_outline": []}}
    )
    first, second = build_source_model(original), build_source_model(solid_back)
    assert first.parts[0].mesh.volume < second.parts[0].mesh.volume
    assert second.parts[0].mesh.euler_number == 2
    assert geometry_fingerprint(original) != geometry_fingerprint(solid_back)


def test_opening_outside_source_silhouette_is_rejected():
    invalid = SourceGeometry.model_validate(
        {
            **spec().model_dump(),
            "traces": {
                **TRACES,
                "hole_outline": [[0.01, 0.1], [0.02, 0.1], [0.02, 0.2], [0.01, 0.2]],
            },
        }
    )
    with pytest.raises(ValueError, match="ouverture"):
        build_source_model(invalid)


def test_geometry_glb_roundtrip_uses_meters_and_matches_saved_mesh(tmp_path):
    result = write_geometry(spec(), tmp_path)
    scene = trimesh.load(tmp_path / "model.glb", force="scene")
    assert scene.bounds[1][1] == pytest.approx(0.8, abs=0.002)
    data = json.loads((tmp_path / "mesh.json").read_text())
    assert data["source_asset_id"] == "drawing"
    assert data["fingerprint"] == result["fingerprint"]
    assert len(data["parts"]) == 3


def test_geometry_requires_current_validated_source_and_human_confirmation(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        bad = client.post(
            url + "/geometry",
            json={"revision": p["revision"], "spec": spec("foreign").model_dump()},
        )
        assert bad.status_code == 422
        response = client.post(
            url + "/geometry",
            json={
                "revision": p["revision"],
                "spec": spec(p["clean_validation"]["asset"]["id"]).model_dump(),
            },
        )
        assert response.status_code == 200
        p = response.json()
        assert p["geometry"]["validated"] is False
        p = client.post(
            url + "/geometry/validate",
            json={"revision": p["revision"], "geometry_id": p["geometry"]["id"]},
        ).json()
        assert p["geometry"]["validated"] is True
        p = client.patch(
            url,
            json={
                "revision": p["revision"],
                "drawing_intention": "Une autre intention",
            },
        ).json()
        assert p["geometry"] is None


def test_self_intersecting_thick_bend_is_rejected_even_with_watertight_mesh():
    folded = spec().model_dump()
    folded["traces"]["shell_profile"] = [
        [0.55, 0.49],
        [0.68, 0.49],
        [0.7, 0.488],
        [0.86, 0.488],
        [0.85, 0.475],
        [0.86, 0.46],
        [0.87, 0.2],
        [0.88, 0.05],
    ]
    with pytest.raises(ValueError, match="épaisseur|cintrage|profil"):
        build_source_model(SourceGeometry.model_validate(folded))
