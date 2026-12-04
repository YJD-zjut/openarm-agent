#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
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

from alignment.pixel_tcp_calibration import PixelTcpMapping  # noqa: E402
from alignment.local_visual_servo import LocalVisualServo, VisualServoState  # noqa: E402


OPENARM_WS = Path("/home/yjd/openarm_ws")
ACTIVATE = OPENARM_WS / "scripts" / "activate_openarm_ws.sh"


class WristVisualServoStep:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.mapping, self.alignment_cfg = self.load_mapping(args.local_alignment)
        self.servo = LocalVisualServo(self.mapping, self.alignment_cfg)
        self.servo.max_step_m = float(args.max_step_mm) / 1000.0
        self.pipeline = rs.pipeline()
        self.config = rs.config()
        self.config.enable_device(args.serial)
        self.config.enable_stream(rs.stream.color, args.width, args.height, rs.format.bgr8, args.fps)
        self.window = "Wrist Visual Servo Single Step"
        self.mode = "target"
        self.target_px: tuple[int, int] | None = None
        self.block_px: tuple[int, int] | None = None
        self.last_step: tuple[float, float] | None = None
        self.busy = False
        self.mode = "block" if args.target_center else "target"
        self.message = (
            "Click block center, then press n. Target is image center."
            if args.target_center
            else "1 target/gripper center | 2 block center | click both | n step | q quit"
        )

    @staticmethod
    def load_mapping(path: Path) -> tuple[PixelTcpMapping, dict]:
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        mapping = payload.get("pixel_tcp_mapping") or {}
        if not mapping.get("valid", False):
            raise RuntimeError(f"Pixel-TCP mapping is not valid in {path}")
        return (
            PixelTcpMapping(
                valid=True,
                J_px_per_m=mapping["J_px_per_m"],
                J_pinv_m_per_px=mapping["J_pinv_m_per_px"],
                condition_number=float(mapping["condition_number"]),
            ),
            payload.get("alignment", {}),
        )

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
        if self.busy:
            self.message = "BUSY: wait for motion to finish"
            return
        point = (int(x), int(y))
        if self.mode == "target":
            self.target_px = point
            self.message = f"target saved {point}; press 2 and click block"
        else:
            self.block_px = point
            self.message = f"block saved {point}; press n for one <= {self.args.max_step_mm:.1f}mm step"

    def read_color(self):
        frames = self.pipeline.wait_for_frames(2000)
        color_frame = frames.get_color_frame()
        if not color_frame:
            raise RuntimeError("No color frame from wrist RealSense")
        return np.asanyarray(color_frame.get_data())

    def draw(self, image):
        display = image.copy()
        h, w = display.shape[:2]
        cv2.drawMarker(display, (w // 2, h // 2), (80, 80, 80), cv2.MARKER_CROSS, 18, 1)
        cv2.putText(display, f"mode: {self.mode}", (12, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
        cv2.putText(display, self.message, (12, 54), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 0), 2)
        if self.busy:
            cv2.putText(display, "BUSY - robot motion running, do not click", (12, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 0, 255), 2)
        if self.args.target_center:
            center = self.default_target_px(display)
            cv2.circle(display, center, 7, (0, 255, 255), 2)
            cv2.putText(display, "target=center", (center[0] + 8, center[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        elif self.target_px is not None:
            cv2.circle(display, self.target_px, 6, (0, 255, 255), 2)
            cv2.putText(display, "target", (self.target_px[0] + 8, self.target_px[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        if self.block_px is not None:
            cv2.circle(display, self.block_px, 6, (0, 0, 255), 2)
            cv2.putText(display, "block", (self.block_px[0] + 8, self.block_px[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
        if self.effective_target_px(display) is not None and self.block_px is not None:
            target = self.effective_target_px(display)
            cv2.line(display, target, self.block_px, (255, 255, 0), 1)
            err = self.error_px()
            cv2.putText(display, f"error_px block-target: ({err[0]:.1f}, {err[1]:.1f})", (12, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 0), 2)
        if self.last_step is not None:
            cv2.putText(display, f"last step base_xy mm: ({self.last_step[0]*1000:.2f}, {self.last_step[1]*1000:.2f})", (12, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 255, 0), 2)
        footer = "click block | n one step | c clear | q quit" if self.args.target_center else "1 target | 2 block | c clear | n one step | q quit"
        cv2.putText(display, footer, (12, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
        return display

    def default_target_px(self, image) -> tuple[int, int]:
        h, w = image.shape[:2]
        return (w // 2, h // 2)

    def effective_target_px(self, image=None) -> tuple[int, int] | None:
        if self.args.target_center:
            if image is None:
                return (int(self.args.width) // 2, int(self.args.height) // 2)
            return self.default_target_px(image)
        return self.target_px

    def error_px(self) -> tuple[float, float]:
        target = self.effective_target_px()
        if target is None or self.block_px is None:
            raise RuntimeError("Need block point first")
        return (
            float(self.block_px[0] - target[0]),
            float(self.block_px[1] - target[1]),
        )

    def compute_step(self) -> tuple[float, float, str]:
        state = VisualServoState(accumulated_lateral_m=np.zeros(2, dtype=np.float64), iteration=0)
        step, status = self.servo.compute_step(self.error_px(), state)
        return float(step[0]), float(step[1]), status

    def run_motion(self, dx: float, dy: float) -> None:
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
            f"{max(self.args.max_step_mm / 1000.0 + 0.001, 0.002):.4f}",
            "--duration",
            f"{self.args.move_duration:.2f}",
            "--start-hold",
            "0.50",
            "--post-hold",
            "1.00",
            "--joint-goal-tolerance",
            f"{self.args.joint_tolerance_rad:.5f}",
            "--joint-verify-tolerance",
            f"{self.args.joint_tolerance_rad:.5f}",
            "--orientation-weight",
            "0.08",
            "--regularization-weight",
            "0.08",
            "--tcp-verify-tolerance",
            "0.012",
            "--execute",
        ]
        shell_cmd = f"source {shlex.quote(str(ACTIVATE))} >/dev/null && {' '.join(shlex.quote(part) for part in cmd)}"
        completed = subprocess.run(["bash", "-lc", shell_cmd], cwd=REPO_ROOT, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"Visual servo jog failed: dx={dx:.4f}, dy={dy:.4f}, returncode={completed.returncode}")

    def handle_step(self) -> None:
        if self.target_px is None or self.block_px is None:
            if self.args.target_center and self.block_px is not None:
                pass
            else:
                self.message = "Need block click first" if self.args.target_center else "Need target and block clicks first"
                return
        dx, dy, status = self.compute_step()
        self.last_step = (dx, dy)
        if status != "step":
            self.message = f"No motion: {status}, computed=({dx*1000:.2f},{dy*1000:.2f})mm"
            return
        self.message = f"Executing one step dx={dx*1000:.2f}mm dy={dy*1000:.2f}mm..."
        self.busy = True
        try:
            image = self.read_color()
            cv2.imshow(self.window, self.draw(image))
        except Exception:
            pass
        cv2.waitKey(1)
        try:
            self.run_motion(dx, dy)
        except Exception as exc:
            self.target_px = None
            self.block_px = None
            self.mode = "target"
            self.message = f"Step failed and points cleared: {exc}"
            raise
        finally:
            self.busy = False
        self.target_px = None
        self.block_px = None
        self.mode = "block" if self.args.target_center else "target"
        self.message = (
            "Step executed. Point cleared; click block again before next step."
            if self.args.target_center
            else "Step executed. Points cleared; press 1/2 and re-click before next step."
        )

    def run(self) -> int:
        self.start()
        try:
            while True:
                image = self.read_color()
                cv2.imshow(self.window, self.draw(image))
                key = cv2.waitKey(20) & 0xFF
                if key in (ord("q"), 27):
                    return 0
                if self.busy:
                    continue
                if key == ord("1"):
                    self.mode = "target"
                    self.message = "Click target/gripper center"
                elif key == ord("2"):
                    self.mode = "block"
                    self.message = "Click block center"
                elif key == ord("c"):
                    self.target_px = None
                    self.block_px = None
                    self.message = "Cleared. 1 target, 2 block."
                elif key == ord("n"):
                    try:
                        self.handle_step()
                    except Exception as exc:
                        self.message = f"Step failed: {exc}"
                        print(self.message, flush=True)
        finally:
            self.stop()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run one conservative wrist visual servo correction step.")
    parser.add_argument("--serial", default="236422071100")
    parser.add_argument("--arm-side", choices=["right", "left"], default="right")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--local-alignment", type=Path, default=REPO_ROOT / "config" / "local_alignment.yaml")
    parser.add_argument("--max-step-mm", type=float, default=0.5)
    parser.add_argument("--move-duration", type=float, default=2.5)
    parser.add_argument("--joint-tolerance-rad", type=float, default=0.006)
    parser.add_argument("--target-center", action=argparse.BooleanOptionalAction, default=True)
    return parser.parse_args()


def main() -> int:
    return WristVisualServoStep(parse_args()).run()


if __name__ == "__main__":
    raise SystemExit(main())
