import json
import ezdxf
import pytest
from shapely.geometry import Polygon
from app.production import ProductionParameters, generate_production, place_parts
from app.source_geometry import write_geometry
from test_source_geometry import spec


def parameters():
    return ProductionParameters(
        stock_width=1220,
        stock_height=2440,
        tool_diameter=6,
        gap=15,
        bending="laminated",
        plies=3,
        assembly_notes="Équerres démontables sous la coque, positionnement et perçage sur gabarit après montage à blanc.",
    )


def test_production_uses_exact_geometry_and_groups_laminated_plies(tmp_path):
    directory = tmp_path / "geometry"
    write_geometry(spec(), directory)
    result = generate_production(
        directory / "mesh.json", parameters(), tmp_path / "production"
    )
    meta = result["metadata"]
    assert len(meta["parts"]) == 5
    assert [p["thickness_mm"] for p in meta["parts"]].count(3) == 3
    assert len({meta["geometry_fingerprint"]}) == 1
    doc = ezdxf.readfile(tmp_path / "production/cutting-3mm.dxf")
    cuts = list(doc.modelspace().query('LWPOLYLINE[layer=="CUT"]'))
    assert len(cuts) == 6 and all(
        p.closed for p in cuts
    )  # every ply retains its opening
    assert doc.units == 4
    from build123d import import_step

    step = import_step(tmp_path / "production/model.step")
    assert step.is_valid and len(step.solids()) == 3
    assert (tmp_path / "production/model.glb").read_bytes() == (
        directory / "model.glb"
    ).read_bytes()
    assert "faceted" in meta["limitations"][0]


def test_stock_smaller_than_source_part_is_rejected(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    with pytest.raises(ValueError, match="dépasse"):
        generate_production(
            tmp_path / "g/mesh.json",
            parameters().model_copy(update={"stock_width": 100}),
            tmp_path / "p",
        )


def ready_project(client):
    from test_generation import project_with_sketch

    p = project_with_sketch(client)
    url = f"/api/projects/{p['id']}"
    p = client.post(
        url + "/geometry",
        json={
            "revision": p["revision"],
            "spec": spec(p["clean_validation"]["asset"]["id"]).model_dump(),
        },
    ).json()
    p = client.post(
        url + "/geometry/validate",
        json={"revision": p["revision"], "geometry_id": p["geometry"]["id"]},
    ).json()
    j = client.post(
        url + "/jobs", json={"revision": p["revision"], "kind": "views"}
    ).json()
    client.app.state.store.update_job(
        j["id"],
        status="succeeded",
        output=p["sketch"],
        views=[
            {"key": k, "name": k, "asset": p["sketch"]}
            for k in ["front", "side", "top", "perspective"]
        ],
    )
    p = client.post(
        url + "/validate", json={"revision": p["revision"], "job_id": j["id"]}
    ).json()
    scene = client.post(
        url + "/jobs", json={"revision": p["revision"], "kind": "scene"}
    ).json()
    client.app.state.store.update_job(
        scene["id"], status="succeeded", output=p["sketch"]
    )
    p = client.post(
        url + "/scene/validate", json={"revision": p["revision"], "job_id": scene["id"]}
    ).json()
    return p, url


def document_preparation(client, project, url):
    from test_workshop_plan import reviewed_parameters

    chosen = reviewed_parameters(project["production"]["metadata"]["manufacturing"])
    response = client.post(
        url + "/production",
        json={"revision": project["revision"], "parameters": chosen.model_dump()},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_package_requires_confirmation_and_preserves_every_selected_artifact(tmp_path):
    import io, zipfile
    from fastapi.testclient import TestClient
    from app.main import create_app

    with TestClient(create_app(tmp_path)) as c:
        p, url = ready_project(c)
        response = c.post(
            url + "/production",
            json={"revision": p["revision"], "parameters": parameters().model_dump()},
        )
        assert response.status_code == 200, response.text
        p = response.json()
        pid = p["production"]["id"]
        assert (
            c.get(url + "/package", params={"expected_production_id": pid}).status_code
            == 422
        )
        p = document_preparation(c, p, url)
        pid = p["production"]["id"]
        p = c.post(
            url + "/production/validate",
            json={"revision": p["revision"], "production_id": pid},
        ).json()
        assert (
            c.get(
                url + "/package", params={"expected_production_id": "stale"}
            ).status_code
            == 409
        )
        response = c.get(url + "/package", params={"expected_production_id": pid})
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            names = archive.namelist()
            assert all(
                "images/" + v + ".png" in names
                for v in [
                    "front",
                    "side",
                    "top",
                    "perspective",
                    "lifestyle-1",
                    "croquis-original",
                    "croquis-valide",
                ]
            )
            assert (
                "fabrication/model.step" in names and "fabrication/model.glb" in names
            )
            assert (
                "fabrication/cutting-3mm.dxf" in names
                and "source-traces.json" in names
                and "synthese.html" in names
            )
        p = c.patch(
            url,
            json={
                "revision": p["revision"],
                "production_settings": {**p["production_settings"], "plies": 4},
            },
        ).json()
        assert p["production"] is None
        assert (
            c.get(url + "/package", params={"expected_production_id": pid}).status_code
            == 409
        )


def test_curved_laminate_plies_have_distinct_developed_lengths(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    result = generate_production(tmp_path / "g/mesh.json", parameters(), tmp_path / "p")
    plies = [p for p in result["metadata"]["parts"] if p["name"].startswith("shell")]
    assert len({round(p["height_mm"], 2) for p in plies}) == 3
    assert {round(p["ply_center_offset_mm"], 2) for p in plies} == {-3, 0, 3}


def test_new_scene_attempt_does_not_change_retained_lifestyle_or_package(tmp_path):
    import io, zipfile
    from fastapi.testclient import TestClient
    from app.main import create_app

    with TestClient(create_app(tmp_path)) as c:
        p, url = ready_project(c)
        original = p["validated_scene_id"]
        p = c.post(
            url + "/production",
            json={"revision": p["revision"], "parameters": parameters().model_dump()},
        ).json()
        p = document_preparation(c, p, url)
        p = c.post(
            url + "/production/validate",
            json={"revision": p["revision"], "production_id": p["production"]["id"]},
        ).json()
        pid = p["production"]["id"]
        job = c.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "scene"}
        ).json()
        new_asset = c.app.state.store.save_image(
            __import__("PIL.Image", fromlist=["Image"]).new("RGB", (20, 20), "red"),
            "other.png",
        )
        c.app.state.store.update_job(job["id"], status="succeeded", output=new_asset)
        response = c.get(url + "/package", params={"expected_production_id": pid})
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            metadata = json.loads(archive.read("projet.json"))
            assert [j["id"] for j in metadata["scenes"]] == [original]
        p = c.post(
            url + "/scene/validate",
            json={"revision": p["revision"], "job_id": job["id"]},
        ).json()
        assert p["production"] is None
        assert (
            c.get(url + "/package", params={"expected_production_id": pid}).status_code
            == 409
        )
