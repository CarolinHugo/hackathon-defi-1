import os
import io
import json
import zipfile
import uuid
import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
import httpx

from .schemas import (
    CreateProject,
    Crop,
    PatchProject,
    JobRequest,
    Validation,
    CadRequest,
    CadValidation,
    Rectify,
    DrawingValidation,
)
from .store import Store
from .jobs import Worker
from .materials import WOODS

ROOT = Path(__file__).resolve().parents[2]


def create_app(data_dir=None, start_worker=False):
    store = Store(
        Path(data_dir or os.environ.get("SKETCH2CNC_DATA", ROOT / ".local-data"))
    )
    worker = Worker(store)

    @asynccontextmanager
    async def lifespan(app):
        if start_worker:
            worker.start()
        yield
        worker.close()

    app = FastAPI(title="Sketch2CNC local", version="0.2.0", lifespan=lifespan)
    app.state.store = store

    @app.get("/api/materials")
    def materials():
        return WOODS

    def present(project):
        return {**project, "jobs": store.all_jobs(project["id"])}

    @app.get("/api/projects")
    def projects():
        return [present(p) for p in store.projects()]

    @app.post("/api/projects", status_code=201)
    def create(data: CreateProject):
        project = store.create(data.name)
        if data.template == "atto":
            asset = store.import_image(
                (ROOT / "public/assets/atto-sketch.jpg").read_bytes(),
                "Atto — Anthony.jpg",
            )
            project = store.update(
                project["id"], 0, {"original": asset, "sketch": asset}
            )
        return present(project)

    @app.get("/api/projects/{project_id}")
    def project(project_id: str):
        return present(store.project(project_id))

    @app.patch("/api/projects/{project_id}")
    def patch(project_id: str, data: PatchProject):
        changes = data.model_dump(exclude={"revision"}, exclude_none=True)
        return present(store.update(project_id, data.revision, changes))

    @app.post("/api/projects/{project_id}/sketch")
    def upload(project_id: str, revision: int, file: UploadFile = File()):
        with store.lock:
            store.assert_revision(project_id, revision)
            content = file.file.read(30 * 1024 * 1024 + 1)
            if len(content) > 30 * 1024 * 1024:
                raise HTTPException(
                    413, "L’image dépasse 30 Mo. Réduisez sa taille avant l’import."
                )
            asset = store.import_image(content, file.filename or "croquis.png")
            return present(
                store.update(
                    project_id,
                    revision,
                    {
                        "original": asset,
                        "sketch": asset,
                        "crop": None,
                        "stage": "sketch",
                    },
                )
            )

    @app.post("/api/projects/{project_id}/crop")
    def crop(project_id: str, data: Crop):
        return present(store.crop(project_id, data))

    @app.post("/api/projects/{project_id}/rectify")
    def rectify(project_id: str, data: Rectify):
        return present(store.rectify(project_id, data))

    @app.post("/api/projects/{project_id}/drawing/validate")
    def validate_drawing(project_id: str, data: DrawingValidation):
        return present(store.validate_drawing(project_id, data))

    @app.get("/api/assets/{asset_id}")
    def image(asset_id: str):
        return FileResponse(store.asset_path(asset_id), media_type="image/png")

    @app.post("/api/projects/{project_id}/jobs", status_code=202)
    def generate(project_id: str, data: JobRequest):
        return store.create_job(project_id, data)

    @app.post("/api/projects/{project_id}/validate")
    def validate(project_id: str, data: Validation):
        return present(store.validate(project_id, data))

    @app.get("/api/projects/{project_id}/export")
    def export(project_id: str, expected_job_id: str):
        with store.lock:
            project = store.project(project_id)
            if not project["validated_variant_id"]:
                raise HTTPException(
                    422, "Validez un rendu avant d’exporter la sélection."
                )
            if project["validated_variant_id"] != expected_job_id:
                raise HTTPException(
                    409,
                    "Le rendu retenu a changé dans un autre onglet. Rechargez le projet avant d’exporter.",
                )
            job = store.job(project["validated_variant_id"])
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, asset in (
                    ("croquis-original.png", project["original"]),
                    ("croquis-recadre.png", project["sketch"]),
                    ("rendu-valide.png", job["output"]),
                ):
                    archive.write(store.asset_path(asset["id"]), name)
                metadata = {
                    "version": 2,
                    "project": project,
                    "validated_render": job,
                    "credits": "Références Atto © Anthony, fournies pour le hackathon. Rendus générés localement avec DreamShaper 8, ControlNet et LCM.",
                }
                archive.writestr(
                    "projet.json", json.dumps(metadata, ensure_ascii=False, indent=2)
                )
                for scene in store.all_jobs(project_id):
                    if (
                        scene["kind"] == "scene"
                        and scene["status"] == "succeeded"
                        and scene.get("parent_id") == job["id"]
                    ):
                        archive.write(
                            store.asset_path(scene["output"]["id"]),
                            f"situations/{scene['id']}.png",
                        )
            return Response(
                buffer.getvalue(),
                media_type="application/zip",
                headers={
                    "Content-Disposition": 'attachment; filename="selection-sketch2cnc.zip"'
                },
            )

    @app.get("/api/health")
    def health():
        result = {
            "local": True,
            "comfyui": False,
            "ollama": False,
            "vision_model": False,
        }
        with httpx.Client(timeout=2, trust_env=False) as client:
            try:
                response = client.get("http://127.0.0.1:8188/system_stats")
                result["comfyui"] = response.is_success
            except httpx.HTTPError:
                pass
            try:
                response = client.get("http://127.0.0.1:11434/api/tags")
                response.raise_for_status()
                result["ollama"] = True
                result["vision_model"] = any(
                    m["name"] == "qwen2.5vl:7b" for m in response.json()["models"]
                )
            except (httpx.HTTPError, ValueError, KeyError):
                pass
        return result

    @app.post("/api/projects/{project_id}/cad")
    def cad(project_id: str, data: CadRequest):
        from .cad import ChairParameters, generate_cad
        from pydantic import ValidationError

        store.assert_revision(project_id, data.revision)
        if not data.confirmed_template:
            raise HTTPException(
                422,
                "Choisissez et confirmez le gabarit de construction avant de le générer.",
            )
        try:
            parameters = ChairParameters.model_validate(data.parameters)
        except ValidationError as error:
            raise HTTPException(
                422, "; ".join(e["msg"] for e in error.errors())
            ) from None
        cad_id = uuid.uuid4().hex
        directory = store.root / "cad" / cad_id
        try:
            manifest = generate_cad(parameters, directory)
            result = {
                "id": cad_id,
                "validated": False,
                **manifest,
                "urls": {
                    name: f"/api/projects/{project_id}/cad/{cad_id}/files/{name}"
                    for name in manifest["files"]
                },
            }
            dimensions = {
                k: str(v) for k, v in parameters.model_dump().items() if k != "template"
            }
            return present(
                store.update(
                    project_id, data.revision, {"cad": result, "dimensions": dimensions}
                )
            )
        except ValueError as error:
            shutil.rmtree(directory, ignore_errors=True)
            raise HTTPException(422, str(error)) from None
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    def current_cad(project_id):
        project = store.project(project_id)
        if not project["cad"]:
            raise HTTPException(422, "Générez le modèle avec les paramètres actuels.")
        return project, project["cad"]

    @app.post("/api/projects/{project_id}/cad/validate")
    def validate_cad(project_id: str, data: CadValidation):
        with store.lock:
            project = store.assert_revision(project_id, data.revision)
            if not project["cad"] or project["cad"]["id"] != data.cad_id:
                raise HTTPException(
                    422, "Ce modèle ne correspond plus aux paramètres actuels."
                )
            return present(
                store.update(
                    project_id,
                    data.revision,
                    {"cad": {**project["cad"], "validated": True}},
                )
            )

    @app.get("/api/projects/{project_id}/cad/{cad_id}/files/{filename}")
    def cad_file(project_id: str, cad_id: str, filename: str):
        _, result = current_cad(project_id)
        if result["id"] != cad_id or filename not in result["files"]:
            raise HTTPException(404, "Fichier introuvable.")
        types = {
            ".glb": "model/gltf-binary",
            ".svg": "image/svg+xml",
            ".json": "application/json",
            ".step": "model/step",
            ".dxf": "image/vnd.dxf",
        }
        return FileResponse(
            store.root / "cad" / result["id"] / filename,
            media_type=types[Path(filename).suffix],
        )

    @app.get("/api/projects/{project_id}/cad/export")
    def cad_export(project_id: str, expected_cad_id: str):
        _, result = current_cad(project_id)
        if result["id"] != expected_cad_id:
            raise HTTPException(
                409,
                "Le modèle a changé dans un autre onglet. Rechargez le projet avant d’exporter.",
            )
        if not result["validated"]:
            raise HTTPException(
                422,
                "Contrôlez puis validez le modèle et ses paramètres avant l’export.",
            )
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name in result["files"]:
                archive.write(store.root / "cad" / result["id"] / name, name)
        return Response(
            buffer.getvalue(),
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="fabrication-sketch2cnc.zip"'
            },
        )

    from .geometry_routes import register_geometry_routes

    register_geometry_routes(app, store, present)

    return app


app = create_app(start_worker=True)
