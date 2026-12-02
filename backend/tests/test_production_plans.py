import math
from xml.etree import ElementTree as ET

import pytest

from app.production import generate_production
from app.source_geometry import write_geometry
from test_production import parameters
from test_source_geometry import spec, DIMENSIONS


def test_printable_plan_has_coted_views_and_every_distinct_lamination_ply(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    result = generate_production(tmp_path / "g/mesh.json", parameters(), tmp_path / "p")
    assert "technical-plan.pdf" in result["files"]
    from pypdf import PdfReader

    pdf = PdfReader(tmp_path / "p/technical-plan.pdf")
    assert len(pdf.pages) == 3
    text = "\n".join(page.extract_text() for page in pdf.pages)
    assert all(
        name in text
        for name in ["Face", "Profil", "Dessus", "P01", "P05", "Nomenclature"]
    )
    assert f"Largeur {DIMENSIONS['width']:g} mm" in text
    assert f"Hauteur {DIMENSIONS['height']:g} mm" in text
    assert "sans compensation" in text
    for part in result["metadata"]["parts"]:
        assert f"{part['height_mm']:.2f} mm" in text
    svg = ET.parse(tmp_path / "p/technical-plan.svg").getroot()
    assert len(svg.findall(".//{*}g[@data-dimension]")) >= 6


def test_flat_part_plans_paginate_all_twenty_plies_without_omitting_parts(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    p = parameters().model_copy(
        update={"plies": 20, "stock_width": 10000, "stock_height": 10000}
    )
    result = generate_production(tmp_path / "g/mesh.json", p, tmp_path / "p")
    assert "technical-plan.pdf" in result["files"]
    from pypdf import PdfReader

    pdf = PdfReader(tmp_path / "p/technical-plan.pdf")
    assert len(pdf.pages) == 1 + math.ceil(22 / 4)
    text = "\n".join(page.extract_text() for page in pdf.pages[1:])
    assert all(f"P{i:02d}" in text for i in range(1, 23))
    for page in pdf.pages:
        assert float(page.mediabox.width) == pytest.approx(297 * 72 / 25.4, abs=0.01)
        assert float(page.mediabox.height) == pytest.approx(420 * 72 / 25.4, abs=0.01)
    assert len([f for f in result["files"] if f.startswith("part-plan-")]) == 6
