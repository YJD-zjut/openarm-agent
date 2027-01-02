"""Matched live solver versus one-way postprocessing. Closed physical states only."""
import gzip,json,os
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import monotonic_ns
import numpy as np
from .timing_study import sealed,origins,load
from .near_lower import read
from .lower_timing import LowerTiming
from .lower_checkpoint import state
from .jaw_descent import MeasuredDescent
from .idle_cost import Native
from .solve_capture import SolvePipe


class Adjusted(LowerTiming,MeasuredDescent,Native):
    lower_timing='checked'


def sources():
    _,op,base,start,high=next(v for v in origins() if v[0]=='391' and v[1]==8)
    yield base,start,high,'full',Adjusted
    r,raw=sealed(395)
    rec,=[v for v in r['cases'] if v['tag']=='357' and v['op']==6]
    assert rec['current']['steps']==0 and rec['paired']
    x=np.load(BytesIO(raw('357-6/entry.npy')),allow_pickle=False)
    other,_,_=read('357')
    assert rec['source']==other[0]['run']
    yield other,(rec['entry'],x),rec['high'],'wait',Adjusted
    # Developer challenge only. This closed control has a known penetration
    # stop. The protection stays enabled in both isolated instances.
    yield base,start,high,'stop',Native


def run_one(folder,base,entry,high,mode,cls,enabled):
    s=cls(base,entry,folder)
    if enabled:s.solve_recorder=SolvePipe
    meta=entry[0]
    first=float(s.d.time)
    start=monotonic_ns()
    error=None
    try:
        s.move(np.array(meta['goal']),meta['slider'],'lower')
        if mode!='stop':
            s.release()
            s.move(np.array(high),.044,'withdraw')
            s.step(1100)
    except ValueError as exc:error=str(exc)
    finally:
        motion=monotonic_ns()
        s.finish_traces()
        end=monotonic_ns()
    if mode=='stop':
        assert s.locked and error=='load_guard_stop' and len(s.stages)==1
        assert s.planner.payload and round((s.d.time-first)*1000)==1317
    else:
        assert not s.locked and not error and s.stages[0]['retiming']['descent']==mode
        assert [v['label']for v in s.stages]==['lower','release','withdraw_vertical','withdraw']
    t,q,v,u=zip(*(x[:4]for x in s.trace))
    with (folder/'state.npz').open('xb') as f:
        np.savez_compressed(f,time=t,qpos=q,qvel=v,ctrl=u,last=state(s.m,s.d))
    with (folder/'stages.json').open('x') as f:json.dump(s.stages,f,allow_nan=False)
    ticks=round(1000*(s.d.time-first))
    stamps={}
    for name,size in (('solve',ticks*len(s.layout)),('sweep',ticks+1)):
        with gzip.open(folder/f'{name}.jsonl.gz','rb') as f:data=f.read()
        assert data.count(b'\n')==size
        if name=='solve':
            stamp=b'"run":"'+folder.name.encode()+b'"'
            assert data.count(stamp)==size
            data=data.replace(stamp,b'"run":"@same-run@"')
        stamps[name]=dict(rows=size,sha=sha256(data).hexdigest())
    capture=None
    if enabled:
        capture=json.loads((folder/'solve-capture.json').read_bytes())
        assert capture['steps']==ticks and capture['rows']==stamps['solve']['rows']
    return dict(mode=mode,ticks=ticks,start=first,end=float(s.d.time),locked=s.locked,error=error,
                stamps=stamps,wall_s=(end-start)/1e9,motion_s=(motion-start)/1e9,capture=capture)


def run(job):
    load()
    out=[]
    for base,start,high,mode,cls in sources():
        a=job/(mode+'-direct')
        b=job/(mode+'-pipe')
        u=run_one(a,base,start,high,mode,cls,False)
        v=run_one(b,base,start,high,mode,cls,True)
        for key in ('ticks','start','end','locked','error','stamps'):assert u[key]==v[key],key
        assert (a/'stages.json').read_bytes()==(b/'stages.json').read_bytes()
        if mode!='stop':
            assert (a/'lower-drive-0.npy').read_bytes()==(b/'lower-drive-0.npy').read_bytes()
        with np.load(a/'state.npz',allow_pickle=False)as p,np.load(b/'state.npz',allow_pickle=False)as q:
            assert all(np.array_equal(p[k],q[k])for k in ('time','qpos','qvel','ctrl','last'))
        result=dict(mode=mode,match=True,direct=u,pipe=v)
        with (job/'completed.jsonl').open('a')as f:print(json.dumps(result,allow_nan=False),file=f)
        out.append(result)
    return dict(job=job.name,code=(job/'code').read_text().strip(),cases=out,
                scope='Independent simulation from three recorded origins. Forced diagnostic stop is not a policy task.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF401'
    print(json.dumps(run(job),allow_nan=False,indent=1))
