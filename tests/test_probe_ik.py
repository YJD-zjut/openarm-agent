from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from alignment.probe_ik import solve_probe_ik
from controllers.serial_chain_kinematics import SerialChainKinematics


@pytest.mark.parametrize("delta", [[.002,0,0],[-.002,0,0],[0,.002,0],[0,-.002,0]])
def test_xy_solution_preserves_shoulder_and_orientation(delta):
    root = Path(__file__).resolve().parents[1]
    kin = SerialChainKinematics.from_urdf_file(root/"generated/v10_bimanual_stock_gravity.urdf", "right")
    q = np.array([.79335,.99164,-1.16979,1.89117,.95808,.71126,-1.38082])
    t = kin.forward(q)
    target = t[:3,3]+delta
    result = solve_probe_ik(kin, q, target, t[:3,:3], freeze_shoulder=True)
    assert result[0] == q[0]
    assert np.max(abs(result-q)) <= .05
    actual = kin.forward(result)
    assert np.linalg.norm(actual[:3,3]-target) < .00015
    assert Rotation.from_matrix(t[:3,:3].T@actual[:3,:3]).magnitude() < np.deg2rad(.15)


def test_nonfinite_probe_goal_rejected():
    with pytest.raises(ValueError, match="Nonfinite"):
        solve_probe_ik(None, np.zeros(7), [float("nan"),0,0], np.eye(3), True)


def test_unreachable_local_goal_rejected():
    root = Path(__file__).resolve().parents[1]
    kin = SerialChainKinematics.from_urdf_file(root/"generated/v10_bimanual_stock_gravity.urdf", "right")
    q = np.array([.79335,.99164,-1.16979,1.89117,.95808,.71126,-1.38082])
    t = kin.forward(q)
    with pytest.raises(ValueError, match="IK failed"):
        solve_probe_ik(kin, q, t[:3,3]+[.5,0,0], t[:3,:3], True)
