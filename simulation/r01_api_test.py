import json
from r01_api import *
s=dict(status='confirmed',locked=False,id='s1',eef=[0,0,.2],quat=[1,0,0,0],base_z=0.,surface=0.)
obs=dict(snapshot_id='f1',state_id='s1',eef=s['eef'],quat=s['quat'])
a=dict(frame='current_tcp',xyz_m=[.02,0,0],yaw_world_rad=math.pi/2)
def check(name,r,expected):
    assert np.allclose(r['xyz'],expected,rtol=0,atol=1e-12)
    assert np.allclose(pose(r['quat']).apply([0,0,1]),[0,0,-1])
    print(json.dumps(dict(case=name,result=r)))
one=resolve(a,s)
check('combined',one,[.02,0,.2])
rot=resolve(dict(a,xyz_m=[0,0,0]),s)
s2=dict(s,id='s2',quat=rot['quat'])
check('after_rotation',resolve(a,s2),[0,.02,.2])
s3=dict(s2,id='s3',eef=[.002,0,.2])
check('measured_start',resolve(a,s3),[.002,.02,.2])
check('fixed_world',resolve(dict(a,frame='world',xyz_m=[.02,0,.2]),s3),[.02,0,.2])
b=dict(a,frame='snapshot_tcp',snapshot_id='f1')
check('bound',resolve(b,s,obs),[.02,0,.2])
for tag,u,v,msg in [
 ('old',b,s2,'stale_snapshot'),('unknown',a,dict(s,status='unknown'),'unconfirmed_state'),
 ('partial',a,dict(s,status='partial'),'unconfirmed_state'),
 ('locked',a,dict(s,locked=True),'motion_locked'),
 ('tilt',dict(a,pitch=0),s,'invalid_contract'),
 ('bool',dict(a,xyz_m=[True,0,0]),s,'invalid_vector'),
 ('bad',dict(a,yaw_world_rad=float('nan')),s,'invalid_yaw'),
 ('floor',dict(a,frame='world',xyz_m=[0,0,0]),s,'outside_body_or_support_clearance'),
 ('long',dict(a,xyz_m=[.501,0,0]),s,'segment_exceeds_500mm')]:
    try:resolve(u,v,obs)
    except ValueError as e:
        assert str(e)==msg
        print(json.dumps(dict(case=tag,refused=msg)))
    else:raise AssertionError(tag)
assert grip_command('open')==-1 and grip_command('close')==1
try:grip_command('hold')
except ValueError:pass
else:raise AssertionError('unexpected hold')
