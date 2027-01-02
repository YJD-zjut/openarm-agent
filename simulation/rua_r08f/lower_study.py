"""F388. Post-closure same-state native lower harness. Never imported into an agent."""
import gzip,json,os
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from itertools import groupby
import numpy as np
from backend import Sim,uid
from model import make
from plan import fk,mj,PADS,Planner
from rua_f.loads import record,channels
from rua_r08m.foundation.retime import Smooth,load
from .release_contact import ContactReview
from .axis_timing import CoordinatedExit
from .gap_audit import records
from .lower_checkpoint import state,predicates,SPEC
from .jaw_descent import SDK_GRIPPER_LEAD_M,LowerRamp,STROKE,CLOSE
from .lower_history import table,pad


def inputs():
    h,d,get=records('385')
    root=Path(__file__).parent/'F387'
    j=json.loads((root/'report.json').read_bytes())
    assert j['source']==d.name and not j['isolated'] and j['locked'] and not j['change']
    assert j['match']['solves_each']==dict(block0=68083,block1=68083)
    sha={v:k for k,v in (r.split('  ',1)for r in (root/'originals.sha256').read_text().splitlines())}
    cfg=json.loads(get('config.json'))
    m=make(cfg)
    assert m.opt.timestep==.001 and m.opt.integrator==mj.mjtIntegrator.mjINT_IMPLICITFAST
    with np.load(BytesIO(get('physics.npz')),allow_pickle=False) as a:
        expected={k:a[k] for k in ('time','qpos','qvel','ctrl')}
    refs={}
    for info in j['states']:
        p=Path('runs/r08-jobs')/j['job']/info['name']
        b=p.read_bytes()
        assert sha256(b).hexdigest()==sha[str(p)]==info['sha']
        refs[info['op'],info['label']]=info,np.load(BytesIO(b),allow_pickle=False)
    return j,get,m,cfg,refs,expected


class Probe(CoordinatedExit,ContactReview,Smooth):
    """Identical body, constraints, guard and time law. Only the recorders differ."""
    def __init__(self,base,entry,folder):
        j,get,self.m,self.cfg,refs,expected=base
        self.run=folder
        folder.mkdir()
        self.layout=json.loads(get('layout.json'))
        self.planner=Planner(self.m)
        self.locked=False
        meta,b=entry
        self.d=mj.MjData(self.m)
        mj.mj_setState(self.m,self.d,b,SPEC)
        mj.mj_forward(self.m,self.d)
        mj.mj_setState(self.m,self.d,b,SPEC)
        self.lost=meta['lost']
        self.planner.allowed=meta['allowed']
        self.planner.support=meta['support']
        if meta['payload']:
            i,A=meta['payload']
            self.planner.payload=i,np.array(A)
        self.grasp_height=meta['height']
        self.lower_tcp_above_table=meta['prior_height']
        self.trace=[]
        self.stages=[]
        self.ops=[dict(attempt_id=uid(),tool='place_on_support')]
        self.observed=meta['allowed']
        self.obj=int(self.m.geom(self.observed).bodyid[0])
        self.roles={int(self.m.geom(n).bodyid[0]):'hand' for n in PADS}
        self.roles[int(self.m.geom('front_table').bodyid[0])]='table'
        self.pads={self.m.geom(n).id for n in PADS}
        self.observations=[]
        self.ramp=None
        self.tape=[]
        self.name=folder.name
        assert self.d.time==meta['t'] and np.array_equal(state(self.m,self.d),b)
        assert self.layout[self.observed]==int(self.m.jnt_qposadr[self.m.body(self.obj).jntadr[0]])

    def _integrate(self):
        m,d=self.m,self.d
        t=float(d.time)
        label=self.stages[-1]['label']
        if self.ramp and label=='lower':
            d.ctrl[15]=self.ramp.step(d.qpos[9:17].copy())
        # Full integration states are the reproducible raw tape. The
        # read-only solver record is computed after the real guarded tick.
        self.tape.append(state(m,d))
        Sim._integrate(self)
        x=record(mj,m,d,{self.obj},self.roles,self.observed,t)
        x.update(stage=label,xyz_m=d.xpos[self.obj].tolist(),tcp_m=fk(d)[:3,3].tolist(),
                 slides_m=d.qpos[16:18].tolist(),post_s=d.time)
        self.observations.append(x)

    def save(self):
        with (self.run/'native.npz').open('xb') as f:
            np.savez_compressed(f,spec=int(SPEC),tape=np.array(self.tape),last=state(self.m,self.d))
        with gzip.open(self.run/'solver.jsonl.gz','xt',compresslevel=3) as f:
            for x in self.observations:f.write(json.dumps(x,allow_nan=False,separators=(',',':'))+'\n')
        with (self.run/'stages.json').open('x') as f:json.dump(self.stages,f,allow_nan=False)

    def summary(self):
        xs=[x for x in self.observations if x['stage']=='lower']
        if not xs:return
        tail=xs[-450:]
        load=float(-self.m.body(self.obj).mass[0]*self.m.opt.gravity[2])
        forces=np.array([channels(x,[0,0,1]) for x in tail])
        touch=[bool(table(x)) for x in tail]
        return dict(ticks=len(xs),tail_samples=len(tail),table_ticks=sum(touch),
                    transitions=sum(1 for k,v in groupby(touch))-1,
                    paired=sum(pad(x,self.pads) for x in xs),
                    foreign=sum(any(c['role']=='other'for c in x['contacts']) for x in xs),
                    last_jaw_mm=1000*xs[-1]['slides_m'][0],
                    mean_table_weights=float(np.mean(forces[:,1])/load),
                    peak_depth_mm=-1000*min([0.]+[c['gap_m'] for x in xs for c in table(x)]),
                    mean_pad_normal_N=float(np.mean(forces[:,3])),
                    movement_in_final_hold_mm=1000*float(np.ptp([v['xyz_m'][2] for v in tail])),
                    final_table=touch[-1])


