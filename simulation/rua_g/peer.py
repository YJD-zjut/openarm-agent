"""Run against Scientist 8714562 or c96a340 simulation/. No live calls or model."""
from types import SimpleNamespace as NS
import math
import numpy as np
from scipy.spatial.transform import Rotation as R
from r03g_motion import Extended
from r03g_open import Uncapped,Continuous
from r03g_probe import advance
from r03c import program
from r01_session import Session
from r01_a11_guard import reserve
if not __debug__:raise RuntimeError('need assertions')


def reject(fn):
    try:fn()
    except ValueError as e:return str(e)
    raise AssertionError('accepted unexpectedly')


def schema(cls):
    s=cls.__new__(cls)
    s.variant='conditional'
    s.readonly=False
    s.snapshot=None
    return s,{t['function']['name']:t['function'] for t in s.model_tools}


for cls in (Uncapped,Extended):
    s,t=schema(cls)
    assert s.decision_slots is s.trial_tokens is None and s.continuous_steps
    print(cls.__name__,len(t),'orientation' in t['move']['parameters']['properties'],t['move']['parameters']['required'])
assert Continuous.worker_flags==('--re-boxes-continuous',)
rot=R.from_rotvec([.07,-.13,.2])*R.from_rotvec([math.pi,0,0])
state=dict(id='s',locked=False,status='confirmed',eef=[0,0,.18],quat=rot.as_quat().tolist(),surface=0,base_z=0)
def move(a):return s.prepare_motion('move',a,state)
for frame in ('tcp','world'):
    v=[.03,.07,-.04]
    a=dict(frame='current_tcp',xyz_m=[.01,0,0],orientation=dict(rotation_frame=frame,rotation_vector_rad=v))
    _,cmd,n=move(a)
    expected=rot*R.from_rotvec(v) if frame=='tcp' else R.from_rotvec(v)*rot
    np.testing.assert_allclose(R.from_quat(cmd['quat']).as_matrix(),expected.as_matrix(),atol=1e-12)
    np.testing.assert_allclose(cmd['xyz'],state['eef']+rot.apply(a['xyz_m']))
    assert reserve(cmd)==n==54
for axis in ('closing_world','approach_world'):
    k=1 if axis=='closing_world' else 2
    t=move(dict(a,orientation={axis:[1,2,3]}))[1]
    np.testing.assert_allclose(R.from_quat(t['quat']).as_matrix()[:,k],np.arange(1,4)/math.sqrt(14))
for item in [dict(a,orientation={}),dict(a,yaw_world_rad=0),dict(a,orientation=dict(quat_xyzw=[0]*4)),
             dict(a,frame='snapshot_tcp',snapshot_id='stale'),dict(a,xyz_m=[0,0,float('nan')])]:
    reject(lambda:move(item))
for name,expect in [('close',1),('open',-1)]:
    _,cmd,n=s.prepare_motion('gripper',dict(command=name),state)
    assert cmd==dict(grip=expect) and n==12
for name in [True,0.4,'partial']:
    reject(lambda:s.prepare_motion('gripper',dict(command=name),state))
print('worker reserve bool alias',reserve({'grip':True}),'not accepted via command API')
r=Session.call(NS(seen=set(),unknown=True,feedback=lambda k,v:v),'new','move',a,'s')
assert r['status']=='unknown'
for status in ['partial','unknown','interrupted','not_started']:
    seen=[]
    def invoke(k,v):
        seen.append(k)
        return dict(status=status)
    program('call("move");call("gripper")',{},invoke,float('inf'))
    assert seen==['move']
print('ordered rotations, position, axes, identity, gripper, unknown and interruption checks passed')
# Diagnostic only. Does advance compare the first partial with the initial distance?
sent=[]
def actor(i,k,a):
    sent.append(a)
    if len(sent)==1:
        return dict(status='partial',permission='new_check',target_minus_actual_world_m=[.05,0,0],
                    rotation_error_rad=0.,resolved=dict(xyz=[.02,0,.18],quat=state['quat']))
    return dict(status='interrupted')
advance(NS(actor=actor,prepare_motion=s.prepare_motion,unknown=False,current=lambda:state),dict(frame='world',xyz_m=[.02,0,.18],orientation=dict(quat_xyzw=state["quat"])))
print('synthetic advance initial gap .02, first residual .05, calls',len(sent))
