"""Developer fixture with unchanged guards. Record the rejected pairs without bypassing checks."""
import sys,json
import numpy as np
from backend import put,fk,contact_name
from rua_r04b.diverse import Diverse
exp=Diverse('E01')
cfg,api,_,_=exp.setup()
s=exp.sim_class(cfg)
print('cylinder',s.run.name,flush=True)
exp.started(s)
check=s.planner.check
ledger=[]
def record(d,path):
    bad=check(d,path)
    if s.planner.payload or bad:
        row=dict(time=float(d.time),payload=s.planner.allowed,support=bool(s.planner.support),
                 bad=[list(map(str,b)) for b in bad],initial=path[0].tolist(),goal=path[-1].tolist(),
                 rejected_at=s.planner.test.qpos[9:16].tolist() if bad else None,
                 live_pairs=[[contact_name(s.m,k) for k in c.geom]+[float(c.dist)] for c in d.contact],
                 base_z_axis=fk(d)[:3,2].tolist())
        ledger.append(row)
        print(row['time'],row['support'],row['bad'][:3],flush=True)
    return bad
s.planner.check=record
ev=dict(calls=[],observations=[],search=[])
def call(n,**a):
    exp.validate_arguments(s,n,a,exp.tools_for(s,api))
    r=exp.call(s,n,a,ev)
    print(n,r.get('status'),r.get('reason'),r.get('error'))
    return r
try:
    sid=call('get_robot_snapshot')['snapshot_id']
    idx=max(range(len(s.views['d415'])),key=lambda i:s.views['d415'][i]['rgb'][1])
    print('operator selected visible green',idx)
    preview=call('prepare_grasp_preview',snapshot_id=sid,view='d415',index=idx)
    r=call('execute_grasp_attempt',preview_id=preview['options'][0]['preview_id'],after_operation=0)
    if r.get('reason')=='planned collision' and not s.locked and s.planner.payload:
        before=s.d.qpos.copy();t=s.d.time
        for frame in ('base','tcp'):
            for h in (-.01,.01,.05):
                try:
                    s.solve(dict(action='move_relative',frame=frame,translation_m=[0,0,h],rotation_vector_rad=[0.,0.,0.],
                            assessment=dict(holding_state='candidate',reason='offline kinematic feasibility only')))
                    print(frame,h,'planned')
                except ValueError as e:print(frame,h,str(e))
        assert s.d.time==t and np.array_equal(before,s.d.qpos) and len(s.ops)==1
finally:
    put(s.run/'checks.json',ledger)
    s.close()
