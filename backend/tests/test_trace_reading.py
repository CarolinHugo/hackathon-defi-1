import json
from pathlib import Path
import httpx
from app.vision import propose_traces


def test_vision_reads_dimensions_without_delegating_point_coordinates(monkeypatch):
    payloads = []

    class LocalClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            payloads.append(kwargs["json"])
            return httpx.Response(
                200,
                json={"response": json.dumps({"visible_dimensions": []})},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.vision.httpx.Client", LocalClient)
    result = propose_traces(Path(__file__).parent / "fixtures/chair-clean.png")
    assert result["supported"] and len(result["traces"]["hole_outline"]) >= 6
    assert result["visible_dimensions"] == []
    assert "traces" not in payloads[0]["format"]["properties"]


def test_dimensions_are_read_from_source_crop_not_the_clean_diffusion_image(
    monkeypatch, tmp_path
):
    import base64, io
    from PIL import Image

    received = []

    class LocalClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, **kwargs):
            received.append(kwargs["json"])
            return httpx.Response(
                200,
                json={"response": '{"visible_dimensions":[]}'},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.vision.httpx.Client", LocalClient)
    Image.new("RGB", (100, 80), "red").save(tmp_path / "source.png")
    propose_traces(
        Path(__file__).parent / "fixtures/chair-clean.png", tmp_path / "source.png"
    )
    sent = Image.open(io.BytesIO(base64.b64decode(received[0]["images"][0])))
    assert sent.width / sent.height == 1.25 and sent.getpixel((0, 0)) == (255, 0, 0)
