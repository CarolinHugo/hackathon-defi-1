"""Image-grounded trace proposals. No stock chair coordinates are used."""

import heapq

import cv2
import numpy as np
from PIL import Image, ImageOps
from shapely.geometry import Polygon, LineString
from skimage.morphology import skeletonize

from .source_geometry import GROUPS


def _polygon(contour):
    points = cv2.approxPolyDP(contour, 1.4, True).reshape(-1, 2)
    polygon = Polygon(points)
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    if polygon.geom_type != "Polygon":
        polygon = max(polygon.geoms, key=lambda p: p.area)
    return polygon


def _path(skeleton, start, end):
    ys, xs = np.nonzero(skeleton)
    vertices = set(zip(xs.tolist(), ys.tolist()))
    if not vertices:
        raise ValueError("Le trait du piètement est interrompu.")
    first = min(vertices, key=lambda p: (p[0] - start[0]) ** 2 + (p[1] - start[1]) ** 2)
    last = min(vertices, key=lambda p: (p[0] - end[0]) ** 2 + (p[1] - end[1]) ** 2)
    costs, previous, queue = {first: 0}, {}, [(0, first)]
    while queue:
        distance, node = heapq.heappop(queue)
        if node == last:
            break
        if distance > costs[node]:
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                target = (node[0] + dx, node[1] + dy)
                if (dx == 0 and dy == 0) or target not in vertices:
                    continue
                score = distance + (1.414 if dx and dy else 1)
                if score < costs.get(target, float("inf")):
                    costs[target] = score
                    previous[target] = node
                    heapq.heappush(queue, (score, target))
    if last not in costs:
        raise ValueError(
            "Les deux pieds du flanc ne sont pas reliés par un trait exploitable."
        )
    nodes = [last]
    while nodes[-1] != first:
        nodes.append(previous[nodes[-1]])
    result = cv2.approxPolyDP(
        np.asarray(nodes[::-1], dtype=np.float32).reshape(-1, 1, 2), 1.5, False
    ).reshape(-1, 2)
    return result


def _outline_quad(polygon, seam):
    """Circumscribe a drawn surface using its shared seam and side tangents."""
    hull = np.asarray(polygon.convex_hull.exterior.coords[:-1])
    left, right = np.asarray(seam[0]), np.asarray(seam[-1])
    axis = right - left
    axis /= np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]])
    if np.dot(hull.mean(axis=0) - (left + right) / 2, normal) < 0:
        normal = -normal
    front = []
    for base in (left, right):
        index = int(np.argmin(np.linalg.norm(hull - base, axis=1)))
        neighbors = [hull[(index - 1) % len(hull)], hull[(index + 1) % len(hull)]]
        neighbor = max(neighbors, key=lambda p: np.dot(p - base, normal))
        direction = neighbor - base
        denominator = direction @ normal
        if denominator < 1e-8:
            raise ValueError("Les côtés du plan d’assise sont indéterminés.")
        front.append(
            base + direction * ((np.max(hull @ normal) - base @ normal) / denominator)
        )
    return [front[0], front[1], right, left]


def _back_quad(polygon, seam):
    """Use the whole back's side direction, not a rounded junction's tangent."""
    hull = np.asarray(polygon.convex_hull.exterior.coords[:-1])
    left, right = np.asarray(seam[0]), np.asarray(seam[-1])
    axis = right - left
    axis /= np.linalg.norm(axis)
    normal = np.array([-axis[1], axis[0]])
    if (hull.mean(axis=0) - (left + right) / 2) @ normal < 0:
        normal = -normal
    corners = cv2.boxPoints(cv2.minAreaRect(hull.astype(np.float32)))
    edges = np.roll(corners, -1, axis=0) - corners
    direction = max(
        edges, key=lambda edge: abs(edge @ normal) / np.linalg.norm(edge)
    ).astype(float)
    direction /= np.linalg.norm(direction)
    if direction @ normal < 0:
        direction = -direction
    across = np.array([direction[1], -direction[0]])
    if across @ axis < 0:
        across = -across
    near, far = [], []
    # Supporting lines contain the complete drawn outline. Their intersections
    # with the shared seam keep the seat/back join at the same source line.
    for boundary in ((hull @ across).min(), (hull @ across).max()):
        base = np.linalg.solve(np.array([across, normal]), [boundary, left @ normal])
        near.append(base)
        far.append(
            base
            + direction
            * (((hull @ normal).max() - base @ normal) / (direction @ normal))
        )
    return [far[0], far[1], near[1], near[0]]


