"""F395. Check the candidate on other closed poses and on real guarded opening.

No policy continuation; decisions are fixed. Every tested lower, release,
withdrawal and rest uses the native planner, integrator and stop checks.
"""
import json,os
from pathlib import Path
from io import BytesIO
import numpy as np
from .near_lower import read,entry
from .timing_study import origins,drag,Timed,sealed,predicates,load
from .release_study import ExitProbe,effect,fk,SPEC
from .lower_checkpoint import state


def finish(folder,base,start,stages,conditions,high):
    assert not conditions['locked']
    s=ExitProbe(base,start,folder)
    s.stages.extend(stages)
    assert predicates(s)==conditions
    initial=s.d.xpos[s.obj].copy()
    tcp=fk(s.d)[:3,3].copy()
    step='release'
    error=None
    try:
        s.release()
        step='withdraw'
        s.move(np.array(high),.044,'withdraw')
        step='settle'
        s.step(1100)
        step='complete'
    except ValueError as exc:error=str(exc)
    finally:s.save()
    review=s._release_review.report if s._release_review is not None else None
    return dict(end=step,attempt=s.ops[-1]['attempt_id'],error=error,locked=s.locked,
                review=review,post=effect(s,initial,tcp))


def from_terminal(meta,last,v):
    return dict(meta,t=last[0],lost=v['lost'],support=v['support']),last


def main_cases(job):
    r,raw=sealed(393)
    for tag,n,base,origin,high in origins():
        name=f'{tag}-{n}-full'
        c,=[v for v in r['cases'] if v['tag']==tag and v['op']==n and v['mode']=='full']
        assert not c['error'] and not c['locked']
        stages=json.loads(raw(name+'/stages.json'))
        with np.load(BytesIO(raw(name+'/native.npz')),allow_pickle=False) as a:
            assert int(a['spec'])==int(SPEC)
            last=a['last']
        end=c['conditions']
        assert stages[-1]['finished_time']==last[0]==end['t']
        start=from_terminal(origin[0],last,end)
        after=finish(job/name,base,start,stages,end,high)
        yield dict(tag=tag,op=n,source='F393',current=c,release=after)


def lower(cls,folder,base,start):
    s=cls(base,start,folder)
    if cls==Timed:s.lower_timing='full'
    error=None
    meta=start[0]
    try:s.move(np.array(meta['goal']),meta['slider'],'lower')
    except ValueError as exc:error=str(exc)
    finally:s.save()
    data=dict(observation=s.summary(),error=error,locked=s.locked,conditions=predicates(s),
              steps=len(s.tape),drag=drag(s.m,s.tape,s.observations))
    return s,data


def paired(s,r,ref,expected):
    if r['error'] or r['locked'] or r['drag'] is None:return False
    k=np.where((expected['time']>s.tape[0][0])&(expected['time']<=s.d.time))[0]
    if len(k)!=len(s.trace) or not len(k):return False
    e=[float(np.max(abs(expected[key][k]-np.array([x[i] for x in s.trace]))))
       for i,key in enumerate(('time','qpos','qvel','ctrl'))]
    obs=r['observation']
    r.update(samples=len(k),max_abs_t_q_v_u=e)
    return (max(e)<1.e-6 and e[0]==0 and obs['table_ticks']==ref['dwell_touch_ms']
           and obs['transitions']==ref['transitions'] and obs['paired']==obs['ticks']
           and abs(r['drag']['all_peak_mm']-ref['max_depth_mm'])<.001)


def run_pose(job,base,stages,ops,ref):
    tag,n=ref['tag'],ref['operation']
    row=dict(tag=tag,op=n,target=ref['target'],source=base[0]['run'],paired=False)
    assert row['source']==ref['run'] and ops[n-1]['status']=='completed' and ref['released']
    i,=[j for j,v in enumerate(stages)
           if v['label']=='lower' and round(1000*v['initial_time'])==ref['t0_ms']]
    folder=job/f'{tag}-{n}'
    folder.mkdir()
    start,row['fitted']=entry(folder,base,stages,i,ref['target'],n)
    if start is None:return row
    original,before=lower(ExitProbe,folder/'control',base,start)
    row.update(control=before,paired=paired(original,before,ref,base[-1]))
    if not row['paired']:return row
    with (folder/'entry.npy').open('xb') as f:np.save(f,start[1],allow_pickle=False)
    high=stages[i-1]['q_goal']
    s,c=lower(Timed,folder/'candidate',base,start)
    row.update(current=c,entry=start[0],high=high)
    if not c['error'] and not c['locked']:
        terminal=from_terminal(start[0],state(s.m,s.d),c['conditions'])
        row['release']=finish(folder/'exit',base,terminal,s.stages,c['conditions'],high)
    return row


def run(job):
    load()
    cases=[]
    def log(row):
        with (job/'completed.jsonl').open('a') as f:
            print(json.dumps(row,allow_nan=False),file=f)
        cases.append(row)
    for item in main_cases(job):log(item)
    data,_=sealed(386)
    for tag in ('351','352','357','358','371','376','380','381'):
        base,stages,ops=read(tag)
        for ref in data['cases']:
            if ref['tag']==tag:log(run_pose(job,base,stages,ops,ref))
    assert len(cases)==20
    return dict(job=job.name,code=(job/'code').read_text().strip(),cases=cases,
                scope='4 retained F393 controls and 16 other recorded poses, not independent trials.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF395'
    print(json.dumps(run(job),allow_nan=False,indent=1))
