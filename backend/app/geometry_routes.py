import shutil
import uuid

from fastapi import HTTPException
from fastapi.responses import FileResponse
from pydantic import ValidationError

from .schemas import GeometryRequest, GeometryValidation
from .source_geometry import (
    SourceGeometry,
    write_geometry,
    build_source_model,
    validate_contacts,
    geometry_fingerprint,
)
from .reconstruction import propose_reconstruction, quality_report


def register_geometry_routes(app, store, present):
    @app.post("/api/projects/{project_id}/geometry/fit")
    def fit_geometry(project_id: str, data: GeometryRequest):
        project = store.assert_revision(project_id, data.revision)
        try:
            spec = SourceGeometry.model_validate(data.spec)
        except ValidationError as error:
            raise HTTPException(
                422, "; ".join(e["msg"] for e in error.errors())
            ) from None
        if (
            not project["clean_validation"]
            or spec.source_asset_id != project["clean_validation"]["asset"]["id"]
        ):
            raise HTTPException(
                422,
                "La proposition doit utiliser le croquis propre actuellement validé.",
            )
        result = propose_reconstruction(spec)
        with store.lock:
            store.assert_revision(project_id, data.revision)
            return {
                **result,
                "base_revision": data.revision,
                "base_fingerprint": geometry_fingerprint(spec),
            }

    @app.post("/api/projects/{project_id}/geometry")
    def geometry(project_id: str, data: GeometryRequest):
        p = store.assert_revision(project_id, data.revision)
        try:
            spec = SourceGeometry.model_validate(data.spec)
        except ValidationError as error:
            raise HTTPException(
                422, "; ".join(e["msg"] for e in error.errors())
            ) from None
        if (
            not p["clean_validation"]
            or spec.source_asset_id != p["clean_validation"]["asset"]["id"]
        ):
            raise HTTPException(
                422, "La géométrie doit utiliser le croquis propre actuellement validé."
            )
        geometry_id = uuid.uuid4().hex
        directory = store.root / "geometry" / geometry_id
        try:
            result = write_geometry(spec, directory)
            result.update(
                id=geometry_id,
                validated=False,
                dirty=False,
                source_asset=p["clean_validation"]["asset"],
                spec=spec.model_dump(),
                urls={
                    name: f"/api/projects/{project_id}/geometry/{geometry_id}/files/{name}"
                    for name in result["files"]
                },
            )
            return present(
                store.update(
                    project_id,
                    data.revision,
                    {"geometry": result, "geometry_draft": spec.model_dump()},
                )
            )
        except ValueError as error:
            shutil.rmtree(directory, ignore_errors=True)
            raise HTTPException(422, str(error)) from None
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    @app.post("/api/projects/{project_id}/geometry/validate")
    def validate_geometry(project_id: str, data: GeometryValidation):
        with store.lock:
            p = store.assert_revision(project_id, data.revision)
            if (
                not p["geometry"]
                or p["geometry"].get("dirty")
                or p["geometry"]["id"] != data.geometry_id
                or not p["clean_validation"]
                or p["geometry"]["spec"]["source_asset_id"]
                != p["clean_validation"]["asset"]["id"]
            ):
                raise HTTPException(
                    422,
                    "Contrôlez une géométrie correspondant au croquis propre actuel.",
                )
            try:
                spec = SourceGeometry.model_validate(p["geometry"]["spec"])
                model = build_source_model(spec)
                validate_contacts(model)
                quality = quality_report(spec, model)
                if not quality["ready"]:
                    raise ValueError(
                        "Les dimensions calculées diffèrent des dimensions choisies. Contrôlez les plans et le profil avant validation."
                    )
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            return present(
                store.update(
                    project_id,
                    data.revision,
                    {"geometry": {**p["geometry"], "validated": True}},
                )
            )

    @app.get("/api/projects/{project_id}/geometry/{geometry_id}/files/{filename}")
    def geometry_file(project_id: str, geometry_id: str, filename: str):
        p = store.project(project_id)
        if (
            not p["geometry"]
            or p["geometry"]["id"] != geometry_id
            or filename not in p["geometry"]["files"]
        ):
            raise HTTPException(404, "Fichier de géométrie introuvable.")
        return FileResponse(
            store.root / "geometry" / geometry_id / filename,
            media_type="model/gltf-binary"
            if filename.endswith(".glb")
            else "application/json",
        )
