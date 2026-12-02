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