def match(s,base):
    expected=base[-1]
    solves=0
    with gzip.GzipFile(fileobj=BytesIO(base[1]('solve.jsonl.gz'))) as f:
        for line in f:
            t=float(line.split(b'"solve_s":',1)[1].split(b',',1)[0])
            if t<s.tape[0][0]:continue
            if t>=s.d.time:break
            row=json.loads(line)
            if row['target']!=s.observed:continue
            v=s.observations[solves]
            # rua_f.loads.record holds geom pairs as tuples in memory.
            # Both sides of this comparison must be on the wire.
            compare=json.loads(json.dumps(v,allow_nan=False))
            assert {k:row[k] for k in v}==compare,(s.name,t,'solve mismatch')
            solves+=1
    assert solves==len(s.tape)
    ix=np.where((expected['time']>s.tape[0][0])&(expected['time']<=s.d.time))[0]
    assert len(ix)==len(s.trace)>0
    for i,key in enumerate(('time','qpos','qvel','ctrl')):
        assert np.array_equal(expected[key][ix],np.array([v[i] for v in s.trace])),(s.name,key)
    return dict(solves=solves,measurements=len(ix))


def recovered(base,entry):
    """Read F388's already executed native tape. Never step this branch twice."""
    from types import SimpleNamespace
    root=Path(__file__).parent/'F388'
    manifest={k:h for h,k in (l.split('  ',1) for l in (root/'originals.sha256').read_text().splitlines())}
    folder=Path('runs/r08-jobs/R08OF388/legacy4')
    def raw(name):
        p=folder/name
        b=p.read_bytes()
        assert sha256(b).hexdigest()==manifest[str(p)]
        return b
    stage,=json.loads(raw('stages.json'))
    m=base[2]
    d=mj.MjData(m)
    meta,b=entry
    with np.load(BytesIO(raw('native.npz')),allow_pickle=False) as data:
        assert int(data['spec'])==int(SPEC)
        tape=data['tape']
        last=data['last']
    mj.mj_setState(m,d,b,SPEC)
    x0=state(m,d)
    mj.mj_setState(m,d,tape[0],SPEC)
    initial=mj.MjData(m)
    mj.mj_setState(m,initial,x0,SPEC)
    d.ctrl[:]=initial.ctrl
    assert np.array_equal(state(m,d),b) and d.time==meta['t']
    x=Probe.__new__(Probe)
    x.m=m
    x.obj=int(m.geom(meta['allowed']).bodyid[0])
    x.observed=meta['allowed']
    x.pads={m.geom(k).id for k in PADS}
    x.trace=[]
    x.d=d
    x.tape=tape
    x.name='legacy4'
    x.locked=False
    x.planner=SimpleNamespace(allowed=meta['allowed'],support=meta['support'],
                              payload=(meta['payload'][0],np.array(meta['payload'][1])))
    x.lost=0
    with gzip.GzipFile(fileobj=BytesIO(raw('solver.jsonl.gz')))as f:x.observations=list(map(json.loads,f))
    assert len(x.observations)==len(tape) and stage['finished_time']==last[0]
    for i,t in enumerate(tape):
        after=tape[i+1] if i+1<len(tape) else last
        if round(after[0]*1000)%10:continue
        mj.mj_setState(m,d,after,SPEC)
        q,v=d.qpos.copy(),d.qvel.copy()
        mj.mj_setState(m,d,t,SPEC)
        x.trace.append((float(after[0]),q,v,d.ctrl.copy()))
    mj.mj_setState(m,d,last,SPEC)
    mj.mj_forward(m,d)
    assert set(PADS)|{'front_table'}<=x.touch()
    return dict(op=4,mode='legacy',lead_m=None,reason=None,locked=False,from_job='R08OF388',
                observation=x.summary(),comparison=match(x,base),conditions=predicates(x),
                arm_final=d.ctrl[8:15].tolist(),jaw_command_mm=1000*float(d.ctrl[15]))


def case(job,base,n,mode,lead):
    meta,b=entry=base[4][n,'lower']
    if mode=='legacy' and n==4:return recovered(base,entry)
    s=Probe(base,entry,job/(mode+str(n)))
    assert meta['support'] and meta['slider']==CLOSE and s.planner.payload and not s.lost
    if lead is not None:
        s.ramp=LowerRamp(s.d.qpos[9:17],s.d.ctrl[15],lead,s.m.opt.timestep)
    reason=None
    try:
        s.move(np.array(meta['goal']),meta['slider'],'lower')
    except ValueError as exc:
        reason=str(exc)
    finally:
        s.save()
    bound=None
    if lead is None:bound=match(s,base)
    return dict(op=n,mode=mode,lead_m=lead,reason=reason,locked=s.locked,comparison=bound,
                observation=s.summary(),conditions=predicates(s),arm_final=s.d.ctrl[8:15].tolist(),
                jaw_command_mm=1000*float(s.d.ctrl[15]))


def run(job):
    base=inputs()
    load()
    cases=[case(job,base,n,name,u) for name,u in (
      ('legacy',None),('sdk',SDK_GRIPPER_LEAD_M),('stroke',.2*STROKE),('half',.1*STROKE))
           for n in (4,6)]
    return dict(job=job.name,code=(job/'code').read_text().strip(),origin=base[0]['run'],
            cases=cases,scope='Developer paired lower only. No release or action after a stop. '
            'One slider as input, symmetric passive side and forces never control the source.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF389'
    print(json.dumps(run(job),indent=1,allow_nan=False))
