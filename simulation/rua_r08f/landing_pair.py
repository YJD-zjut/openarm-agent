"""Recreate OF322's first confirmed transport in a new isolated instance.

Replay recorded waiting ticks, not host speed. Stop at the first different
outcome. All control and vision still run in the real owner.
"""
import json
import os
from pathlib import Path
from backend import put,uid
from rua_r08m.effects import solve,brief,read
from .hold_pair import compare_through,known_components,local_actor,library,load,records,offline,rebind,remember
from .fixtures import CROSSING


def source():
    h,p,get=records('322')
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert not h['controller_isolated'] and not h['exception'] and h['termination']==e['termination']=='stop'
    assert h['binding']['fixture']=='live_notice' and h['carry_redirect']['delivered']
    assert all(not r['halted'] and not r.get('execution_unknown') for r in ops)
    seq=[x for x in known_components(get,e,ops) if x[0]<=16]
    assert len(seq)==20 and all(x[1] in ('get_robot_snapshot','placement_probes',
                   'prepare_grasp_preview','execute_grasp_attempt','place_on_support') for x in seq)
    assert seq[-1][2]['x_m']==.355 and seq[-1][2]['y_m']==-.037 and seq[-1][3]['status']=='completed'
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    waits={r['cid']:r['ticks'] for r in trace if r['event']=='idle_finished'}
    components=[a['cid']for a in trace if a['event']=='program_component' and a['turn']<=16]
    ticks=[waits.get(k) for k in components]
    assert [n for n in ticks if n is not None]==[6211,3150,2062,10447,12191]
    return h,p,get,seq,ticks


def fixed_commands(job,fixture,source_data,last_alignment=None,*,end_after_carry=False,after_read=None,witness=None):
    """Known component decisions, new handles. Never continue after a discrepancy."""
    h,p,get,seq,ticks=source_data
    b=h['binding']
    actor=local_actor(b['feedback'],b['history'],b['geometry'],fixture,workspace=b['workspace'])
    cfg,api,_,limit=actor.setup()
    assert limit is None and cfg==json.loads(get('config.json'))
    library()
    load()
    if end_after_carry:
        class StopAtBoundary(actor.sim_class):
            def move(self,q,f,label):
                result=super().move(q,f,label)
                if label=='carry':
                    raise ValueError('diagnostic_end_of_carry')
                return result
        actor.sim_class=StopAtBoundary
    if witness is not None:
        actor.sim_class=witness(actor.sim_class)
    s=actor.sim_class(cfg)
    put(job/'origin.json',dict(job=job.name,run=s.run.name,source=p.name,fixture=fixture))
    ev=dict(observations=[],requests=[],calls=[],search=[])
    actor.started(s)
    def isolated(*x):return offline(*x)
    isolated.preflight=offline
    cell=actor.open_native(s,isolated,ev)
    timer=cell.stream.idle_clock
    ns=0
    timer.now=lambda:ns
    seen={}
    last=change=None
    try:
        for j,((i,name,args,was),wait) in enumerate(zip(seq,ticks,strict=True)):
            if i!=last:
                hist=[dict(role='system',content=actor.system)]
                cell.prepare(i,dict(tools=api,messages=hist),hist)
                last=i
            params=rebind(args,seen)
            if last_alignment and j==len(seq)-1:
                assert name=='execute_grasp_attempt' and not s.locked
                s.alignment_profile=last_alignment
            items=[]
            cell.rpc(i,uid(),items,[],name,params)
            item,=items
            v=item['result']
            ev['calls'].append(dict(i=i,id=item['id'],tool=name,args=params,result=v))
            assert not cell.owner.isolated and not actor.unknown(v)
            if v.get('error') is None and (v.get('snapshot_id') or v.get('options')):
                remember(was,v,seen)
            fields=('status','reason','error','halted','partial','operation_number','stages')
            if s.locked or any(v.get(k)!=was.get(k) for k in fields):
                change=dict(turn=i,name=name,current={k:v.get(k) for k in fields})
                break
            if was.get('attempt_id'):assert was['attempt_id']!=v['attempt_id']
            if witness and isinstance(wait,dict) and wait['renew']:
                timer.before_request(wait['renew'])
            assert bool(timer.active)==(wait is not None)
            if witness and isinstance(wait,dict):
                assert s.snap is None and not s.plans
                for n,k in enumerate(wait['steps']):
                    ns+=k*1_000_000
                    timer.tick(final=n+1==len(wait['steps']))
                    if cell.terminal:break
                if timer.active:timer.tick(final=True)
                if cell.terminal:break
            elif wait:
                assert s.snap is None and not s.plans
                ns+=wait*1_000_000
                timer.tick(final=True)
            if after_read and name=='get_robot_snapshot' and v.get('snapshot_id'):
                change=after_read(cell,i,was,v,ev,seen)
                if change:break
    finally:
        cell.close()
        put(s.run/'events.json',ev)
        s.close()
    return s,ev,timer,change


def run(job,fixture):
    data=source()
    h,p,get,seq,ticks=data
    s,ev,timer,change=fixed_commands(job,fixture,data)
    prior=next(r for r in json.loads(get('stages.json')) if r['label']=='carry')
    leg=next((r for r in s.stages if r['label']=='carry'),None)
    paired=compare_through(s,get,prior,leg,prior['initial_time']) if leg else None
    rt=list(map(json.loads,(s.run/'runtime.jsonl').read_text().splitlines()))
    shots=[r['sample'] for r in rt if r['event']=='landing_sample']
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished']
    motion=[r for r in rt if r['event']=='carry_interrupted']
    f=s.run/'crossing.jsonl'
    impulse=list(map(json.loads,f.read_text().splitlines())) if f.is_file() else []
    if leg:
        start=round(leg['initial_time']*1000)
        assert [e['t_ms'] for e in impulse]==list(range(start,start+CROSSING[fixture]))
        assert all(e['run']==s.run.name and e['body']==1 and e['base_N_Nm']==[1.,0,0,0,0,0] for e in impulse)
    physical={}
    if leg:
        for name,all_rows in solve(s.run).items():
            g=[v for v in all_rows if v['t']+1e-8>=leg['initial_time']]
            if not g:continue
            physical[name]=dict(samples=len(g),contact_sides_only=sum(v['pad_pairs']==2 and
                not v['table'] and not v['n_other'] for v in g),other_ticks=sum(bool(v['n_other'])for v in g),
                initial=g[0]['xyz'],final=g[-1]['xyz'],table_ticks=sum(bool(v['table']) for v in g),
                table_only_tail=brief(g)['table_only_tail_s'])
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),fixture=fixture,
        source=p.name,model_calls=0,components=len(ev['calls']),matched=paired,waited_ms=timer.elapsed_ms,
        change=change,locked=s.locked,impulse_ticks=len(impulse),observed=shots,stop=motion,
        operations=[dict(operation=r['operation_number'],tool=r['tool'],status=r['status'],
                 reason=r.get('reason'),stages=r['stages']) for r in s.ops],
        physical=physical,scope='Fixed public commands up to the first transport. No autonomous score.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    pairs={'R08OF326':'crossing_short','R08OF327':'crossing_long','R08OF329':'area_long'}
    assert __debug__ and job.name in pairs
    print(json.dumps(run(job,pairs[job.name]),indent=1,allow_nan=False))
