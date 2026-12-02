import io
import json
import shutil
import uuid
import zipfile

from fastapi import HTTPException
from fastapi.responses import FileResponse, Response

from .production import ProductionParameters, generate_production
from .workshop_plan import REPORT_VERSION
from .schemas import Input, Validation
from pydantic import Field


class ProductionRequest(Input):
    revision: int = Field(ge=0)
    parameters: ProductionParameters


class ProductionValidation(Input):
    revision: int = Field(ge=0)
    production_id: str


def current_batch(store, p):
    if (
        not p.get("geometry")
        or not p["geometry"]["validated"]
        or p["geometry"].get("dirty")
        or not p["validated_variant_id"]
    ):
        raise HTTPException(
            422, "Validez la forme et les quatre vues avant la fabrication."
        )
    job = store.job(p["validated_variant_id"])
    if (
        job["kind"] != "views"
        or job["status"] != "succeeded"
        or len(job.get("views", [])) != 4
        or job["geometry"]["id"] != p["geometry"]["id"]
    ):
        raise HTTPException(
            422,
            "Les anciens rendus et gabarits doivent être remplacés par les quatre vues du meuble contrôlé.",
        )
    scenes = [
        j
        for j in store.all_jobs(p["id"])
        if j["kind"] == "scene"
        and j["status"] == "succeeded"
        and j.get("parent_id") == job["id"]
        and j["id"] == p.get("validated_scene_id")
    ]
    if not scenes:
        raise HTTPException(
            422,
            "Créez et retenez une mise en situation du lot validé pour terminer le palier 1.",
        )
    return job, scenes


