import io
from pathlib import Path

import numpy as np
from PIL import Image

from app.contours import grounded_traces
from app.images import control_image


def test_contours_are_grounded_in_actual_chair_lines_and_keep_opening():
    source = Path(__file__).parent / "fixtures/chair-clean.png"
    clean = Image.open(source)
    proposal = grounded_traces(clean)
    assert proposal["supported"] is True
    assert len(proposal["traces"]["hole_outline"]) >= 6
    for group in proposal["traces"].values():
        assert all(0 <= value <= 1 for point in group for value in point)
    assert proposal["method"] == "source-contours"


def test_blank_image_never_returns_a_replacement_chair():
    proposal = grounded_traces(Image.new("RGB", (512, 512), "white"))
    assert proposal["supported"] is False
    assert all(not points for points in proposal["traces"].values())


def test_image_grounded_contours_preserve_opening_in_closed_source_mesh():
    from app.source_geometry import SourceGeometry, build_source_model

    proposal = grounded_traces(
        Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    )
    model = build_source_model(
        SourceGeometry(
            source_asset_id="chair-clean",
            traces=proposal["traces"],
            dimensions={
                "width": 500,
                "height": 800,
                "depth": 450,
                "seat_height": 450,
                "shell_thickness": 9,
                "frame_thickness": 18,
                "frame_width": 32,
                "frame_inset": 12,
            },
        )
    )
    assert len(model.parts[0].flat.interiors) == 1
    assert all(part.mesh.is_watertight for part in model.parts)


def test_incompatible_source_rails_cannot_be_validated_for_production():
    from app.source_geometry import (
        SourceGeometry,
        build_source_model,
        validate_contacts,
    )
    from test_source_geometry import DIMENSIONS
    import pytest

    proposal = grounded_traces(
        Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    )
    model = build_source_model(
        SourceGeometry(
            source_asset_id="drawing", traces=proposal["traces"], dimensions=DIMENSIONS
        )
    )
    with pytest.raises(ValueError, match="flanc|coque"):
        validate_contacts(model)


def test_perspective_planes_cannot_collapse_the_seat_back_join():
    from app.source_geometry import SourceGeometry, build_source_model
    from test_source_geometry import DIMENSIONS
    import pytest

    traces = grounded_traces(
        Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    )["traces"]
    traces["seat_quad"] = [
        [x / 512, y / 512] for x, y in [[175, 248], [264, 269], [319, 245], [231, 227]]
    ]
    with pytest.raises(ValueError, match="raccord"):
        build_source_model(
            SourceGeometry(
                source_asset_id="drawing", traces=traces, dimensions=DIMENSIONS
            )
        )
