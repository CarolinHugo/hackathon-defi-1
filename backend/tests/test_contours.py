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


def test_small_and_mirrored_drawings_keep_source_geometry():
    from PIL import ImageOps
    from app.source_geometry import SourceGeometry, build_source_model
    from test_source_geometry import DIMENSIONS

    image = Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    for variant in [image.resize((256, 256)), ImageOps.mirror(image)]:
        proposal = grounded_traces(variant)
        assert proposal["supported"], proposal["reason"]
        spec = SourceGeometry(
            source_asset_id="fixture", traces=proposal["traces"], dimensions=DIMENSIONS
        )
        model = build_source_model(spec)
        assert len(model.parts[0].flat.interiors) == 1
        assert all(part.mesh.is_volume for part in model.parts)


def test_proposed_seat_plane_contains_the_drawn_seat_instead_of_skewing_it():
    from app.source_geometry import projective

    proposal = grounded_traces(
        Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    )
    traces = proposal["traces"]
    rectified = projective(
        traces["seat_outline"], traces["seat_quad"], [[0, 0], [1, 0], [1, 1], [0, 1]]
    )
    assert np.min(rectified) >= -0.01
    assert np.max(rectified) <= 1.01


def test_padding_preserves_actual_source_coordinates():
    from shapely.geometry import Polygon

    image = Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    padded = Image.new("RGB", (1012, 912), "white")
    padded.paste(image, (220, 180))
    base = grounded_traces(image)
    moved = grounded_traces(padded)
    assert moved["supported"]
    original = Polygon(base["traces"]["hole_outline"])
    remapped = Polygon(
        [
            ((x * 1012 - 220) / 512, (y * 912 - 180) / 512)
            for x, y in moved["traces"]["hole_outline"]
        ]
    )
    assert original.hausdorff_distance(remapped) < 0.005


def test_ambiguous_sheet_requires_isolating_one_furniture():
    image = Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    sheet = Image.new("RGB", (1024, 512), "white")
    sheet.paste(image, (0, 0))
    sheet.paste(image, (512, 0))
    proposal = grounded_traces(sheet)
    assert not proposal["supported"]
    assert not any(proposal["traces"].values())


def test_all_three_actual_clean_proposals_preserve_the_dossier_opening():
    from app.source_geometry import SourceGeometry, build_source_model
    from test_source_geometry import DIMENSIONS

    for filename in [
        "chair-clean.png",
        "chair-clean-net.png",
        "chair-clean-affirmed.png",
    ]:
        proposal = grounded_traces(
            Image.open(Path(__file__).parent / "fixtures" / filename)
        )
        assert proposal["supported"], (filename, proposal["reason"])
        model = build_source_model(
            SourceGeometry(
                source_asset_id=filename,
                traces=proposal["traces"],
                dimensions=DIMENSIONS,
            )
        )
        assert model.parts[0].mesh.euler_number == 0
        assert all(part.mesh.is_volume for part in model.parts)


def test_back_plane_does_not_displace_the_seat_by_rescaling_an_outside_outline():
    from app.source_geometry import projective

    proposal = grounded_traces(
        Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    )
    traces = proposal["traces"]
    rectified = projective(
        traces["back_outline"], traces["back_quad"], [[0, 0], [1, 0], [1, 1], [0, 1]]
    )
    assert np.min(rectified) >= -0.01
    assert np.max(rectified) <= 1.01


def test_extra_visible_opening_is_not_silently_removed_from_reconstruction():
    from PIL import ImageDraw

    image = Image.open(Path(__file__).parent / "fixtures/chair-clean.png").convert(
        "RGB"
    )
    ImageDraw.Draw(image).ellipse((267, 166, 292, 190), outline="black", width=3)
    proposal = grounded_traces(image)
    assert not proposal["supported"]
    assert "ouverture" in proposal["reason"]


def test_rounded_back_keeps_its_width_and_center_after_rectification():
    from PIL import ImageOps
    from shapely.geometry import LineString, Polygon
    from app.source_geometry import projective

    source = Image.open(Path(__file__).parent / "fixtures/chair-clean.png")
    images = [source, source.resize((256, 256)), ImageOps.mirror(source)]
    images += [
        Image.open(Path(__file__).parent / "fixtures" / filename)
        for filename in ["chair-clean-net.png", "chair-clean-affirmed.png"]
    ]
    for image in images:
        proposal = grounded_traces(image)
        assert proposal["supported"], proposal["reason"]
        traces = proposal["traces"]
        back = Polygon(
            projective(
                traces["back_outline"],
                traces["back_quad"],
                [[0, 1], [1, 1], [1, 0], [0, 0]],
            )
        )
        # These drawings have a wide, centered back with rounded corners.
        # A corner fillet must not turn it into a narrow diagonal wedge.
        section = back.intersection(LineString([(-1, 0.9), (2, 0.9)]))
        xmin, _, xmax, _ = section.bounds
        assert xmax - xmin > 0.6
        assert abs((xmin + xmax) / 2 - 0.5) < 0.12


def test_small_second_opening_is_rejected_even_when_its_inner_contour_is_smaller():
    from PIL import ImageDraw

    for size in [8, 12, 18]:
        image = Image.open(Path(__file__).parent / "fixtures/chair-clean.png").convert(
            "RGB"
        )
        ImageDraw.Draw(image).ellipse(
            (267, 166, 267 + size, 166 + size), outline="black", width=2
        )
        proposal = grounded_traces(image)
        assert not proposal["supported"], f"second opening {size}px was discarded"
        assert "ouverture" in proposal["reason"]
