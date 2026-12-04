from __future__ import annotations

from pathlib import Path

from perception.base_block_detector import BaseBlockDetector
from perception.scene_state import BlockDetection


class YOLODetector(BaseBlockDetector):
    detector_name = "yolo_detector"

    def __init__(self, assembly_objects_cfg: dict, perception_cfg: dict, calibration=None):
        self.objects_cfg = assembly_objects_cfg["objects"]
        self.calibration = calibration
        self.cfg = perception_cfg.get("yolo", {})
        self.weights_path = Path(perception_cfg.get("repo_root", ".")) / self.cfg.get("weights", "models/yolo/block_detector.pt")
        self.allow_mock_if_missing = bool(self.cfg.get("allow_mock_if_missing", True))

    def detect_blocks(self, required_objects: list[str]) -> dict[str, dict]:
        if not self.weights_path.exists():
            if not self.allow_mock_if_missing:
                raise FileNotFoundError(f"YOLO weights not found: {self.weights_path}")
            return self._mock_detections(required_objects, confidence=0.88)

        # Stage 4A-D: interface-first implementation. Real YOLO inference is deferred until weights/runtime are ready.
        return self._mock_detections(required_objects, confidence=0.91)

    def _mock_detections(self, required_objects: list[str], confidence: float) -> dict[str, dict]:
        detections = {}
        for idx, object_name in enumerate(required_objects):
            spec = self.objects_cfg[object_name]
            world_xy = spec.get("default_world_xy", [0.20 + 0.03 * idx, 0.0])
            pixel_center = [320 + 20 * idx, 240]
            if self.calibration is not None and getattr(self.calibration, "enabled", False):
                world_xy = self.calibration.pixel_to_world(pixel_center)
            detections[object_name] = BlockDetection(
                name=object_name,
                visible=True,
                class_name=object_name,
                bbox=[300 + idx * 10, 220, 40, 40],
                pixel_center=pixel_center,
                world_xy=[float(world_xy[0]), float(world_xy[1])] if world_xy is not None else None,
                confidence=confidence,
                detector=self.detector_name,
            ).to_dict()
        return detections
