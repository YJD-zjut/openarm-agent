from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


@dataclass(frozen=True)
class ConnectorDetection:
    label: str
    center_px: tuple[int, int]
    depth_m: float
    confidence: float
    method: str
    debug: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "center_px": [int(self.center_px[0]), int(self.center_px[1])],
            "depth_m": float(self.depth_m),
            "confidence": float(self.confidence),
            "method": self.method,
            "debug": self.debug,
        }


def color_mask_bgr(image_bgr: np.ndarray, label: str) -> np.ndarray:
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    if label == "red_peg":
        lower1 = np.array([0, 60, 35], dtype=np.uint8)
        upper1 = np.array([12, 255, 255], dtype=np.uint8)
        lower2 = np.array([165, 60, 35], dtype=np.uint8)
        upper2 = np.array([179, 255, 255], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower1, upper1) | cv2.inRange(hsv, lower2, upper2)
    elif label == "blue_hole":
        lower = np.array([85, 45, 25], dtype=np.uint8)
        upper = np.array([135, 255, 255], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower, upper)
    else:
        raise ValueError(f"Unsupported connector label: {label}")
    kernel = np.ones((3, 3), dtype=np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    return mask


def crop_mask_to_roi(mask: np.ndarray, roi_xywh: tuple[int, int, int, int] | None) -> np.ndarray:
    if roi_xywh is None:
        return mask
    x, y, w, h = [int(v) for v in roi_xywh]
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(mask.shape[1], x + max(1, w))
    y2 = min(mask.shape[0], y + max(1, h))
    cropped = np.zeros_like(mask)
    cropped[y1:y2, x1:x2] = mask[y1:y2, x1:x2]
    return cropped


def largest_component(mask: np.ndarray) -> np.ndarray:
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return np.zeros_like(mask)
    areas = stats[1:, cv2.CC_STAT_AREA]
    idx = int(np.argmax(areas)) + 1
    return np.where(labels == idx, 255, 0).astype(np.uint8)


def erode_or_keep(mask: np.ndarray, iterations: int = 1) -> np.ndarray:
    kernel = np.ones((3, 3), dtype=np.uint8)
    eroded = cv2.erode(mask, kernel, iterations=iterations)
    if int(np.count_nonzero(eroded)) < 20:
        return mask
    return eroded


def weighted_centroid(xs: np.ndarray, ys: np.ndarray, weights: np.ndarray) -> tuple[int, int]:
    total = float(np.sum(weights))
    if total <= 1e-9:
        return int(round(float(np.mean(xs)))), int(round(float(np.mean(ys))))
    u = int(round(float(np.sum(xs * weights) / total)))
    v = int(round(float(np.sum(ys * weights) / total)))
    return u, v


def median_depth_m(depth_raw: np.ndarray, x: int, y: int, depth_scale: float) -> float:
    patch = depth_raw[max(0, y - 2) : y + 3, max(0, x - 2) : x + 3].astype(np.float64)
    valid = patch[patch > 0]
    if valid.size == 0:
        return 0.0
    return float(np.median(valid) * float(depth_scale))


def detect_connector(
    image_bgr: np.ndarray,
    depth_raw: np.ndarray,
    *,
    label: str,
    depth_scale: float,
    roi_xywh: tuple[int, int, int, int] | None = None,
) -> ConnectorDetection:
    raw_mask = crop_mask_to_roi(color_mask_bgr(image_bgr, label), roi_xywh)
    block_mask = largest_component(raw_mask)
    if int(np.count_nonzero(block_mask)) < 20:
        raise RuntimeError(f"No color component found for {label}")

    inner_mask = erode_or_keep(block_mask, iterations=1)
    ys, xs = np.where(inner_mask > 0)
    depths = depth_raw[ys, xs].astype(np.float64) * float(depth_scale)
    valid = depths > 0.05
    xs = xs[valid]
    ys = ys[valid]
    depths = depths[valid]
    if depths.size < 20:
        raise RuntimeError(f"Too few valid depth pixels in {label} mask: {depths.size}")

    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    gray_values = gray[ys, xs].astype(np.float64)

    if label == "red_peg":
        # The peg protrudes toward the camera, so it is usually the nearest cluster inside the red block.
        threshold = float(np.percentile(depths, 18))
        keep = depths <= threshold
        weights = np.maximum(0.0, threshold - depths) + 1e-6
        method = "color_mask_nearest_depth_cluster"
    else:
        # The hole is usually darker and slightly farther. Combine far-depth and darkness scores.
        depth_threshold = float(np.percentile(depths, 82))
        dark_threshold = float(np.percentile(gray_values, 30))
        keep = (depths >= depth_threshold) | (gray_values <= dark_threshold)
        depth_score = np.maximum(0.0, depths - float(np.median(depths)))
        dark_score = np.maximum(0.0, float(np.median(gray_values)) - gray_values) * float(depth_scale)
        weights = depth_score + dark_score + 1e-6
        method = "color_mask_far_or_dark_cluster"

    if int(np.count_nonzero(keep)) < 5:
        keep = np.ones_like(depths, dtype=bool)
    center = weighted_centroid(xs[keep], ys[keep], weights[keep])
    depth_m = median_depth_m(depth_raw, center[0], center[1], depth_scale)
    confidence = min(1.0, float(np.count_nonzero(keep)) / max(1.0, float(depths.size) * 0.25))

    x, y, w, h = cv2.boundingRect(block_mask)
    return ConnectorDetection(
        label=label,
        center_px=center,
        depth_m=depth_m,
        confidence=confidence,
        method=method,
        debug={
            "block_bbox_xywh": [int(x), int(y), int(w), int(h)],
            "mask_pixels": int(depths.size),
            "candidate_pixels": int(np.count_nonzero(keep)),
            "depth_min_m": float(np.min(depths)),
            "depth_median_m": float(np.median(depths)),
            "depth_max_m": float(np.max(depths)),
        },
    )


def draw_connector_detection(image_bgr: np.ndarray, detection: ConnectorDetection, gt: tuple[int, int] | None = None) -> np.ndarray:
    out = image_bgr.copy()
    u, v = detection.center_px
    cv2.drawMarker(out, (u, v), (0, 255, 0), cv2.MARKER_CROSS, 24, 2)
    cv2.circle(out, (u, v), 7, (0, 255, 0), 2)
    if gt is not None:
        cv2.drawMarker(out, gt, (0, 255, 255), cv2.MARKER_TILTED_CROSS, 24, 2)
        cv2.circle(out, gt, 7, (0, 255, 255), 2)
        error = float(np.linalg.norm(np.asarray([u, v]) - np.asarray(gt)))
        text = f"{detection.label} err={error:.1f}px conf={detection.confidence:.2f}"
    else:
        text = f"{detection.label} conf={detection.confidence:.2f}"
    cv2.putText(out, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    return out
