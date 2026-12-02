import io
import hashlib
import json
import sqlite3
import threading
import time
import uuid
import secrets
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

from .schemas import Settings
from .drawings import drawing_signature, rectify_image


def signature(sketch, settings):
    data = {
        "sketch": sketch["id"] if sketch else None,
        **{k: settings[k] for k in ("finish", "intention", "camera")},
        "material": settings.get("material", Settings().material.model_dump()),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "assets").mkdir(exist_ok=True)
        self.lock = threading.RLock()
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS assets (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, data TEXT NOT NULL);
            """)

    def connect(self):
        return sqlite3.connect(self.root / "projects.sqlite3", timeout=15)

    def project(self, project_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT data FROM projects WHERE id=?", (project_id,)
            ).fetchone()
        if not row:
            raise HTTPException(404, "Projet introuvable.")
        return self.normalize(json.loads(row[0]))

    @staticmethod
    def normalize(project):
        if "material" not in project["settings"]:
            legacy_color = {
                "natural": "#e8d5a5",
                "blue": "#91a5b8",
                "clay": "#a34d37",
            }.get(project["settings"].get("finish"), "#c4a06b")
            project["settings"]["material"] = {
                **Settings().material.model_dump(),
                "finish": "painted",
                "color": legacy_color,
            }
        for key in (
            "corrected",
            "correction",
            "clean_validation",
            "geometry",
            "geometry_draft",
            "views",
            "production",
            "validated_scene_id",
        ):
            project.setdefault(key, None)
        project.setdefault("production_settings", {})
        project.setdefault(
            "drawing_intention",
            "Conserver la silhouette, les proportions et les ouvertures. Un trait net sur fond blanc.",
        )
        return project

    def projects(self):
        with self.connect() as db:
            return sorted(
                [
                    self.normalize(json.loads(r[0]))
                    for r in db.execute("SELECT data FROM projects")
                ],
                key=lambda p: p["updated_at"],
                reverse=True,
            )

    def create(self, name):
        project = self.normalize(
            {
                "id": uuid.uuid4().hex,
                "name": name,
                "revision": 0,
                "created_at": time.time(),
                "updated_at": time.time(),
                "settings": Settings().model_dump(),
                "stage": "sketch",
                "dimensions": {"height": "", "width": "", "depth": "", "thickness": ""},
                "original": None,
                "sketch": None,
                "crop": None,
                "validated_variant_id": None,
                "cad": None,
            }
        )
        with self.connect() as db:
            db.execute(
                "INSERT INTO projects VALUES (?,?)",
                (project["id"], json.dumps(project)),
            )
        return project

    def update(self, project_id, revision, changes):
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT data FROM projects WHERE id=?", (project_id,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "Projet introuvable.")
            project = self.normalize(json.loads(row[0]))
            if project["revision"] != revision:
                raise HTTPException(
                    409, "Le projet a changé. Rechargez sa dernière version."
                )
            source_changed = (
                "sketch" in changes and changes["sketch"] != project["sketch"]
            )
            correction_changed = (
                "corrected" in changes and changes["corrected"] != project["corrected"]
            )
            drawing_changed = (
                "drawing_intention" in changes
                and changes["drawing_intention"] != project["drawing_intention"]
            )
            if source_changed:
                changes = {**changes, "corrected": None, "correction": None}
            if source_changed or correction_changed or drawing_changed:
                changes = {**changes, "clean_validation": None}
            if (
                source_changed
                or correction_changed
                or drawing_changed
                or (
                    "clean_validation" in changes
                    and changes["clean_validation"] != project["clean_validation"]
                )
            ):
                project.update(
                    validated_variant_id=None,
                    geometry=None,
                    geometry_draft=None,
                    views=None,
                    cad=None,
                    production=None,
                    validated_scene_id=None,
                )
            if signature(
                changes.get("sketch", project["sketch"]),
                changes.get("settings", project["settings"]),
            ) != signature(project["sketch"], project["settings"]):
                project["validated_variant_id"] = None
                project["validated_scene_id"] = None
                project["production"] = None
                project["validated_scene_id"] = None
            if (
                "dimensions" in changes
                and changes["dimensions"] != project["dimensions"]
            ):
                project["cad"] = None
            if (
                "geometry_draft" in changes
                and changes["geometry_draft"] != project["geometry_draft"]
                and project["geometry"]
            ):
                from .source_geometry import SourceGeometry, geometry_fingerprint

                try:
                    same = (
                        geometry_fingerprint(
                            SourceGeometry.model_validate(changes["geometry_draft"])
                        )
                        == project["geometry"]["fingerprint"]
                    )
                except ValueError:
                    same = False
                if not same:
                    project["geometry"] = {
                        **project["geometry"],
                        "validated": False,
                        "dirty": True,
                    }
                    project.update(
                        views=None,
                        cad=None,
                        validated_variant_id=None,
                        production=None,
                        validated_scene_id=None,
                    )
            if "geometry" in changes and changes["geometry"] != project["geometry"]:
                project.update(
                    views=None,
                    cad=None,
                    validated_variant_id=None,
                    production=None,
                    validated_scene_id=None,
                )
            if (
                "production_settings" in changes
                and changes["production_settings"] != project["production_settings"]
            ) or (
                "validated_variant_id" in changes
                and changes["validated_variant_id"] != project["validated_variant_id"]
            ):
                project["production"] = None
            if (
                "validated_scene_id" in changes
                and changes["validated_scene_id"] != project["validated_scene_id"]
            ):
                project["production"] = None
            if (
                "validated_variant_id" in changes
                and changes["validated_variant_id"] != project["validated_variant_id"]
            ):
                project["validated_scene_id"] = None
            project.update(changes)
            project["revision"] += 1
            project["updated_at"] = time.time()
            db.execute(
                "UPDATE projects SET data=? WHERE id=?",
                (json.dumps(project), project_id),
            )
            return project

    def assert_revision(self, project_id, revision):
        p = self.project(project_id)
        if p["revision"] != revision:
            raise HTTPException(
                409, "Le projet a changé. Rechargez sa dernière version."
            )
        return p

    def save_image(self, image, name):
        image = image.convert("RGB")
        asset_id = uuid.uuid4().hex
        path = self.root / "assets" / f"{asset_id}.png"
        temporary = path.with_suffix(".tmp")
        image.save(temporary, format="PNG")
        temporary.replace(path)
        asset = {
            "id": asset_id,
            "url": f"/api/assets/{asset_id}",
            "name": Path(name).name,
            "width": image.width,
            "height": image.height,
        }
        with self.connect() as db:
            db.execute("INSERT INTO assets VALUES (?,?)", (asset_id, json.dumps(asset)))
        return asset

    def import_image(self, content, name):
        try:
            with Image.open(io.BytesIO(content)) as source:
                if source.format not in ("PNG", "JPEG", "WEBP"):
                    raise ValueError("Format non pris en charge")
                source.load()
                image = ImageOps.exif_transpose(source)
                if image.mode in ("RGBA", "LA") or "transparency" in image.info:
                    rgba = image.convert("RGBA")
                    background = Image.new("RGBA", image.size, "white")
                    image = Image.alpha_composite(background, rgba).convert("RGB")
                return self.save_image(image, name)
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
        ):
            raise HTTPException(
                422, "Choisissez une image JPG, PNG ou WebP lisible."
            ) from None

    def asset_path(self, asset_id):
        with self.connect() as db:
            row = db.execute("SELECT id FROM assets WHERE id=?", (asset_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Image introuvable.")
        return self.root / "assets" / f"{row[0]}.png"

    def crop(self, project_id, data):
        with self.lock:
            project = self.assert_revision(project_id, data.revision)
            if not project["original"]:
                raise HTTPException(422, "Importez un croquis avant de le recadrer.")
            with Image.open(self.asset_path(project["original"]["id"])) as image:
                if (
                    data.x + data.width > image.width
                    or data.y + data.height > image.height
                ):
                    raise HTTPException(
                        422, "Le cadre doit rester dans l’image originale."
                    )
                asset = self.save_image(
                    image.crop(
                        (data.x, data.y, data.x + data.width, data.y + data.height)
                    ),
                    "croquis-recadre.png",
                )
            return self.update(
                project_id,
                data.revision,
                {"sketch": asset, "crop": data.model_dump(exclude={"revision"})},
            )

    def all_jobs(self, project_id=None):
        with self.connect() as db:
            rows = (
                db.execute("SELECT data FROM jobs WHERE project_id=?", (project_id,))
                if project_id
                else db.execute("SELECT data FROM jobs")
            )
            return sorted(
                [json.loads(r[0]) for r in rows],
                key=lambda j: j["created_at"],
                reverse=True,
            )

    def job(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT data FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Rendu introuvable.")
        return json.loads(row[0])

    def update_job(self, job_id, **changes):
        with self.lock, self.connect() as db:
            job = self.job(job_id)
            job.update(changes)
            db.execute("UPDATE jobs SET data=? WHERE id=?", (json.dumps(job), job_id))
        return job

    def create_job(self, project_id, data):
        with self.lock:
            project = self.assert_revision(project_id, data.revision)
            if not project["sketch"]:
                raise HTTPException(
                    422, "Importez un croquis avant de lancer une génération."
                )
            if data.kind in ("render", "scene", "trace", "views") and not project.get(
                "clean_validation"
            ):
                raise HTTPException(
                    422, "Validez un croquis propre avant de générer les rendus."
                )
            parent = None
            if data.kind == "views" and (
                not project.get("geometry")
                or not project["geometry"]["validated"]
                or project["geometry"].get("dirty")
            ):
                raise HTTPException(
                    422, "Contrôlez et validez la forme avant les quatre vues."
                )
            if data.kind == "views":
                from .source_geometry import (
                    SourceGeometry,
                    build_source_model,
                    validate_contacts,
                )

                try:
                    validate_contacts(
                        build_source_model(
                            SourceGeometry.model_validate(project["geometry"]["spec"])
                        )
                    )
                except ValueError as error:
                    raise HTTPException(422, str(error)) from None
            if data.kind == "scene":
                if not project["validated_variant_id"]:
                    raise HTTPException(
                        422, "Validez un rendu studio avant de le mettre en situation."
                    )
                parent = self.job(project["validated_variant_id"])
            if any(
                j["status"] in ("queued", "running") and j["kind"] == data.kind
                for j in self.all_jobs(project_id)
            ):
                raise HTTPException(
                    409, "Une opération de ce type est déjà en cours pour ce projet."
                )
            source = project.get("corrected") or project["sketch"]
            if data.kind not in ("clean", "analysis") and project.get(
                "clean_validation"
            ):
                source = project["clean_validation"]["asset"]
            job = {
                "id": uuid.uuid4().hex,
                "project_id": project_id,
                "kind": data.kind,
                "status": "queued",
                "phase": "En file locale",
                "error": None,
                "created_at": time.time(),
                "started_at": None,
                "finished_at": None,
                "settings": project["settings"],
                "sketch": source,
                "signature": drawing_signature(project)
                if data.kind == "clean"
                else signature(source, project["settings"]),
                "drawing_intention": project["drawing_intention"],
                "variants": [],
                "seed": data.seed if data.seed is not None else secrets.randbits(32),
                "output": None,
                "result": None,
                "comfy_prompt_id": None,
                "parent_id": parent["id"] if parent else None,
                "source": parent["output"] if parent else None,
                "measurement_source": project.get("corrected") or project["sketch"],
                "geometry": project.get("geometry") if data.kind == "views" else None,
                "views": [],
            }
            with self.connect() as db:
                db.execute(
                    "INSERT INTO jobs VALUES (?,?,?)",
                    (job["id"], project_id, json.dumps(job)),
                )
            return job

    def validate(self, project_id, data):
        with self.lock:
            project = self.assert_revision(project_id, data.revision)
            if not project.get("clean_validation"):
                raise HTTPException(
                    422, "Validez un croquis propre avant de retenir un rendu."
                )
            job = self.job(data.job_id)
            if (
                job["project_id"] != project_id
                or job["kind"] not in ("render", "views")
                or job["status"] != "succeeded"
                or not job["output"]
            ):
                raise HTTPException(422, "Choisissez un rendu terminé de ce projet.")
            if job["kind"] == "views":
                if (
                    len(job.get("views", [])) != 4
                    or {v["key"] for v in job["views"]}
                    != {"front", "side", "top", "perspective"}
                    or not project.get("geometry")
                    or not project["geometry"]["validated"]
                    or project["geometry"].get("dirty")
                    or job["geometry"]["id"] != project["geometry"]["id"]
                ):
                    raise HTTPException(
                        422,
                        "Les quatre vues doivent être terminées et correspondre à la forme validée.",
                    )
            source = (
                project["clean_validation"]["asset"]
                if project.get("clean_validation")
                else (project.get("corrected") or project["sketch"])
            )
            if job["signature"] != signature(source, project["settings"]):
                raise HTTPException(
                    422,
                    "Ce rendu correspond à un autre croquis ou à d’autres réglages. Reprenez ses réglages ou générez un nouveau rendu.",
                )
            return self.update(
                project_id, data.revision, {"validated_variant_id": job["id"]}
            )

    def rectify(self, project_id, data):
        with self.lock:
            p = self.assert_revision(project_id, data.revision)
            if not p["sketch"]:
                raise HTTPException(
                    422,
                    "Importez puis recadrez une vue avant de corriger sa perspective.",
                )
            try:
                with Image.open(self.asset_path(p["sketch"]["id"])) as image:
                    corrected = self.save_image(
                        rectify_image(image, data.corners),
                        "croquis-perspective-corrigee.png",
                    )
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
            return self.update(
                project_id,
                data.revision,
                {"corrected": corrected, "correction": {"corners": data.corners}},
            )

    def validate_drawing(self, project_id, data):
        with self.lock:
            p = self.assert_revision(project_id, data.revision)
            job = self.job(data.job_id)
            if (
                job["project_id"] != project_id
                or job["kind"] != "clean"
                or job["status"] != "succeeded"
                or job["signature"] != drawing_signature(p)
            ):
                raise HTTPException(
                    422,
                    "Choisissez une proposition de croquis terminée correspondant à votre cadrage et votre intention actuels.",
                )
            variant = next(
                (
                    v
                    for v in job.get("variants", [])
                    if v["asset"]["id"] == data.asset_id
                ),
                None,
            )
            if not variant:
                raise HTTPException(
                    422, "Cette variante n’appartient pas aux propositions du croquis."
                )
            return self.update(
                project_id,
                data.revision,
                {
                    "clean_validation": {
                        "asset": variant["asset"],
                        "job_id": job["id"],
                        "signature": job["signature"],
                        "validated_at": time.time(),
                    }
                },
            )
