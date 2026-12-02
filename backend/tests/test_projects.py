import io

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app


def image_bytes():
    image = Image.new("RGB", (100, 80), "white")
    image.paste("black", (50, 0, 100, 80))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def test_project_settings_survive_reopening_database(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        project = client.post("/api/projects", json={"name": "Mon meuble"}).json()
        response = client.patch(
            f"/api/projects/{project['id']}",
            json={
                "revision": project["revision"],
                "name": "Chaise bleue",
                "settings": {**project["settings"], "intention": "Du chêne bleu"},
            },
        )
        assert response.status_code == 200
    with TestClient(create_app(tmp_path)) as client:
        restored = client.get(f"/api/projects/{project['id']}").json()
        assert restored["name"] == "Chaise bleue"
        assert restored["settings"]["intention"] == "Du chêne bleu"
        assert client.get("/api/projects").json()[0]["id"] == project["id"]


def test_stale_writes_do_not_overwrite_newer_settings(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        p = client.post("/api/projects", json={"name": "Chaise"}).json()
        url = f"/api/projects/{p['id']}"
        assert (
            client.patch(url, json={"revision": 0, "name": "Nouveau"}).status_code
            == 200
        )
        assert (
            client.patch(url, json={"revision": 0, "name": "Ancien"}).status_code == 409
        )
        assert client.get(url).json()["name"] == "Nouveau"


def test_crop_uses_original_pixels_and_survives_reload(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        p = client.post("/api/projects", json={"name": "Chaise"}).json()
        url = f"/api/projects/{p['id']}"
        uploaded = client.post(
            url + "/sketch?revision=0",
            files={
                "file": ("../dessin.png", image_bytes(), "image/png"),
            },
        )
        assert uploaded.status_code == 200
        p = uploaded.json()
        original_id = p["original"]["id"]
        cropped = client.post(
            url + "/crop",
            json={
                "revision": p["revision"],
                "x": 50,
                "y": 0,
                "width": 50,
                "height": 80,
            },
        )
        assert cropped.status_code == 200
        p = cropped.json()
        result = Image.open(io.BytesIO(client.get(p["sketch"]["url"]).content))
        assert result.size == (50, 80)
        assert result.getpixel((25, 40)) == (0, 0, 0)
        assert p["original"]["id"] == original_id
        assert p["sketch"]["id"] != original_id
        assert p["original"]["name"] == "dessin.png"


def test_invalid_upload_and_crop_leave_previous_sketch_intact(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        p = client.post("/api/projects", json={"name": "Chaise"}).json()
        url = f"/api/projects/{p['id']}"
        invalid = client.post(
            url + "/sketch?revision=0",
            files={"file": ("x.png", b"broken", "image/png")},
        )
        assert invalid.status_code == 422
        p = client.post(
            url + "/sketch?revision=0",
            files={"file": ("x.png", image_bytes(), "image/png")},
        ).json()
        crop = client.post(
            url + "/crop",
            json={
                "revision": p["revision"],
                "x": 95,
                "y": 0,
                "width": 20,
                "height": 30,
            },
        )
        assert crop.status_code == 422
        assert client.get(url).json()["sketch"]["id"] == p["sketch"]["id"]


def test_asset_routes_do_not_serve_arbitrary_files(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/api/assets/unknown").status_code == 404
        assert client.post("/api/projects", json={"name": "   "}).status_code == 422
