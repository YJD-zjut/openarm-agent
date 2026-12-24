"""Read-only cross-check of B01 A/D and H, no live body, no integration."""
from pathlib import Path
from unittest.mock import patch
import json,sys
import numpy as np
import mujoco as mj
from model import make
from plan import Planner,fk
from backend import TransportSearchFailure
from rua_r05m.b01_autonomous import PreviewRelocate
from rua_r05m.placement_preview import preview
from transport08 import _blocked

root=Path(sys.argv[1])
a=json.loads((root/'M04-B01A/audit.json').read_bytes())
h=json.loads((root/'M04-B01H/audit.json').read_bytes())
p=PreviewRelocate(semantic_port=19999)
cfg,api,_,_=p.setup()
assert len([r for r in api if r['function']['name']=='check_placement'])==1
s=p.sim_class.__new__(p.sim_class)
s.cfg=cfg
s.m=make(cfg)
s.d=mj.MjData(s.m)
s.d.qpos[:]=a['qpos']
mj.mj_forward(s.m,s.d)
np.testing.assert_allclose(fk(s.d),a['actual_tcp'],rtol=0,atol=1e-12)
s.planner=Planner(s.m)
s.planner.payload=a['addr'],np.array(a['rel'])
s.planner.allowed='block0'
s.grasp_height=a['height']
s.snap=s.stamp='review'
s.locked=False
s.ops=[]
s.scene_state=(s.d.time,s.d.qpos.tobytes(),0)
def state():
    return (s.snap,len(s.ops),s.d.time,s.d.qpos.tobytes(),s.d.ctrl.tobytes(),s.d.qvel.tobytes(),s.planner.payload[1].tobytes())
def fail(*a,**k):raise AssertionError('side effect')
before=state()
with patch.object(mj,'mj_step',fail),patch.object(s,'move',fail),patch('socket.socket.connect',fail):
    def call(xy,sid=s.snap):
        r=p.call(s,'check_placement',dict(snapshot_id=sid,x_m=xy[0],y_m=xy[1]),{})
        assert before==state() and r['executed'] is False
        return r
    assert call([.28,-.2],'old')['error']=='stale_snapshot'
    for xy in [[.5,0],[.6,.1],[.4,.1],[.3,0],[.28,-.2]]:
        r=call(xy)
        assert r.get('dispatch_authorization') is None and r['nominal_route_found']==(xy==[.28,-.2]),str(r)[:180]
        g=r['geometry']
        R=fk(s.d)[:3,:3]
        offset=R@np.array(g['wrist_axis_point_in_tcp'])
        sh=np.array(g['shoulder_axis_point'])
        # Sample actual orientations; lower bound must not exceed any of these.
        yaw=np.linspace(0,2*np.pi,361)
        delta=(np.array(xy)-sh[:2])+np.stack([np.cos(yaw)*offset[0]-np.sin(yaw)*offset[1],
                                              np.sin(yaw)*offset[0]+np.cos(yaw)*offset[1]],axis=-1)
        for z,b in zip(g['high_low_tcp_z'],g['high_low_min_wrist_distance']):
            assert b<=np.hypot(np.linalg.norm(delta,axis=1),z+offset[2]-sh[2]).min()+1e-12
        if xy[0]>=.5: assert min(g['high_low_min_wrist_distance'])>g['shoulder_to_wrist_upper_bound']
        summary=None if r['nominal_route_found'] else TransportSearchFailure(r['checks']).summary
        if xy in [[.4,.1],[.3,0]]:
            orig=next(v['summary'] for v in h if v['xy']==xy)
            import copy
            def discrete(row):
                result=copy.deepcopy(row)
                for pair in result.get('first_predicted_pairs',[]):
                    distance=pair['pair_gap_m'].pop()
                    assert np.isfinite(distance)
                    pair['gap_sign']=int(np.sign(distance))
                return result
            assert discrete(summary)==discrete(orig)
            print('exact equality',summary==orig,'gap deltas m',
                  [x['pair_gap_m'][2]-y['pair_gap_m'][2] for x,y in zip(
                   summary.get('first_predicted_pairs',[]),orig.get('first_predicted_pairs',[]))])
        print(xy,summary or 'nominal route')
    s.planner.explain_sweep=True
    step={}
    bad=[('block0','bracket',-.002)]
    assert _blocked(s.planner,step,bad) is bad and 'block0' not in str(step)
print('unchanged, no integration')
