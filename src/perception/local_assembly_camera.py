from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import yaml


@dataclass(frozen=True)
class CameraFrame:
    raw: object
    roi: object
    roi_offset_xy: tuple[int, int]


class LocalAssemblyCamera:
    def __init__(self, config_path: Path, camera_device: int | None = None):
        self.config_path = Path(config_path)
        self.config = yaml.safe_load(self.config_path.read_text(encoding="utf-8")) or {}
        camera_cfg = self.config.get("camera", {})
        self.device_id = int(camera_device if camera_device is not None else camera_cfg.get("device_id", 0))
        self.width = int(camera_cfg.get("width", 1280))
        self.height = int(camera_cfg.get("height", 720))
        self.fps = float(camera_cfg.get("fps", 30))
        self.flip_horizontal = bool(camera_cfg.get("flip_horizontal", False))
        self.flip_vertical = bool(camera_cfg.get("flip_vertical", False))
        self.rotate_deg = int(camera_cfg.get("rotate_deg", 0))
        self.roi_cfg = self.config.get("roi", {})
        self.cap: cv2.VideoCapture | None = None

    def open(self) -> None:
        self.cap = cv2.VideoCapture(self.device_id, cv2.CAP_V4L2)
        if not self.cap.isOpened():
            raise RuntimeError(f"Failed to open local assembly camera device {self.device_id}")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def read(self) -> CameraFrame:
        if self.cap is None:
            raise RuntimeError("Local assembly camera is not open")
        ok, frame = self.cap.read()
        if not ok or frame is None:
            raise RuntimeError(f"Failed to read frame from camera device {self.device_id}")
        frame = self._transform(frame)
        roi, offset = self._crop_roi(frame)
        return CameraFrame(raw=frame, roi=roi, roi_offset_xy=offset)

    def save_frame(self, frame: CameraFrame, output_dir: Path, stem: str) -> dict[str, str]:
        output_dir.mkdir(parents=True, exist_ok=True)
        raw_path = output_dir / f"{stem}_raw.png"
        roi_path = output_dir / f"{stem}_roi.png"
        cv2.imwrite(str(raw_path), frame.raw)
        cv2.imwrite(str(roi_path), frame.roi)
        return {"raw": str(raw_path), "roi": str(roi_path)}

    def roi_tuple(self) -> tuple[int, int, int, int] | None:
        if not bool(self.roi_cfg.get("enabled", False)):
            return None
        return (
            int(self.roi_cfg.get("x", 0)),
            int(self.roi_cfg.get("y", 0)),
            int(self.roi_cfg.get("width", self.width)),
            int(self.roi_cfg.get("height", self.height)),
        )

    def _transform(self, frame):
        if self.flip_horizontal:
            frame = cv2.flip(frame, 1)
        if self.flip_vertical:
            frame = cv2.flip(frame, 0)
        if self.rotate_deg == 90:
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        elif self.rotate_deg == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        elif self.rotate_deg == 270:
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
        elif self.rotate_deg not in (0, 90, 180, 270):
            raise ValueError(f"rotate_deg must be one of 0/90/180/270, got {self.rotate_deg}")
        return frame

    def _crop_roi(self, frame):
        roi = self.roi_tuple()
        if roi is None:
            return frame, (0, 0)
        x, y, w, h = roi
        height, width = frame.shape[:2]
        x = max(0, min(x, width - 1))
        y = max(0, min(y, height - 1))
        w = max(1, min(w, width - x))
        h = max(1, min(h, height - y))
        return frame[y : y + h, x : x + w], (x, y)
