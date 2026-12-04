"""Local IK for fixed-orientation XY probes; optionally freeze loaded shoulder."""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def solve_probe_ik(kin, q, xyz, rotation, freeze_shoulder=False):
    q = np.asarray(q, float)
    xyz = np.asarray(xyz, float)
    rotation = np.asarray(rotation, float)
    if q.shape != (7,) or xyz.shape != (3,) or rotation.shape != (3, 3):
        raise ValueError("Invalid probe IK dimensions")
    if not all(np.isfinite(x).all() for x in (q, xyz, rotation)):
        raise ValueError("Nonfinite probe IK input")
    indices = np.arange(1, 7) if freeze_shoulder else np.arange(7)
    def unpack(values):
        candidate = q.copy()
        candidate[indices] = values
        return candidate
    def residual(values):
        candidate = unpack(values)
        t = kin.forward(candidate)
        return np.r_[1000*(t[:3,3]-xyz),
                     200*Rotation.from_matrix(rotation.T@t[:3,:3]).as_rotvec(),
                     .05*(candidate-q)]
    lower = np.maximum(kin.lower_bounds[indices]+.02, q[indices]-.05)
    upper = np.minimum(kin.upper_bounds[indices]-.02, q[indices]+.05)
    if np.any(q[indices] < lower) or np.any(q[indices] > upper):
        raise ValueError("Current probe seed violates joint margin")
    fit = least_squares(residual, q[indices], bounds=(lower, upper), max_nfev=300)
    solved = unpack(fit.x)
    t = kin.forward(solved)
    if not fit.success or np.linalg.norm(t[:3,3]-xyz) > .00015 or Rotation.from_matrix(rotation.T@t[:3,:3]).magnitude() > np.deg2rad(.15):
        raise ValueError("Local continuous-seed IK failed")
    return solved
