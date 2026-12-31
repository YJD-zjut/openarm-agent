"""Use the recorded joint samples and the original pose requests, not seed reports."""
from pathlib import Path
import json,math,sys
import numpy as np
from scipy.spatial.transform import Slerp,Rotation
from collections import Counter

from .panda_motion import OUT,source,skeleton,err
from .prefix import summarize


def probe(root):
    run,_,ev,history=source(root/'R08S005')
    model=skeleton(run/'actual.xml')
    ops=list(map(json.loads,(run/'control/audit.jsonl').open()))
    trace=list(map(json.loads,(run/'evaluation/trace.jsonl').open()))
    poses=[np.asarray(trace[r['end']-1]['state'][1:10]) for r in ops]
    calls=[]
    cached={}
    turn=0
    for event in history:
        if event['kind']=='preflight':
            turn=event['turn']
        if event['kind']!='workspace_plan':
            continue
        rec=event['record']
        p=rec['prediction']
        seq=event['joints']
        owner=event['id'].split('/')[0]
        assert rec['state'].startswith(owner)
        k=int(rec['state'][len(owner):])
        state=poses[k]
        model.reset(state)
        q=state[:7]
        assert np.array_equal(q,seq[0])
        start,r=model.fk(q)
        target=np.array(p['target']['xyz'])
        goal=Rotation.from_quat(p['target']['quat'])
        rot=Slerp([0,1],Rotation.concatenate([r,goal]))
        n=max(1,math.ceil(math.dist(start,target)/.005),math.ceil((r.inv()*goal).magnitude()/.05))
        assert n+1==p['expected'] and len(seq)==p['samples']
        stop=None
        # Test every accepted recorded sample against its demanded pose and
        # actual adjacent joints. Re-solve the first omitted point separately.
        for i,u in enumerate(np.linspace(0,1,n+1)[1:],1):
            xyz=(1-u)*start+u*target
            R=rot(u)
            if i<len(seq):
                nxt=np.array(seq[i])
                mm,rad=err(model,nxt,dict(xyz=xyz,quat=R.as_quat()))
                assert mm<=1 and rad<=.01 and np.max(np.abs(nxt-q))<=.3
                q=nxt
                continue
            nxt,mm,rad=model.ik(q,(xyz,R))
            dq=np.abs(nxt-q)
            loss=dict(mm=mm>1,rad=rad>.01,jump=np.max(dq)>.3)
            stop=dict(sample=i+1,mm=mm,rad=rad,max_change=float(max(dq)),
                      axes=(np.flatnonzero(dq>.3)+1).tolist(),violations=[s for s,b in loss.items() if b])
            break
        assert (stop is None)==(p['end'] is not None)
        def endpoint(at):
            key=tuple(at)+tuple(target)+tuple(goal.as_quat())
            if key not in cached:
                qend,mm,angle=model.ik(at,(target,goal))
                cached[key]=dict(mm=mm,rad=angle,meets_existing_resolution=bool(mm<=1 and angle<=.01),
                                 endpoint_q=qend.tolist())
            return cached[key]
        calls.append(dict(turn=turn,ref=rec['ref'],state=rec['state'],snapshot=rec['snapshot'],
                          event=int(event['id'].split('/')[1]),goal=p['target'],samples=len(seq),expected=n+1,
                          stop=stop,current=endpoint(state[:7]),initial=endpoint(poses[0][:7])))
    assert len(calls)==399
    return calls,summary(calls,run.name)


def summary(calls,run):
    assert len(calls)==399
    p11=calls[10]
    assert p11['ref']=='p11' and p11['turn']==37
    results={}
    for key,group in [('first',[r for r in calls if r['turn']<=32]),
                      ('prefix',[r for r in calls if r['turn']>32 and r['event']<=2691]),
                      ('second',[r for r in calls if r['turn']>32])]:
        results[key]=summarize(group)
        results[key]['first_omitted']=dict(Counter(('+'.join(x['stop']['violations']) or 'different_solver_outcome')
                                          if x['stop'] else 'complete' for x in group))
    results.update(source=run,p11=p11)
    return results


if __name__=='__main__':
    p=Path(sys.argv[1])
    if p.is_file():
        rows=json.loads(p.read_bytes())
        report=summary(rows,sys.argv[2])
    else:
        rows,report=probe(p)
    for name,record in [('s005-branches',rows),('s005-summary',report)]:
        (OUT/(name+'.json')).write_text(json.dumps(record,allow_nan=False,indent=1,default=np.generic.item))
    for k in ('first','prefix','second'):
        x=report[k]
        print(k,x['n'],x['distinct_targets'],x['row_pass'],x['any_pass_per_target'],x['first_omitted'])
    print('p11', report['p11']['stop'])
