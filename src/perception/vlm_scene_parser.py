from __future__ import annotations

from perception.base_block_detector import BaseBlockDetector
from perception.scene_state import BlockDetection


class VLMSceneParser(BaseBlockDetector):
    detector_name = "vlm_scene_parser"

    def __init__(self, assembly_objects_cfg: dict):
        self.objects_cfg = assembly_objects_cfg["objects"]

    def detect_blocks(self, required_objects: list[str], image=None) -> dict[str, dict]:
        detections = {}
        for idx, object_name in enumerate(required_objects):
            detections[object_name] = BlockDetection(
                name=object_name,
                visible=True,
                class_name=object_name,
                bbox=[290 + idx * 10, 210, 44, 44],
                pixel_center=[312 + idx * 18, 232],
                world_xy=None,
                confidence=0.7,
                detector=self.detector_name,
            ).to_dict()
        return detections
