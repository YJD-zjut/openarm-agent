#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.cad_pose_backend import RGBDMaskPoseInput  # noqa: E402


CONNECTOR_COLORS = {
    "peg": (0, 0, 255),
    "hole": (255, 180, 0),
}


def intrinsics_matrix(intrinsics: dict) -> tuple[float, float, float, float]:
    if all(key in intrinsics for key in ("fx", "fy", "ppx", "ppy")):
        return float(intrinsics["fx"]), float(intrinsics["fy"]), float(intrinsics["ppx"]), float(intrinsics["ppy"])
    if all(key in intrinsics for key in ("fx", "fy", "cx", "cy")):
        return float(intrinsics["fx"]), float(intrinsics["fy"]), float(intrinsics["cx"]), float(intrinsics["cy"])
    matrix = intrinsics.get("camera_matrix")
    if matrix is not None:
        return float(matrix[0][0]), float(matrix[1][1]), float(matrix[0][2]), float(matrix[1][2])
    raise KeyError("Intrinsics must contain fx/fy/ppx/ppy, fx/fy/cx/cy, or camera_matrix")


def project(point_xyz: np.ndarray, intrinsics: dict) -> tuple[int, int] | None:
    x, y, z = [float(v) for v in point_xyz]
    if z <= 1e-6:
        return None
    fx, fy, cx, cy = intrinsics_matrix(intrinsics)
    return int(round(fx * x / z + cx)), int(round(fy * y / z + cy))


def transform_point(transform: np.ndarray, point: list[float]) -> np.ndarray:
    return (transform @ np.asarray([point[0], point[1], point[2], 1.0], dtype=np.float64))[:3]


def draw_line_3d(image: np.ndarray, transform: np.ndarray, start: list[float], end: list[float], intrinsics: dict, color: tuple[int, int, int], thickness: int = 2) -> None:
    p0 = project(transform_point(transform, start), intrinsics)
    p1 = project(transform_point(transform, end), intrinsics)
    if p0 is None or p1 is None:
        return
    cv2.line(image, p0, p1, color, thickness)


