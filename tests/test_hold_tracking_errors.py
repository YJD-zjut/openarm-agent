import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location("hold_diagnostic", Path(__file__).parents[1] / "scripts/diagnose_arm_hold.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class LinearKinematics:
    def forward(self, joints):
        pose = np.eye(4)
        pose[:3, 3] = joints[:3]
        return pose


def test_tracking_displacement():
    result = module.tracking_errors(LinearKinematics(), [0] * 7, [.01, 0, 0, 0, 0, 0, 0])
    assert result["translation_error_m"] == pytest.approx(.01)
    assert result["rotation_error_deg"] == pytest.approx(0)


def test_invalid_feedback_rejected():
    with pytest.raises(ValueError):
        module.tracking_errors(LinearKinematics(), [0] * 7, [float("nan")] * 7)
