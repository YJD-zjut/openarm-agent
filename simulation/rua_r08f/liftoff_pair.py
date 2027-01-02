"""OF287 paired departure in a new guarded body. Never restore a state or lease."""
import gzip,io,json,os
from pathlib import Path
import numpy as np
from backend import put,uid
from rua_r08m.effects import read,solve,brief
from .desktop import local_actor,library,load
from .gap_audit import records
from .independent_check import offline
from .liftoff import SourceSupport
from .withdraw_check import rebind,remember,compare
from .liftoff_audit import intervals
from .episode_check import check


def source():
    h,p,get=records('287')
    ops=json.loads(get('operations.json'))
    ev=json.loads(get('events.json'))
    check(not h['controller_isolated'] and h['termination']==ev['termination']=='safety_stop'
          and h['binding']['fixture']=='framed_pair','original')
    check([o['status'] for o in ops]==['stopped']*3
          and [o['reason'] for o in ops]==['visual_target_changed','wrist_visibility','load_guard_stop']
          and [o['halted'] for o in ops]==[False,False,True] and all(o['partial'] for o in ops)
          and ops[-1]['stages'][-2:]==['close','lift'],'source boundaries')
    # Match each subcall argument, component, and closed body receipt.
    seen=[(e['turn'],e['parent'],e['cid'],e['tool'],e['args'])
          for e in map(json.loads,get('runtime.jsonl').splitlines()) if e['event']=='program_component']
    slots=[(c['i'],c['id'],u['id'],u['tool'],u['result'])
           for c in ev['calls'] if c['schema'] and c['tool']=='workspace' for u in c['result']['components']]
    check(len(seen)==len(set(x[2] for x in seen))==14 and
          [x[:4] for x in seen]==[x[:4] for x in slots],'call binding')
    check([x[-1]['attempt_id'] for x in slots if x[-1].get('attempt_id')]==[a['attempt_id'] for a in ops]
          and all(not x[-1].get('execution_unknown') for x in slots)
          and all(x[3] in ('get_robot_snapshot','get_robot_state','prepare_grasp_preview','execute_grasp_attempt')
                  for x in slots),'unresolved action')
    return p,get,[(u[0],u[3],u[4],v[4]) for u,v in zip(seen,slots,strict=True)]


def account(get,s):
    # Reconcile every integrated solve, including OF287's final stopped
    # sample, not just the 10-ms export. Controller code sees no originals.
    src=gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz')))
    counts={}
    with src,gzip.open(s.run/'solve.jsonl.gz') as current:
        for a in map(json.loads,src):
            b=json.loads(next(current))
            check(a.pop('run')!=b.pop('run')==s.run.name,'run')
            check(a==b,('physical mismatch',a['solve_s'],a['target']))
            counts[a['target']]=counts.get(a['target'],0)+1
    orig=json.loads(get('stages.json'))[-1]
    stage=next(x for x in read(s.run/'stages.json') if x['label']=='lift')
    same=compare(s,get('physics.npz'),orig,stage)
    check(all(same['prefix_exact'].values()) and same['same_goal'] and same['same_s']
          and same['same_start'],'prefix')
    with gzip.open(s.run/'solve.jsonl.gz') as sol:
        interval,=intervals(read(s.run/'stages.json'),map(json.loads,sol),s.m)
    return dict(original_solves=counts,prefix=same,independent_transition=interval)


def run(job,cls=SourceSupport):
    p,get,seq=source()
    actor=local_actor('samples','current_window','seeded','framed_pair',workspace='coder')
    class Body(cls,actor.sim_class):pass
    actor.sim_class=Body
    cfg,api,_,lim=actor.setup()
    check(cfg==json.loads(get('config.json')) and lim is None,'scene')
    library()
    load()
    s=actor.sim_class(cfg)
    put(job/'origin.json',dict(source=p.name,job=job.name,run=s.run.name))
    events=dict(observations=[],requests=[],calls=[],search=[])
    actor.started(s)
    def isolated(*args):
        return offline(*args)
    isolated.preflight=offline
    native=actor.open_native(s,isolated,events)
    turn=-1
    seen={}
    try:
        for i,name,args,old in seq:
            if i!=turn:
                # Drain the prior notification through the real runtime.
                hist=[dict(role='system',content=actor.system)]
                native.prepare(i,dict(tools=api,messages=hist),hist)
                turn=i
                parent=uid()
            a=rebind(args,seen)
            items=[]
            native.rpc(i,parent,items,[],name,a)
            item,=items
            v=item['result']
            events['calls'].append(dict(i=i,id=item['id'],tool=name,args=a,result=v))
            check(not native.owner.isolated and not actor.unknown(v),'unknown')
            if i==seq[-1][0]:break
            check(not s.locked and all(old.get(k)==v.get(k) for k in
                   ('status','reason','halted','partial','error','operation_number','stages')),
                  ('unmatched result',i,name))
            if old.get('error'):
                check(old.get('status')=='rejected' and not v.get('attempt_id'),'rejected')
            else:
                remember(old,v,seen)
            if old.get('attempt_id'):
                check(old['attempt_id']!=v['attempt_id'],'stale')
    finally:
        native.close()
        put(s.run/'events.json',events)
        s.close()
    records=account(get,s)
    guard,=list(s.run.glob('liftoff-*.json'))
    review=read(guard)
    check(review['operation']==s.ops[-1]['attempt_id'],'unexpected guard')
    effect=solve(s.run)
    return dict(job=job.name,source=p.name,run=s.run.name,model_calls=0,code=(job/'code').read_text().strip(),
                status=v.get('status'),reason=v.get('reason'),locked=s.locked,guard=review,**records,
                physical={k:brief([r for r in g if r['t']>=.45-1e-8]) for k,g in effect.items()},
                scope='Fixed subcalls, independent simulation, no new model choices or automatic placement.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    check(__debug__ and job.name=='R08OF290','registered pair')
    print(json.dumps(run(job),allow_nan=False,indent=1))
