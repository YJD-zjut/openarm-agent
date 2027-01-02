"""Bounded, offline profiling of passive 1 ms solves with intact body checks.

No prompt, camera or GPU work. All digests compare uncompressed bytes.
"""
import cProfile,gzip,json,os,pstats
from hashlib import sha256
from pathlib import Path
from time import monotonic_ns
from types import SimpleNamespace
import numpy as np
from .timing_study import origins
from .lower_checkpoint import state,predicates
from .lower_study import Probe
from .release_study import ExitProbe
from .settled_hold import step_idle


class Native(ExitProbe):
    stream=None
    def _integrate(self):
        # Bypass the diagnostic recorder. Keep SimpleBody -> Live -> Sweep ->
        # Observer -> Sim._integrate() exactly as installed for a passive hold.
        return super(Probe,self)._integrate()

    def finish_traces(self):
        self.sweep.close()
        self._audit.close()


def record_cost(s,folder,*,profile):
    def emit(name,**info):
        assert name=='idle_interval' and info['command_unchanged']
        intervals.append(info)
    intervals=[]
    cell=SimpleNamespace(sim=s,active=None,terminal=None,owner=SimpleNamespace(busy=False,isolated=False),
                         emit=emit)
    initial=predicates(s)
    assert not initial['desk'] and initial['pads'] and not initial['support']
    assert not s.forbidden_collision() and not s.locked
    measures=[]
    def batch(number):
        for _ in range(number):
            t=monotonic_ns()
            step_idle(cell,20)
            measures.append(monotonic_ns()-t)
    start=monotonic_ns()
    batch(150)
    elapsed=monotonic_ns()-start
    if profile:
        pr=cProfile.Profile()
        pr.enable()
        batch(50)
        pr.disable()
        pr.dump_stats(str(folder/'capture.prof'))
    else:batch(50)
    s.finish_traces()
    closed=monotonic_ns()
    with (folder/'steps.json').open('x') as f:json.dump(intervals,f,allow_nan=False)
    with (folder/'samples.npz').open('xb') as f:
        t,q,v,u=zip(*(item[:4] for item in s.trace))
        np.savez_compressed(f,time=t,qpos=q,qvel=v,ctrl=u,last=state(s.m,s.d),ns=np.array(measures))
    traces={}
    for name,lines in [('sweep',4001),('solve',8000)]:
        path=folder/f'{name}.jsonl.gz'
        raw=gzip.decompress(path.read_bytes())
        assert raw.count(b'\n')==lines
        if name=='solve':raw=raw.replace(s.run.name.encode(),b'@same-run@')
        traces[name]=dict(lines=lines,sha=sha256(raw).hexdigest(),size=path.stat().st_size)
    return dict(initial=initial,final=predicates(s),control_batches=150,
                clocked_s=3.,wall_s=elapsed/1e9,total_s=(closed-start)/1e9,
                batch_ms=(np.percentile(measures[:150],[50,90,95,99,100])/1.e6).tolist(),
                budget_misses=sum(t>20000000 for t in measures[:150]),traces=traces,profile=profile)


def profile_cost(folder):
    stats=pstats.Stats(str(folder/'capture.prof'))
    rows=[]
    for (file,line,func),(cc,n,self_s,cumulative_s,_) in stats.stats.items():
        rows.append(dict(file=Path(file).name,line=line,func=func,calls=n,
                         own_ms=self_s*1000,cumulative_ms=cumulative_s*1000))
    return dict(total_s=stats.total_tt,exclusive=sorted(rows,key=lambda v:-v['own_ms'])[:25],
                inclusive=sorted(rows,key=lambda v:-v['cumulative_ms'])[:30])


def trial(job,cls,*,profile,name):
    tag,n,base,(meta,x),_=next(v for v in origins() if v[0]=='391' and v[1]==8)
    # Original high position; no authorization to contact the desk in a hold.
    s=cls(base,(dict(meta,support=False),x),job/name)
    value=record_cost(s,s.run,profile=profile)
    if profile:value['breakdown']=profile_cost(s.run)
    return dict(tag=tag,op=n,**value)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF396'
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),
           native=trial(job,Native,profile=True,name='original')),
           allow_nan=False,indent=1))
