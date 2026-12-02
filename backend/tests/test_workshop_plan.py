import io
import json

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.main import create_app
from app.production import ProductionParameters, generate_production
from app.source_geometry import write_geometry
from test_production import parameters, ready_project
from test_source_geometry import spec


def workshop():
    return {
        "fasteners": "Équerres démontables : références et quantités à comparer au montage à blanc.",
        "fastener_positions": "Sous la coque, sur les deux flancs ; reporter les positions sur un gabarit repéré.",
        "drilling": "Percer après contrôle du gabarit ; diamètre et profondeur selon les fixations retenues.",
        "mold": "Gabarit de moule issu du profil Y/Z ; contrôler le rayon sur un échantillon.",
        "adhesive": "Colle de lamellation choisie par le fabricant.",
        "clamping": "Serrage réparti avec cales de protection, suivant la fiche de la colle.",
        "cure_hours": 24,
        "grain": "Fil longitudinal selon le développé de chaque pli.",
    }


def reviewed_parameters(report, base=None):
    value = (base or parameters()).model_dump()
    value.update(
        workshop=workshop(),
        corner_plan={
            "geometry_fingerprint": report["geometry_fingerprint"],
            "cutting_fingerprint": report["cutting_fingerprint"],
            "tool_diameter_mm": report["tool_diameter_mm"],
            "operations": {
                issue["part_id"]: {
                    "method": "manual_finish",
                    "instructions": f"{issue['part_id']} : reprise manuelle des angles sur gabarit, contrôle du contour nominal avant montage.",
                }
                for issue in report["issues"]
                if issue["severity"] == "warning"
            },
        },
    )
    return ProductionParameters.model_validate(value)


def test_unresolved_corner_findings_and_incomplete_workshop_plan_block_approval(
    tmp_path,
):
    write_geometry(spec(), tmp_path / "g")
    result = generate_production(tmp_path / "g/mesh.json", parameters(), tmp_path / "p")
    report = result["metadata"]["manufacturing"]
    assert report["ready"] and not report["approval_ready"]
    assert report["version"] == 3
    assert set(report["preparation"]["unresolved_part_ids"]) == {
        i["part_id"] for i in report["issues"] if i["severity"] == "warning"
    }
    assert len(report["preparation"]["missing_workshop_fields"]) == 8


def test_every_corner_operation_is_exported_without_waiving_the_actual_warning(
    tmp_path,
):
    write_geometry(spec(), tmp_path / "g")
    first = generate_production(
        tmp_path / "g/mesh.json", parameters(), tmp_path / "first"
    )
    original = first["metadata"]["manufacturing"]
    chosen = reviewed_parameters(original)
    chosen.workshop.fasteners = (
        "Équerres <script>alert('x')</script> et vis inox choisies."
    )
    result = generate_production(
        tmp_path / "g/mesh.json", chosen, tmp_path / "reviewed"
    )
    report = result["metadata"]["manufacturing"]
    assert report["approval_ready"]
    assert report["issues"] == original["issues"]
    assert len(report["preparation"]["corner_operations"]) == len(original["issues"])
    assert (tmp_path / "first/cutting-3mm.dxf").read_text().split("ENTITIES")[1].split(
        "ENDSEC"
    )[0] == (tmp_path / "reviewed/cutting-3mm.dxf").read_text().split("ENTITIES")[
        1
    ].split("ENDSEC")[0]
    assert (tmp_path / "first/model.glb").read_bytes() == (
        tmp_path / "reviewed/model.glb"
    ).read_bytes()
    html = (tmp_path / "reviewed/assembly-guide.html").read_text()
    assert "<script>" not in html and "&lt;script&gt;" in html
    text = "\n".join(
        page.extract_text()
        for page in PdfReader(tmp_path / "reviewed/assembly-guide.pdf").pages
    )
    for issue in report["issues"]:
        assert issue["part_id"] in text
    assert "24" in text and "Reprise manuelle" in text
    assert "Préparation documentée" in text
    assert "validation atelier" in text
    assert "machining-operations.csv" in result["files"]
    saved = json.loads((tmp_path / "reviewed/manufacturing-report.json").read_text())
    assert saved == report


@pytest.mark.parametrize("change", ["tool", "geometry", "partial"])
def test_stale_or_partial_corner_operations_cannot_authorize_new_parts(
    tmp_path, change
):
    write_geometry(spec(), tmp_path / "g")
    first = generate_production(
        tmp_path / "g/mesh.json", parameters(), tmp_path / "first"
    )
    value = reviewed_parameters(first["metadata"]["manufacturing"]).model_dump()
    if change == "tool":
        value["tool_diameter"] = 7
    elif change == "geometry":
        value["corner_plan"]["geometry_fingerprint"] = "0" * 64
    else:
        del value["corner_plan"]["operations"]["P03"]
    result = generate_production(
        tmp_path / "g/mesh.json",
        ProductionParameters.model_validate(value),
        tmp_path / "next",
    )
    report = result["metadata"]["manufacturing"]
    assert not report["approval_ready"]
    assert "P03" in report["preparation"]["unresolved_part_ids"]


