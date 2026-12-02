import csv
import json
import math

import ezdxf
import pytest
from xml.etree import ElementTree as ET
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from app.production import place_parts, generate_production
from app.source_geometry import write_geometry
from test_production import parameters, ready_project
from test_source_geometry import spec


def part(name="test", hole=None):
    return {
        "name": name,
        "thickness_mm": 18,
        "outline": list(box(0, 0, 100, 100).exterior.coords),
        "holes": [list(hole.exterior.coords)] if hole is not None else [],
    }


def test_placement_keeps_the_chosen_gap_instead_of_silently_increasing_it():
    p = parameters().model_copy(update={"gap": 8})
    placed = place_parts([part("left"), part("right")], p)
    assert placed[0]["flat"].distance(placed[1]["flat"]) == pytest.approx(8)


def test_gap_smaller_than_the_selected_cutter_is_rejected():
    from app.production import ProductionParameters

    with pytest.raises(ValueError, match="espace|Espace"):
        ProductionParameters.model_validate({**parameters().model_dump(), "gap": 3})


def test_cutter_cannot_enter_a_smaller_opening():
    from app.manufacturing import manufacturing_report

    placed = place_parts([part(hole=Point(50, 50).buffer(2))], parameters())
    report = manufacturing_report(placed, parameters())
    assert not report["ready"]
    assert report["issues"][0]["code"] == "inaccessible_hole"


def test_narrow_opening_passage_is_not_treated_as_two_accessible_pockets():
    from app.manufacturing import manufacturing_report

    hole = unary_union(
        [Point(30, 50).buffer(10), Point(60, 50).buffer(10), box(30, 48, 60, 52)]
    )
    report = manufacturing_report(
        place_parts([part(hole=hole)], parameters()), parameters()
    )
    assert not report["ready"]
    assert any(i["code"] == "disconnected_hole" for i in report["issues"])


def test_square_opening_reports_the_uncut_internal_corner_without_changing_contours():
    from app.manufacturing import manufacturing_report

    placed = place_parts([part(hole=box(30, 30, 70, 70))], parameters())
    original = placed[0]["flat"].wkb
    report = manufacturing_report(placed, parameters())
    assert report["ready"]
    issue = next(i for i in report["issues"] if i["code"] == "internal_radius")
    assert issue["severity"] == "warning" and issue["deviation_mm"] > 0.25
    assert placed[0]["flat"].wkb == original


def test_report_checks_bounds_and_clearance_for_each_stock_thickness():
    from app.manufacturing import manufacturing_report

    placed = place_parts([part("left"), part("right")], parameters())
    placed[1]["flat"] = placed[0]["flat"]
    placed[0]["flat"] = affinity.translate(placed[0]["flat"], xoff=-50)
    report = manufacturing_report(placed, parameters())
    assert not report["ready"]
    assert {i["code"] for i in report["issues"]} >= {"stock_bounds", "part_clearance"}


