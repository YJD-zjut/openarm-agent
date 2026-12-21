"""Post-run S83 only. Privileged collision comparison, no integration or feedback."""
import json,gzip,sys
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from r03f_evidence import events
from r03g_ledger import audit
from r01_shadow import Static
from r03_plan import visible_clouds
from r01_shadow_check import hand
from r04_pose_read import packet


def compare(tag):
    meta=audit(tag,True);p=Path(meta['run'])
    logs=events(tag);plan=next(e for e in logs if e['kind']=='workspace_plan' and e['record']['ref']=='p2')
    commands=list(map(json.loads,(p/'control/audit.jsonl').read_bytes().splitlines()))
    cmd=commands[-1];start=cmd['start'];end=cmd['end']
    trace=list(map(json.loads,(p/'evaluation/trace.jsonl').read_bytes().splitlines()))
    static=Static(p/'actual.xml')
    baseline=np.array(trace[start-1]['state'][1:1+static.m.nq])
    source,data=packet(p,plan,start)
    assert np.array_equal(data['arm_q'],baseline[:7])
    static.reset(baseline.copy())
    tree=cKDTree(np.vstack(list(visible_clouds(static,data).values())))
    shapes=hand(static.m)
    def sample(q):
        static.reset(baseline.copy());pos,rot=static.fk(np.asarray(q))
        hits=static.hits(np.asarray(q));counts={}
        for g,(n,b) in shapes.items():
            centre=static.d.geom_xpos[g]
            near=tree.data[tree.query_ball_point(centre,static.m.geom_rbound[g])]
            counts[static.m.geom(g).name]=int(np.sum((((near-centre)@static.d.geom_xmat[g].reshape(3,3))@n.T+b<=0).all(axis=1))) if len(near) else 0
        return dict(tcp_m=pos.tolist(),quat_xyzw=rot.as_quat().tolist(),oracle_contacts=hits,visible_counts=counts)
    predicted=[sample(q) for q in plan['joints']]
    actual=[dict(step=i,**sample(trace[i-1]['state'][1:8])) for i in range(start,end+1)]
    rows=list(map(json.loads,(p/'evaluation/a11.jsonl').read_bytes().splitlines()))
    first=next(r for r in rows if r['error'])
    return dict(tag=tag,source='archived original p2 and raw state',packet=source.name,goal=cmd['cmd'],preview=plan['record']['prediction'],
                predicted=predicted,actual=actual,first_error=dict(time=first['time'],index=first['index'],error=first['error'],fingers=first['fingers'],pairs=first['pairs']),
                limitation='Privileged collisions are retrospective; per-control samples can miss the first substep contact. No new execution or model inference.')

if __name__=='__main__':print(json.dumps(compare(sys.argv[1]),indent=2,allow_nan=False))
