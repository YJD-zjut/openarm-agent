import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from openarm_mcp.action_effect import delta, residual, analyze


@pytest.mark.parametrize('frame',['tcp','base'])
def test_measured_delta(frame):
    a=np.eye(4)
    a[:3,:3]=Rotation.from_euler('z',90,degrees=True).as_matrix()
    b=a.copy()
    b[1,3]=.02
    b[:3,:3]=Rotation.from_rotvec([0,.1,0]).as_matrix()@a[:3,:3]
    axis=np.array([1,0,0] if frame=='tcp' else [0,1,0])
    out=delta(a,b,frame)
    np.testing.assert_allclose(out['translation_m'],axis*.02,atol=1e-9)
    np.testing.assert_allclose(out['rotation_vector_rad'],axis*.1,atol=1e-9)
    assert residual(out,out)['angle_rad']<1e-9


def test_unknown_and_identity():
    req=dict(action='move_relative',frame='base',translation_m=[.02,0,0],rotation_vector_rad=[0,0,0])
    result=dict(bundle_id='test',status='unknown')
    goal=dict(relative_intent=req,actual_reference_tcp=np.eye(4).tolist(),goal_tcp=np.eye(4).tolist())
    row=analyze('test',req,result,goal,intent=dict(req,translation_m=[0,0,0]))
    assert row['actual'] is None and row['independent_effect'] is None
    assert row['intent_to_nominal']['distance_m']==pytest.approx(.02)
    assert row['nominal_to_goal']['distance_m']==pytest.approx(.02)
    with pytest.raises(ValueError):analyze('other',req,result,goal)
    with pytest.raises(ValueError):analyze('test',dict(req,frame='tcp'),result,goal)


def test_closure_not_effect():
    row=analyze('test',dict(action='gripper',gripper_command='close'),
                dict(bundle_id='test',status='succeeded',gripper_outcome='contact_or_empty_close_unconfirmed'))
    assert row['task_success'] is None and row['independent_effect'] is None