def _detect(image):
    result = {
        "supported": False,
        "reason": "Les contours ne sont pas assez lisibles. Ajustez le croquis ou tracez les repères manuellement.",
        "traces": {key: [] for key in GROUPS},
        "warnings": [],
        "method": "source-contours",
    }
    gray = np.asarray(image.convert("L"))
    height, width = gray.shape
    mask = np.uint8(gray < 115) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:
        return result
    hierarchy = hierarchy[0]
    try:
        boxes = [cv2.boundingRect(c) for c in contours]
        areas = [cv2.contourArea(c) for c in contours]
        faces = [
            i
            for i, (x, y, w, h) in enumerate(boxes)
            if hierarchy[i, 3] >= 0
            and areas[i] > width * height * 0.008
            and w > width * 0.1
            and h > height * 0.1
        ]
        if not faces:
            return result
        face_id = max(faces, key=lambda i: areas[i])
        face = _polygon(contours[face_id])
        root = int(hierarchy[face_id, 3])
        root_box = boxes[root]
        object_width, object_height = root_box[2:]
        # Closed white areas inside the drawn leg strokes give their actual path.
        legs = [
            i
            for i, (x, y, w, h) in enumerate(boxes)
            if hierarchy[i, 3] == root
            and i != face_id
            and h > object_height * 0.18
            and w < h * 0.45
            and y > face.bounds[1] + (face.bounds[3] - face.bounds[1]) * 0.6
            and areas[i] > 30
        ]
        if len(legs) < 2:
            return result
        front = max(legs, key=lambda i: boxes[i][1] + boxes[i][3])
        front_center = boxes[front][0] + boxes[front][2] / 2
        rear_candidates = [
            i
            for i in legs
            if boxes[i][0] + boxes[i][2] / 2 > front_center + object_width * 0.1
        ]
        if not rear_candidates:
            return result
        rear = max(rear_candidates, key=lambda i: boxes[i][1] + boxes[i][3])
        rear_center = boxes[rear][0] + boxes[rear][2] / 2
        connectors = [
            i
            for i, (x, y, w, h) in enumerate(boxes)
            if i not in (face_id, front, rear)
            and hierarchy[i, 3] == root
            and w > object_width * 0.2
            and h < object_height * 0.25
            and x <= front_center + 10
            and x + w >= rear_center - 10
            and areas[i] > 40
        ]
        # Reduced images can join the rail interior to one leg. Keep that actual
        # connected region rather than requiring three separate white contours.
        selected = [front, rear]
        if connectors:
            selected.append(max(connectors, key=lambda i: areas[i]))
        frame_mask = np.zeros_like(mask)
        cv2.drawContours(
            frame_mask,
            [contours[i] for i in selected],
            -1,
            255,
            cv2.FILLED,
        )
        frame_mask = cv2.dilate(frame_mask, np.ones((3, 3), np.uint8), iterations=2)

        def foot(index):
            points = contours[index].reshape(-1, 2)
            return points[points[:, 1] >= points[:, 1].max() - 2].mean(axis=0)

        path = _path(skeletonize(frame_mask > 0), foot(front), foot(rear))
        highest = path[:, 1].min()
        first = next(
            p for p in path[1:] if p[1] <= highest + (path[0, 1] - highest) * 0.2
        )
        last = next(
            p for p in path[-2::-1] if p[1] <= highest + (path[-1, 1] - highest) * 0.2
        )
        frame_quad = [first, last, path[-1], path[0]]
        # A hole is a white cavity inside a closed ink loop within the face.
        # Count each cavity before selecting one: a smaller loop must not be
        # discarded because its inner contour is below a large-area cutoff.
        descendants = []
        for i in range(len(contours)):
            parent, depth = int(hierarchy[i, 3]), 0
            while parent >= 0 and parent != face_id:
                parent = int(hierarchy[parent, 3])
                depth += 1
            if (
                parent == face_id
                and depth % 2 == 1
                and areas[i] >= max(9, face.area * 0.001)
            ):
                descendants.append((i, depth))
        hole = None
        if descendants:
            if len(descendants) > 1:
                return {
                    **result,
                    "issue": "multiple_openings",
                    "reason": "Plusieurs ouvertures sont visibles. La reconstruction actuelle accepte une seule ouverture dans le dossier.",
                }
            hole_id = descendants[0][0]
            candidate = _polygon(contours[hole_id])
            if face.contains(candidate):
                hole = candidate
        points = np.asarray(face.exterior.coords[:-1])
        hull = face.convex_hull
        concavity = [
            float(
                Polygon([(x, y), (x + 0.001, y), (x, y + 0.001)]).centroid.distance(
                    hull.boundary
                )
            )
            for x, y in points
        ]
        left_candidates = [
            i
            for i, (x, y) in enumerate(points)
            if x < face.centroid.x
            and y > face.bounds[1] + (face.bounds[3] - face.bounds[1]) * 0.3
        ]
        junction_left = points[max(left_candidates, key=lambda i: concavity[i])]
        target_y = (
            hole.bounds[3] + 2
            if hole
            else junction_left[1] + (face.bounds[3] - face.bounds[1]) * 0.12
        )
        right_candidates = [
            p for p in points if p[0] > face.centroid.x and p[1] >= target_y
        ]
        junction_right = max(right_candidates, key=lambda p: p[0])
        if junction_right[0] - junction_left[0] < object_width * 0.15:
            return result
        slope = (junction_right[1] - junction_left[1]) / (
            junction_right[0] - junction_left[0]
        )
        if hole:
            clearance = (
                max(
                    y - (junction_left[1] + slope * (x - junction_left[0]))
                    for x, y in hole.exterior.coords
                )
                + 3
            )
            if clearance > 0:
                junction_left = junction_left + [0, clearance]
                junction_right = junction_right + [0, clearance]
        line_y = lambda x: junction_left[1] + slope * (x - junction_left[0])
        upper = Polygon(
            [
                (-width, -height),
                (width * 2, -height),
                (width * 2, line_y(width * 2)),
                (-width, line_y(-width)),
            ]
        )
        back = face.intersection(upper)
        seat = face.difference(upper)
        if (
            back.geom_type != "Polygon"
            or seat.geom_type != "Polygon"
            or min(back.area, seat.area) < face.area * 0.06
        ):
            return result
        # A second pen stroke can create a tiny inward loop at the seat lip.
        # Only regularize that stroke-sized defect, not genuine concave seats.
        if (
            seat.convex_hull.area - seat.area <= seat.area * 0.06
            and seat.exterior.hausdorff_distance(seat.convex_hull.exterior)
            <= object_height * 0.02
        ):
            seat = seat.convex_hull
        if hole and not back.contains(hole):
            result["warnings"].append(
                "Vérifiez la limite entre assise et dossier autour de l’ouverture."
            )
        junction = face.intersection(
            LineString([(-width, line_y(-width)), (width * 2, line_y(width * 2))])
        )
        if junction.geom_type != "LineString":
            return result
        junction_ends = sorted(list(junction.coords), key=lambda point: point[0])
        back_quad = _back_quad(back, junction_ends)
        seat_quad = _outline_quad(seat, junction_ends)
        profile_points = np.asarray(face.convex_hull.exterior.coords[:-1])
        front_point = max(
            (p for p in profile_points if p[1] >= profile_points[:, 1].max() - 3),
            key=lambda p: p[0],
        )
        top_point = max(
            (p for p in profile_points if p[1] <= profile_points[:, 1].min() + 10),
            key=lambda p: p[0],
        )
        start = int(np.argmin(np.linalg.norm(profile_points - front_point, axis=1)))
        end = int(np.argmin(np.linalg.norm(profile_points - top_point, axis=1)))
        paths = []
        for step in (1, -1):
            indices, index = [start], start
            while index != end and len(indices) <= len(profile_points):
                index = (index + step) % len(profile_points)
                indices.append(index)
            curve = profile_points[indices]
            paths.append(curve)
        profile = min(
            paths, key=lambda p: np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
        )
        profile_line = LineString(profile)
        deviation = max(
            profile_line.interpolate(fraction, normalized=True).distance(face.boundary)
            for fraction in np.linspace(0, 1, 80)
        )
        if deviation > object_height * 0.02:
            return {
                **result,
                "reason": "La courbure visible demande un tracé manuel pour conserver sa forme.",
            }

        def outline(polygon):
            # Keep both exact seam endpoints: dropping one collapses the join
            # after perspective rectification, even when the 2D error is tiny.
            return list(polygon.exterior.coords[:-1])

        pixel_traces = {
            "back_quad": back_quad,
            "back_outline": outline(back),
            "hole_outline": outline(hole) if hole else [],
            "seat_quad": seat_quad,
            "seat_outline": outline(seat),
            "frame_quad": frame_quad,
            "shell_profile": profile.tolist(),
            "frame_path": path.tolist(),
        }
        result.update(
            supported=True,
            reason="Contours repérés sur le trait du croquis. Contrôlez les plans et les jonctions avant validation.",
            traces={
                key: [[float(x) / width, float(y) / height] for x, y in values]
                for key, values in pixel_traces.items()
            },
        )
        result["warnings"].append(
            "Les plans de perspective et la jonction assise-dossier sont des propositions à ajuster sur le dessin."
        )
    except (ValueError, StopIteration, IndexError, cv2.error):
        return result
    return result


