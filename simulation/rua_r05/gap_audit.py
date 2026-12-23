"""Offline only. Retrospective control error vs separation for the observed contact pair."""
import json,sys
from pathlib import Path
import numpy as np
import mujoco as mj
from r01_shadow import Static,samples
from rua_r05.signal_history import check,one


def audit(root):
    s=Static(root/'actual.xml')
    check([s.m.geom(i).name for i in (88,71)]==['basket_1_g2','gripper0_finger2_collision'],'pair')
    path=one(e['joints'] for e in map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines())
             if e['kind']=='workspace_plan')
    t=list(map(json.loads,(root/'evaluation/trace.jsonl').read_bytes().splitlines()))
    q=np.array(t[9]['state'][1:s.m.nq+1])
    np.testing.assert_allclose(q[:7],path[0],atol=1e-9,rtol=0)
    def gap():
        s.reset(q)
        return 1000*mj.mj_geomDistance(s.m,s.d,88,71,1.,None)
    values=[]
    for j in samples(np.asarray(path),.003):
        q[:7]=j
        values.append(gap())
    end=np.array(t[-1]['state'][1:s.m.nq+1])
    q[:7]=end[:7]
    same_jaw=gap()
    q[7:9]=end[7:9]
    return dict(run=root.name,ideal_samples=len(values),min_mm=min(values),ideal_end_mm=values[-1],
                final_actual_arm_initial_jaw_mm=same_jaw,final_actual_arm_actual_jaw_mm=gap())


if __name__=='__main__':
    print(json.dumps([audit(Path(p)) for p in sys.argv[1:]],indent=2))
