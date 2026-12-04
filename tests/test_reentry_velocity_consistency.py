import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from analyze_reentry_velocity_consistency import consistency
from run_reviewed_mit_a_continuation import position_window_speed,guard
from run_reviewed_mit_a_reentry_24s import guard as original_guard


def test_bias_sensitivity_is_separate_from_raw_velocity_integral():
    t=np.linspace(0,1,101); q=.04*t; bias=-.002442002442
    result=consistency(t,q,np.full(len(t),.04+bias),bias)
    assert result['raw_velocity_integral_rad']==pytest.approx(.04+bias)
    assert result['bias_sensitivity_integral_rad']==pytest.approx(.04)
    assert result['bias_sensitivity_end_residual_rad']==pytest.approx(0)
    with pytest.raises(ValueError): consistency([0,0],[0,1],[1,1],0)


def test_position_window_uses_actual_elapsed_time_and_rejects_missing_window():
    readings=[dict(t=t,actual_rad=[.08*t]*7) for t in [0.,.02,.04,.06,.08]]
    assert position_window_speed(readings,.1,[.008]*7)==pytest.approx([.08]*7)
    assert position_window_speed([],0,[0]*7) is None
    with pytest.raises(RuntimeError,match='comparison window'):
        position_window_speed(readings,1,[.08]*7)


def test_old_gate_preserved_and_new_gate_still_rejects_excess_speed():
    plan=dict(expected_kp_codes=[500]*7,expected_kd_codes=[500]*7,
              start_reference_rad=[0]*7,target_reference_rad=[.1]*7)
    actual=[dict(q=.01,state=1,v=0.) for _ in range(7)]
    command=[dict(q=.01,kp_code=500,kd_code=500,v_code=2047) for _ in range(7)]
    actual[3]['v']=.16
    with pytest.raises(RuntimeError,match='velocity'): original_guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
    guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
    actual[3]['v']=.26
    with pytest.raises(RuntimeError,match='velocity'): guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