def grounded_traces(image):
    """Detect in object coordinates and return points on the unmodified source."""
    original = image.convert("RGB")
    gray = np.asarray(original.convert("L"))
    count, _, stats, _ = cv2.connectedComponentsWithStats(np.uint8(gray < 115), 8)
    empty = {
        "supported": False,
        "reason": "Les contours ne sont pas assez lisibles. Ajustez le croquis ou tracez les repères manuellement.",
        "traces": {key: [] for key in GROUPS},
        "warnings": [],
        "method": "source-contours",
    }
    if count < 2:
        return empty
    components = sorted(stats[1:], key=lambda row: row[cv2.CC_STAT_AREA], reverse=True)
    x, y, width, height, area = map(int, components[0])
    if area < 12 or min(width, height) < 8:
        return empty
    for cx, cy, cw, ch, pixels in components[1:]:
        if pixels > area * 0.45 and not (
            x <= cx and y <= cy and cx + cw <= x + width and cy + ch <= y + height
        ):
            return {
                **empty,
                "reason": "Plusieurs objets sont visibles. Isolez une seule assise avant de proposer les tracés.",
            }
    margin = max(3, round(max(width, height) * 0.15))
    left, top = max(0, x - margin), max(0, y - margin)
    right, bottom = (
        min(original.width, x + width + margin),
        min(original.height, y + height + margin),
    )
    cropped = original.crop((left, top, right, bottom))
    # Keep pen strokes at a stable working resolution. Upsampling too much
    # would turn raster noise into small, physically impossible profile bends.
    scale = 240 / max(width, height)
    resized = cropped.resize(
        (round(cropped.width * scale), round(cropped.height * scale)),
        Image.Resampling.LANCZOS,
    )
    pad_x, pad_y = (512 - resized.width) // 2, (512 - resized.height) // 2
    working = Image.new("RGB", (512, 512), "white")
    working.paste(resized, (pad_x, pad_y))
    result = _detect(working)
    if result.get("issue") == "multiple_openings":
        return result
    mirrored = False
    if not result["supported"]:
        result = _detect(ImageOps.mirror(working))
        mirrored = result["supported"]
    if not result["supported"]:
        return result
    scale_x, scale_y = resized.width / cropped.width, resized.height / cropped.height
    result["traces"] = {
        key: [
            [
                float(
                    ((512 - 1 - x * 512 if mirrored else x * 512) - pad_x) / scale_x
                    + left
                )
                / original.width,
                float((y * 512 - pad_y) / scale_y + top) / original.height,
            ]
            for x, y in points
        ]
        for key, points in result["traces"].items()
    }
    if any(
        not (0 <= value <= 1)
        for group in result["traces"].values()
        for point in group
        for value in point
    ):
        return {
            **empty,
            "reason": "Le plan proposé sort de l’image. Laissez une marge autour du meuble ou ajustez les repères manuellement.",
        }
    return result
