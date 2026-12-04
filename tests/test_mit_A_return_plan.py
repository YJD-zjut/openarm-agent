import hashlib
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def test_return_preserves_retained_start_and_original_A_reference():
    p=json.loads((ROOT/'results/mit_round1_20261105/A_return_once_plan.json').read_text())
    current=json.loads((ROOT/p['captured_state_source']).read_text())
    a=json.loads((ROOT/p['trajectory_a_source']).read_text())
    old=json.loads((ROOT/'results/mit_round1_20261105/reentry_v2_reviewed_plan.json').read_text())
    assert p['start_reference_rad']==current['reference_rad']
    assert p['target_reference_rad']==a['seed_reference_rad']
    assert p['operating_policy']==old['operating_policy']
    assert p['expected_kp_codes']==old['expected_kp_codes'] and p['expected_kd_codes']==old['expected_kd_codes']
    assert p['motion_duration_sec']==8 and p['hold_duration_sec']==12
    assert not p['execution_allowed'] and p['no_automatic_A_trial']
    assert max(p['peak_velocity_rad_s'])<.05 and max(p['peak_acceleration_rad_s2'])<.02
    q=np.array([r['q'] for r in p['samples']])
    assert q[0].tolist()==p['start_reference_rad'] and q[-1].tolist()==p['target_reference_rad']
    assert p['model_height_floor_m']==min(p['initial_actual_model_xyz_m'][2],p['previous_A_actual_model_xyz_m'][2])-.005
    assert hashlib.sha256((ROOT/p['executor_script']).read_bytes()).hexdigest()==p['executor_sha256']
    for path,digest in p['additional_artifacts_sha256'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