def test_export_has_closed_nominal_cuts_separate_labels_and_an_exact_cutlist(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    result = generate_production(tmp_path / "g/mesh.json", parameters(), tmp_path / "p")
    report = json.loads((tmp_path / "p/manufacturing-report.json").read_text())
    assert report["ready"] and report["parts_count"] == 5
    assert result["metadata"]["manufacturing"] == report
    rows = list(csv.DictReader((tmp_path / "p/cut-list.csv").open()))
    assert len(rows) == 5 and len({r["part_id"] for r in rows}) == 5
    doc = ezdxf.readfile(tmp_path / "p/cutting-3mm.dxf")
    assert doc.units == 4
    assert len(doc.modelspace().query('TEXT[layer=="LABELS"]')) == 3
    cuts = doc.modelspace().query('LWPOLYLINE[layer=="CUT"]')
    assert len(cuts) == 6 and all(c.closed for c in cuts)
    svg = ET.parse(tmp_path / "p/cutting-3mm.svg").getroot()
    assert svg.attrib["width"] == "1220.0mm"
    cut_group = svg.find("{*}g[@id='CUT']")
    assert cut_group.attrib["transform"] == "translate(0 2440.0) scale(1 -1)"
    svg_ring = cut_group.find(".//{*}polygon").attrib["points"].split()
    points = [tuple(map(float, xy.split(","))) for xy in svg_ring[:-1]]
    assert (
        Polygon(points).hausdorff_distance(Polygon(list(cuts[0].get_points("xy"))))
        < 0.0001
    )
    preview = ET.parse(tmp_path / "p/cutting-18mm-preview.svg").getroot()
    preview_box = list(map(float, preview.attrib["viewBox"].split()))
    assert preview_box[3] < parameters().stock_height / 2
    assert preview.find("{*}g[@id='LABELS']") is not None
    for row in rows:
        item = next(
            p for p in result["metadata"]["parts"] if p["part_id"] == row["part_id"]
        )
        assert float(row["width_mm"]) == pytest.approx(item["width_mm"], abs=0.001)
        assert float(row["height_mm"]) == pytest.approx(item["height_mm"], abs=0.001)


def test_human_confirmation_cannot_override_a_blocked_manufacturing_report(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app

    with TestClient(create_app(tmp_path)) as client:
        p, url = ready_project(client)
        p = client.post(
            url + "/production",
            json={"revision": p["revision"], "parameters": parameters().model_dump()},
        ).json()
        production = {
            **p["production"],
            "metadata": {
                **p["production"]["metadata"],
                "manufacturing": {
                    "version": 3,
                    "cutting_fingerprint": "0" * 64,
                    "ready": False,
                },
            },
        }
        p = client.app.state.store.update(
            p["id"], p["revision"], {"production": production}
        )
        response = client.post(
            url + "/production/validate",
            json={"revision": p["revision"], "production_id": production["id"]},
        )
        assert response.status_code == 422 and "découpe" in response.json()["detail"]


@pytest.mark.parametrize("width,ready", [(5.8, False), (6.02, True)])
def test_octagonal_opening_requires_real_clearance_even_if_erosion_is_nonempty(
    width, ready
):
    from app.manufacturing import manufacturing_report

    radius = width / 2 / math.cos(math.pi / 8)
    hole = Polygon(
        [
            (
                50 + radius * math.cos(i * math.pi / 4),
                50 + radius * math.sin(i * math.pi / 4),
            )
            for i in range(8)
        ]
    )
    report = manufacturing_report(
        place_parts([part(hole=hole)], parameters()), parameters()
    )
    assert report["ready"] is ready
    if not ready:
        assert any(i["code"] == "inaccessible_hole" for i in report["issues"])


def test_a_narrow_terminal_slot_cannot_disappear_into_a_radius_warning(tmp_path):
    source = spec().model_copy(deep=True)
    opening = unary_union([box(0.18, 0.22, 0.21, 0.25), box(0.20, 0.23, 0.265, 0.234)])
    source.traces["hole_outline"] = list(opening.exterior.coords)[:-1]
    write_geometry(source, tmp_path / "g")
    result = generate_production(tmp_path / "g/mesh.json", parameters(), tmp_path / "p")
    report = result["metadata"]["manufacturing"]
    assert not report["ready"]
    assert any(i["code"] == "narrow_hole_slot" for i in report["issues"])


@pytest.mark.parametrize("width,ready", [(3.4, False), (8, True)])
def test_curved_terminal_passages_are_checked_without_blocking_a_wider_passage(
    width, ready
):
    from app.manufacturing import manufacturing_report
    from shapely.geometry import LineString

    curve = [(30, 40)] + [
        (
            40 + 20 * math.cos(-math.pi / 2 + i * math.pi / 80),
            60 + 20 * math.sin(-math.pi / 2 + i * math.pi / 80),
        )
        for i in range(41)
    ]
    hole = unary_union(
        [
            Point(30, 40).buffer(10),
            LineString(curve).buffer(width / 2, cap_style="flat"),
        ]
    )
    report = manufacturing_report(
        place_parts([part(hole=hole)], parameters()), parameters()
    )
    assert report["ready"] is ready
    if not ready:
        assert any(i["code"] == "narrow_hole_slot" for i in report["issues"])


def test_a_local_acute_corner_remains_an_explicit_cam_radius_warning():
    from app.manufacturing import manufacturing_report

    hole = unary_union(
        [Point(30, 50).buffer(15), Polygon([(35, 43), (35, 57), (70, 50)])]
    )
    report = manufacturing_report(
        place_parts([part(hole=hole)], parameters()), parameters()
    )
    assert report["ready"]
    assert any(i["code"] == "internal_radius" for i in report["issues"])


def test_equal_decimal_stock_thickness_keeps_all_five_parts_in_one_vector_file(
    tmp_path,
):
    source = spec().model_copy(deep=True)
    source.dimensions.shell_thickness = 9.6
    source.dimensions.frame_thickness = 3.2
    write_geometry(source, tmp_path / "g")
    result = generate_production(tmp_path / "g/mesh.json", parameters(), tmp_path / "p")
    doc = ezdxf.readfile(tmp_path / "p/cutting-3.2mm.dxf")
    assert len(doc.modelspace().query('TEXT[layer=="LABELS"]')) == 5
    assert len(doc.modelspace().query('LWPOLYLINE[layer=="CUT"]')) == 8
    assert len(result["metadata"]["manufacturing"]["sheets"]) == 1
    svg = ET.parse(tmp_path / "p/cutting-3.2mm.svg").getroot()
    assert len(svg.findall(".//{*}g[@data-part-id]")) == 5


def test_distinct_stock_keys_cannot_share_a_rounded_filename(tmp_path):
    from app.production import vectors

    parts = [
        {**part("a"), "thickness_mm": 100.0001},
        {**part("b"), "thickness_mm": 100.0002},
    ]
    vectors(place_parts(parts, parameters()), parameters(), tmp_path)
    assert (tmp_path / "cutting-100.0001mm.dxf").exists()
    assert (tmp_path / "cutting-100.0002mm.dxf").exists()


def test_outdated_manufacturing_report_requires_regeneration_even_if_previously_approved(
    tmp_path,
):
    from fastapi.testclient import TestClient
    from app.main import create_app

    with TestClient(create_app(tmp_path)) as client:
        p, url = ready_project(client)
        p = client.post(
            url + "/production",
            json={"revision": p["revision"], "parameters": parameters().model_dump()},
        ).json()
        production = {
            **p["production"],
            "metadata": {
                **p["production"]["metadata"],
                "manufacturing": {"version": 1, "ready": True},
            },
        }
        p = client.app.state.store.update(
            p["id"], p["revision"], {"production": production}
        )
        assert (
            client.post(
                url + "/production/validate",
                json={"revision": p["revision"], "production_id": production["id"]},
            ).status_code
            == 422
        )
        client.app.state.store.update(
            p["id"], p["revision"], {"production": {**production, "validated": True}}
        )
        assert (
            client.get(
                url + "/package", params={"expected_production_id": production["id"]}
            ).status_code
            == 422
        )
