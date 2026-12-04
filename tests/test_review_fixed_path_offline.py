import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from review_fixed_path_offline import review


def test_reports_start_gap_and_unexcited_joints_without_approval():
    plan = {'command_start_rad': [0]*7, 'actual_start_rad': [-.02]*7,
            'spatial_waypoints_rad': [[0]*7, [.02, 0, 0, 0, 0, 0, 0]]}
    result = review(plan)
    assert result['initial_reference_minus_actual_rad'] == [.02]*7
    assert result['joint_excited_at_0p01rad_analysis_threshold'] == [True] + [False]*6
    assert result['safe_to_execute'] is False


def test_rejects_wrong_start():
    plan = {'command_start_rad': [0]*7, 'actual_start_rad': [0]*7,
            'spatial_waypoints_rad': [[.01]*7, [.02]*7]}
    with pytest.raises(ValueError):
        review(plan)
