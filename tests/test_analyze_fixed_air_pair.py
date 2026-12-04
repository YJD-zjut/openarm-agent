import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from analyze_fixed_air_pair import decompose_actual_fk_residual, decompose_increment_error, response


class LinearKin:
    def forward(self, q):
        result = np.eye(4)
        result[0,3] = q[0]
        result[1,3] = 2*q[1]
        result[2,3] = 3*q[2]
        return result


def test_ratio_unavailable_for_unexcited_joint():
    first = {'actual_rad':[0]*7,'command_rad':[0]*7}
    last = {'actual_rad':[.01]*7,'command_rad':[.02]+[.001]*6}
    rows = response(first,last)
    assert rows[0]['response_ratio'] == pytest.approx(.5)
    assert all(x['response_ratio'] is None for x in rows[1:])


def test_linear_fk_partition_and_remainder():
    first = {'actual_rad':[0]*7}
    last = {'actual_rad':[.01,.02,.03,0,0,0,0]}
    result = decompose_actual_fk_residual(LinearKin(),first,last)
    assert result['exact_actual_xyz_residual_mm'] == pytest.approx([10,40,90])
    assert result['linearization_remainder_xyz_mm'] == pytest.approx([0,0,0],abs=1e-6)


def test_increment_error_partition():
    first = {'actual_rad':[0]*7,'command_rad':[0]*7}
    last = {'actual_rad':[.01,.02,.03,0,0,0,0], 'command_rad':[.02,.01,.02,0,0,0,0]}
    result = decompose_increment_error(LinearKin(),first,last)
    assert result['exact_actual_minus_reference_increment_xyz_mm'] == pytest.approx([-10,20,30])
    assert result['linearization_remainder_xyz_mm'] == pytest.approx([0,0,0],abs=1e-6)
