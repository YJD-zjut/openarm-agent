"""Recover settled boundaries in a closed run without executing its old program.

The 10 ms trace lacks a warm start. Never assert a common integration state
from approximate agreement. First confirm that the adverse response survives.
"""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os,json
import numpy as np
from plan import fk,mj,PADS
from model import make
from .lower_study import Probe,state,SPEC,load,records
from .release_study import ExitProbe
from .jaw_descent import MeasuredDescent
from .lower_checkpoint import predicates


class Descent(MeasuredDescent,ExitProbe):
    pass


def read(tag):
    h,path,get=records(tag)
    assert h['termination']=='stop' and not h['exception'] and not h['controller_isolated']
    rt=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished'] and not rt[-1]['isolated']
    ops=json.loads(get('operations.json'))
    assert all(not x.get('execution_unknown') and not x.get('halted') for x in ops)
    assert all(r['event']!='runtime_call' or r['stage']!='committed' or
               any(q.get('cid')==r['cid'] and q.get('stage')=='returned'for q in rt) for r in rt)
    cfg=json.loads(get('config.json'))
    assert not cfg.get('margin11') and not cfg.get('latency_steps')
    m=make(cfg)
    assert m.opt.timestep==.001 and m.opt.integrator==mj.mjtIntegrator.mjINT_IMPLICITFAST and not m.na
    with np.load(BytesIO(get('physics.npz')),allow_pickle=False) as a:
        expected={k:a[k] for k in ('time','qpos','qvel','ctrl')}
    physical=json.loads(get('stages.json'))
    return (h,get,m,cfg,{},expected),physical,ops


def settled(base,end):
    _,_,m,_,_,expected=base
    times=expected['time']
    k=np.searchsorted(times,end,side='right')-1
    assert k>0 and np.array_equal(expected['ctrl'][k-1],expected['ctrl'][k])
    d=mj.MjData(m)
    d.time=times[k]
    ticks=round((end-d.time)*1000)
    assert 0<=ticks<10 and end>=d.time and abs(end-d.time-ticks*.001)<1.e-8
    for key in ('qpos','qvel','ctrl'):getattr(d,key)[:]=expected[key][k]
    return state(m,d),float(d.time),ticks


def entry(job,base,stages,i,name,n):
    # The target label is used exclusively in this sealed developer trial,
    # for the original collision/latch guard and independent observation.
    close=next(x for x in reversed(stages[:i]) if x['label']=='close')
    carry,lower=stages[i-1:i+1]
    assert carry['label']=='carry' and carry['finished_time']==lower['initial_time']
    assert all(x['finished_time']-x['initial_time']>.45 for x in (close,carry))
    info=close['plane_reference']
    assert info['applied']
    meta=dict(op=n,label='lower',goal=lower['q_goal'],slider=lower['slide_goal'],allowed=name,
              support=False,payload=None,lost=0,height=info['observed_height_m'],
              prior_height=info['estimated_offset_m'])
    fitted=[]
    for ref in (close,carry):
        x,t,ticks=settled(base,ref['finished_time'])
        s=Probe(base,(dict(meta,t=t),x),job/(ref['label']+str(n)))
        s.stages.append(dict(label=ref['label'],initial_time=t))
        assert not s.forbidden_collision() and PADS<=s.touch()
        if ref is carry:
            v=predicates(s)
            assert not v['unexpected'] and v['slip_mm']<=5 and not v['desk']
        try:
            s.step(ticks)
        finally:s.save()
        assert s.d.time==ref['finished_time'] and PADS<=s.touch() and not s.lost and not s.locked
        delta=float(np.max(abs(fk(s.d)-np.array(ref['actual_tcp']))))
        fitted.append(dict(stage=ref['label'],t=t,ticks=ticks,pose_max_abs=delta))
        if delta>=1.e-6:return None,fitted
        if ref is close:
            s.latch_guard()
            j,rel=s.planner.payload
            meta.update(payload=[j,rel.tolist()])
    # This flag is enabled by Sim.place after the completed, high carry.
    assert not s.planner.support and not predicates(s)['desk']
    meta.update(t=float(s.d.time),support=True)
    return (meta,state(s.m,s.d)),fitted


def control(job,base,entry,n,ref):
    meta,x=entry
    s=Descent(base,entry,job/('observed'+str(n)))
    with (s.run/'entry.npy').open('xb') as f:np.save(f,x,allow_pickle=False)
    error=None
    try:s.move(np.array(meta['goal']),meta['slider'],'lower')
    except ValueError as exc:error=str(exc)
    finally:s.save()
    result=dict(meta=meta,entry_sha=sha256((s.run/'entry.npy').read_bytes()).hexdigest(),
                observed=s.summary(),locked=s.locked,error=error,conditions=predicates(s))
    if error is not None or s.locked:return result
    exp=base[-1]
    k=np.where((exp['time']>meta['t'])&(exp['time']<=s.d.time))[0]
    assert len(k)==len(s.trace)>0 and np.array_equal(exp['time'][k],[r[0] for r in s.trace])
    errors={key:float(np.max(abs(exp[key][k]-np.asarray([r[j]for r in s.trace]))))
            for j,key in enumerate(('time','qpos','qvel','ctrl'))}
    result.update(trajectory_max_abs=errors,samples=len(k),exact_samples=not any(errors.values()),
                  paired_basis=(max(errors.values())<1.e-6 and s.summary()['table_ticks']==ref['dwell_touch_ms']
                      and s.summary()['transitions']==ref['transitions'] and s.summary()['paired']==len(s.tape)
                      and abs(s.summary()['peak_depth_mm']-ref['max_depth_mm'])<.001))
    return result


def run(job):
    tag='391'
    base,stages,ops=read(tag)
    load()
    assert base[0]['binding']['fixture']=='ramp_long'
    info=json.loads((Path(__file__).parent/'OF391/lower.json').read_bytes())
    results=[]
    for ref in info:
        n=ref['operation']
        assert ref['run']==base[0]['run'] and ops[n-1]['status']=='completed' and ref['released']
        i,=[i for i,v in enumerate(stages)
               if v['label']=='lower' and round(1000*v['initial_time'])==ref['t0_ms']]
        start,samples=entry(job,base,stages,i,ref['target'],n)
        row=dict(operation=n,fitted=samples,carry=stages[i-1]['q_goal'])
        if start is not None:row.update(control(job,base,start,n,ref))
        results.append(row)
    return dict(job=job.name,code=(job/'code').read_text().strip(),tag=tag,source=base[0]['run'],
        origin='10 ms recorded time/q/v/drive plus guarded short stationary advance. Unknown prior warm start.',
        controls=results)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF392'
    print(json.dumps(run(job),indent=1,allow_nan=False))