def register_production_routes(app, store, present):
    @app.post("/api/projects/{project_id}/scene/validate")
    def validate_scene(project_id: str, data: Validation):
        with store.lock:
            p = store.assert_revision(project_id, data.revision)
            job = store.job(data.job_id)
            if (
                job["project_id"] != project_id
                or job["kind"] != "scene"
                or job["status"] != "succeeded"
                or not job["output"]
                or not p["validated_variant_id"]
                or job["parent_id"] != p["validated_variant_id"]
            ):
                raise HTTPException(
                    422, "Choisissez une situation terminée du lot actuellement retenu."
                )
            return present(
                store.update(
                    project_id, data.revision, {"validated_scene_id": job["id"]}
                )
            )

    @app.post("/api/projects/{project_id}/production")
    def production(project_id: str, data: ProductionRequest):
        p = store.assert_revision(project_id, data.revision)
        batch, scenes = current_batch(store, p)
        production_id = uuid.uuid4().hex
        directory = store.root / "production" / production_id
        measurements = next(
            (
                j["result"].get("visible_dimensions", [])
                for j in store.all_jobs(project_id)
                if j["kind"] == "trace"
                and j["status"] == "succeeded"
                and j["sketch"]["id"] == p["clean_validation"]["asset"]["id"]
            ),
            [],
        )
        try:
            result = generate_production(
                store.root / "geometry" / p["geometry"]["id"] / "mesh.json",
                data.parameters,
                directory,
                measurements,
                store.root / "views" / batch["id"] / "model.glb"
                if batch.get("model_url")
                else None,
            )
            result.update(
                id=production_id,
                validated=False,
                validation_version=2,
                batch_id=batch["id"],
                scene_id=scenes[0]["id"],
                geometry_id=p["geometry"]["id"],
                urls={
                    name: f"/api/projects/{project_id}/production/{production_id}/files/{name}"
                    for name in result["files"]
                },
            )
            return present(
                store.update(
                    project_id,
                    data.revision,
                    {
                        "production_settings": data.parameters.model_dump(),
                        "production": result,
                    },
                )
            )
        except ValueError as error:
            shutil.rmtree(directory, ignore_errors=True)
            raise HTTPException(422, str(error)) from None
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    @app.post("/api/projects/{project_id}/production/validate")
    def validate_production(project_id: str, data: ProductionValidation):
        with store.lock:
            p = store.assert_revision(project_id, data.revision)
            batch, _ = current_batch(store, p)
            result = p.get("production")
            if (
                not result
                or result["id"] != data.production_id
                or result["batch_id"] != batch["id"]
                or result.get("scene_id") != p.get("validated_scene_id")
                or result["geometry_id"] != p["geometry"]["id"]
            ):
                raise HTTPException(
                    422,
                    "Contrôlez les pièces correspondant au modèle et au lot actuels.",
                )
            if result.get("validation_version") != 2:
                raise HTTPException(
                    422, "Régénérez le dossier avec les contrôles actuels."
                )
            report = result.get("metadata", {}).get("manufacturing")
            if (
                not report
                or report.get("version") != REPORT_VERSION
                or not report.get("ready")
            ):
                raise HTTPException(
                    422,
                    "Régénérez le dossier et corrigez les points bloquants de découpe avant validation.",
                )
            if not report.get("approval_ready"):
                raise HTTPException(
                    422,
                    "Complétez la préparation atelier et les traitements des angles avant validation.",
                )
            from .source_geometry import (
                SourceGeometry,
                build_source_model,
                validate_contacts,
            )

            try:
                validate_contacts(
                    build_source_model(
                        SourceGeometry.model_validate(p["geometry"]["spec"])
                    )
                )
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            return present(
                store.update(
                    project_id,
                    data.revision,
                    {"production": {**result, "validated": True}},
                )
            )

    @app.get("/api/projects/{project_id}/production/{production_id}/files/{filename}")
    def production_file(project_id: str, production_id: str, filename: str):
        p = store.project(project_id)
        result = p.get("production")
        if (
            not result
            or result["id"] != production_id
            or filename not in result["files"]
        ):
            raise HTTPException(404, "Fichier de production introuvable.")
        return FileResponse(store.root / "production" / production_id / filename)

    @app.get("/api/projects/{project_id}/package")
    def package(project_id: str, expected_production_id: str):
        with store.lock:
            p = store.project(project_id)
            batch, scenes = current_batch(store, p)
            result = p.get("production")
            if not result or result["id"] != expected_production_id:
                raise HTTPException(
                    409,
                    "Le dossier a changé. Rechargez la synthèse avant de télécharger.",
                )
            if result.get("validation_version") != 2:
                raise HTTPException(
                    422,
                    "Régénérez le dossier pour contrôler le développé de chaque pli.",
                )
            report = result.get("metadata", {}).get("manufacturing")
            if report is not None and (
                report.get("version") != REPORT_VERSION
                or not report.get("ready")
                or not report.get("approval_ready")
            ):
                raise HTTPException(
                    422, "Régénérez le dossier avec les contrôles de découpe actuels."
                )
            if not result["validated"]:
                raise HTTPException(
                    422,
                    "Validez les pièces et le plan avant de télécharger le package.",
                )
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in result["files"]:
                    archive.write(
                        store.root / "production" / result["id"] / name,
                        "fabrication/" + name,
                    )
                for name, asset in [
                    ("croquis-original", p["original"]),
                    ("croquis-recadre", p["sketch"]),
                    ("croquis-corrige", p.get("corrected")),
                    ("croquis-valide", p["clean_validation"]["asset"]),
                ]:
                    if asset:
                        archive.write(
                            store.asset_path(asset["id"]), "images/" + name + ".png"
                        )
                for view in batch["views"]:
                    archive.write(
                        store.asset_path(view["asset"]["id"]),
                        "images/" + view["key"] + ".png",
                    )
                for i, scene in enumerate(scenes):
                    archive.write(
                        store.asset_path(scene["output"]["id"]),
                        f"images/lifestyle-{i + 1}.png",
                    )
                archive.write(
                    store.root / "geometry" / p["geometry"]["id"] / "geometry.json",
                    "source-traces.json",
                )
                archive.writestr(
                    "projet.json",
                    json.dumps(
                        {
                            "project": p,
                            "batch": batch,
                            "scenes": scenes,
                            "credits": "Références Atto © Anthony, fournies pour le hackathon.",
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                )
                from xml.sax.saxutils import escape

                archive.writestr(
                    "synthese.html",
                    f'<!doctype html><html lang="fr"><meta charset="utf-8"><title>{escape(p["name"])}</title><style>body{{font:16px system-ui;max-width:1000px;margin:40px auto}}img{{width:45%;max-width:450px}}</style><h1>{escape(p["name"])}</h1><h2>Avant</h2><img src="images/croquis-original.png" alt="Croquis original"><h2>Après</h2>'
                    + "".join(
                        f'<img src="images/{v["key"]}.png" alt="{v["name"]}">'
                        for v in batch["views"]
                    )
                    + '<h2>En situation</h2><img src="images/lifestyle-1.png"><p><a href="fabrication/model.glb">Modèle GLB</a> · <a href="fabrication/model.step">STEP facetté</a> · <a href="fabrication/assembly-guide.html">Guide d’assemblage</a></p><p>Références Atto © Anthony. Paramètres et limites dans fabrication/parameters.json.</p></html>',
                )
            return Response(
                buffer.getvalue(),
                media_type="application/zip",
                headers={
                    "Content-Disposition": 'attachment; filename="package-production.zip"'
                },
            )
