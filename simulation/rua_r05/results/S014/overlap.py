"""Trace camera support of the two palm overlaps; offline, no physics or new camera."""
import sys,json
from pathlib import Path
import numpy as np
import mujoco as mj
from r03_plan import Static,visible_clouds,hand,predict,cKDTree
from rua_r05.signal_history import check

def measure(p,ctrl,idx):
    xml=p/'actual.xml'
    with np.load(p/f'{idx}.npz') as packet:
        frame=dict(packet)
    check(int(frame['steps'])==ctrl['start'],'source')
    pred=predict(xml,frame,frame['arm_q'],ctrl['cmd'])
    s=Static(xml)
    s.d.qpos[:7]=frame['arm_q']
    s.d.qpos[7:9]=frame['jaw']
    s.reset(s.d.qpos.copy())
    clouds={k:cKDTree(v) for k,v in visible_clouds(s,frame).items()}
    g=s.m.geom('gripper0_hand_collision').id
    n,b=hand(s.m)[g]
    report=[]
    for i,q in enumerate(pred['joints']):
        s.d.qpos[:7]=q
        mj.mj_fwdPosition(s.m,s.d)
        center=s.d.geom_xpos[g]
        counts={}
        for k,tree in clouds.items():
            pts=tree.data[tree.query_ball_point(center,s.m.geom_rbound[g])]
            margin=-np.max(((pts-center)@s.d.geom_xmat[g].reshape(3,3))@n.T+b,axis=1)
            hits=pts[margin>=0]
            if len(hits):
                counts[k]=dict(n=len(hits),low=hits.min(0).tolist(),high=hits.max(0).tolist(),
                               max_plane_depth_mm=float(margin.max()*1000))
        report.append(dict(sample=i,hits=counts,total=sum(x['n'] for x in counts.values())))
    check(max(r['total'] for r in report)==pred['peak']['palm'],'reconstruction')
    return report
p=Path(sys.argv[1])
controls=list(map(json.loads,(p/'control/audit.jsonl').open()))
print(json.dumps({i:measure(p,controls[i],idx) for i,idx in [(10,21),(13,27)]},indent=2))
