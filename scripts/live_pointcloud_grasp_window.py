#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
ESTIMATE_SCRIPT = REPO_ROOT / "scripts" / "estimate_block_pointcloud.py"
DEFAULT_CONFIG = REPO_ROOT / "config" / "pointcloud_grasp.yaml"
DEFAULT_OUTPUT = Path("/tmp/openarm_live_pointcloud_window.json")
DEFAULT_DEBUG_IMAGE = Path("/tmp/openarm_live_pointcloud_window.png")


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def estimate(block: str, output: Path, debug_image: Path, num_frames: int, placement_preview: bool) -> dict:
    cmd = [
        sys.executable,
        str(ESTIMATE_SCRIPT),
        "--block",
        block,
        "--num-frames",
        str(num_frames),
        "--samples",
        "1",
        "--sample-period",
        "0.0",
        "--output",
        str(output),
        "--debug-image",
        str(debug_image),
    ]
    if placement_preview:
        cmd.extend(["--min-height-above-plane", "-1.0", "--max-height-above-plane", "1.0"])
    subprocess.run(cmd, check=True, cwd=REPO_ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return json.loads(output.read_text(encoding="utf-8"))


def draw_status(
    image_path: Path,
    target: list[float],
    center: list[float] | None,
    good_radius: float,
    max_radius: float,
    status: str,
    error: str | None = None,
):
    image = cv2.imread(str(image_path))
    if image is None:
        image = 255 * (cv2.UMat(480, 640, cv2.CV_8UC3).get())
    color = (40, 220, 40) if status == "GOOD" else (0, 190, 255) if status == "OK" else (40, 40, 230)
    lines = [
        f"status: {status}",
        f"target xyz: {target[0]:+.4f}, {target[1]:+.4f}, {target[2]:+.4f} m",
        f"good <= {good_radius * 100:.1f} cm | executable <= {max_radius * 100:.1f} cm",
    ]
    if center is None:
        lines.append(error or "not detected")
    else:
        delta = [center[i] - target[i] for i in range(3)]
        xy = (delta[0] ** 2 + delta[1] ** 2) ** 0.5
        lines.extend(
            [
                f"center xyz: {center[0]:+.4f}, {center[1]:+.4f}, {center[2]:+.4f} m",
                f"delta cm : {delta[0] * 100:+.1f}, {delta[1] * 100:+.1f}, {delta[2] * 100:+.1f}",
                f"xy error : {xy * 100:.1f} cm",
            ]
        )
    y0 = 28
    for idx, line in enumerate(lines):
        y = y0 + idx * 24
        cv2.putText(image, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 0, 0), 4)
        cv2.putText(image, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.62, color, 2)
    return image


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live text feedback for placing block inside pointcloud grasp window.")
    parser.add_argument("--block", default="red_block")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--debug-image", type=Path, default=DEFAULT_DEBUG_IMAGE)
    parser.add_argument("--num-frames", type=int, default=4)
    parser.add_argument("--period", type=float, default=0.6)
    parser.add_argument("--good-radius", type=float, default=0.03)
    parser.add_argument("--max-radius", type=float, default=0.06)
    parser.add_argument(
        "--placement-preview",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Use a wide height range so the window still shows badly placed blocks.",
    )
    parser.add_argument("--gui", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = load_yaml(args.config).get("pointcloud_grasp") or {}
    target = cfg.get("center_base_xyz")
    if target is None or len(target) != 3:
        print(f"Invalid pointcloud grasp config: {args.config}", file=sys.stderr)
        return 2
    target = [float(v) for v in target]
    print("Pointcloud placement target:", flush=True)
    print(f"  target xyz = {[round(v, 4) for v in target]}", flush=True)
    print("  Move block until xy <= 3cm if possible; <= 6cm is executable.", flush=True)
    print("  Press q in the window or Ctrl+C in the terminal to stop.", flush=True)
    if args.gui:
        cv2.namedWindow("openarm pointcloud grasp placement", cv2.WINDOW_NORMAL)
    while True:
        try:
            payload = estimate(args.block, args.output, args.debug_image, args.num_frames, args.placement_preview)
            center = (payload.get("summary") or {}).get("center_median_xyz") or payload.get("center_base_xyz")
            if center is None:
                print("not detected", flush=True)
                status = "MOVE"
                if args.gui:
                    image = draw_status(
                        args.debug_image,
                        target,
                        None,
                        args.good_radius,
                        args.max_radius,
                        status,
                        error="not detected",
                    )
                    cv2.imshow("openarm pointcloud grasp placement", image)
            else:
                center = [float(v) for v in center]
                delta = [center[i] - target[i] for i in range(3)]
                xy = (delta[0] ** 2 + delta[1] ** 2) ** 0.5
                if xy <= args.good_radius:
                    status = "GOOD"
                elif xy <= args.max_radius:
                    status = "OK"
                else:
                    status = "MOVE"
                print(
                    f"{status:4s} center=({center[0]:.3f},{center[1]:.3f},{center[2]:.3f}) "
                    f"delta_cm=({delta[0]*100:+.1f},{delta[1]*100:+.1f},{delta[2]*100:+.1f}) "
                    f"xy={xy*100:.1f}cm",
                    flush=True,
                )
                if args.gui:
                    image = draw_status(
                        args.debug_image,
                        target,
                        center,
                        args.good_radius,
                        args.max_radius,
                        status,
                    )
                    cv2.imshow("openarm pointcloud grasp placement", image)
            if args.gui and (cv2.waitKey(1) & 0xFF) == ord("q"):
                return 0
        except KeyboardInterrupt:
            return 0
        except Exception as exc:
            print(f"error: {exc}", flush=True)
            if args.gui:
                image = draw_status(
                    args.debug_image,
                    target,
                    None,
                    args.good_radius,
                    args.max_radius,
                    "MOVE",
                    error=str(exc),
                )
                cv2.imshow("openarm pointcloud grasp placement", image)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    return 0
        time.sleep(max(0.1, args.period))


if __name__ == "__main__":
    raise SystemExit(main())
