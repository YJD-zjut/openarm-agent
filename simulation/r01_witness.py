"""Single isolated deterministic non-contact command witness, no policy."""
import json
from pathlib import Path
from r01_session import Session
from bridge11 import Arm
import numpy as np
from scipy.spatial.transform import Rotation as R
root=Path('../../R01/harness')
with (root/'witness.id').open('x') as f:
    a=Arm(dict(fixture14=3302,initial=0))
    print(a.run.name,file=f,flush=True)
s=Session(a,'reference-check','deterministic',230)
try:
    initial=s.current()
    xyz=initial['eef']
    target=dict(frame='world',xyz_m=xyz,yaw_world_rad=.20)
    first=s.snapshot['snapshot_id']
    def call(n,name,args):
        z=s.call(str(n),name,args,s.current()['id'])
        print(n,z['status'],z.get('reason'),s.current()['steps'],flush=True)
        return z
    assert call(0,'read_body_state',{})['status']=='read'
    assert call(1,'move',dict(target,xyz_m=[0.,0.,-1.]))['status']=='not_started'
    assert call(2,'move',target)['status']=='motion_completed'
    assert call(2,'move',target)['status']=='not_started'
    assert call(3,'move',dict(target,frame='snapshot_tcp',snapshot_id=first))['status']=='not_started'
    for n,dx in enumerate([.02,-.02],4):
        before=s.current()
        assert call(n,'move',dict(target,frame='current_tcp',xyz_m=[dx,0.,0.]))['status']=='motion_completed'
        measured=np.array(s.current()['eef'])-before['eef']
        expected=R.from_quat(before['quat']).apply([dx,0,0])
        assert np.linalg.norm(measured-expected)<.003
        assert call('obs'+str(n),'observe',{})['status']=='read'
    for n,g in enumerate(['close','open'],6):
        assert call(n,'gripper',dict(command=g))['status']=='motion_completed'
        print(g,s.current()['gap_m'])
finally:
    s.close();a.close()