def draw_block_axes(image: np.ndarray, transform: np.ndarray, intrinsics: dict, axis_len: float = 0.018) -> None:
    origin = [0.0, 0.0, 0.0]
    draw_line_3d(image, transform, origin, [axis_len, 0.0, 0.0], intrinsics, (0, 0, 255), 3)
    draw_line_3d(image, transform, origin, [0.0, axis_len, 0.0], intrinsics, (0, 255, 0), 3)
    draw_line_3d(image, transform, origin, [0.0, 0.0, axis_len], intrinsics, (255, 0, 0), 3)
    center = project(transform_point(transform, origin), intrinsics)
    if center is not None:
        cv2.circle(image, center, 5, (255, 255, 255), -1)
        cv2.putText(image, "block", (center[0] + 6, center[1] - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)


def draw_block_wireframe(image: np.ndarray, transform: np.ndarray, intrinsics: dict, half: float = 0.010) -> None:
    corners = [
        [-half, -half, -half],
        [half, -half, -half],
        [half, half, -half],
        [-half, half, -half],
        [-half, -half, half],
        [half, -half, half],
        [half, half, half],
        [-half, half, half],
    ]
    edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    projected = [project(transform_point(transform, corner), intrinsics) for corner in corners]
    for i, j in edges:
        if projected[i] is not None and projected[j] is not None:
            cv2.line(image, projected[i], projected[j], (255, 255, 0), 1)


def connector_position(connector: dict) -> np.ndarray:
    if "tip_xyz" in connector:
        return np.asarray(connector["tip_xyz"], dtype=np.float64)
    return np.asarray(connector["center_xyz"], dtype=np.float64)


def draw_connector(image: np.ndarray, connector: dict, intrinsics: dict) -> None:
    point = connector_position(connector)
    axis = np.asarray(connector["axis_xyz"], dtype=np.float64)
    axis_norm = np.linalg.norm(axis)
    if axis_norm > 1e-9:
        axis = axis / axis_norm
    else:
        axis = np.asarray([0.0, 0.0, 1.0], dtype=np.float64)
    p0 = project(point, intrinsics)
    p1 = project(point + axis * 0.010, intrinsics)
    if p0 is None:
        return
    color = CONNECTOR_COLORS.get(connector.get("type"), (220, 220, 220))
    cv2.drawMarker(image, p0, color, cv2.MARKER_CROSS, 18, 2)
    if p1 is not None:
        cv2.arrowedLine(image, p0, p1, color, 2, tipLength=0.25)
    label = connector.get("name") or connector.get("face", "")
    cv2.putText(image, str(label), (p0[0] + 5, p0[1] + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)


def draw_connector_minimal(image: np.ndarray, connector: dict, intrinsics: dict) -> None:
    point = connector_position(connector)
    axis = np.asarray(connector["axis_xyz"], dtype=np.float64)
    axis_norm = np.linalg.norm(axis)
    axis = axis / axis_norm if axis_norm > 1e-9 else np.asarray([0.0, 0.0, 1.0], dtype=np.float64)
    p0 = project(point, intrinsics)
    p1 = project(point + axis * 0.008, intrinsics)
    if p0 is None:
        return
    color = CONNECTOR_COLORS.get(connector.get("type"), (220, 220, 220))
    if connector.get("type") == "peg":
        cv2.circle(image, p0, 5, color, -1)
    else:
        cv2.circle(image, p0, 4, color, 2)
    if p1 is not None:
        cv2.line(image, p0, p1, color, 2)


def draw_legend(image: np.ndarray) -> None:
    cv2.circle(image, (18, 22), 5, CONNECTOR_COLORS["peg"], -1)
    cv2.putText(image, "peg tip", (30, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.5, CONNECTOR_COLORS["peg"], 1)
    cv2.circle(image, (18, 46), 4, CONNECTOR_COLORS["hole"], 2)
    cv2.putText(image, "hole center", (30, 51), cv2.FONT_HERSHEY_SIMPLEX, 0.5, CONNECTOR_COLORS["hole"], 1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render CAD 6D pose and connector projections on the captured RGB image.")
    parser.add_argument("--package-json", type=Path, required=True)
    parser.add_argument("--pose-json", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("/tmp/openarm_cad_pose_overlay.png"))
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--minimal", action="store_true", help="Draw a cleaner overlay without connector labels.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    package = RGBDMaskPoseInput.from_dict(json.loads(args.package_json.read_text(encoding="utf-8")))
    pose = json.loads(args.pose_json.read_text(encoding="utf-8"))
    transform = np.asarray(pose["T_camera_block"], dtype=np.float64)
    image = cv2.imread(str(package.rgb_path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"Failed to read RGB image: {package.rgb_path}")
    mask = cv2.imread(str(package.mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is not None:
        overlay = image.copy()
        overlay[mask > 0] = (0.55 * overlay[mask > 0] + 0.45 * np.asarray([0, 255, 255])).astype(np.uint8)
        image = overlay

    draw_block_wireframe(image, transform, package.intrinsics)
    draw_block_axes(image, transform, package.intrinsics)
    connectors = pose.get("connector_candidates_camera", {})
    if connectors.get("peg"):
        if args.minimal:
            draw_connector_minimal(image, connectors["peg"], package.intrinsics)
        else:
            draw_connector(image, connectors["peg"], package.intrinsics)
    for hole in connectors.get("holes", {}).values():
        if args.minimal:
            draw_connector_minimal(image, hole, package.intrinsics)
        else:
            draw_connector(image, hole, package.intrinsics)

    if args.minimal:
        draw_legend(image)
    else:
        text = f"{pose.get('backend', 'cad_pose')} conf={pose.get('confidence')}"
        cv2.putText(image, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 240, 40), 2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(args.output), image)
    print(f"saved: {args.output}")
    if args.show:
        cv2.imshow("CAD Pose Overlay", image)
        cv2.waitKey(0)
        cv2.destroyWindow("CAD Pose Overlay")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
