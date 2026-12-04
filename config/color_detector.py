from __future__ import annotations

from perception.base_block_detector import BaseBlockDetector
from perception.scene_state import BlockDetection


class ColorDetector(BaseBlockDetector):
    detector_name = "color_detector"

    def __init__(self, assembly_objects_cfg: dict, calibration=None):
        self.objects_cfg = assembly_objects_cfg["objects"]
        self.calibration = calibration

    def detect_blocks(self, required_objects: list[str]) -> dict[str, dict]:
        detections = {}
        for idx, object_name in enumerate(required_objects):
            spec = self.objects_cfg[object_name]
            world_xy = spec.get("default_world_xy", [0.20 + 0.03 * idx, 0.0])
            pixel_center = [320 + 20 * idx, 240]
            if self.calibration is not None and getattr(self.calibration, "enabled", False):
                world_xy = self.calibration.pixel_to_world(pixel_center)
            detection = BlockDetection(
                name=object_name,
                visible=True,
                class_name=object_name,
                bbox=[300 + idx * 10, 220, 340 + idx * 10, 260],
                pixel_center=pixel_center,
                world_xy=[float(world_xy[0]), float(world_xy[1])],
                confidence=0.92,
                detector=self.detector_name,
            )
            detections[object_name] = detection.to_dict()
        return detections
