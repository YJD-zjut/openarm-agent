"""Read-only scratch sweeps for A18. Keep every native guard and never command a motion."""
from rua_r05m.b01 import *
from model import make
from plan import Planner,mj
from unittest.mock import patch
from collections import Counter
a=json.loads((out.parent/'M04-B01A/audit.json').read_bytes())
run=Path.home()/'evorua-r05-a18/simulation/runs/d46bcd5e92ad4968915df00e522ba546'
load=lambda p:json.loads((run/p).read_bytes())
m=make(load('config.json'))
d=mj.MjData(m)
d.qpos[:]=a['qpos']
mj.mj_forward(m,d)
p=Planner(m)
p.allowed='block0'
p.payload=a['addr'],np.array(a['rel'])
T=fk(d)
h=a['height']
native=Planner.check
rows=[]
for turn in (11,15):
    r=json.loads(load(str(turn)+'.request.json')['messages'][-1]['content'])
    sid=r['intent']['snapshot_id']
    q=load(sid+'.body.json')['measurement']['joints']['position']
    np.testing.assert_array_equal(d.qpos[:18],q)
    assert h==r['placement_geometry']['height_parameter_m']
    xy=np.array([r['intent']['x_m'],r['intent']['y_m']])
    surface=table+axes[:,2]*half[2]
    z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
    for angle in (0,90,-90,180):
        checks=[]
        log=[]
        def traced(self,data,path):
            bad=native(self,data,path)
            checks.append(dict(at_yaw=angle+log[-1]['yaw_delta_deg'],support=self.support,
                payload=self.payload is not None,bad=bad,tcp=fk(self.test)[:3,3].tolist()))
            return bad
        with patch.object(Planner,'check',traced):
            found=routes(m,d,Rot.from_euler('z',angle,degrees=True).as_matrix()@T[:3,:3],xy,z,d.qpos[9:16],p,log,h)
        if angle==0:assert log==load('transport-'+str(r['operation_number'])+'.json')
        print(turn,angle,Counter(x['result']for x in log),[x['bad'][:1] for x in checks if x['bad']][:2],flush=True)
        rows.append(dict(turn=turn,xy=xy.tolist(),developer_yaw_offset_deg=angle,original_log=angle==0,log=log,checks=checks))
(out/'audit.json').write_text(json.dumps(rows,indent=2))
