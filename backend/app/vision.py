import base64
import io
import json

import httpx
from PIL import Image, ImageOps


def analyse(image_path):
    with Image.open(image_path) as image:
        resized = ImageOps.contain(image.convert("RGB"), (1280, 1280))
        buffer = io.BytesIO()
        resized.save(buffer, "JPEG", quality=90)
    try:
        with httpx.Client(timeout=180, trust_env=False) as client:
            response = client.post(
                "http://127.0.0.1:11434/api/generate",
                json={
                    "model": "qwen2.5vl:7b",
                    "prompt": "Décris ce croquis de meuble en français. Décris uniquement la silhouette et les éléments visibles. N’invente aucune dimension, aucun matériau invisible, aucun assemblage caché. Retourne un JSON avec description (texte), points_a_verifier (liste de textes) et cotes_lisibles (liste de textes, vide si aucune cote).",
                    "images": [base64.b64encode(buffer.getvalue()).decode()],
                    "format": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "points_a_verifier": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                            "cotes_lisibles": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                        "required": [
                            "description",
                            "points_a_verifier",
                            "cotes_lisibles",
                        ],
                    },
                    "stream": False,
                    "keep_alive": 0,
                    "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 512},
                },
            )
            response.raise_for_status()
            return json.loads(response.json()["response"])
    except (httpx.HTTPError, ValueError, KeyError) as error:
        raise RuntimeError(
            "L’analyse locale a échoué. Vérifiez Ollama et le modèle qwen2.5vl:7b sur le port 11434."
        ) from error
