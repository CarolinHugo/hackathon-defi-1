import json
import struct
import xml.etree.ElementTree as ET

import ezdxf
import pytest
from build123d import import_step
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.cad import ChairParameters, build_chair, generate_cad
from app.main import create_app


PARAMETERS = dict(
    template="panel-chair-v1",
    height=800,
    width=500,
    depth=450,
    thickness=18,
    seatHeight=450,
    railWidth=70,
    screwDiameter=4,
    clearance=0.5,
    toolDiameter=6,
    stockWidth=1220,
    stockHeight=2440,
    assembly="screws",
)


def test_model_matches_user_dimensions_and_has_five_nonoverlapping_parts():
    model, parts = build_chair(ChairParameters(**PARAMETERS))
    bounds = model.bounding_box().size
    assert tuple(bounds) == pytest.approx((500, 450, 800))
    assert len(model.solids()) == 5
    assert model.is_valid
    assert {p.name for p in parts} == {
        "side-left",
        "side-right",
        "seat",
        "back",
        "front-brace",
    }
    for i, part in enumerate(parts):
        for other in parts[i + 1 :]:
            intersection = part.solid & other.solid
            assert intersection is None or intersection.volume < 0.0001


@pytest.mark.parametrize(
    "changes",
    [
        {"seatHeight": 810},
        {"thickness": 250},
        {"railWidth": 230},
        {"toolDiameter": 80},
        {"width": float("nan")},
        {"height": -1},
    ],
)
def test_impossible_geometry_is_rejected(changes):
    with pytest.raises(ValidationError):
        ChairParameters(**{**PARAMETERS, **changes})


def test_step_glb_and_cutting_files_can_be_reopened(tmp_path):
    manifest = generate_cad(ChairParameters(**PARAMETERS), tmp_path)
    restored = import_step(tmp_path / "chair.step")
    assert tuple(restored.bounding_box().size) == pytest.approx((500, 450, 800))
    assert len(restored.solids()) == 5
    glb = (tmp_path / "chair.glb").read_bytes()
    magic, version, length = struct.unpack("<III", glb[:12])
    assert magic == 0x46546C67 and version == 2 and length == len(glb)
    dxf = ezdxf.readfile(tmp_path / "cutting.dxf")
    assert dxf.header["$INSUNITS"] == 4
    assert not dxf.audit().has_errors
    assert len(list(dxf.modelspace())) > 20
    svg = ET.parse(tmp_path / "cutting.svg").getroot()
    assert svg.attrib["width"].endswith("mm")
    metadata = json.loads((tmp_path / "parameters.json").read_text())
    assert metadata["parameters"]["thickness"] == 18
    assert len(metadata["parts"]) == 5
    assert "technical-plan.svg" in manifest["files"]


def test_stock_too_small_is_reported_instead_of_overlapping_parts(tmp_path):
    with pytest.raises(ValueError, match="panneau"):
        generate_cad(
            ChairParameters(**{**PARAMETERS, "stockWidth": 300, "stockHeight": 400}),
            tmp_path,
        )


def test_changing_dimensions_invalidates_previous_cad_and_validation(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = client.post("/api/projects", json={"name": "Mon gabarit"}).json()
        url = f"/api/projects/{p['id']}"
        assert (
            client.post(
                url + "/cad",
                json={
                    "revision": 0,
                    "confirmed_template": False,
                    "parameters": PARAMETERS,
                },
            ).status_code
            == 422
        )
        response = client.post(
            url + "/cad",
            json={"revision": 0, "confirmed_template": True, "parameters": PARAMETERS},
        )
        assert response.status_code == 200
        p = response.json()
        assert p["cad"]["validated"] is False
        assert client.get(url + "/cad/export").status_code == 422
        p = client.post(
            url + "/cad/validate",
            json={"revision": p["revision"], "cad_id": p["cad"]["id"]},
        ).json()
        assert p["cad"]["validated"] is True
        assert client.get(url + "/cad/export").status_code == 200
        p = client.patch(
            url, json={"revision": p["revision"], "dimensions": {"height": "850"}}
        ).json()
        assert p["cad"] is None
        assert client.get(url + "/cad/export").status_code == 422
