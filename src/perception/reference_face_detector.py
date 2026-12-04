"""Experimental fixed-view face matching. Offline only, not a motion gate."""
from dataclasses import dataclass
from itertools import product

import cv2
import numpy as np
from scipy.optimize import minimize


@dataclass(frozen=True)
class ReferenceFaceResult:
    polygon_px: np.ndarray
    center_px: np.ndarray
    mean_edge_distance_px: float
    red_fraction: float
    edge_distances_px: tuple
    edge_support_fractions: tuple
    edge_mode_used: str = "gray"
    reliable_edges: tuple = ()


def sample_edge_distances(distance, polygon):
    p = np.asarray(polygon, np.float32)
    t = np.linspace(.05, .95, 60, dtype=np.float32)[None, :, None]
    samples = (p[:, None] * (1-t) + np.roll(p, -1, axis=0)[:, None] * t).reshape(-1, 2)
    return cv2.remap(distance, samples[:, :1], samples[:, 1:], cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=12).reshape(4, -1)


def supplement_weak_edges(polygon, gray_distance, color_distance, *,
                          max_distance=3., min_support=.75):
    """Freeze reliable line equations; intersect them with repaired weak lines.

    Corners may slide ALONG a frozen line when its neighbour changes. The frozen
    line's orientation and perpendicular position cannot change.
    """
    original = np.asarray(polygon, np.float32)
    face_center(original)
    values = sample_edge_distances(gray_distance, original)
    reliable = (values.mean(axis=1) <= max_distance) & ((values <= 2).mean(axis=1) >= min_support)
    # With two uncertain sides their shared corner is underconstrained by the
    # reliable evidence. Do not guess a new face from colour texture alone.
    if reliable.sum() < 3:
        raise ValueError("Insufficient reliable gray edges for constrained color repair")
    lines = []
    for i, a in enumerate(original):
        b = original[(i+1) % 4]
        tangent = (b-a) / np.linalg.norm(b-a)
        normal = np.array([-tangent[1], tangent[0]])
        midpoint = (a+b)/2
        if reliable[i]:
            lines.append((normal, float(normal @ midpoint)))
            continue
        candidates = []
        for angle in np.deg2rad(np.arange(-6., 6.1, 1.)):
            rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
            n = rotation @ normal
            v = rotation @ tangent
            for offset in np.arange(-10., 10.1, 1.):
                center = midpoint + offset*n
                ts = np.linspace(-.45, .45, 60)[:, None]
                samples = (center + ts*np.linalg.norm(b-a)*v).astype(np.float32)
                distances = cv2.remap(color_distance, samples[:, :1], samples[:, 1:], cv2.INTER_LINEAR,
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=12).ravel()
                if distances.mean() > max_distance or (distances <= 2).mean() < min_support:
                    continue
                score = float(distances.mean()) + .005*offset**2 + .002*np.rad2deg(angle)**2
                candidates.append((score, n, float(n @ center)))
        if not candidates:
            raise ValueError(f"No supported color supplement for edge {i}")
        _, n, c = min(candidates, key=lambda x: x[0])
        lines.append((n, c))
    corners = []
    for i in range(4):
        n0, c0 = lines[(i-1) % 4]
        n1, c1 = lines[i]
        matrix = np.stack([n0, n1])
        if abs(np.linalg.det(matrix)) < .1:
            raise ValueError("Nearly parallel neighbouring face edges")
        corners.append(np.linalg.solve(matrix, [c0, c1]))
    repaired = np.asarray(corners, np.float32)
    face_center(repaired)
    if np.max(np.linalg.norm(repaired-original, axis=1)) > 15:
        raise ValueError("Color repair moves a corner too far")
    h, w = gray_distance.shape
    if np.any(repaired < 1) or np.any(repaired[:, 0] > w-2) or np.any(repaired[:, 1] > h-2):
        raise ValueError("Repaired face touches image boundary")
    area_ratio = abs(cv2.contourArea(repaired)/cv2.contourArea(original))
    if not .75 <= area_ratio <= 1.25:
        raise ValueError("Color repair changes face area excessively")
    mixed = np.where(reliable[:, None], sample_edge_distances(gray_distance, repaired),
                     sample_edge_distances(color_distance, repaired))
    validate_edge_evidence(mixed, max_distance=max_distance, min_support=min_support)
    return repaired, tuple(bool(x) for x in reliable), mixed


def face_center(polygon):
    polygon = np.asarray(polygon, np.float32)
    if polygon.shape != (4, 2) or not cv2.isContourConvex(polygon.reshape(-1, 1, 2)):
        raise ValueError("Expected a convex perimeter-ordered quadrilateral")
    if abs(cv2.contourArea(polygon)) < 100:
        raise ValueError("Face polygon too small")
    transform = cv2.getPerspectiveTransform(
        np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32), polygon)
    return cv2.perspectiveTransform(np.array([[[.5, .5]]], np.float32), transform)[0, 0]


