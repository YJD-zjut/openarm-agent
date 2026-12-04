from __future__ import annotations


class CameraCalibration:
    def pixel_to_world(self, u: float, v: float) -> tuple[float, float]:
        return float(u), float(v)
