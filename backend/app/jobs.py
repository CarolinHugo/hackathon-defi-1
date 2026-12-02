import io
import logging
import threading
import time

from PIL import Image

from .comfy import ComfyClient
from .images import control_image, cutout, compose_scene
from .vision import analyse, propose_traces

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, store, comfy_url="http://127.0.0.1:8188"):
        self.store = store
        self.comfy = ComfyClient(comfy_url)
        self.stop = threading.Event()
        self.thread = None

    def recover(self):
        for job in self.store.all_jobs():
            if job["status"] == "running":
                self.store.update_job(
                    job["id"],
                    status="failed",
                    phase="Interrompu",
                    error="Le serveur a été arrêté pendant cette opération. Vous pouvez la relancer.",
                    finished_at=time.time(),
                )

    def start(self):
        self.recover()
        self.thread = threading.Thread(
            target=self.loop, daemon=True, name="local-render-worker"
        )
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=3)

    def loop(self):
        while not self.stop.is_set():
            if not self.run_one():
                self.stop.wait(0.5)

    def run_one(self):
        jobs = [j for j in self.store.all_jobs() if j["status"] == "queued"]
        if not jobs:
            return False
        # A single worker prevents competing vision/diffusion allocations on MPS.
        job = min(jobs, key=lambda j: j["created_at"])
        progress = lambda **changes: self.store.update_job(job["id"], **changes)
        progress(status="running", started_at=time.time(), phase="Préparation locale")
        try:
            image_path = self.store.asset_path(job["sketch"]["id"])
            if job["kind"] == "analysis":
                progress(phase="Analyse du croquis avec Qwen")
                result = analyse(image_path)
                progress(
                    status="succeeded",
                    phase="Analyse terminée",
                    result=result,
                    finished_at=time.time(),
                )
            elif job["kind"] == "trace":
                progress(phase="Lecture des contours du dessin et des cotes avec Qwen")
                result = propose_traces(
                    image_path,
                    self.store.asset_path(
                        job.get("measurement_source", job["sketch"])["id"]
                    ),
                )
                progress(
                    status="succeeded",
                    phase="Tracés proposés · contrôle humain requis",
                    result=result,
                    finished_at=time.time(),
                )
            elif job["kind"] == "views":
                from .render_views import render_views

                results = render_views(
                    self.store.root / "geometry" / job["geometry"]["id"] / "mesh.json",
                    job["settings"],
                    progress,
                    self.stop,
                )
                views = [
                    {
                        "key": key,
                        "name": name,
                        "asset": self.store.save_image(image, f"{key}.png"),
                    }
                    for key, name, image in results
                ]
                from .render_views import write_material_model

                write_material_model(
                    self.store.root / "geometry" / job["geometry"]["id"] / "mesh.json",
                    job["settings"]["material"],
                    self.store.root / "views" / job["id"] / "model.glb",
                )
                progress(
                    status="succeeded",
                    phase="Quatre vues terminées · à contrôler",
                    views=views,
                    model_url=f"/api/projects/{job['project_id']}/jobs/{job['id']}/model",
                    output=next(v["asset"] for v in views if v["key"] == "perspective"),
                    finished_at=time.time(),
                )
            elif job["kind"] == "clean":
                with Image.open(image_path) as image:
                    content = control_image(image)
                variants = []
                for index, (name, denoise) in enumerate(
                    (
                        ("Trait fidèle", 0.22),
                        ("Trait net", 0.34),
                        ("Trait affirmé", 0.46),
                    )
                ):
                    if self.stop.is_set():
                        raise RuntimeError(
                            "Préparation des croquis interrompue. Relancez les propositions."
                        )
                    progress(phase=f"Proposition de croquis {index + 1}/3 · {name}")
                    seed = (job["seed"] + index) % 4294967296
                    output = self.comfy.generate(
                        content,
                        job["settings"],
                        seed,
                        progress,
                        self.stop,
                        mode="clean",
                        intention=job["drawing_intention"],
                        denoise=denoise,
                    )
                    asset = self.store.import_image(
                        output, f"croquis-propre-{index + 1}.png"
                    )
                    variants.append(
                        {"asset": asset, "seed": seed, "name": name, "denoise": denoise}
                    )
                    progress(variants=variants)
                progress(
                    status="succeeded",
                    phase="Trois croquis proposés · à contrôler",
                    finished_at=time.time(),
                )
            elif job["kind"] == "scene":
                progress(phase="Détourage local du rendu validé")
                with Image.open(self.store.asset_path(job["source"]["id"])) as image:
                    foreground = cutout(image)
                content = self.comfy.generate(
                    None, job["settings"], job["seed"], progress, self.stop
                )
                progress(phase="Composition du meuble et du décor")
                with Image.open(io.BytesIO(content)) as background:
                    asset = self.store.save_image(
                        compose_scene(foreground, background), "mise-en-situation.png"
                    )
                progress(
                    status="succeeded",
                    phase="Mise en situation terminée",
                    output=asset,
                    finished_at=time.time(),
                )
            else:
                with Image.open(image_path) as image:
                    content = control_image(image)
                output = self.comfy.generate(
                    content, job["settings"], job["seed"], progress, self.stop
                )
                asset = self.store.import_image(output, "rendu-local.png")
                progress(
                    status="succeeded",
                    phase="Rendu terminé",
                    output=asset,
                    finished_at=time.time(),
                )
        except Exception as error:
            logger.exception("Local job %s failed", job["id"])
            progress(
                status="failed",
                phase="Échec",
                error=str(error)
                if isinstance(error, RuntimeError)
                else "L’opération locale a échoué. Consultez le journal du serveur.",
                finished_at=time.time(),
            )
        return True