def validate_edge_evidence(values, *, max_distance=3., min_support=.75):
    """Require evidence on each side, not merely a low whole-perimeter mean."""
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or values.shape[0] != 4 or values.shape[1] == 0:
        raise ValueError("Expected four nonempty edge sample arrays")
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("Invalid edge evidence")
    if max_distance <= 0 or not 0 <= min_support <= 1:
        raise ValueError("Invalid edge evidence thresholds")
    distances = tuple(float(v) for v in values.mean(axis=1))
    supports = tuple(float(v) for v in (values <= 2.).mean(axis=1))
    if max(distances) > max_distance or min(supports) < min_support:
        raise ValueError(f"Unsupported face edge: distances={distances}, support={supports}")
    return distances, supports


def detect_reference_face(image, reference_polygon, *, scales=None,
                          max_edge_distance_px=3., min_red_fraction=.75,
                          exterior_edges=(1, 2), max_single_edge_distance_px=3.,
                          min_single_edge_support=.75, edge_mode="gray"):
    """Search translations/scales of a supplied reference, then refine corners.

    No per-image labels are used. Limited to an unchanged observation orientation;
    returned matches are candidates, not proof of physical alignment or yaw.
    Reference corners must be TL, TR, BR, BL for the default exterior_edges:
    right/bottom edges border background in this particular fixed view.
    """
    if edge_mode == "gray_then_color":
        options = dict(scales=scales, max_edge_distance_px=max_edge_distance_px,
                       min_red_fraction=min_red_fraction, exterior_edges=exterior_edges,
                       max_single_edge_distance_px=max_single_edge_distance_px,
                       min_single_edge_support=min_single_edge_support)
        try:
            return detect_reference_face(image, reference_polygon, edge_mode="gray", **options)
        except ValueError as exc:
            if not str(exc).startswith("No supported face among"):
                raise
        # Color adds evidence, not relaxed thresholds; retain its provenance.
        return detect_reference_face(image, reference_polygon, edge_mode="color", **options)
    reference = np.asarray(reference_polygon, np.float32)
    face_center(reference)
    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Expected uint8 BGR image")
    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    red = (((hsv[:, :, 0] <= 15) | (hsv[:, :, 0] >= 165)) &
           (hsv[:, :, 1] >= 60) & (hsv[:, :, 2] >= 35)).astype(np.uint8)
    if red.sum() < 1000:
        raise ValueError("Insufficient red support")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0), 8, 24)
    gray_edges = edges.copy()
    if edge_mode in ("color", "per_edge"):
        # Channel differences can retain boundaries suppressed by luminance conversion.
        for channel in cv2.split(image):
            edges |= cv2.Canny(cv2.GaussianBlur(channel, (3, 3), 0), 8, 24)
    elif edge_mode != "gray":
        raise ValueError("Unknown edge mode")
    color_distance = np.minimum(cv2.distanceTransform(255-edges, cv2.DIST_L2, 3), 12)
    if edge_mode == "per_edge":
        edges = gray_edges
    edges &= cv2.dilate(red * 255, np.ones((9, 9), np.uint8))
    if not np.any(edges):
        raise ValueError("No supported edges")
    distance = cv2.distanceTransform(255 - edges, cv2.DIST_L2, 3)
    # Capping prevents one weak edge dominating all other edge evidence.
    distance = np.minimum(distance, 12).astype(np.float32)
    best = None
    hypotheses = []
    scale_values = np.linspace(.65, 1.1, 10) if scales is None else scales
    for scale_x, scale_y, shear in product(scale_values, scale_values, (-.1, 0., .1, .2)):
        if scale_x <= 0 or scale_y <= 0:
            raise ValueError("Scale must be positive")
        polygon = (reference - reference.min(axis=0)) * [scale_x, scale_y]
        polygon[:, 0] += shear * polygon[:, 1]
        polygon = (polygon - polygon.min(axis=0) + 8).astype(np.float32)
        w, h = np.ceil(polygon.max(axis=0) + 9).astype(int)
        if w > width or h > height:
            continue
        outline = np.zeros((h, w), np.float32)
        interior = np.zeros((h, w), np.float32)
        exterior = np.zeros((h, w), np.float32)
        cv2.polylines(outline, [np.round(polygon).astype(np.int32)], True, 1., 1)
        cv2.fillConvexPoly(interior, np.round(polygon).astype(np.int32), 1.)
        for edge_index in exterior_edges:
            a, b = polygon[edge_index], polygon[(edge_index + 1) % 4]
            tangent = b - a
            normal = np.array([tangent[1], -tangent[0]]) / np.linalg.norm(tangent)
            a, b = .9 * a + .1 * b, .1 * a + .9 * b
            cv2.line(exterior, tuple(np.round(a + 5 * normal).astype(int)),
                     tuple(np.round(b + 5 * normal).astype(int)), 1., 3)
        costs = cv2.matchTemplate(distance, outline, cv2.TM_CCORR) / outline.sum()
        coverage = cv2.matchTemplate(red.astype(np.float32), interior, cv2.TM_CCORR) / interior.sum()
        if exterior.sum():
            outside_red = cv2.matchTemplate(red.astype(np.float32), exterior, cv2.TM_CCORR) / exterior.sum()
            costs += 8 * outside_red
        costs[coverage < min_red_fraction] = np.inf
        y, x = np.unravel_index(np.argmin(costs), costs.shape)
        if np.isfinite(costs[y, x]):
            hypotheses.append((float(costs[y, x]), (polygon + [x, y]).astype(np.float32)))
        if best is None or costs[y, x] < best[0]:
            best = (float(costs[y, x]), polygon + [x, y])
    if best is None or not np.isfinite(best[0]):
        raise ValueError("No reference-shaped red candidate")
    initial = best[1].astype(np.float32)
    t = np.linspace(.05, .95, 60, dtype=np.float32)[None, :, None]

    def edge_values(flat):
        p = np.asarray(flat, np.float32).reshape(4, 2)
        samples = (p[:, None] * (1 - t) + np.roll(p, -1, axis=0)[:, None] * t).reshape(-1, 2)
        values = cv2.remap(distance, samples[:, 0:1], samples[:, 1:2], cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=12)
        return values.reshape(4, -1)

    def edge_cost(flat):
        return float(edge_values(flat).mean())

    def objective(flat):
        p = np.asarray(flat, np.float32).reshape(4, 2)
        outside = []
        for i in exterior_edges:
            a, b = p[i], p[(i + 1) % 4]
            tangent = b - a
            normal = np.array([tangent[1], -tangent[0]]) / max(np.linalg.norm(tangent), 1e-6)
            ts = np.linspace(.1, .9, 40)[:, None]
            samples = (a * (1-ts) + b * ts + 5 * normal).astype(np.float32)
            outside.append(cv2.remap(red.astype(np.float32), samples[:, 0:1], samples[:, 1:2],
                                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=1).mean())
        return edge_cost(flat) + (8 * float(np.mean(outside)) if outside else 0) + .004 * float(np.mean((flat - initial.ravel()) ** 2))

    seeds = []
    for _, polygon in sorted(hypotheses, key=lambda item: item[0]):
        if all(np.sqrt(np.mean((polygon - prior)**2)) >= 5. for prior in seeds):
            seeds.append(polygon)
        if len(seeds) == 12:
            break
    failures = []
    for initial in seeds:
        bounds = [(max(1., v - 10), min((width if i % 2 == 0 else height) - 2., v + 10))
                  for i, v in enumerate(initial.ravel())]
        fitted = minimize(objective, initial.ravel(), method="Powell", bounds=bounds,
                          options={"maxiter": 80, "xtol": .05}).x.reshape(4, 2).astype(np.float32)
        try:
            center = face_center(fitted)
            reliable_edges = (True,)*4
            values = edge_values(fitted.ravel())
            try:
                edge_distances, supports = validate_edge_evidence(
                    values, max_distance=max_single_edge_distance_px,
                    min_support=min_single_edge_support)
            except ValueError:
                if edge_mode != "per_edge":
                    raise
                fitted, reliable_edges, values = supplement_weak_edges(
                    fitted, distance, color_distance,
                    max_distance=max_single_edge_distance_px, min_support=min_single_edge_support)
                center = face_center(fitted)
                edge_distances, supports = validate_edge_evidence(
                    values, max_distance=max_single_edge_distance_px,
                    min_support=min_single_edge_support)
            mask = np.zeros(red.shape, np.uint8)
            cv2.fillConvexPoly(mask, np.round(fitted).astype(np.int32), 1)
            fraction = float(red[mask > 0].mean())
            cost = float(values.mean())
            if cost > max_edge_distance_px or fraction < min_red_fraction:
                raise ValueError(f"Weak face match: edge_distance={cost:.2f}, red_fraction={fraction:.2f}")
            return ReferenceFaceResult(fitted, center, cost, fraction, edge_distances, supports, edge_mode, reliable_edges)
        except ValueError as exc:
            failures.append(str(exc))
    raise ValueError(f"No supported face among {len(seeds)} hypotheses: {failures[0]}")
