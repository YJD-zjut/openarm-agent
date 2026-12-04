import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from freeze_fixed_baseline_candidate import freeze


def test_freeze_retains_path_and_denies_execution():
    plan = {'frame': 'base', 'command_start_rad': [0]*7, 'actual_start_rad': [-.01]*7,
            'spatial_waypoints_rad': [[0]*7, [.02]*7], 'segments': [{'duration_sec': 8}],
            'command_delta_mm': [20, 0, -8]}
    result = freeze(plan, b'test')
    assert result['waypoints_rad'] == plan['spatial_waypoints_rad']
    assert result['execution_allowed'] is False
    assert result['separate_return_required'] is True
