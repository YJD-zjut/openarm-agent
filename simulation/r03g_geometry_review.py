"""Independent postmortem: compare stored preview FK and measured joint trace."""
from r03f_evidence import root,events
import numpy as np
from r01_shadow import Static
import hashlib,json,sys
from pathlib import Path

def check(t,log,step):
    d=root/t
    e=events(t)
    run=Path(Path(log).read_text().splitlines()[0])
    files=json.loads((d/'files.json').read_bytes())
    assert hashlib.sha256((run/'actual.xml').read_bytes()).hexdigest()==files['actual.xml']
    s=Static(run/'actual.xml')
    states=[np.array(json.loads(r)['state'][1:1+s.m.nq]) for r in (d/'evaluation/trace.jsonl').read_bytes().splitlines()]
    s.reset(states[step-1])
    plan=[v for v in e if v['kind']=='workspace_plan'][-1]
    x=plan['record']['prediction']
    path=np.array(plan['joints'])
    def sample(q):
        xyz,r=s.fk(q)
        return dict(fk=xyz.tolist(),hits=s.hits(q))
    planned=[sample(q) for q in path]
    actual=[]
    for k in range(step,len(states)+1):
        state=states[k-1]
        s.reset(state)
        q=state[:7]
        a=sample(q)
        i=np.linalg.norm(path-q,axis=1).argmin()
        a.update(step=k,nearest_plan=int(i),joint_distance_rad=float(np.linalg.norm(q-path[i])),jaw=state[7:9].tolist())
        if t=='GS20':
            # Hold the world at pre-dispatch. Swap arm and jaw state independently.
            fixed=states[step-1].copy()
            a['hybrid_hits']={}
            for arm in (False,True):
                for jaw in (False,True):
                    hybrid=fixed.copy()
                    if arm:hybrid[:7]=q
                    if jaw:hybrid[7:9]=state[7:9]
                    s.reset(hybrid)
                    a['hybrid_hits'][f'arm{int(arm)}_jaw{int(jaw)}']=s.hits(hybrid[:7])
        actual.append(a)
    return dict(visible_peak=x['peak'],planned_fixed_environment=planned,actual=actual)

if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    for t,k in [('GS20',57),('GS18',100)]:
        r=check(t,Path(sys.argv[1])/t,k)
        (root/(t+'-geometry.json')).write_text(json.dumps(r,indent=2))
        print(t,[len(x['hits']) for x in r['planned_fixed_environment']],[(i['step'],i['nearest_plan'],len(i['hits'])) for i in r['actual']])
