import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.materials import Material, material_prompt
from test_generation import project_with_sketch


def test_material_library_has_distinct_wood_species_and_survives_reload(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        woods = client.get("/api/materials").json()
        assert {w["id"] for w in woods} >= {
            "oak",
            "walnut",
            "ash",
            "beech",
            "birch_plywood",
        }
        p = project_with_sketch(client)
        material = {
            "wood": "walnut",
            "finish": "painted",
            "color": "#367b94",
            "roughness": 0.32,
            "grain_scale": 1.4,
        }
        response = client.patch(
            f"/api/projects/{p['id']}",
            json={
                "revision": p["revision"],
                "settings": {**p["settings"], "material": material},
            },
        )
        assert response.status_code == 200
    with TestClient(create_app(tmp_path)) as client:
        restored = client.get(f"/api/projects/{p['id']}").json()
        assert restored["settings"]["material"] == material


@pytest.mark.parametrize(
    "change",
    [
        {"wood": "plastic"},
        {"color": "red;system"},
        {"roughness": 1.4},
        {"grain_scale": 0},
    ],
)
def test_invalid_material_cannot_enter_render_pipeline(change):
    with pytest.raises(ValidationError):
        Material(**change)


def test_material_prompt_describes_selected_wood_and_custom_color():
    prompt = material_prompt(Material(wood="walnut", finish="painted", color="#367b94"))
    assert "walnut" in prompt and "#367b94" in prompt


def test_library_wood_changes_real_shader_and_raw_wood_does_not_keep_paint_color():
    from app.materials import Material, WOODS, shader_values

    colors = {
        shader_values(Material(wood=wood["id"], finish="natural", color="#0000ff"))[
            "color"
        ]
        for wood in WOODS
    }
    assert len(colors) == 5
    assert "#0000ff" not in colors
    assert (
        shader_values(Material(wood="oak", finish="painted", color="#0000ff"))["color"]
        == "#0000ff"
    )


def test_colored_glb_keeps_canonical_geometry_in_meters(tmp_path):
    import trimesh, numpy as np
    from app.source_geometry import write_geometry
    from app.render_views import write_material_model
    from test_source_geometry import spec

    write_geometry(spec(), tmp_path / "g")
    write_material_model(
        tmp_path / "g/mesh.json",
        Material(wood="walnut", finish="painted", color="#123456").model_dump(),
        tmp_path / "v/model.glb",
    )
    original = trimesh.load(tmp_path / "g/model.glb", force="scene")
    colored = trimesh.load(tmp_path / "v/model.glb", force="scene")
    assert np.allclose(original.bounds, colored.bounds)
    assert all(
        list(m.visual.material.baseColorFactor) == [18, 52, 86, 255]
        for m in colored.geometry.values()
    )
