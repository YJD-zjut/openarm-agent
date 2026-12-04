#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from estimate_block_pointcloud import (  # noqa: E402
    RGBDCapture,
    build_detector,
    estimate_once,
    load_yaml,
    matrix_from_payload,
)


DEFAULT_CONFIG = REPO_ROOT / "config" / "pointcloud_grasp.yaml"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fast GUI for pointcloud grasp placement.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--num-frames", type=int, default=2)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--stride", type=int, default=2)
    parser.add_argument("--bbox-margin-ratio", type=float, default=0.18)
    parser.add_argument("--min-height-above-plane", type=float, default=-1.0)
    parser.add_argument("--max-height-above-plane", type=float, default=1.0)
    parser.add_argument("--good-radius", type=float, default=0.03)
    parser.add_argument("--max-radius", type=float, default=0.06)
    parser.add_argument("--period", type=float, default=0.15)
    return parser.parse_args()


def draw_panel(
    image: np.ndarray,
    target: list[float],
    center: list[float] | None,
    status: str,
    good_radius: float,
    max_radius: float,
    message: str = "",
) -> np.ndarray:
    color = (40, 220, 40) if status == "GOOD" else (0, 190, 255) if status == "OK" else (40, 40, 230)
    lines = [
        f"status: {status}",
        f"target xyz: {target[0]:+.4f}, {target[1]:+.4f}, {target[2]:+.4f} m",
        f"GOOD <= {good_radius * 100:.1f} cm | OK <= {max_radius * 100:.1f} cm",
    ]
    if center is None:
        lines.append(message or "not detected")
    else:
        delta = [center[i] - target[i] for i in range(3)]
        xy = float((delta[0] ** 2 + delta[1] ** 2) ** 0.5)
        lines.extend(
            [
                f"center xyz: {center[0]:+.4f}, {center[1]:+.4f}, {center[2]:+.4f} m",
                f"delta cm : {delta[0] * 100:+.1f}, {delta[1] * 100:+.1f}, {delta[2] * 100:+.1f}",
                f"xy error : {xy * 100:.1f} cm",
            ]
        )
    cv2.rectangle(image, (0, 0), (640, 150), (20, 20, 20), -1)
    for idx, line in enumerate(lines):
        y = 28 + idx * 24
        cv2.putText(image, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.62, color, 2)
    cv2.putText(image, "press q to close", (12, image.shape[0] - 14), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
    return image


def draw_detection(image: np.ndarray, payload: dict, object_uv: np.ndarray) -> np.ndarray:
    x, y, w, h = payload["detection"]["bbox"]
    cv2.rectangle(
        image,
        (int(round(x)), int(round(y))),
        (int(round(x + w)), int(round(y + h))),
        (40, 220, 40),
        2,
    )
    for u, v in object_uv[:: max(1, len(object_uv) // 250)]:
        cv2.circle(image, (int(u), int(v)), 1, (0, 0, 255), -1)
    return image


def main() -> int:
    args = parse_args()
    cfg = load_yaml(args.config).get("pointcloud_grasp") or {}
    target = cfg.get("center_base_xyz")
    if target is None or len(target) != 3:
        print(f"Invalid pointcloud grasp config: {args.config}", file=sys.stderr)
        return 2
    target = [float(v) for v in target]

    calibration_cfg = load_yaml(REPO_ROOT / "config" / "calibration.yaml")
    eye_cfg = load_yaml(REPO_ROOT / "config" / "eye_to_hand_calibration.yaml")
    T_base_camera = matrix_from_payload(eye_cfg["calibration"]["T_base_camera"])
    intrinsics = eye_cfg["camera_intrinsics"]
    plane = calibration_cfg["eye_to_hand"]["workspace_plane"]
    normal = np.asarray(plane.get("normal", [0.0, 0.0, 1.0]), dtype=np.float64)
    normal = normal / max(1e-9, float(np.linalg.norm(normal)))
    offset_d = float(plane.get("offset_d", 0.0))

    detector = build_detector()
    capture = RGBDCapture(args.width, args.height, args.fps)
    cv2.namedWindow("openarm pointcloud grasp placement", cv2.WINDOW_NORMAL)
    capture.start()
    print("Fast GUI started. Move block until GOOD or OK. Press q to close.", flush=True)
    try:
        while True:
            try:
                payload, color, object_uv = estimate_once(
                    detector=detector,
                    capture=capture,
                    block=args.block,
                    num_frames=max(1, args.num_frames),
                    intrinsics=intrinsics,
                    T_base_camera=T_base_camera,
                    normal=normal,
                    offset_d=offset_d,
                    stride=max(1, args.stride),
                    bbox_margin_ratio=float(args.bbox_margin_ratio),
                    min_height_above_plane=float(args.min_height_above_plane),
                    max_height_above_plane=float(args.max_height_above_plane),
                )
                center = [float(v) for v in payload["center_base_xyz"]]
                delta = [center[i] - target[i] for i in range(3)]
                xy = float((delta[0] ** 2 + delta[1] ** 2) ** 0.5)
                status = "GOOD" if xy <= args.good_radius else "OK" if xy <= args.max_radius else "MOVE"
                image = draw_detection(color.copy(), payload, object_uv)
                image = draw_panel(image, target, center, status, args.good_radius, args.max_radius)
                print(
                    f"{status:4s} center=({center[0]:.3f},{center[1]:.3f},{center[2]:.3f}) "
                    f"delta_cm=({delta[0]*100:+.1f},{delta[1]*100:+.1f},{delta[2]*100:+.1f}) "
                    f"xy={xy*100:.1f}cm",
                    flush=True,
                )
            except Exception as exc:
                try:
                    color, _ = capture.read()
                except Exception:
                    color = np.zeros((args.height, args.width, 3), dtype=np.uint8)
                image = draw_panel(color.copy(), target, None, "MOVE", args.good_radius, args.max_radius, str(exc))
                print(f"error: {exc}", flush=True)
            cv2.imshow("openarm pointcloud grasp placement", image)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                return 0
            time.sleep(max(0.0, args.period))
    finally:
        capture.stop()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
