import time
import uuid

import httpx
from .materials import Material, material_prompt

CHECKPOINT = "DreamShaper_8_pruned.safetensors"
CONTROLNET = "control_v11p_sd15_lineart_fp16.safetensors"
LORA = "lcm-lora-sdv1-5.safetensors"
FINISHES = {
    "natural": "pale straw yellow lacquered wood, subtle visible wood grain",
    "blue": "slate blue painted wood, satin finish, subtle wood grain",
    "clay": "terracotta red clay painted wood, satin finish, subtle wood grain",
}
CAMERAS = {
    "sketch": "same camera angle as the reference sketch",
    "front": "front view, centered symmetrical camera",
    "side": "side profile view",
    "top": "top down view",
    "perspective": "three quarter perspective view",
}


def render_graph(image_name, settings, seed):
    selected_material = (
        material_prompt(Material.model_validate(settings["material"]))
        if settings.get("material")
        else FINISHES[settings["finish"]]
    )
    positive = f"professional studio product photograph of one designer chair isolated on a seamless pure white background, {selected_material}, {CAMERAS[settings['camera']]}, faithful to reference silhouette and proportions, soft shadows, sharp focus. Designer intention: {settings['intention']}"
    return {
        "1": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": CHECKPOINT},
        },
        "2": {
            "class_type": "LoraLoader",
            "inputs": {
                "model": ["1", 0],
                "clip": ["1", 1],
                "lora_name": LORA,
                "strength_model": 1.0,
                "strength_clip": 1.0,
            },
        },
        "3": {
            "class_type": "ModelSamplingDiscrete",
            "inputs": {"model": ["2", 0], "sampling": "lcm", "zsnr": False},
        },
        "4": {
            "class_type": "CLIPTextEncode",
            "inputs": {"clip": ["2", 1], "text": positive},
        },
        "5": {
            "class_type": "CLIPTextEncode",
            "inputs": {
                "clip": ["2", 1],
                "text": "blurry, distorted, extra legs, extra chairs, cartoon, drawing, sketch, text, watermark, room, walls, tiles, frame, border, gray background, cluttered background",
            },
        },
        "6": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "13": {"class_type": "ImageInvert", "inputs": {"image": ["6", 0]}},
        "7": {
            "class_type": "ControlNetLoader",
            "inputs": {"control_net_name": CONTROLNET},
        },
        "8": {
            "class_type": "ControlNetApplyAdvanced",
            "inputs": {
                "positive": ["4", 0],
                "negative": ["5", 0],
                "control_net": ["7", 0],
                "image": ["13", 0],
                "strength": 1.0 if settings["camera"] == "sketch" else 0.65,
                "start_percent": 0.0,
                "end_percent": 1.0,
            },
        },
        "9": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": 512, "height": 512, "batch_size": 1},
        },
        "10": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["3", 0],
                "positive": ["8", 0],
                "negative": ["8", 1],
                "latent_image": ["9", 0],
                "seed": seed,
                "steps": 6,
                "cfg": 1.5,
                "sampler_name": "lcm",
                "scheduler": "sgm_uniform",
                "denoise": 1.0,
            },
        },
        "11": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["10", 0], "vae": ["1", 2]},
        },
        "12": {
            "class_type": "SaveImage",
            "inputs": {"images": ["11", 0], "filename_prefix": "sketch2cnc/render"},
        },
    }


def scene_graph(settings, seed):
    graph = render_graph("", settings, seed)
    for node in ("6", "7", "8", "13"):
        del graph[node]
    graph["4"]["inputs"]["text"] = (
        f"interior architectural photograph, empty room, clear open floor in foreground, natural daylight, light walls, oak wooden floor, realistic perspective, no furniture. Scene: {settings['scene']}"
    )
    graph["5"]["inputs"]["text"] = (
        "chairs, furniture, people, text, watermark, blur, distortion, clutter, objects in foreground"
    )
    graph["10"]["inputs"].update(positive=["4", 0], negative=["5", 0])
    graph["12"]["inputs"]["filename_prefix"] = "sketch2cnc/background"
    return graph


