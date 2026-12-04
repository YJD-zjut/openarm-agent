from __future__ import annotations

from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class VisualServoConfig:
    gain: float = 0.5
    max_step_m: float = 0.0008
    max_total_offset_m: float = 0.004


@dataclass
class VisualServoState:
    accumulated_lateral_m: np.ndarray
    iteration: int = 0


class LocalVisualServo:
    def __init__(self, mapping, alignment_cfg: dict):
        self.mapping = mapping
        self.gain = float(alignment_cfg.get("gain", 0.5))
        self.max_step_m = float(alignment_cfg.get("max_step_m", 0.0008))
        self.max_total_offset_m = float(alignment_cfg.get("max_total_offset_m", 0.004))
        self.pixel_error_threshold = float(alignment_cfg.get("pixel_error_threshold", 4.0))

    def compute_step(self, error_px, state: VisualServoState):
        error = np.asarray(error_px, dtype=float)
        if np.linalg.norm(error) <= self.pixel_error_threshold:
            return np.zeros(2, dtype=float), "aligned"
        delta = pixel_error_to_tcp_delta(
            error.tolist(), self.mapping.J_pinv_m_per_px,
            state.accumulated_lateral_m.tolist(),
            VisualServoConfig(self.gain, self.max_step_m, self.max_total_offset_m),
        )
        return np.asarray(delta, dtype=float), "step"


def pixel_error_to_tcp_delta(
    error_px: list[float],
    pinv_m_per_px: list[list[float]],
    accumulated_m: list[float] | None = None,
    config: VisualServoConfig = VisualServoConfig(),
) -> list[float]:
    error = np.asarray(error_px, dtype=float).reshape(2)
    pinv = np.asarray(pinv_m_per_px, dtype=float).reshape(2, 2)
    if not np.isfinite(error).all() or not np.isfinite(pinv).all():
        raise ValueError("pixel error and mapping must be finite")
    # J maps measured robot displacement to the change in pixel error.
    delta = -config.gain * (pinv @ error)
    norm = float(np.linalg.norm(delta))
    if norm > config.max_step_m:
        delta *= config.max_step_m / norm
    total = np.asarray(accumulated_m if accumulated_m is not None else [0.0, 0.0]) + delta
    total_norm = float(np.linalg.norm(total))
    if total_norm > config.max_total_offset_m:
        total = total * (config.max_total_offset_m / total_norm)
        delta = total - np.asarray(accumulated_m if accumulated_m is not None else [0.0, 0.0])
    return delta.tolist()
