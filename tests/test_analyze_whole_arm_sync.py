import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from analyze_whole_arm_sync import cartesian_metrics, compare_conditions, observation_drift, phase_metrics, snapshots, return_residual


def test_sync_rejects_stale_and_mixed_phase():
    ranges = {j: (10, 28) for j in range(1, 8)}
    rows = []
    for j in range(1, 8):
        rows.extend([{'t': 1 + j*.001, 'phase': 'motion', 'id': j, 'data': '8000800000800800'},
                     {'t': 1 + j*.001, 'phase': 'motion', 'id': j+16, 'data': f'{0x10+j:02x}80008008000000'}])
    rows += [{'t': 1.009, 'phase': 'motion', 'id': 1, 'data': '8000800000800800'},
             {'t': 2, 'phase': 'hold', 'id': 1, 'data': '8000800000800800'}]
    found, rejected = snapshots(rows, ranges, period=.001, max_age=.025)
    assert len(found) == 1
    assert rejected > 0
    assert found[0]['phase'] == 'motion'


def test_motion_metrics_do_not_claim_unexcited_joint_response():
    samples = [{'t': t, 'phase': phase, 'command_rad': [c]*7, 'actual_rad': [a]*7}
               for t, phase, c, a in [(0, 'motion', 0, 0), (1, 'motion', .1, .02), (2, 'hold', .1, .03)]]
    result = phase_metrics(samples, 'motion', 'hold')
    assert result[0]['response_latency_sec'] == 0
    assert result[0]['overshoot_vs_final_reference_rad'] == 0
    assert result[0]['hold_end_error_rad'] == pytest.approx(.07)
    samples[1]['command_rad'] = [.001]*7
    assert phase_metrics(samples, 'motion', 'hold')[0]['response_latency_sec'] is None


def test_comparison_refuses_missing_or_changed_conditions():
    assert not compare_conditions({}, {})['comparable_without_change_evidence']


def test_return_residual_requires_ordered_explicit_phases():
    first = {'t': 1, 'phase': 'preflight', 'actual_rad': [1]*7, 'command_rad': [2]*7}
    last = {'t': 2, 'phase': 'return_hold', 'actual_rad': [1.1]*7, 'command_rad': [2]*7}
    assert return_residual([first, last], 'preflight', 'return_hold')['actual_joint_residual_rad'][0] == pytest.approx(.1)
    assert not return_residual([first, last], 'return_hold', 'preflight')['available']
    assert not return_residual([first], 'preflight', 'return_hold')['available']


def test_cartesian_error_and_drift_distinguish_reference_from_actual():
    def sample(t, actual, command):
        return {'t': t, 'phase': 'hold', 'actual_rad': [actual]*7, 'command_rad': [command]*7,
                'actual_model_xyz_m': [actual, 0, 0], 'command_model_xyz_m': [command, 0, 0]}
    rows = [sample(0, 0, .1), sample(.1, .01, .1), sample(.2, 0, .1)]
    result = cartesian_metrics(rows, 'hold')
    assert result['axis_max_abs_error_m'][0] == pytest.approx(.1)
    drift = observation_drift(rows, 'hold', required_duration=.2)
    assert drift['sufficient_observation']
    assert drift['model_actual_delta_m'][0] == 0
    assert drift['model_actual_axis_span_m'][0] == pytest.approx(.01)
    assert not drift['physical_stop_verified']
    assert not observation_drift(rows, 'hold', required_duration=10)['sufficient_observation']


def test_drift_rejects_gap_and_missing_phase():
    row = {'t': 0, 'phase': 'hold', 'actual_rad': [0]*7, 'command_rad': [0]*7,
           'actual_model_xyz_m': [0]*3, 'command_model_xyz_m': [0]*3}
    assert not observation_drift([row], 'hold')['available']
    assert not observation_drift([row, dict(row, t=11)], 'hold')['sufficient_observation']
