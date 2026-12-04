import sys
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from prepare_mit_a_reentry import design,time_law
from run_reviewed_mit_a_reentry import guard


class Kin:
    lower_bounds=np.array([-2.,-2.,-2.,0.,-2.,-2.,-2.])
    upper_bounds=np.array([2.]*7)
    def within_limits(self,q,margin=0):
        return bool(np.all(q>=self.lower_bounds+margin) and np.all(q<=self.upper_bounds-margin))
    def forward(self,q):
        t=np.eye(4); t[:3,3]=q[:3]; return t


def test_departure_preserves_existing_small_margin_without_reset():
    q=np.zeros(7); q[3]=.005
    actual=q.copy(); actual[5]=-.0004
    target=q.copy(); target[3]=.2
    p=design(Kin(),q,actual,target)
    assert p['initial_below_0p02_margin_joints']==[4]
    assert p['adaptive_margin_lower_rad'][3]==.005
    assert p['samples'][0]['q']==q.tolist()
    assert p['samples'][-1]['q']==target.tolist()
    assert not p['execution_allowed']
    assert time_law(0)==(0,0,0) and time_law(1)==(1,0,0)


def test_rejects_hard_limit_dynamics_and_non_grid_timing():
    q=np.zeros(7); q[3]=.005; target=q.copy(); target[3]=.2
    actual=q.copy(); actual[3]=-.001
    with pytest.raises(ValueError,match='Hard joint'): design(Kin(),q,actual,target)
    with pytest.raises(ValueError,match='Exceeds proposed'): design(Kin(),q,q,target,duration=1)
    with pytest.raises(ValueError,match='sampling grid'): design(Kin(),q,q,target,duration=43.99)


def test_24_second_revision_preserves_path_and_bounds_encoding_steps():
    import json
    root=Path(__file__).resolve().parents[1]
    old=json.loads((root/'results/mit_round1_20261105/reentry_to_A_approval.json').read_text())
    from controllers.serial_chain_kinematics import SerialChainKinematics
    kin=SerialChainKinematics.from_urdf_file(root/'generated/v10_bimanual_stock_gravity.urdf','right')
    p=design(kin,old['start_reference_rad'],old['start_actual_rad'],old['target_reference_rad'],duration=24)
    assert p['start_codes']==old['start_codes'] and p['goal_codes']==old['goal_codes']
    assert max(p['peak_velocity_rad_s'])<.10 and max(p['peak_acceleration_rad_s2'])<.02
    assert max(p['encoded_step_velocity_rad_s'])<.10
    assert p['hold_duration_sec']==12 and not p['execution_allowed']


def test_live_guard_rejects_disabled_gain_and_direction_policy_changes():
    plan=dict(expected_kp_codes=[500]*7,expected_kd_codes=[500]*7,
              start_reference_rad=[0]*7,target_reference_rad=[.1]*7)
    actual=[dict(q=.01,state=1,v=0.) for _ in range(7)]
    command=[dict(q=.01,kp_code=500,kd_code=500,v_code=2047) for _ in range(7)]
    guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
    actual[3]['state']=0
    with pytest.raises(RuntimeError,match='enabled'): guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
    actual[3]['state']=1; command[1]['kp_code']=600
    with pytest.raises(RuntimeError,match='gain'): guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
    command[1]['kp_code']=500; command[2]['v_code']=2048
    with pytest.raises(RuntimeError,match='Velocity-target'): guard(actual,command,plan,np.array([-1]*7),np.array([1]*7))
