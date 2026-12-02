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


def propose_traces(image_path, measurement_path=None):
    """Pixels determine contours; Qwen only reads explicitly written dimensions."""
    from .contours import grounded_traces
    from .source_geometry import GeometryDimensions

    with Image.open(image_path) as image:
        result = grounded_traces(image)
    with Image.open(measurement_path or image_path) as image:
        resized = ImageOps.contain(image.convert("RGB"), (1280, 1280))
        buffer = io.BytesIO()
        resized.save(buffer, "PNG")
    schema = {
        "type": "object",
        "properties": {
            "visible_dimensions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "field": {
                            "type": "string",
                            "enum": list(GeometryDimensions.model_fields),
                        },
                        "value": {"type": "number"},
                        "unit": {"type": "string", "enum": ["mm", "cm", "m"]},
                        "source_text": {"type": "string"},
                        "confidence": {"type": "number"},
                    },
                    "required": ["field", "value", "unit", "source_text", "confidence"],
                },
            }
        },
        "required": ["visible_dimensions"],
    }
    try:
        with httpx.Client(timeout=180, trust_env=False) as client:
            response = client.post(
                "http://127.0.0.1:11434/api/generate",
                json={
                    "model": "qwen2.5vl:7b",
                    "prompt": 'Lis UNIQUEMENT les cotes chiffrées explicitement écrites sur ce dessin. Ne déduis aucune dimension par estimation ou habitude. Si aucun nombre avec une cote lisible n’est écrit, retourne {"visible_dimensions": []}. Chaque cote doit citer exactement le texte visible et son unité. Les mesures seront confirmées par un humain.',
                    "images": [base64.b64encode(buffer.getvalue()).decode()],
                    "format": schema,
                    "stream": False,
                    "keep_alive": 0,
                    "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 512},
                },
            )
            response.raise_for_status()
            dimensions = json.loads(response.json()["response"])["visible_dimensions"]
        result["visible_dimensions"] = [
            d
            for d in dimensions
            if d.get("field") in GeometryDimensions.model_fields
            and d.get("unit") in ("mm", "cm", "m")
            and 0 <= d.get("confidence", -1) <= 1
            and d.get("value", 0) > 0
            and d.get("source_text", "").strip()
        ]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        result["visible_dimensions"] = []
        result["warnings"].append(
            "Lecture des cotes indisponible. Saisissez vos mesures sans les déduire du dessin."
        )
    result["measurement_source"] = "source-crop"
    return result
