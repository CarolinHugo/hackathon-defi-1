import os
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .schemas import CreateProject, Crop, PatchProject
from .store import Store

ROOT = Path(__file__).resolve().parents[2]


def create_app(data_dir=None):
    store = Store(Path(data_dir or os.environ.get("SKETCH2CNC_DATA", ROOT / ".local-data")))
    app = FastAPI(title="Sketch2CNC local", version="0.2.0")
    app.state.store = store

    @app.get("/api/projects")
    def projects():
        return store.projects()

    @app.post("/api/projects", status_code=201)
    def create(data: CreateProject):
        project = store.create(data.name)
        if data.template == "atto":
            asset = store.import_image((ROOT / "public/assets/atto-sketch.jpg").read_bytes(), "Atto — Anthony.jpg")
            project = store.update(project["id"], 0, {"original": asset, "sketch": asset})
        return project

    @app.get("/api/projects/{project_id}")
    def project(project_id: str):
        return store.project(project_id)

    @app.patch("/api/projects/{project_id}")
    def patch(project_id: str, data: PatchProject):
        changes = data.model_dump(exclude={"revision"}, exclude_none=True)
        return store.update(project_id, data.revision, changes)

    @app.post("/api/projects/{project_id}/sketch")
    def upload(project_id: str, revision: int, file: UploadFile = File()):
        with store.lock:
            store.assert_revision(project_id, revision)
            content = file.file.read(30 * 1024 * 1024 + 1)
            if len(content) > 30 * 1024 * 1024:
                raise HTTPException(413, "L’image dépasse 30 Mo. Réduisez sa taille avant l’import.")
            asset = store.import_image(content, file.filename or "croquis.png")
            return store.update(project_id, revision, {"original": asset, "sketch": asset, "crop": None, "stage": "sketch"})

    @app.post("/api/projects/{project_id}/crop")
    def crop(project_id: str, data: Crop):
        return store.crop(project_id, data)

    @app.get("/api/assets/{asset_id}")
    def image(asset_id: str):
        return FileResponse(store.asset_path(asset_id), media_type="image/png")

    return app


app = create_app()
