import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.jobs import Worker
from test_projects import image_bytes


def project_with_sketch(client):
    p = client.post("/api/projects", json={"name": "Chaise"}).json()
    p = client.post(
        f"/api/projects/{p['id']}/sketch?revision=0",
        files={"file": ("chair.png", image_bytes(), "image/png")},
    ).json()
    url = f"/api/projects/{p['id']}"
    job = client.post(
        url + "/jobs", json={"revision": p["revision"], "kind": "clean"}
    ).json()
    client.app.state.store.update_job(
        job["id"],
        status="succeeded",
        variants=[{"asset": p["sketch"], "name": "Trait fidèle", "seed": 1}],
    )
    return client.post(
        url + "/drawing/validate",
        json={
            "revision": p["revision"],
            "job_id": job["id"],
            "asset_id": p["sketch"]["id"],
        },
    ).json()


def test_job_requires_sketch_and_snapshots_inputs(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        empty = client.post("/api/projects", json={"name": "Vide"}).json()
        assert (
            client.post(
                f"/api/projects/{empty['id']}/jobs",
                json={"revision": 0, "kind": "render"},
            ).status_code
            == 422
        )
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        job = client.post(
            url + "/jobs",
            json={"revision": p["revision"], "kind": "render", "seed": 42},
        ).json()
        assert job["status"] == "queued"
        client.patch(
            url,
            json={
                "revision": p["revision"],
                "settings": {**p["settings"], "finish": "clay"},
            },
        )
        persisted = client.get(url).json()["jobs"][0]
        assert persisted["settings"]["finish"] == "blue"
        assert persisted["seed"] == 42
        assert persisted["sketch"]["id"] == p["sketch"]["id"]


def test_validation_rejects_pending_foreign_and_outdated_renders(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        job = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "render"}
        ).json()
        assert (
            client.post(
                url + "/validate", json={"revision": p["revision"], "job_id": job["id"]}
            ).status_code
            == 422
        )
        store = app.state.store
        asset = store.save_image(Image.new("RGB", (512, 512), "blue"), "render.png")
        store.update_job(job["id"], status="succeeded", output=asset)
        validated = client.post(
            url + "/validate", json={"revision": p["revision"], "job_id": job["id"]}
        )
        assert validated.status_code == 200
        p = validated.json()
        assert p["validated_variant_id"] == job["id"]
        p = client.patch(
            url,
            json={
                "revision": p["revision"],
                "settings": {**p["settings"], "intention": "Nouvelle forme"},
            },
        ).json()
        assert p["validated_variant_id"] is None
        assert (
            client.post(
                url + "/validate", json={"revision": p["revision"], "job_id": job["id"]}
            ).status_code
            == 422
        )
        other = project_with_sketch(client)
        assert (
            client.post(
                f"/api/projects/{other['id']}/validate",
                json={"revision": other["revision"], "job_id": job["id"]},
            ).status_code
            == 422
        )


def test_worker_persists_local_service_failure_and_recovers_interrupted_jobs(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        job = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "render"}
        ).json()
        worker = Worker(app.state.store, comfy_url="http://127.0.0.1:1")
        worker.run_one()
        failed = client.get(url).json()["jobs"][0]
        assert failed["status"] == "failed"
        assert "ComfyUI" in failed["error"]
        app.state.store.update_job(job["id"], status="running")
        worker.recover()
        assert client.get(url).json()["jobs"][0]["status"] == "failed"


def test_zip_contains_real_validated_image_and_snapshot(tmp_path):
    import zipfile

    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        job = client.post(
            url + "/jobs",
            json={"revision": p["revision"], "kind": "render", "seed": 42},
        ).json()
        asset = app.state.store.save_image(
            Image.new("RGB", (32, 32), "blue"), "render.png"
        )
        app.state.store.update_job(job["id"], status="succeeded", output=asset)
        assert client.get(url + "/export").status_code == 422
        client.post(
            url + "/validate", json={"revision": p["revision"], "job_id": job["id"]}
        )
        assert (
            client.get(
                url + "/export", params={"expected_job_id": "stale-render"}
            ).status_code
            == 409
        )
        response = client.get(url + "/export", params={"expected_job_id": job["id"]})
        archive = zipfile.ZipFile(io.BytesIO(response.content))
        image = Image.open(io.BytesIO(archive.read("rendu-valide.png")))
        assert image.getpixel((10, 10)) == (0, 0, 255)
        metadata = json.loads(archive.read("projet.json"))
        assert metadata["validated_render"]["seed"] == 42
        assert "croquis-original.png" in archive.namelist()


def test_control_image_is_padded_without_stretching(tmp_path):
    from app.images import control_image

    output = Image.open(io.BytesIO(control_image(Image.new("RGB", (100, 50), "black"))))
    assert output.size == (512, 512)
    assert output.getpixel((256, 256)) == (0, 0, 0)
    assert output.getpixel((256, 0)) == (255, 255, 255)


def test_control_image_removes_paper_tint_without_removing_dark_lines():
    from app.images import control_image

    paper = Image.new("RGB", (100, 100), (235, 230, 225))
    paper.paste("black", (45, 10, 55, 90))
    result = Image.open(io.BytesIO(control_image(paper)))
    assert result.getpixel((100, 100)) == (255, 255, 255)
    assert result.getpixel((256, 256)) == (0, 0, 0)
