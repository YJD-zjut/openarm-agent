from __future__ import annotations

import numpy as np

from perception.connector_pose import normalize, transform_axis


def resolve_horizontal_peg_direction(
    T_world_block: np.ndarray,
    target_center_world: np.ndarray,
    *,
    peg_axis_local: list[float] = (0.0, 0.0, 1.0),
) -> np.ndarray:
    """Resolve the common 180-degree yaw ambiguity for a horizontal peg.

    The selected candidate points the peg toward the target block while
    preserving the detected block position and pitch/roll.
    """
    transform = np.asarray(T_world_block, dtype=np.float64)
    target = np.asarray(target_center_world, dtype=np.float64)
    if transform.shape != (4, 4) or target.shape != (3,):
        raise ValueError("Expected T_world_block (4x4) and target_center_world (3,)")
    direction = target - transform[:3, 3]
    direction[2] = 0.0
    direction = normalize(direction)
    candidates = []
    for yaw in (0.0, np.pi):
        c, s = np.cos(yaw), np.sin(yaw)
        Rz = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])
        candidate = transform.copy()
        candidate[:3, :3] = Rz @ transform[:3, :3]
        peg_axis = transform_axis(candidate, list(peg_axis_local))
        score = float(np.dot(peg_axis[:2], direction[:2]))
        candidates.append((score, candidate))
    return max(candidates, key=lambda item: item[0])[1]
