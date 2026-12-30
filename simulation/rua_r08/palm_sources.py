"""Offline per-view origin of observed depth inside a candidate palm, not collision truth."""
import sys,json
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.spatial import cKDTree
from r03_plan import Static, hand, visible_clouds


def audit(p):
    s=Static(p/'actual.xml')
    m,d=s.m,s.d
    palms={g:w for g,w in hand(m).items() if m.body(m.geom_bodyid[g]).name=='gripper0_right_gripper'}
    out={}
    for e in map(json.loads,next(p.glob('?'*32+'.jsonl')).open()):
        if e['kind']=='sample':
            snap=e
            trees=None
        if e['kind']!='workspace_plan':continue
        r=e['record']
        pred=r['prediction']
        if not pred['peak']['palm']:continue
        assert r['snapshot']==snap['snapshot_id'] and r['state']==snap['state']['id']
        if trees is None:
            with np.load(p/f"{snap['source_index']}.npz",allow_pickle=False) as data:
                d.qpos[:7]=data['arm_q']
                d.qpos[7:9]=data['jaw']
                s.reset(d.qpos.copy())
                trees={c:cKDTree(x) for c,x in visible_clouds(s,data).items()}
        hits=[]
        for q in e['joints']:
            d.qpos[:7]=q
            mj.mj_fwdPosition(m,d)
            hit={}
            for c,tree in trees.items():
                xyz=[]
                for g,(n,b) in palms.items():
                    x=d.geom_xpos[g]
                    pts=tree.data[tree.query_ball_point(x,m.geom_rbound[g])]
                    xyz.extend(pts[((((pts-x)@d.geom_xmat[g].reshape(3,3))@n.T+b)<=0).all(axis=1)])
                if xyz:
                    hit[c]=dict(count=len(xyz),world_mm=np.round(1000*np.array([np.min(xyz,0),np.max(xyz,0)]),2).tolist())
            hits.append(hit)
        counts=[sum(v['count'] for v in h.values()) for h in hits]
        assert max(counts)==pred['peak']['palm'] and counts[0]==pred['current']['palm']
        peak=counts.index(max(counts))
        out[r['ref']]=dict(step=snap['state']['steps'],peak_index=peak,sources=hits[peak],counts=counts)
    return out


def west_check(p):
    candidates=audit(p)
    ev=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).open()))
    assert ev[-1]['kind']=='end'
    i,=[i for i,e in enumerate(ev) if e['kind']=='goal_resolution' and e['ref']=='p9']
    cmd=next(e for e in ev[i:] if e['kind']=='dispatch')
    assert cmd['cmd']==ev[i]['resolved']
    rows=list(map(json.loads,(p/'evaluation/a11.jsonl').open()))
    samples=[x for x in rows if x['key'][0]==cmd['execution']]
    assert samples[-1]['terminal']
    report=json.loads((p/'39.response').read_text())['choices'][0]['message']['content']
    assert '(0.024, 0.065)' in report
    before=next(e for e in reversed(ev[:next(i for i,e in enumerate(ev) if e['kind']=='preflight' and e['turn']==39)]) if e['kind']=='dispatch')
    xy=next(x['objects']['19']['xyz'][:2] for x in rows if x['key'][0]==before['execution'] and x['terminal'])
    return dict(candidates=candidates,executed_goal=cmd,records=len(samples),
                body_pairs=sorted(set(tuple(c[2:4]) for x in samples for c in x['pairs'])),
                turn39_report=report,actual_yellow_xy=xy,
                discrepancy_mm=1000*np.linalg.norm(np.asarray(xy)-[.024,.065]))

if __name__=='__main__':print(json.dumps(west_check(Path(sys.argv[1])),indent=2))
