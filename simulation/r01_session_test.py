from r01_session import *
import tempfile,numpy as np
from pathlib import Path
class Stub:
    def __init__(self,root):
        self.run=root;self.i=0;self.locked=False;self.moves=0;self.fail=None
        self.data=dict(eef=np.array([0.,0.,.2]),quat=np.array([1.,0.,0.,0.]),
                       base_z=0,surface=0,steps=10,time=.5,error='')
        self.data.update({k+t:np.zeros(1) for k in CAMS for t in ('','_z','_T','_K')})
    def gap(self):return .07
    def frame(self,c):
        self.i+=1
        if c is None:return
        self.moves+=1
        if self.fail=='lost':raise TimeoutError
        self.data.update(steps=self.data['steps']+2,error=self.fail or '')
for fault in ('lost','endpoint_residual',None):
    with tempfile.TemporaryDirectory() as tmp:
        arm=Stub(Path(tmp));s=Session(arm,'test','deterministic')
        a=s.current()['id'];arm.fail=fault
        b=dict(frame='snapshot_tcp',snapshot_id=s.snapshot['snapshot_id'],xyz_m=[0,0,.01],yaw_world_rad=0)
        assert s.call('0','gripper',{'command':'hold'},a)['status']=='not_started'
        r=s.call('1','move',b,a)
        assert s.call('1','move',b,a)['status']=='not_started'
        assert s.call('2','move',b,s.current()['id'])['status'] in ('not_started','unknown')
        assert arm.moves==1
        obs=s.call('3','observe',{},a)
        assert obs['status']==('unknown' if fault=='lost' else 'read')
        if fault!='lost':
            assert s.call('4','gripper',dict(command='close'),a)['reason']=='stale_state'
            if not fault:
                s.limit=15
                assert s.call('5','gripper',dict(command='close'),s.current()['id'])['reason']=='insufficient_segment_budget'
        assert arm.moves==1
        s.delivery({'messages':[dict(tool_call_id='1')]},{'error':'rejected'})
        s.close()
        logs=list(map(json.loads,Path(s.log.file.name).read_text().splitlines()))
        assert not logs[-2]['accepted_response'] and logs[-1]['locked']==bool(fault)
        print(json.dumps(dict(fixture=fault,status=r['status'],dispatch=arm.moves,read=obs['status'],events=len(logs))))
with tempfile.TemporaryDirectory() as tmp:
    arm=Stub(Path(tmp));s=Session(arm,'test','deterministic')
    assert s.call('terminal','read_body_state',{},s.current()['id'])['status']=='read'
    s.close()
    events=list(map(json.loads,Path(s.log.file.name).read_text().splitlines()))
    assert not any(x['kind']=='delivery' for x in events)
    print(json.dumps(dict(fixture='terminal',sent=False)))