def test_long_workshop_notes_are_paginated_in_the_assembly_pdf(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    first = generate_production(
        tmp_path / "g/mesh.json", parameters(), tmp_path / "first"
    )
    value = reviewed_parameters(first["metadata"]["manufacturing"]).model_dump()
    for field in [
        "fasteners",
        "fastener_positions",
        "drilling",
        "mold",
        "adhesive",
        "clamping",
        "grain",
    ]:
        value["workshop"][field] = (
            ("Vérifier l’équerrage, le cœur du bois et les pièces repérées. " * 24)
            + "Fin "
            + field
        )
    result = generate_production(
        tmp_path / "g/mesh.json",
        ProductionParameters.model_validate(value),
        tmp_path / "long",
    )
    assert result["metadata"]["manufacturing"]["approval_ready"]
    pdf = PdfReader(tmp_path / "long/assembly-guide.pdf")
    assert len(pdf.pages) >= 4
    text = "\n".join(page.extract_text() for page in pdf.pages)
    assert "cœur" in text
    for field in [
        "fasteners",
        "fastener_positions",
        "drilling",
        "mold",
        "adhesive",
        "clamping",
        "grain",
    ]:
        assert "Fin " + field in text


def test_changed_ply_count_requires_reviewing_the_new_developed_parts(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    first = generate_production(
        tmp_path / "g/mesh.json", parameters(), tmp_path / "first"
    )
    value = reviewed_parameters(first["metadata"]["manufacturing"]).model_dump()
    value["plies"] = 2
    result = generate_production(
        tmp_path / "g/mesh.json",
        ProductionParameters.model_validate(value),
        tmp_path / "next",
    )
    assert not result["metadata"]["manufacturing"]["approval_ready"]


def test_legacy_corner_plan_can_be_regenerated_but_requires_new_review(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    first = generate_production(
        tmp_path / "g/mesh.json", parameters(), tmp_path / "first"
    )
    value = reviewed_parameters(first["metadata"]["manufacturing"]).model_dump()
    del value["corner_plan"]["cutting_fingerprint"]
    chosen = ProductionParameters.model_validate(value)
    result = generate_production(tmp_path / "g/mesh.json", chosen, tmp_path / "next")
    assert not result["metadata"]["manufacturing"]["approval_ready"]


def test_api_confirmation_and_package_cannot_bypass_unresolved_preparation(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        p, url = ready_project(client)
        response = client.post(
            url + "/production",
            json={"revision": p["revision"], "parameters": parameters().model_dump()},
        )
        assert response.status_code == 200
        p = response.json()
        production = p["production"]
        response = client.post(
            url + "/production/validate",
            json={"revision": p["revision"], "production_id": production["id"]},
        )
        assert (
            response.status_code == 422 and "préparation" in response.json()["detail"]
        )
        p = client.app.state.store.update(
            p["id"], p["revision"], {"production": {**production, "validated": True}}
        )
        assert (
            client.get(
                url + "/package", params={"expected_production_id": production["id"]}
            ).status_code
            == 422
        )
        chosen = reviewed_parameters(production["metadata"]["manufacturing"])
        p = client.post(
            url + "/production",
            json={"revision": p["revision"], "parameters": chosen.model_dump()},
        ).json()
        pid = p["production"]["id"]
        response = client.post(
            url + "/production/validate",
            json={"revision": p["revision"], "production_id": pid},
        )
        assert response.status_code == 200, response.text
        response = client.get(url + "/package", params={"expected_production_id": pid})
        assert response.status_code == 200
        from zipfile import ZipFile

        with ZipFile(io.BytesIO(response.content)) as archive:
            assert "fabrication/assembly-guide.pdf" in archive.namelist()
            assert "fabrication/machining-operations.csv" in archive.namelist()


def test_assembly_pdf_keeps_diameter_and_direction_symbols(tmp_path):
    write_geometry(spec(), tmp_path / "g")
    first = generate_production(
        tmp_path / "g/mesh.json", parameters(), tmp_path / "first"
    )
    chosen = reviewed_parameters(first["metadata"]["manufacturing"])
    chosen.workshop.drilling = "Perçage ⌀6 mm → ⌀8 mm ; contrôler le gabarit."
    generate_production(tmp_path / "g/mesh.json", chosen, tmp_path / "p")
    text = "\n".join(
        page.extract_text()
        for page in PdfReader(tmp_path / "p/assembly-guide.pdf").pages
    )
    assert "⌀6" in text and "→" in text and "⌀8" in text
