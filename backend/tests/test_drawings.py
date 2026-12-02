import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.drawings import rectify_image
from test_projects import image_bytes


def upload(client):
    p = client.post("/api/projects", json={"name": "Mon croquis"}).json()
    return client.post(
        f"/api/projects/{p['id']}/sketch?revision=0",
        files={"file": ("chair.png", image_bytes(), "image/png")},
    ).json()


def test_perspective_rectification_maps_selected_plane_without_stretching_outside():
    source = Image.new("RGB", (200, 200), "white")
    source.paste("blue", (50, 20, 150, 180))
    result = rectify_image(source, [[0.25, 0.1], [0.75, 0.1], [0.75, 0.9], [0.25, 0.9]])
    assert result.size == (100, 160)
    assert result.getpixel((50, 80)) == (0, 0, 255)


@pytest.mark.parametrize(
    "corners",
    [
        [[0, 0], [1, 1], [1, 0], [0, 1]],
        [[0, 0], [0, 0], [1, 1], [0, 1]],
        [[-0.1, 0], [1, 0], [1, 1], [0, 1]],
    ],
)
def test_invalid_perspective_corners_are_rejected(corners):
    with pytest.raises(ValueError):
        rectify_image(Image.new("RGB", (200, 200)), corners)


def test_clean_variant_validation_is_bound_to_source_and_retains_original(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = upload(client)
        url = f"/api/projects/{p['id']}"
        original = p["original"]["id"]
        response = client.post(
            url + "/rectify",
            json={
                "revision": p["revision"],
                "corners": [[0.5, 0], [1, 0], [1, 1], [0.5, 1]],
            },
        )
        assert response.status_code == 200
        p = response.json()
        assert p["corrected"]["width"] == 50
        assert p["original"]["id"] == original
        job = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "clean"}
        ).json()
        assert job["sketch"]["id"] == p["corrected"]["id"]
        asset = app.state.store.save_image(
            Image.new("RGB", (50, 80), "white"), "clean.png"
        )
        app.state.store.update_job(
            job["id"],
            status="succeeded",
            variants=[{"asset": asset, "seed": 42, "name": "Trait fin"}],
        )
        assert (
            client.post(
                url + "/drawing/validate",
                json={
                    "revision": p["revision"],
                    "job_id": job["id"],
                    "asset_id": "unrelated",
                },
            ).status_code
            == 422
        )
        p = client.post(
            url + "/drawing/validate",
            json={
                "revision": p["revision"],
                "job_id": job["id"],
                "asset_id": asset["id"],
            },
        ).json()
        assert p["clean_validation"]["asset"]["id"] == asset["id"]
        render = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "render"}
        ).json()
        assert render["sketch"]["id"] == asset["id"]
        p = client.patch(
            url,
            json={
                "revision": p["revision"],
                "drawing_intention": "Un trait plus léger",
            },
        ).json()
        assert p["clean_validation"] is None
        assert (
            client.post(
                url + "/drawing/validate",
                json={
                    "revision": p["revision"],
                    "job_id": job["id"],
                    "asset_id": asset["id"],
                },
            ).status_code
            == 422
        )


def test_new_crop_invalidates_correction_and_all_downstream_validations(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = upload(client)
        store = app.state.store
        p = store.update(
            p["id"],
            p["revision"],
            {
                "corrected": p["sketch"],
                "clean_validation": {"asset": p["sketch"]},
                "geometry": {"id": "old"},
                "views": {"id": "old"},
                "cad": {"id": "old"},
            },
        )
        p = client.post(
            f"/api/projects/{p['id']}/crop",
            json={"revision": p["revision"], "x": 0, "y": 0, "width": 50, "height": 80},
        ).json()
        assert all(
            p[key] is None
            for key in ("corrected", "clean_validation", "geometry", "views", "cad")
        )


def test_render_requires_a_validated_clean_sketch(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        p = upload(client)
        response = client.post(
            f"/api/projects/{p['id']}/jobs",
            json={"revision": p["revision"], "kind": "render"},
        )
        assert response.status_code == 422


def test_legacy_render_cannot_bypass_clean_sketch_validation(tmp_path):
    from test_generation import project_with_sketch

    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        job = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "render"}
        ).json()
        app.state.store.update_job(job["id"], status="succeeded", output=p["sketch"])
        p = app.state.store.update(p["id"], p["revision"], {"clean_validation": None})
        response = client.post(
            url + "/validate", json={"revision": p["revision"], "job_id": job["id"]}
        )
        assert response.status_code == 422
