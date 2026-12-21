"""Static observed-depth query at each original S82 pose, never mj_step."""
import json,sys,time
from pathlib import Path
from hashlib import sha256
import numpy as np
from r03f_evidence import events
from r03g_ledger import audit
from r04_route import candidates


def packet(root, event, step):
    io=list(map(json.loads,(root/'io.jsonl').read_bytes().splitlines()))
    for r in reversed(io):
        if 'ready' not in r or round(r['clock']*1e9)>event['wall_ns']:
            continue
        f=root/f"{r['index']}.npz"
        with np.load(f,allow_pickle=False) as z:
            if 'agentview' in z and int(z['steps'])==step:
                return f,dict(z)
    raise ValueError('no prior RGB-D packet at this exact step')


def main(tag):
    record=audit(tag,True)
    root=Path(record['run'])
    logs=events(tag)
    plans=[e for e in logs if e['kind']=='workspace_plan']
    output=[]
    for event in plans:
        plan=event['record']
        observation=next(e for e in logs if e['kind']=='observation' and e['snapshot']==plan['snapshot'])
        f,p=packet(root,event,observation['steps'])
        start=time.monotonic()
        found=list(candidates(root/'actual.xml',p,plan['prediction']['target']))
        for r in found:
            r['complete']=bool(r['first']['end'] and not any(r['first']['peak'].values()) and r['second'])
        output.append(dict(ref=plan['ref'],original=plan,source=f.name,source_sha256=sha256(f.read_bytes()).hexdigest(),
                           alternatives=found,seconds=time.monotonic()-start,
                           scope='first-leg known-depth and second-leg kinematics only, no execution guarantee'))
    return output

if __name__=='__main__':
    print(json.dumps(main(sys.argv[1]),indent=2,allow_nan=False))
