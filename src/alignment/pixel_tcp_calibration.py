from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class PixelTcpMapping:
    valid: bool
    J_px_per_m: list[list[float]]
    J_pinv_m_per_px: list[list[float]]
    condition_number: float

    def correction_from_error(self, error_px: tuple[float, float], gain: float) -> np.ndarray:
        pinv = np.asarray(self.J_pinv_m_per_px, dtype=np.float64)
        return -float(gain) * (pinv @ np.asarray(error_px, dtype=np.float64))


def fit_pixel_tcp_mapping(samples: list[dict], max_condition_number: float = 100.0) -> PixelTcpMapping:
    motions = []
    errors = []
    for sample in samples:
        motion = sample.get("lateral_motion_m")
        error_delta = sample.get("error_delta_px")
        if motion is None or error_delta is None:
            continue
        motions.append([float(motion[0]), float(motion[1])])
        errors.append([float(error_delta[0]), float(error_delta[1])])
    if len(motions) < 2:
        raise ValueError("Need at least two calibration samples")
    motion_matrix = np.asarray(motions, dtype=np.float64)
    error_matrix = np.asarray(errors, dtype=np.float64)
    # error_px = motion_m @ J.T
    j_t, *_ = np.linalg.lstsq(motion_matrix, error_matrix, rcond=None)
    j = j_t.T
    cond = float(np.linalg.cond(j))
    pinv = np.linalg.pinv(j)
    return PixelTcpMapping(
        valid=bool(np.isfinite(cond) and cond < float(max_condition_number)),
        J_px_per_m=[[float(v) for v in row] for row in j],
        J_pinv_m_per_px=[[float(v) for v in row] for row in pinv],
        condition_number=cond,
    )
