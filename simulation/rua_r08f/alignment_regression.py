"""Closed OF alignments. No attempt is sent to an actor or resumed.

Match original 10 ms exports before comparing, retain any mismatch explicitly.
"""
from io import BytesIO
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
from .alignment_pair import Trial,records,fk,mj,check


def gather():
    cases={}
    archives=0
    for p in sorted(Path('rua_r08f').glob('OF*/report.json')):
        tag=p.parent.name[2:]
        if not tag.isdigit() or int(tag)>338 or not (p.parent/'originals.sha256').exists():
            continue
        h,_,get=records(tag)
        if h.get('controller_isolated') or h.get('exception'):continue
        stages=json.loads(get('stages.json'))
        if not any(g['label']=='alignment' for g in stages):continue
        last=json.loads(get('runtime.jsonl').splitlines()[-1])
        check(last['event']=='scheduler_closed' and not last['unfinished'] and
              not any(r.get('execution_unknown') for r in json.loads(get('operations.json'))),'source')
        cfg=json.loads(get('config.json'))
        check('latency_steps' not in cfg and 'margin11' not in cfg and
              h['binding']['packages'][0]==mj.mj_versionString()=='3.6.0','plant')
        archives+=1
        with np.load(BytesIO(get('physics.npz'))) as z:
            a={k:z[k] for k in ('time','qpos','qvel','ctrl')}
        for idx,v in enumerate(stages):
            if v['label']!='alignment' or 'finished_time' not in v or tag=='332' and idx in (3,100):
                continue
            check(v['slide_goal']==.044 and 'retiming' not in v,'baseline')
            t=v['initial_time']
            j=int((a['time']<=t+1e-9).sum())-1
            row=[x[j].copy() for x in a.values()]
            advance=round((t-row[0])*1000)
            check(j>0 and 0<=advance<10 and np.array_equal(row[-1],a['ctrl'][j-1]),'settled')
            ix=(a['time']>t+1e-9)&(a['time']<=v['finished_time']+1e-9)
            audit=np.column_stack([x[ix] for x in a.values()])
            key=sha256(json.dumps([cfg,v],sort_keys=True).encode()+np.hstack(row).tobytes()+audit.tobytes()).hexdigest()
            entry=cases.setdefault(key,dict(cfg=cfg,st=v,row=row,advance=advance,audit=audit,source=[]))
            entry['source'].append([tag,idx])
    return archives,cases


def compare(root,cfg,st,row,advance,audit,source):
    root.mkdir()
    out=dict(input_sha256=root.name,source=source)
    for mode in ('original','matched'):
        s=Trial(root,mode,cfg,row,advance,st['initial_time'])
        check(abs(fk(s.d)-st['initial_tcp']).max()<1e-7,'FK')
        reason=None
        try:
            s.move(np.array(st['q_goal']),.044,'alignment')
        except ValueError as exc:
            reason=str(exc)
        result=out[mode]=dict(stop=reason,ticks=len(s.steps),locked=s.locked)
        if s.steps:
            time,q,u,hits=zip(*s.steps)
            result.update(hits=[x for x in hits if x],
                final_rad=float(max(abs(q[-1][9:16]-st['q_goal']))))
            np.savez_compressed(s.run/'trace.npz',time=time,qpos=q,ctrl=u)
        if mode=='original':
            got=np.array([np.hstack(z[:4]) for z in s.trace])
            if audit.shape==got.shape:
                result['max_abs']=float(abs(got-audit).max())
            if reason or result.get('max_abs',1)>1e-6:
                out['unpaired']=True
                break
    return out


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    archives,cases=gather()
    rows=[]
    with open(job/'progress.jsonl','x') as f:
        for key,entry in cases.items():
            r=compare(job/key,**entry)
            rows.append(r)
            print(json.dumps(r,allow_nan=False),file=f,flush=True)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),archives=archives,
        model_calls=0,rows=rows,scope='Completed historical alignment only. F342 entries excluded. '
        'Grouped by exact initial samples, stage and audit. No later grasp inference.'),indent=1,allow_nan=False))
