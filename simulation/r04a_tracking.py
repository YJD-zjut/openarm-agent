"""Replay FK, no integration. Same measured scene and goal for all paths."""
import json,time
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from r03g_ledger import audit
from r03f_evidence import events
from r03_plan import predict,visible_clouds,Static
from r03g2_sweep import pixel_clouds,sweep_links
from r03g_delegate import geometry


def data(tag):
    raw=Path(audit(tag,True)['run'])
    def read(name):return list(map(json.loads,(raw/name).read_bytes().splitlines()))
    return raw,read('evaluation/trace.jsonl'),read('control/audit.jsonl')


def check():
    start=time.monotonic()
    d,t,a=data('R04S83')
    other,u,b=data('R04S92')
    goal=next(e['record']['prediction']['target'] for e in events('R04S83')
              if e['kind']=='workspace_plan' and e['record']['ref']=='p2')
    assert t[:44]==u[:44] and a[-1]['start']==44==b[2]['start']
    assert all(r[-1]['cmd'][k]==goal[k] for r in (a,b) for k in ('xyz','quat'))
    assert (d/'actual.xml').read_bytes()==(other/'actual.xml').read_bytes()
    with np.load(d/'3.npz') as z,np.load(other/'3.npz') as matching:
        frame=dict(z)
        for k in ('agentview_z','robot0_eye_in_hand_z','arm_q','jaw'):
            assert np.array_equal(frame[k],matching[k])
    s=Static(d/'actual.xml')
    q=np.array(t[43]['state'][1:s.m.nq+1])
    s.reset(q)
    assert np.allclose(q[:7],frame['arm_q'],atol=1e-10,rtol=0)
    pred=predict(d/'actual.xml',frame,q[:7],goal)
    assert pred['end'] is not None
    plans=[np.r_[j,q[7:9]] for j in pred['joints']]
    shapes=list(geometry(s))
    out=dict(goal=goal,links={str(g):s.m.body(s.m.geom_bodyid[g]).name for g,_,_ in shapes},
             direct_stop=a[-1]['error'],segmented_stop=b[-1]['error'],clouds={})
    for fn in (visible_clouds,pixel_clouds):
        s.reset(q)
        tree=cKDTree(np.vstack(list(fn(s,frame).values())))
        group=out['clouds'][fn.__name__]=dict(points=tree.n)
        for name,path in [('ik',plans),('direct',[r['state'][1:10] for r in t[43:]]),
                          ('segmented',[r['state'][1:10] for r in u[43:]])]:
            prior={}
            rows=[]
            for j in path:
                s.reset(np.r_[j,q[9:]])
                x=s.d.site_xpos[s.site].copy()
                hits,prior=sweep_links(tree,s.m,s.d,shapes,prior)
                rows.append(dict(tcp=x.tolist(),dz_goal_mm=1000*(x[2]-goal['xyz'][2]),sweep=hits))
            group[name]=rows
    out['elapsed_s']=time.monotonic()-start
    return out


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps(check(),indent=2))
