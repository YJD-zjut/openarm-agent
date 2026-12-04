from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class TopFaceCandidate:
    polygon_px: np.ndarray
    center_px: np.ndarray
    edge_angle_deg: float
    area_px2: float
    red_fraction: float
    mask_touches_frame: bool


def detect_red_top_face_candidate(
    image_bgr: np.ndarray,
    *,
    min_area_px: float = 1000.0,
    min_saturation: int = 90,
    min_value: int = 40,
    close_kernel_px: int = 5,
) -> TopFaceCandidate:
    """Find a red planar quadrilateral candidate in an RGB image.

    This uses color and image geometry only. It cannot semantically distinguish
    the cube's top from another red face; the caller must apply the known view
    and task constraints or reject ambiguous candidates.
    """
    image = np.asarray(image_bgr)
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ValueError("image_bgr must be an HxWx3 uint8 image")
    if min_area_px <= 0 or close_kernel_px < 1:
        raise ValueError("min_area_px and close_kernel_px must be positive")

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    low_red = cv2.inRange(
        hsv, np.array([0, min_saturation, min_value], np.uint8),
        np.array([12, 255, 255], np.uint8),
    )
    high_red = cv2.inRange(
        hsv, np.array([170, min_saturation, min_value], np.uint8),
        np.array([180, 255, 255], np.uint8),
    )
    mask = cv2.bitwise_or(low_red, high_red)
    kernel = np.ones((close_kernel_px, close_kernel_px), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
        contour_area = float(cv2.contourArea(contour))
        if contour_area < min_area_px:
            continue
        perimeter = cv2.arcLength(contour, True)
        for epsilon_ratio in (0.015, 0.02, 0.025, 0.03, 0.04, 0.05):
            polygon = cv2.approxPolyDP(contour, epsilon_ratio * perimeter, True).reshape(-1, 2)
            if len(polygon) != 4 or not cv2.isContourConvex(polygon.reshape(-1, 1, 2)):
                continue
            polygon_area = abs(float(cv2.contourArea(polygon)))
            if polygon_area < min_area_px:
                continue
            fit_error = abs(contour_area - polygon_area) / contour_area
            candidates.append((fit_error, -polygon_area, polygon.astype(np.float32)))
            break

    if not candidates:
        raise ValueError("no sufficiently large red quadrilateral candidate")
    _, negative_area, polygon = min(candidates, key=lambda item: (item[0], item[1]))
    center_of_polygon = np.mean(polygon, axis=0)
    order = np.argsort(np.arctan2(polygon[:, 1] - center_of_polygon[1],
                                  polygon[:, 0] - center_of_polygon[0]))
    polygon = polygon[order]

    diagonal_a = polygon[2] - polygon[0]
    diagonal_b = polygon[3] - polygon[1]
    denominator = float(diagonal_a[0] * diagonal_b[1] - diagonal_a[1] * diagonal_b[0])
    if abs(denominator) < 1e-6:
        raise ValueError("red quadrilateral has nearly parallel diagonals")
    offset = polygon[1] - polygon[0]
    fraction = float((offset[0] * diagonal_b[1] - offset[1] * diagonal_b[0]) / denominator)
    center = polygon[0] + fraction * diagonal_a

    edge_angles = []
    for index in range(4):
        edge = polygon[(index + 1) % 4] - polygon[index]
        angle = float(np.degrees(np.arctan2(edge[1], edge[0])))
        edge_angles.append((angle + 45.0) % 90.0 - 45.0)
    edge_angle = min(edge_angles, key=abs)

    polygon_mask = np.zeros(mask.shape, dtype=np.uint8)
    cv2.fillConvexPoly(polygon_mask, np.round(polygon).astype(np.int32), 1)
    polygon_pixels = int(polygon_mask.sum())
    red_fraction = float(((mask > 0) & (polygon_mask > 0)).sum() / max(1, polygon_pixels))
    height, width = mask.shape
    touches_frame = bool(
        np.any(mask[0, :]) or np.any(mask[-1, :]) or
        np.any(mask[:, 0]) or np.any(mask[:, -1])
    )
    return TopFaceCandidate(
        polygon_px=polygon,
        center_px=center,
        edge_angle_deg=edge_angle,
        area_px2=-negative_area,
        red_fraction=red_fraction,
        mask_touches_frame=touches_frame,
    )
