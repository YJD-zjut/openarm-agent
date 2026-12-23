"""Compare actual TCP to nearest point of the entire preview polyline, not matched times."""
import json,sys
from pathlib import Path
import numpy as np
from r01_shadow import Static
from rua_r05.signal_history import one,check


def project(points,path):
    a=path[:-1]
    v=np.diff(path,axis=0)
    norm=(v*v).sum(axis=1)
    dots=((points[:,None]-a)*v).sum(axis=2)
    u=np.clip(np.divide(dots,norm,where=norm>0,out=np.zeros_like(dots)),0,1)
    closest=a+u[:,:,None]*v
    dist=np.linalg.norm(points[:,None]-closest,axis=2)
    idx=dist.argmin(axis=1)
    return closest[np.arange(len(points)),idx],dist.min(axis=1)


def audit(root):
    s=Static(root/'actual.xml')
    trace=list(map(json.loads,(root/'evaluation/trace.jsonl').read_bytes().splitlines()))
    log=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    controls=[x['receipt'] for x in map(json.loads,(root/'control/audit.jsonl').read_bytes().splitlines()) if x['receipt']['execution']!='init']
    control=controls[-1]
    rec=one(e['result'] for e in log if e['kind']=='receipt' and
            e['result'].get('execution')==control['execution'])
    plan=one(e for e in log if e['kind']=='workspace_plan' and
             e['record']['prediction']['target']==rec['resolved'])
    target=plan['record']['prediction']['target']
    q0=np.array(trace[9]['state'][1:s.m.nq+1])
    path=np.array(plan['joints'])
    np.testing.assert_allclose(q0[:7],path[0],atol=1e-9,rtol=0)
    s.reset(q0)
    ideal=np.array([s.fk(j)[0] for j in path])
    dense=s.inspect(path)
    rows=[v for v in map(json.loads,(root/'evaluation/a11.jsonl').read_bytes().splitlines())
          if v['key'][0] in {c['execution'] for c in controls}]
    first=one(i for i,v in enumerate(rows) if v['key'][0]==control['execution'] and v['index']==control['first']['sample'] and not v['terminal'])
    v=rows[first]
    robot_pairs=[p[:4] for p in v['pairs'] if any(b in s.robot for b in p[2:4])]
    check(robot_pairs,'missing contact')
    xyz=np.array([v['tcp'] for v in rows[:first+1]])
    near,d=project(xyz,ideal)
    frozen=[]
    for r in trace[10:]:
        state=np.array(r['state'][1:s.m.nq+1])
        q=q0.copy()
        q[:9]=state[:9]
        s.reset(q)
        hits=s.hits(q[:7])
        if hits:frozen.append(dict(step=r['step'],pairs=hits))
    return dict(physical=control,goal=target,actual_first=xyz[-1].tolist(),nearest_ideal=near[-1].tolist(),
        first_pairs=robot_pairs,first_distance_mm=1000*d[-1],max_through_first_mm=1000*d.max(),
        ideal_dense={k:dense[k] for k in ('n','hit_samples','pairs')},actual_robot_in_frozen_world=frozen)


if __name__=='__main__':
    print(json.dumps([audit(Path(p)) for p in sys.argv[1:]],indent=2))
