from pathlib import Path
from PIL import Image, ImageOps
import numpy as np
import pytest
from app.contours import grounded_traces
from app.source_geometry import SourceGeometry, build_source_model, validate_contacts
from app.reconstruction import propose_reconstruction
from test_source_geometry import DIMENSIONS


def source_spec(filename="chair-clean.png", dimensions=None):
    traces = grounded_traces(Image.open(Path(__file__).parent / "fixtures" / filename))[
        "traces"
    ]
    return SourceGeometry(
        source_asset_id="fixture", traces=traces, dimensions=dimensions or DIMENSIONS
    )


def test_automatic_support_fit_preserves_source_shell_and_chosen_dimensions():
    original = source_spec()
    before = original.model_dump()
    result = propose_reconstruction(original)
    assert result["ready"], result["reason"]
    candidate = SourceGeometry.model_validate(result["spec"])
    model = build_source_model(candidate)
    assert validate_contacts(model)
    assert candidate.dimensions == original.dimensions
    assert original.model_dump() == before
    for group in original.traces:
        if group != "frame_path":
            assert candidate.traces[group] == original.traces[group]
    assert candidate.traces["frame_path"][0] == original.traces["frame_path"][0]
    assert candidate.traces["frame_path"][-1] == original.traces["frame_path"][-1]
    assert model.parts[0].mesh.euler_number == 0
    assert (
        max(
            np.linalg.norm(
                np.array(candidate.traces["frame_path"])
                - original.traces["frame_path"],
                axis=1,
            )
        )
        < 0.04
    )
    assert len(result["changes"]) > 0


@pytest.mark.parametrize(
    "filename", ["chair-clean.png", "chair-clean-net.png", "chair-clean-affirmed.png"]
)
def test_each_clean_variant_can_propose_compatible_supports_without_custom_points(
    filename,
):
    result = propose_reconstruction(source_spec(filename))
    assert result["ready"], result["reason"]
    assert all(
        c["overlap_mm2"] <= 0.5 and c["gap_mm"] <= 1
        for c in result["quality"]["contacts"]
    )
    assert all(d["pass"] for d in result["quality"]["dimensions"])


@pytest.mark.parametrize(
    "changes",
    [
        {
            "width": 600,
            "height": 900,
            "depth": 500,
            "seat_height": 460,
            "frame_width": 35,
            "frame_inset": 25,
        },
        {
            "width": 420,
            "height": 760,
            "depth": 400,
            "seat_height": 430,
            "shell_thickness": 6,
            "frame_width": 30,
            "frame_inset": 15,
        },
    ],
)
def test_fitting_uses_user_dimensions_and_never_substitutes_a_standard_chair(changes):
    chosen = {**DIMENSIONS, **changes}
    result = propose_reconstruction(source_spec(dimensions=chosen))
    assert result["ready"], result["reason"]
    assert result["spec"]["dimensions"] == chosen
    assert all(
        d["pass"] and abs(d["error_mm"]) <= 1 for d in result["quality"]["dimensions"]
    )


def test_already_compatible_model_is_returned_without_changing_traces():
    from test_source_geometry import spec

    original = spec()
    result = propose_reconstruction(original)
    assert result["ready"]
    assert result["spec"] == original.model_dump()
    assert result["changes"] == []


def test_crossed_source_profile_stays_rejected_instead_of_being_replaced():
    from test_source_geometry import spec

    original = spec().model_dump()
    original["traces"]["shell_profile"] = [
        [0.55, 0.49],
        [0.68, 0.49],
        [0.7, 0.488],
        [0.86, 0.488],
        [0.85, 0.475],
        [0.86, 0.46],
        [0.87, 0.2],
        [0.88, 0.05],
    ]
    source = SourceGeometry.model_validate(original)
    result = propose_reconstruction(source)
    assert not result["ready"]
    assert result["spec"] == source.model_dump() and not result["changes"]


def test_fitting_api_is_a_nonmutating_proposal_bound_to_revision_and_source(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from test_generation import project_with_sketch

    with TestClient(create_app(tmp_path)) as client:
        project = project_with_sketch(client)
        url = f"/api/projects/{project['id']}"
        source = source_spec().model_dump()
        source["source_asset_id"] = project["clean_validation"]["asset"]["id"]
        response = client.post(
            url + "/geometry/fit",
            json={"revision": project["revision"], "spec": source},
        )
        assert response.status_code == 200, response.text
        proposal = response.json()
        assert proposal["ready"]
        assert (
            proposal["base_revision"] == project["revision"]
            and proposal["base_fingerprint"]
        )
        assert client.get(url).json()["geometry"] is None
        assert client.get(url).json()["revision"] == project["revision"]
        assert (
            client.post(
                url + "/geometry/fit",
                json={"revision": project["revision"] - 1, "spec": source},
            ).status_code
            == 409
        )
        assert (
            client.post(
                url + "/geometry/fit",
                json={
                    "revision": project["revision"],
                    "spec": {**source, "source_asset_id": "foreign"},
                },
            ).status_code
            == 422
        )
        project = client.post(
            url + "/geometry",
            json={"revision": project["revision"], "spec": proposal["spec"]},
        ).json()
        assert project["geometry"]["validated"] is False
        assert project["geometry"]["quality"]["ready"]
        report = client.get(project["geometry"]["urls"]["quality.json"]).json()
        assert report["opening_count"] == 1 and report["closed_parts"] == 3
        assert report["ready"]


def test_fitting_rejects_an_edit_made_while_the_proposal_is_being_computed(
    tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient
    from app.main import create_app
    from test_generation import project_with_sketch

    app = create_app(tmp_path)
    with TestClient(app) as client:
        project = project_with_sketch(client)
        url = f"/api/projects/{project['id']}"
        source = source_spec().model_dump()
        source["source_asset_id"] = project["clean_validation"]["asset"]["id"]

        def concurrent_edit(spec):
            result = propose_reconstruction(spec)
            app.state.store.update(
                project["id"], project["revision"], {"name": "Projet modifié ailleurs"}
            )
            return result

        monkeypatch.setattr(
            "app.geometry_routes.propose_reconstruction", concurrent_edit
        )
        response = client.post(
            url + "/geometry/fit",
            json={"revision": project["revision"], "spec": source},
        )
        assert response.status_code == 409
        assert client.get(url).json()["geometry"] is None


def test_fitted_geometry_exports_keep_the_same_dimensions_and_opening(tmp_path):
    import trimesh
    from build123d import import_step
    from app.source_geometry import write_geometry
    from app.production import generate_production
    from test_production import parameters

    candidate = SourceGeometry.model_validate(
        propose_reconstruction(source_spec())["spec"]
    )
    directory = tmp_path / "geometry"
    write_geometry(candidate, directory)
    result = generate_production(
        directory / "mesh.json", parameters(), tmp_path / "production"
    )
    scene = trimesh.load(tmp_path / "production/model.glb", force="scene")
    assert np.allclose(scene.extents, [0.5, 0.8, 0.45], atol=0.001)
    step = import_step(tmp_path / "production/model.step")
    bounds = step.bounding_box().size
    assert np.allclose([bounds.X, bounds.Y, bounds.Z], [500, 450, 800], atol=1)
    assert step.is_valid and len(step.solids()) == 3
    assert len(result["metadata"]["parts"]) == 5
    assert next(iter(scene.geometry.values())).euler_number == 0
