from __future__ import annotations

from pathlib import Path
from typing import Any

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
        self.confidence_threshold = float(self.cfg.get("confidence_threshold", 0.5))
        self.image_size = int(self.cfg.get("image_size", 640))
        self.device = str(self.cfg.get("device", "cuda"))
        self._model = None

    def detect_blocks(self, required_objects: list[str], image: Any | None = None) -> dict[str, dict]:
        if not self.weights_path.exists():
            if not self.allow_mock_if_missing:
                raise FileNotFoundError(f"YOLO weights not found: {self.weights_path}")
            return self._mock_detections(required_objects, confidence=0.88)

        if image is None:
            # Keep Stage 4 mock/dry-run behavior stable when no real frame is supplied.
            return self._mock_detections(required_objects, confidence=0.91)

        try:
            return self._infer_detections(required_objects, image)
        except Exception as exc:
            if not self.allow_mock_if_missing:
                raise
            fallback = self._mock_detections(required_objects, confidence=0.5)
            for item in fallback.values():
                item["detector"] = f"{self.detector_name}_fallback"
                item["error"] = str(exc)
            return fallback

    def detect_instances(self, required_objects: list[str], image: Any) -> dict[str, list[dict]]:
        """Return every detected instance for each requested class."""
        if not self.weights_path.exists():
            if not self.allow_mock_if_missing:
                raise FileNotFoundError(f"YOLO weights not found: {self.weights_path}")
            return {name: [] for name in required_objects}
        return self._infer_instances(required_objects, image)

    def _load_model(self):
        if self._model is None:
            from ultralytics import YOLO

            self._model = YOLO(str(self.weights_path))
        return self._model

    def _infer_detections(self, required_objects: list[str], image) -> dict[str, dict]:
        instances = self._infer_instances(required_objects, image)
        detections: dict[str, dict] = {}
        for object_name in required_objects:
            candidates = instances[object_name]
            detections[object_name] = max(candidates, key=lambda item: item["confidence"]) if candidates else BlockDetection(
                name=object_name,
                visible=False,
                class_name=object_name,
                bbox=[0.0, 0.0, 0.0, 0.0],
                pixel_center=[0.0, 0.0],
                world_xy=None,
                confidence=0.0,
                detector=self.detector_name,
            ).to_dict()
        return detections

    def _infer_instances(self, required_objects: list[str], image) -> dict[str, list[dict]]:
        model = self._load_model()
        results = model.predict(
            source=image,
            conf=self.confidence_threshold,
            imgsz=self.image_size,
            device=self.device,
            verbose=False,
        )
        if not results:
            return {name: [] for name in required_objects}

        result = results[0]
        names = result.names
        boxes = result.boxes

        by_name: dict[str, list[dict]] = {name: [] for name in required_objects}
        if boxes is not None and len(boxes) > 0:
            xyxy = boxes.xyxy.cpu().numpy()
            confs = boxes.conf.cpu().numpy()
            class_ids = boxes.cls.cpu().numpy().astype(int)
            for box_xyxy, conf, cls_id in zip(xyxy, confs, class_ids):
                class_name = str(names[int(cls_id)])
                if class_name not in required_objects:
                    continue
                x1, y1, x2, y2 = [float(v) for v in box_xyxy.tolist()]
                width = max(0.0, x2 - x1)
                height = max(0.0, y2 - y1)
                pixel_center = [float((x1 + x2) * 0.5), float((y1 + y2) * 0.5)]
                world_xy = None
                if self.calibration is not None and getattr(self.calibration, "enabled", False):
                    world_xy = self.calibration.pixel_to_world(pixel_center)
                candidate = BlockDetection(
                    name=class_name,
                    visible=True,
                    class_name=class_name,
                    bbox=[x1, y1, width, height],
                    pixel_center=pixel_center,
                    world_xy=[float(world_xy[0]), float(world_xy[1])] if world_xy is not None else None,
                    confidence=float(conf),
                    detector=self.detector_name,
                ).to_dict()
                by_name[class_name].append(candidate)

        for detections in by_name.values():
            detections.sort(key=lambda item: item["confidence"], reverse=True)
        return by_name

    def _empty_detections(self, required_objects: list[str]) -> dict[str, dict]:
        return {
            object_name: BlockDetection(
                name=object_name,
                visible=False,
                class_name=object_name,
                bbox=[0.0, 0.0, 0.0, 0.0],
                pixel_center=[0.0, 0.0],
                world_xy=None,
                confidence=0.0,
                detector=self.detector_name,
            ).to_dict()
            for object_name in required_objects
        }

    def _mock_detections(self, required_objects: list[str], confidence: float) -> dict[str, dict]:
        detections = {}
        for idx, object_name in enumerate(required_objects):
            spec = self.objects_cfg[object_name]
            world_xy = spec.get("default_world_xy", [0.20 + 0.03 * idx, 0.0])
            pixel_center = [320 + 20 * idx, 240]
            if (
                self.calibration is not None
                and getattr(self.calibration, "enabled", False)
                and self.weights_path.exists()
            ):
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
