import json
from pathlib import Path
import sys
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fixed_mit_trial import sample_reference
from run_fixed_mit_A_trial import guard

ROOT=Path(__file__).resolve().parents[1]


def test_fixed_reference_phase_boundaries_and_endpoint_are_preserved():
    a=json.loads((ROOT/'results/mit_round1_20261105/paths_review/A.json').read_text())
    for t,phase in [(0,'initial_hold'),(12,'x_out'),(20,'x_out_hold'),(32,'x_back'),
                    (40,'x_back_hold'),(52,'y_out'),(60,'y_out_hold'),(72,'y_back'),(80,'y_back_hold')]:
        q,label=sample_reference(a,t)
        assert label==phase
        assert q==pytest.approx(a['samples'][round(t/.02)]['q'])
    assert sample_reference(a,92)[0]==pytest.approx(a['seed_reference_rad'])
    with pytest.raises(ValueError):sample_reference(a,-.1)


def test_full_path_guard_does_not_mistake_closed_loop_for_zero_corridor():
    a=json.loads((ROOT/'results/mit_round1_20261105/paths_review/A.json').read_text())
    q=np.array([r['q'] for r in a['samples']]);middle=q[900]
    plan=dict(expected_kp_codes=[500]*7,expected_kd_codes=[500]*7,
              reference_lower_rad=q.min(axis=0).tolist(),reference_upper_rad=q.max(axis=0).tolist())
    actual=[dict(q=float(x),state=1,v=0.) for x in middle]
    command=[dict(q=float(x),kp_code=500,kd_code=500,v_code=2047) for x in middle]
    guard(actual,command,plan,np.array([-10]*7),np.array([10]*7))
    command[0]['q']=plan['reference_upper_rad'][0]+.001
    with pytest.raises(RuntimeError,match='corridor'):
        guard(actual,command,plan,np.array([-10]*7),np.array([10]*7))