def clean_graph(image_name, settings, seed, intention, denoise):
    graph = render_graph(image_name, settings, seed)
    graph["4"]["inputs"]["text"] = (
        f"clean technical line drawing of exactly the same chair as reference, corrected perspective, black ink contour lines on pure white paper, preserve all parts and openings, no shading, no texture, professional furniture design sketch. Designer: {intention}"
    )
    graph["5"]["inputs"]["text"] = (
        "photograph, photorealistic, color, gray background, room, shadow, texture, extra legs, extra chair, deformed silhouette, text, dimensions, watermark"
    )
    graph["9"] = {
        "class_type": "VAEEncode",
        "inputs": {"pixels": ["6", 0], "vae": ["1", 2]},
    }
    graph["8"]["inputs"]["strength"] = 1.2
    graph["10"]["inputs"]["denoise"] = denoise
    graph["12"]["inputs"]["filename_prefix"] = "sketch2cnc/clean"
    return graph


class ComfyClient:
    def __init__(self, base_url="http://127.0.0.1:8188"):
        self.base_url = base_url

    def generate(
        self,
        image_bytes,
        settings,
        seed,
        progress,
        stop,
        *,
        mode="render",
        intention="",
        denoise=0.35,
    ):
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=30, trust_env=False
            ) as client:
                if image_bytes is not None:
                    progress(phase="Envoi du croquis à ComfyUI")
                    upload = client.post(
                        "/upload/image",
                        files={
                            "image": (
                                f"sketch2cnc-{uuid.uuid4().hex}.png",
                                image_bytes,
                                "image/png",
                            )
                        },
                        data={"type": "input"},
                    )
                    upload.raise_for_status()
                    info = upload.json()
                    image_name = (
                        f"{info['subfolder']}/{info['name']}"
                        if info.get("subfolder")
                        else info["name"]
                    )
                    graph = (
                        clean_graph(image_name, settings, seed, intention, denoise)
                        if mode == "clean"
                        else render_graph(image_name, settings, seed)
                    )
                else:
                    progress(phase="Préparation du décor dans ComfyUI")
                    graph = scene_graph(settings, seed)
                response = client.post(
                    "/prompt", json={"prompt": graph, "client_id": uuid.uuid4().hex}
                )
                response.raise_for_status()
                result = response.json()
                if result.get("node_errors") or not result.get("prompt_id"):
                    raise RuntimeError(
                        "Le workflow ComfyUI est invalide. Vérifiez les trois modèles installés."
                    )
                prompt_id = result["prompt_id"]
                progress(
                    phase="En attente de ComfyUI",
                    comfy_prompt_id=prompt_id,
                    workflow=graph,
                )
                return self.wait(client, prompt_id, progress, stop)
        except httpx.HTTPError as error:
            raise RuntimeError(
                "ComfyUI est indisponible ou a refusé la génération. Vérifiez le service local sur le port 8188."
            ) from error

    def wait(self, client, prompt_id, progress, stop):
        deadline = time.monotonic() + 600
        phase = ""
        while time.monotonic() < deadline:
            if stop.is_set():
                raise RuntimeError(
                    "Génération interrompue par l’arrêt du serveur. Vous pouvez la relancer."
                )
            response = client.get(f"/history/{prompt_id}")
            response.raise_for_status()
            history = response.json().get(prompt_id)
            if history:
                if history.get("status", {}).get("status_str") == "error":
                    raise RuntimeError(
                        "ComfyUI a rencontré une erreur pendant le rendu. Consultez son journal local et relancez."
                    )
                if history.get("status", {}).get("completed"):
                    images = history.get("outputs", {}).get("12", {}).get("images", [])
                    if not images:
                        raise RuntimeError("ComfyUI n’a retourné aucune image.")
                    image = client.get("/view", params=images[0])
                    image.raise_for_status()
                    return image.content
            queue = client.get("/queue")
            queue.raise_for_status()
            active = any(
                item[1] == prompt_id for item in queue.json().get("queue_running", [])
            )
            current = (
                "Calcul du rendu dans ComfyUI" if active else "En attente de ComfyUI"
            )
            if current != phase:
                progress(phase=current)
                phase = current
            stop.wait(0.7)
        raise RuntimeError(
            "Le rendu a dépassé 10 minutes. Vérifiez la file ComfyUI avant de relancer."
        )
