import numpy as np
import pytest
from execution.retained_handoff import command_continuous_plan,require_continuity

def plan():
 return {'points':[{'time_from_start_s':t,'positions':[.1*t]*7,'velocities':[.1]*7,'accelerations':[0.]*7} for t in [0.,.5,1.,1.5,2.]],'command_path_review':{'passed':True}}

def test_retains_compensation_not_actual():
 p=plan();r=command_continuous_plan(p,[.03]*7,[0.]*7,blend_seconds=1.)
 assert np.allclose(r['points'][0]['positions'],.03)
 assert r['points'][-1]==p['points'][-1]
 assert r['points'][2:]==p['points'][2:]
 assert r['points'][0]['velocities']==p['points'][0]['velocities']
 assert r['points'][0]['accelerations']==p['points'][0]['accelerations']
 assert r['requires_modified_path_collision_and_dynamics_review']
 assert not r['execution_authorized'] and 'command_path_review' not in r
 assert p['points'][0]['positions']==[0.]*7

def test_actual_substitution_rejected():
 with pytest.raises(ValueError,match='discontinuity'):require_continuity([.03]*7,[0.]*7)

def test_quantization_tolerated():
 assert require_continuity([0.]*7,[.00038]*7)<.000382

@pytest.mark.parametrize('value',[[0.]*6,[float('nan')]*7])
def test_bad_values(value):
 with pytest.raises(ValueError):require_continuity(value,[0.]*7)

@pytest.mark.parametrize('seconds',[0,-1,3])
def test_bad_blend(seconds):
 with pytest.raises(ValueError):command_continuous_plan(plan(),[.03]*7,[0.]*7,blend_seconds=seconds)

def test_changed_start_rejected():
 with pytest.raises(ValueError):command_continuous_plan(plan(),[.03]*7,[.1]*7,blend_seconds=1.)

def test_endpoint_derivatives_preserved():
 p=plan();r=command_continuous_plan(p,[.03]*7,[0.]*7,blend_seconds=2.)
 assert r['points'][-1]==p['points'][-1]
 assert r['points'][1]['velocities']!=p['points'][1]['velocities']
