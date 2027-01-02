"""Developer only. Replay *closed* OF385 in isolation and seal the lower entry states.

No model, no pending call or trial continuation. The controller and vetoes are
unchanged. A different result is terminal for the pairing.
"""
import json,os
from hashlib import sha256
from pathlib import Path
import numpy as np
from backend import put
from plan import mj,fk,PADS
from .landing_pair import records,known_components,fixed_commands,compare_through

SPEC=mj.mjtState.mjSTATE_INTEGRATION


def source():
    h,p,get=records('385')
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert h['termination']==e['termination']=='safety_stop' and not h['exception'] and not h['controller_isolated']
    assert h['binding']['fixture']=='wait_long' and all(not o['halted'] and not o.get('execution_unknown') for o in ops)
    tr=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert tr[-1]['event']=='scheduler_closed' and tr[-1]['terminal']=='safety_stop'
    assert not tr[-1]['unfinished'] and not tr[-1]['isolated']
    assert not any(r.get('stage')=='unknown' or r.get('event')=='unbound_execution' for r in tr)
    seq=known_components(get,e,ops)
    assert len(seq)==18 and [r[1] for r in seq].count('place_on_support')==3
    assert seq[-1][3]['reason']=='release_interlock' and ops[-1]['stages']==['carry','lower']
    commands=[r for r in tr if r['event']=='program_component']
    assert all(r['event']!='runtime_call' or r['stage']!='committed' or
               any(q.get('cid')==r['cid'] and q.get('stage')=='returned'for q in tr) for r in tr)
    retired={r['cid']:r['turn']for r in tr if r['event']=='photo_retired'}
    active={}
    key=None
    for ev in tr:
        if ev['event']=='idle_started':
            assert key is None
            key=ev['cid']
            active[key]=dict(renew=retired.get(key),steps=[])
        if ev['event']=='idle_interval':
            active[key]['steps'].append(ev['requested_ms'])
        if ev['event']=='idle_finished':
            assert ev['cid']==key
            w=active[key]
            assert len(w['steps'])==ev['batches']
            if ev.get('guard'):
                assert ev['guard']=='load_guard_stop' and key==commands[-1]['cid'] and ev['ticks']==4
            else:assert sum(w['steps'])==ev['ticks']
            key=None
    assert key is None and len(active)==6 and len(retired)==2
    # No requests: no tokenizer, draft, worker or window projection.
    stub=dict(h,binding=dict(h['binding'],history='receipts'))
    return stub,p,get,seq,[active.get(c['cid'])for c in commands]


def state(m,d):
    buf=np.empty(mj.mj_stateSize(m,SPEC))
    mj.mj_getState(m,d,buf,SPEC)
    return buf


def predicates(s):
    addr,rel=s.planner.payload
    distance=float(np.linalg.norm((fk(s.d)@rel)[:3,3]-s.d.qpos[addr:addr+3]))
    table=s.m.geom('front_table').id
    box=s.m.geom(s.planner.allowed).id
    gaps=[c.dist for c in s.d.contact if {c.geom1,c.geom2}=={table,box}]
    return dict(t=s.d.time,desk='front_table'in s.touch(),pads=PADS<=s.touch(),
                support=s.planner.support,unexpected=s.unexpected_table_contact(s.touch()),
                gap_mm=min(gaps)*1000 if gaps else None,slip_mm=distance*1000,lost=int(s.lost),
                locked=bool(s.locked))


def run(job):
    snap=[]
    transitions=[]
    data=source()
    def witness(cls):
        class Observe(cls):
            def move(self,q,f,label):
                if label in ('lower','close','carry'):
                    p=self.planner
                    path=job/('at-%02d-%s.npy'%(len(self.ops),label))
                    b=state(self.m,self.d)
                    with path.open('xb') as fp:np.save(fp,b,allow_pickle=False)
                    snap.append(dict(name=path.name,sha=sha256(path.read_bytes()).hexdigest(),
                         op=len(self.ops),label=label,t=self.d.time,goal=q.tolist(),slider=f,
                         payload=[p.payload[0],p.payload[1].tolist()] if p.payload else None,
                         allowed=p.allowed,support=p.support,lost=int(getattr(self,'lost',0)),
                         prior_height=getattr(self,'lower_tcp_above_table',None),
                         height=getattr(self,'grasp_height',None)))
                result=super().move(q,f,label)
                if label=='lower':transitions.append(dict(stage='lower_return',**predicates(self)))
                return result
            def release(self):
                if self.planner.payload:
                    transitions.append(dict(stage='release_check',**predicates(self)))
                return super().release()
        return Observe
    s,ev,timer,change=fixed_commands(job,'wait_long',data,witness=witness)
    h,p,get,seq,ticks=data
    rt=list(map(json.loads,(s.run/'runtime.jsonl').read_text().splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished']
    if s.locked and s.planner.payload:transitions.append(dict(stage='stop',**predicates(s)))
    result=dict(job=job.name,code=(job/'code').read_text().strip(),source=p.name,run=s.run.name,
                model_calls=0,components=len(ev['calls']),elapsed_ms=timer.elapsed_ms,
                change=change,terminal=rt[-1].get('terminal'),isolated=rt[-1]['isolated'],
                locked=s.locked,states=snap,conditions=transitions)
    if not change and len(ev['calls'])==len(seq):
        prior=json.loads(get('stages.json'))
        assert [v['label']for v in prior]==[v['label']for v in s.stages]
        assert prior[-1]['finished_time']==s.d.time
        a,b=prior[-2],s.stages[-2]
        result['match']=compare_through(s,get,a,b,s.d.time)
    return result


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF387'
    print(json.dumps(run(job),indent=1,allow_nan=False))
