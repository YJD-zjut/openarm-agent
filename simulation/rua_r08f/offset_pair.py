"""Changing the requested site, not the arm or the placement monitor.

Fixed public prefix, then terminate at the settling boundary, even on a miss.
Evidence after that boundary never drives the arm.
"""
import json,os
from pathlib import Path
from rua_r08m.effects import solve,read
from .carry_change_pair import solved_prefix,compare
from .carry_change import AREA_STOP
from .landing_pair import records,known_components,fixed_commands,CROSSING


def source(xy):
    h,p,get=records('358')
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert not h['controller_isolated'] and not h['exception'] and h['termination']==e['termination']=='stop'
    assert h['binding']['fixture']=='level_long' and ops[2]['reason']==AREA_STOP
    assert all(not r['halted'] and not r.get('execution_unknown') for r in ops)
    seq=[a for a in known_components(get,e,ops) if a[0]<=7]
    assert [a[1] for a in seq]==[
        'get_robot_snapshot','get_robot_state','prepare_grasp_preview','execute_grasp_attempt',
        'get_robot_snapshot','inspect_scene','prepare_grasp_preview','execute_grasp_attempt',
        'get_robot_snapshot','check_placement','place_on_support']
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    waits={r['cid']:r['ticks'] for r in trace if r['event']=='idle_finished'}
    ticks=[waits.get(a['cid']) for a in trace if a['event']=='program_component' and a['turn']<=7]
    assert [n for n in ticks if n is not None]==[5370,17600]
    ticks[-1]=0  # No inference after reaching the diagnostic boundary.
    for i in (-2,-1):
        t,n,a,v=seq[i]
        assert (a['x_m'],a['y_m'])==(.355,-.037)
        seq[i]=t,n,dict(a,x_m=xy[0],y_m=xy[1]),v
    return h,p,get,seq,ticks


def run(job,fixture,xy):
    data=source(xy)
    h,p,get,seq,ticks=data
    s,ev,clock,change=fixed_commands(job,fixture,data,end_after_carry=True)
    rt=list(map(json.loads,(s.run/'runtime.jsonl').read_text().splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished']
    samples=[r['sample'] for r in rt if r['event']=='landing_sample']
    prior=next(r for r in json.loads(get('stages.json')) if r['label']=='carry')
    leg=next((r for r in s.stages if r['label']=='carry'),None)
    assert all(r['label'] not in ('lower','release') for r in s.stages)
    paired=None
    effects={}
    file=s.run/'crossing.jsonl'
    impulse=list(map(json.loads,file.read_text().splitlines())) if file.is_file() else []
    if leg:
        start=leg['initial_time']
        ms=round(start*1000)
        matched=compare(s,get('physics.npz'),prior,leg)
        assert matched['same_start'] and matched['same_s'] and all(matched['prefix_exact'].values())
        paired=dict(trace=matched,solves_each=solved_prefix(s,get,start))
        assert [e['t_ms'] for e in impulse]==list(range(ms,ms+CROSSING[fixture]))
        assert all(e['run']==s.run.name and e['body']==1 and e['base_N_Nm']==[1.,0,0,0,0,0] for e in impulse)
        for name,rows in solve(s.run).items():
            g=[v for v in rows if v['t']+1e-8>=start]
            effects[name]=dict(samples=len(g),both_only=sum(v['pad_pairs']==2 and
                not v['table'] and not v['n_other'] for v in g),other_ticks=sum(bool(v['n_other'])for v in g),
                initial=g[0]['xyz'],final=g[-1]['xyz'],table_ticks=sum(bool(v['table']) for v in g))
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),fixture=fixture,
        source=p.name,model_calls=0,components=len(ev['calls']),matched=paired,waited_ms=clock.elapsed_ms,
        change=change,locked=s.locked,xy=xy,impulse_ticks=len(impulse),observed=samples,
        alarms=[r for r in rt if r['event']=='carry_interrupted'],
        operations=[dict(operation=r['operation_number'],tool=r['tool'],status=r['status'],
                 reason=r.get('reason'),stages=r['stages']) for r in s.ops],
        physical=effects,scope='Fixed public prefix. End after carry even without alert. No autonomous score.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    cases={'R08OF366':('level_long',(.330,-.020)),
           'R08OF368':('depth_long',(.330,-.020)),
           'R08OF369':('depth_short',(.330,-.020))}
    assert __debug__ and job.name in cases
    print(json.dumps(run(job,*cases[job.name]),indent=1,allow_nan=False))
