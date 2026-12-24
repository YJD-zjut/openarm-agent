"""Developer diagnostic only. No model. Recreate the known grasp in a new world."""
from pathlib import Path
import json,os
import numpy as np
from backend import axes,half,table
from plan import fk,pose,Rot
from transport08 import routes
from rua_r05m.simple_framework import SimpleRelocate

root=Path.home()/'evorua-r05-a17/simulation/runs/c51614bb3fd84045bcf5a0f5c7ff15b4'
out=Path(os.environ['R04_OUTPUT'])
read=lambda f:json.loads((root/f).read_bytes())

def prefix():
    policy=SimpleRelocate(semantic_port=19152)
    cfg=policy.setup()[0]
    s=policy.sim_class(cfg)
    print(s.run.name,flush=True)
    policy.started(s)
    s.get_robot_snapshot()
    opt,=s.preview(s.snap,'d415',0)['options']
    op=s.dispatch('execute_grasp_attempt',preview_id=opt['preview_id'],after_operation=0)
    assert op['status']=='completed',str(op.get('reason'))
    assert s.planner.payload and s.planner.allowed=='block0'
    return s

def main():
    s=prefix()
    try:
        ops=read('operations.json')
        e=read('events.json')['calls']
        assert [e[i]['result']['error'] for i in (10,11)]==['operation_identity','stale_snapshot']
        assert e[12]['result']['snapshot_id']==ops[2]['intent']['snapshot_id']
        addr,rel=s.planner.payload
        h=s.grasp_height
        T=fk(s.d)
        surface=table+axes[:,2]*half[2]
        record=dict(run=s.run.name,actual_tcp=T.tolist(),height=h,addr=addr,rel=rel.tolist(),
                    qpos=s.d.qpos.tolist(),touch=sorted(s.touch()),sim_s=s.d.time,probes=[])
        for op in ops[1:]:
            a=op['intent']
            np.testing.assert_allclose(s.d.qpos[:18],op['actual_before']['joint_state']['position'],atol=1e-11,rtol=0)
            np.testing.assert_allclose(T,op['actual_before']['tcp_pose']['T_base_tcp'],atol=1e-11,rtol=0)
            assert abs(h-e[1]['result']['surfaces']['d415'][0]['height'])<1e-10
            xy=np.array([a['x_m'],a['y_m']])
            z=surface[2]-np.dot(axes[:2,2],xy-surface[:2])/axes[2,2]
            seed=s.d.qpos[9:16].copy()
            log=[]
            assert routes(s.m,s.d,T[:3,:3],xy,z,seed,s.planner,log,h) is None
            assert log==read('transport-%s.json'%op['operation_number'])
            for tilt,R in [('actual',T[:3,:3]),('normal',Rot.align_vectors([(-axes[:,2])],[T[:3,2]])[0].as_matrix()@T[:3,:3])]:
                for yaw in [0,10,-10,20,-20,30,-30,45,-45,60,-60,90,-90,135,-135,180]:
                    rot=Rot.from_euler('z',yaw,degrees=True).as_matrix()@R
                    for dz in [.071,.051,.031,.011,-.01055]:
                        q=s.planner.ik(pose([*xy,z+h+dz],rot),seed)
                        row=dict(xy=xy.tolist(),tilt=tilt,yaw=yaw,offset=dz,z=z+h+dz,ik=q is not None)
                        if q is not None and dz>0:
                            lo=s.planner.ik(pose([*xy,z+h-.01055],rot),q)
                            row['support_ik']=lo is not None
                            row['carry_check']=s.planner.check(s.d,[seed,q])
                        record['probes'].append(row)
            (out/'audit.json').write_text(json.dumps(record,indent=2))
            print(xy,sum(r['ik'] for r in record['probes'] if r['xy']==xy.tolist()),flush=True)
    finally:s.close()
if __name__=='__main__':main()
