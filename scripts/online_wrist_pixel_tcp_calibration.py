#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import shlex
import subprocess
import sys
import time
from pathlib import Path


def sanitize_pythonpath() -> None:
    blocked_markers = (
        "/home/yjd/openarm_ws/.pydeps",
        "/usr/local/lib/python3.10/dist-packages",
    )
    sys.path[:] = [
        entry for entry in sys.path if not any(marker in (entry or "") for marker in blocked_markers)
    ]
    import os

    pythonpath = os.environ.get("PYTHONPATH", "")
    if pythonpath:
        filtered = [
            entry
            for entry in pythonpath.split(":")
            if entry and not any(marker in entry for marker in blocked_markers)
        ]
        os.environ["PYTHONPATH"] = ":".join(filtered)


sanitize_pythonpath()

import cv2
import numpy as np
import pyrealsense2 as rs
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from alignment.pixel_tcp_calibration import fit_pixel_tcp_mapping  # noqa: E402


OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"


class OnlineWristPixelTcpCalibration:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.config.enable_device(args.serial)
        self.config.enable_stream(rs.stream.color, args.width, args.height, rs.format.bgr8, args.fps)
        self.latest = None
        self.clicks: dict[str, tuple[int, int]] = {}
        self.origin_tcp_xy: tuple[float, float] | None = None
        self.motion_xy_by_phase: dict[str, tuple[float, float]] = {}
        self.phase = "click_initial"
        self.message = "Click block center, then press n"
        self.window = "Online Wrist Pixel-TCP Calibration"

    def start(self) -> None:
        self.pipeline.start(self.config)
        for _ in range(10):
            self.pipeline.wait_for_frames(2000)
            time.sleep(0.02)
        cv2.namedWindow(self.window, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(self.window, self.on_mouse)

    def stop(self) -> None:
        try:
            self.pipeline.stop()
        finally:
            cv2.destroyAllWindows()

    def on_mouse(self, event, x, y, _flags, _param) -> None:
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        if self.phase not in ("click_initial", "click_x", "click_y"):
            return
        self.clicks[self.phase] = (int(x), int(y))
        self.message = f"{self.phase}: saved ({x}, {y}); press n"

    def read_color(self):
        frames = self.pipeline.wait_for_frames(2000)
        color_frame = frames.get_color_frame()
        if not color_frame:
            raise RuntimeError("No color frame from wrist RealSense")
        self.latest = np.asanyarray(color_frame.get_data())
        return self.latest

    def draw(self, image):
        display = image.copy()
        cv2.putText(display, f"phase: {self.phase}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        cv2.putText(display, self.message, (12, 56), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        cv2.putText(display, "left click same block center | n next/move | q quit", (12, display.shape[0] - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        colors = {
            "click_initial": (255, 255, 255),
            "click_x": (0, 0, 255),
            "click_y": (255, 0, 0),
        }
        labels = {
            "click_initial": "p0",
            "click_x": "px",
            "click_y": "py",
        }
        for key, point in self.clicks.items():
            color = colors.get(key, (0, 255, 255))
            cv2.drawMarker(display, point, color, cv2.MARKER_CROSS, 20, 2)
            cv2.putText(display, labels.get(key, key), (point[0] + 8, point[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        return display

    def read_tcp_xy(self) -> tuple[float, float]:
        cmd = [
            "/usr/bin/python3",
            str(REPO_ROOT / "scripts" / "read_tf_pose.py"),
            "--base-frame",
            "openarm_body_link0",
            "--target-link",
            f"openarm_{self.args.arm_side}_hand_tcp",
            "--timeout",
            "3.0",
        ]
        shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && {' '.join(shlex.quote(part) for part in cmd)}"
        completed = subprocess.run(["bash", "-lc", shell_cmd], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
        payload = json.loads(completed.stdout)
        xyz = payload["translation_xyz"]
        return float(xyz[0]), float(xyz[1])

    def run_motion(self, dx: float, dy: float) -> tuple[float, float]:
        before_xy = self.read_tcp_xy()
        cmd = [
            "/usr/bin/python3",
            str(REPO_ROOT / "scripts" / "jog_tcp_target.py"),
            "--arm-side",
            self.args.arm_side,
            "--dx",
            f"{dx:.6f}",
            "--dy",
            f"{dy:.6f}",
            "--dz",
            "0.000000",
            "--frame",
            "base",
            "--max-step-m",
            f"{self.args.max_step_m:.4f}",
            "--duration",
            f"{self.args.move_duration:.2f}",
            "--start-hold",
            "0.50",
            "--post-hold",
            f"{self.args.settle_time:.2f}",
            "--orientation-weight",
            "0.08",
            "--regularization-weight",
            "0.08",
            "--tcp-verify-tolerance",
            f"{self.args.tcp_verify_tolerance:.4f}",
            "--execute",
        ]
        shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && {' '.join(shlex.quote(part) for part in cmd)}"
        completed = subprocess.run(["bash", "-lc", shell_cmd], cwd=REPO_ROOT, check=False)
        after_xy = self.read_tcp_xy()
        actual_delta = (after_xy[0] - before_xy[0], after_xy[1] - before_xy[1])
        actual_norm = float((actual_delta[0] ** 2 + actual_delta[1] ** 2) ** 0.5)
        if completed.returncode != 0 and actual_norm < self.args.min_actual_motion_m:
            raise RuntimeError(
                f"Small TCP jog failed and actual xy motion is too small: "
                f"requested=({dx:.4f},{dy:.4f}) actual=({actual_delta[0]:.4f},{actual_delta[1]:.4f}) "
                f"returncode={completed.returncode}"
            )
        if completed.returncode != 0:
            print(
                "WARNING: jog command returned nonzero but actual motion is usable: "
                f"requested=({dx:.4f},{dy:.4f}) actual=({actual_delta[0]:.4f},{actual_delta[1]:.4f})",
                flush=True,
            )
        return actual_delta

    def handle_next(self) -> bool:
        delta = float(self.args.delta_mm) / 1000.0
        if self.phase == "click_initial":
            if self.phase not in self.clicks:
                self.message = "Need initial click first"
                return True
            self.origin_tcp_xy = self.read_tcp_xy()
            self.message = f"Moving +base_x {self.args.delta_mm:.1f}mm..."
            cv2.waitKey(1)
            try:
                self.run_motion(delta, 0.0)
            except Exception as exc:
                self.message = f"Motion failed, still at initial: {exc}"
                print(self.message, flush=True)
                return True
            if self.origin_tcp_xy is not None:
                current_xy = self.read_tcp_xy()
                self.motion_xy_by_phase["click_x"] = (
                    current_xy[0] - self.origin_tcp_xy[0],
                    current_xy[1] - self.origin_tcp_xy[1],
                )
            self.phase = "click_x"
            self.message = "Click same block center after +x, then press n"
            return True
        if self.phase == "click_x":
            if self.phase not in self.clicks:
                self.message = "Need +x click first"
                return True
            self.message = (
                f"Moving from +x to +y in two safe steps: "
                f"-x {self.args.delta_mm:.1f}mm, then +y {self.args.delta_mm:.1f}mm..."
            )
            cv2.waitKey(1)
            try:
                self.run_motion(-delta, 0.0)
                self.run_motion(0.0, delta)
            except Exception as exc:
                self.message = f"Motion failed, still at +x: {exc}"
                print(self.message, flush=True)
                return True
            if self.origin_tcp_xy is not None:
                current_xy = self.read_tcp_xy()
                self.motion_xy_by_phase["click_y"] = (
                    current_xy[0] - self.origin_tcp_xy[0],
                    current_xy[1] - self.origin_tcp_xy[1],
                )
            self.phase = "click_y"
            self.message = "Click same block center after +y, then press n"
            return True
        if self.phase == "click_y":
            if self.phase not in self.clicks:
                self.message = "Need +y click first"
                return True
            self.save_mapping()
            return False
        return True

    def save_mapping(self) -> None:
        delta = float(self.args.delta_mm) / 1000.0
        p0 = self.clicks["click_initial"]
        px = self.clicks["click_x"]
        py = self.clicks["click_y"]
        motion_x = self.motion_xy_by_phase.get("click_x", (delta, 0.0))
        motion_y = self.motion_xy_by_phase.get("click_y", (0.0, delta))
        samples = [
            {
                "lateral_motion_m": [float(motion_x[0]), float(motion_x[1])],
                "error_delta_px": [float(px[0] - p0[0]), float(px[1] - p0[1])],
                "from": "initial",
                "to": "+base_x",
                "commanded_motion_m": [delta, 0.0],
            },
            {
                "lateral_motion_m": [float(motion_y[0]), float(motion_y[1])],
                "error_delta_px": [float(py[0] - p0[0]), float(py[1] - p0[1])],
                "from": "initial",
                "to": "+base_y",
                "commanded_motion_m": [0.0, delta],
            },
        ]
        mapping = fit_pixel_tcp_mapping(samples, max_condition_number=self.args.max_condition_number)
        payload = yaml.safe_load(self.args.output.read_text(encoding="utf-8")) if self.args.output.exists() else {}
        payload = payload or {}
        payload["pixel_tcp_mapping"] = {
            "valid": bool(mapping.valid),
            "calibrated_at": datetime.now().isoformat(timespec="seconds"),
            "source": "online_wrist_pixel_tcp_calibration.py",
            "arm_side": self.args.arm_side,
            "camera_serial": self.args.serial,
            "delta_mm": float(self.args.delta_mm),
            "J_px_per_m": mapping.J_px_per_m,
            "J_pinv_m_per_px": mapping.J_pinv_m_per_px,
            "calibration_samples": samples,
            "condition_number": mapping.condition_number,
            "pre_insert_pose_name": "right_wrist_block_view_pose",
        }
        self.args.output.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
        print(f"saved_mapping: {self.args.output}", flush=True)
        print(json.dumps(payload["pixel_tcp_mapping"], ensure_ascii=False, indent=2), flush=True)
        self.message = f"Saved mapping valid={mapping.valid}; q quit"

    def run(self) -> int:
        self.start()
        try:
            while True:
                image = self.read_color()
                cv2.imshow(self.window, self.draw(image))
                key = cv2.waitKey(20) & 0xFF
                if key in (ord("q"), 27):
                    return 1 if self.phase != "done" else 0
                if key == ord("n"):
                    if not self.handle_next():
                        self.phase = "done"
                if self.phase == "done":
                    image = self.read_color()
                    cv2.imshow(self.window, self.draw(image))
                    cv2.waitKey(1000)
                    return 0
        finally:
            self.stop()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Online right-wrist pixel-to-TCP calibration with two small robot jogs.")
    parser.add_argument("--serial", default="236422071100")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--delta-mm", type=float, default=5.0)
    parser.add_argument("--max-step-m", type=float, default=0.006)
    parser.add_argument("--move-duration", type=float, default=3.5)
    parser.add_argument("--settle-time", type=float, default=1.0)
    parser.add_argument("--tcp-verify-tolerance", type=float, default=0.012)
    parser.add_argument("--min-actual-motion-m", type=float, default=0.001)
    parser.add_argument("--max-condition-number", type=float, default=100.0)
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "config" / "local_alignment.yaml")
    return parser.parse_args()


def main() -> int:
    return OnlineWristPixelTcpCalibration(parse_args()).run()


if __name__ == "__main__":
    raise SystemExit(main())
