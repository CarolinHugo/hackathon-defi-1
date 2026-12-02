import csv
import json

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
                "manufacturing": {"version": 1, "ready": False},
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
