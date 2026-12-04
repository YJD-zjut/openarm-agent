#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
import sys
from pathlib import Path

import cv2
import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from perception.local_assembly_camera import LocalAssemblyCamera  # noqa: E402
from perception.manual_connector_annotator import ConnectorAnnotation  # noqa: E402


FAILURE_TYPES = {
    "camera_failure",
    "manual_point_missing",
    "user_aborted",
}


class LocalAssemblyWindow:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.camera = LocalAssemblyCamera(args.camera_config, args.camera_device)
        self.annotation = ConnectorAnnotation()
        self.state = "OBSERVE"
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.run_dir = REPO_ROOT / "logs" / "runs"
        self.image_dir = self.run_dir / f"{self.run_id}_local_assembly_images"
        self.events: list[dict] = []
        self.latest_frame = None
        display_cfg = self.camera.config.get("display", {})
        self.display_scale = float(args.display_scale if args.display_scale is not None else display_cfg.get("display_scale", 1.6))

    def run(self) -> int:
        self.camera.open()
        cv2.namedWindow("Local Bimanual Assembly", cv2.WINDOW_NORMAL)
        cv2.setMouseCallback("Local Bimanual Assembly", self._on_mouse)
        try:
            while True:
                try:
                    frame = self.camera.read()
                    self.latest_frame = frame
                    display = self._draw_overlay(frame.roi.copy())
                    if self.display_scale != 1.0:
                        display = cv2.resize(display, None, fx=self.display_scale, fy=self.display_scale, interpolation=cv2.INTER_LINEAR)
                    cv2.imshow("Local Bimanual Assembly", display)
                    key = cv2.waitKey(20) & 0xFF
                except Exception as exc:
                    self.state = "FAILED"
                    self._log_event("camera_failure", error=str(exc))
                    raise
                if key in (27, ord("q")):
                    self._log_event("quit", state=self.state)
                    break
                self._handle_key(key)
            self._save_run("aborted" if self.state != "SUCCESS" else "success")
            return 0
        finally:
            self.camera.close()
            cv2.destroyAllWindows()

    def _handle_key(self, key: int) -> None:
        if key == 255:
            return
        if key == ord("1"):
            self.annotation.set_mode("peg")
            self._log_event("mode", mode="peg")
        elif key == ord("2"):
            self.annotation.set_mode("socket")
            self._log_event("mode", mode="socket")
        elif key == ord("c"):
            self.annotation.clear()
            self.state = "OBSERVE"
            self._log_event("clear_points")
        elif key == ord("s"):
            self._save_snapshot("manual_save")
        elif key == ord("y"):
            self.state = "SUCCESS"
            self._save_snapshot("success")
            self._log_event("manual_success")
        elif key == ord("f"):
            self.state = "FAILED"
            self._save_snapshot("failure")
            self._log_event("manual_failure")
        elif key in (ord("a"), ord("i"), ord("g"), ord("b"), ord("n")):
            # Motion keys are intentionally disabled in the first MVP window.
            self._log_event("motion_key_ignored", key=chr(key), reason="motion_not_enabled_in_window_mvp")

    def _on_mouse(self, event, x, y, flags, param) -> None:
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        roi_x = int(round(x / self.display_scale))
        roi_y = int(round(y / self.display_scale))
        self.annotation.set_point(roi_x, roi_y)
        self.state = "POINTS_READY" if self.annotation.ready() else "OBSERVE"
        self._log_event("point", mode=self.annotation.mode, x=roi_x, y=roi_y, display_x=int(x), display_y=int(y), annotation=self.annotation.as_dict())

    def _draw_overlay(self, image):
        h, w = image.shape[:2]
        if self.camera.config.get("display", {}).get("draw_crosshair", True):
            cv2.line(image, (w // 2, 0), (w // 2, h), (80, 80, 80), 1)
            cv2.line(image, (0, h // 2), (w, h // 2), (80, 80, 80), 1)

        if self.annotation.peg_px:
            cv2.circle(image, self.annotation.peg_px, 6, (0, 0, 255), 2)
            cv2.putText(image, "peg", (self.annotation.peg_px[0] + 8, self.annotation.peg_px[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
        if self.annotation.socket_px:
            cv2.circle(image, self.annotation.socket_px, 6, (255, 0, 0), 2)
            cv2.putText(image, "socket", (self.annotation.socket_px[0] + 8, self.annotation.socket_px[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 1)
        if self.annotation.ready():
            cv2.line(image, self.annotation.socket_px, self.annotation.peg_px, (0, 255, 255), 1)

        err = self.annotation.error_px()
        lines = [
            "Local Bimanual Assembly",
            f"State: {self.state}",
            f"Mode: click {'red peg/source' if self.annotation.mode == 'peg' else 'blue hole/target'}",
            f"Peg point: {self.annotation.peg_px or 'unset'}",
            f"Socket point: {self.annotation.socket_px or 'unset'}",
            f"Pixel error: {err or 'unset'}",
            "Estimated correction: uncalibrated",
            "Total correction: [0.0, 0.0] mm",
            "Insertion depth: 0.0 / 0.0 mm",
            "Search attempt: 0 / 0",
            "Camera: OK",
            "TF: not used",
            "Controller: disabled",
            "Keys: 1 peg | 2 socket | click set | c clear | s save | y success | f fail | q quit",
        ]
        y = 22
        for line in lines:
            cv2.putText(image, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (30, 255, 30), 1)
            y += 20
        return image

    def _save_snapshot(self, stem: str) -> None:
        if self.latest_frame is None:
            self._log_event("save_failed", reason="no_frame")
            return
        paths = self.camera.save_frame(self.latest_frame, self.image_dir, stem)
        self._log_event("snapshot", stem=stem, paths=paths, annotation=self.annotation.as_dict())

    def _log_event(self, event_type: str, **payload) -> None:
        entry = {
            "time": datetime.now().isoformat(timespec="milliseconds"),
            "event": event_type,
        }
        entry.update(payload)
        self.events.append(entry)

    def _save_run(self, result: str) -> None:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        run = {
            "stage": "stage4_air_bimanual_local_alignment",
            "run_id": self.run_id,
            "mode": self.args.mode,
            "result": result,
            "camera": {
                "config": str(self.args.camera_config),
                "device_id": self.camera.device_id,
                "roi": self.camera.roi_tuple(),
            },
            "annotation": self.annotation.as_dict(),
            "events": self.events,
        }
        path = self.run_dir / f"{self.run_id}_local_bimanual_assembly.json"
        path.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        latest = REPO_ROOT / "logs" / "latest_run.json"
        latest.parent.mkdir(parents=True, exist_ok=True)
        latest.write_text(json.dumps(run, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"saved_run: {path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manual connector annotation window for local air-bimanual assembly.")
    parser.add_argument("--camera-device", type=int, default=None)
    parser.add_argument("--camera-config", type=Path, default=REPO_ROOT / "config" / "local_assembly_camera.yaml")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--display-scale", type=float, default=None)
    return parser.parse_args()


def main() -> int:
    return LocalAssemblyWindow(parse_args()).run()


if __name__ == "__main__":
    raise SystemExit(main())
