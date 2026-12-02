from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.images import compose_scene, trim_frame
from test_generation import project_with_sketch


def test_scene_requires_validated_studio_parent_and_keeps_snapshot(tmp_path):
    app = create_app(tmp_path)
    with TestClient(app) as client:
        p = project_with_sketch(client)
        url = f"/api/projects/{p['id']}"
        assert (
            client.post(
                url + "/jobs", json={"revision": p["revision"], "kind": "scene"}
            ).status_code
            == 422
        )
        render = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "render"}
        ).json()
        output = app.state.store.save_image(
            Image.new("RGB", (512, 512), "blue"), "render.png"
        )
        app.state.store.update_job(render["id"], status="succeeded", output=output)
        p = client.post(
            url + "/validate", json={"revision": p["revision"], "job_id": render["id"]}
        ).json()
        scene = client.post(
            url + "/jobs", json={"revision": p["revision"], "kind": "scene"}
        )
        assert scene.status_code == 202
        assert scene.json()["parent_id"] == render["id"]
        assert scene.json()["source"]["id"] == output["id"]
        assert scene.json()["settings"]["scene"] == p["settings"]["scene"]


def test_scene_composition_preserves_furniture_pixels():
    furniture = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    furniture.paste((12, 72, 131, 255), (180, 90, 330, 440))
    background = Image.new("RGB", (512, 512), (235, 220, 199))
    result = compose_scene(furniture, background)
    assert result.getpixel((256, 200)) == (12, 72, 131)
    assert result.getpixel((10, 10)) == (235, 220, 199)
    assert result.size == (512, 512)


def test_uniform_frame_is_removed_before_foreground_segmentation():
    framed = Image.new("RGB", (512, 512), (90, 90, 90))
    framed.paste((225, 222, 220), (140, 30, 370, 480))
    framed.paste((12, 72, 131), (200, 150, 300, 410))
    cropped, bounds = trim_frame(framed)
    assert bounds == (140, 30, 370, 480)
    assert cropped.size == (230, 450)
    assert cropped.getpixel((60, 120)) == (12, 72, 131)
