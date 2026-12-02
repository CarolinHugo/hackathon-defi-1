import hashlib
import json

import numpy as np
from PIL import Image


def drawing_signature(project):
    source = project.get("corrected") or project["sketch"]
    return hashlib.sha256(
        json.dumps(
            {
                "source": source["id"] if source else None,
                "intention": project.get("drawing_intention", ""),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def rectify_image(image: Image.Image, corners):
    points = np.asarray(corners, dtype=float)
    if (
        points.shape != (4, 2)
        or not np.isfinite(points).all()
        or np.any(points < 0)
        or np.any(points > 1)
    ):
        raise ValueError(
            "Placez quatre coins dans l’image, dans l’ordre haut gauche, haut droit, bas droit, bas gauche."
        )
    edges = np.roll(points, -1, axis=0) - points
    turns = [
        a[0] * b[1] - a[1] * b[0] for a, b in zip(edges, np.roll(edges, -1, axis=0))
    ]
    area = 0.5 * abs(
        sum(
            points[i, 0] * points[(i + 1) % 4, 1]
            - points[(i + 1) % 4, 0] * points[i, 1]
            for i in range(4)
        )
    )
    if min(turns) <= 1e-5 or area < 0.005:
        raise ValueError(
            "Le cadre de perspective doit être convexe, suffisamment grand et sans coins croisés."
        )
    pixels = points * (image.width, image.height)
    width = round(
        (np.linalg.norm(pixels[1] - pixels[0]) + np.linalg.norm(pixels[2] - pixels[3]))
        / 2
    )
    height = round(
        (np.linalg.norm(pixels[3] - pixels[0]) + np.linalg.norm(pixels[2] - pixels[1]))
        / 2
    )
    if min(width, height) < 2:
        raise ValueError("Le cadre est trop petit.")
    rows, values = [], []
    for (x, y), (u, v) in zip(
        ((0, 0), (width, 0), (width, height), (0, height)), pixels
    ):
        rows.extend(
            ([x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y])
        )
        values.extend((u, v))
    coefficients = np.linalg.solve(np.asarray(rows), np.asarray(values))
    return image.convert("RGB").transform(
        (width, height),
        Image.Transform.PERSPECTIVE,
        coefficients,
        Image.Resampling.BICUBIC,
        fillcolor="white",
    )
