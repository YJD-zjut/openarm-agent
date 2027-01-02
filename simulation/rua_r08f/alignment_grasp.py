"""Closed commands up through one fully guarded attempt in a new local owner."""
import json
import os
from pathlib import Path
from .landing_pair import known_components,records,compare_through,solve,brief,fixed_commands


def source(tag):
    h,p,get=records(tag)
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert not h['controller_isolated'] and not h['exception'] and h['termination']==e['termination']=='safety_stop'
    assert all(not r.get('execution_unknown') for r in ops) and not any(r['halted'] for r in ops[:-1])
    last=ops[-1]
    assert last['reason']=='collision_stop' and last['halted'] and last['stages'][-1]=='alignment'
    seq=known_components(get,e,ops)
    assert len(seq)=={'336':20,'338':13}[tag] and seq[-1][1]=='execute_grasp_attempt'
    assert seq[-1][3]['attempt_id']==last['attempt_id'] and seq[-1][2]==last['intent']
    assert all(x[1] in ('get_robot_state','get_robot_snapshot','inspect_scene','placement_probes',
          'prepare_grasp_preview','execute_grasp_attempt','place_on_support','check_placement',
          'check_motion','execute_robot_action') for x in seq)
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    waits={r['cid']:r['ticks'] for r in trace if r['event']=='idle_finished'}
    components=[a['cid']for a in trace if a['event']=='program_component']
    ticks=[waits.get(k) for k in components]
    assert [n for n in ticks if n is not None]=={'336':[5518,1661],'338':[]}[tag]
    return h,p,get,seq,ticks


def run(job,tag):
    data=source(tag)
    h,p,get,seq,ticks=data
    s,ev,timer,change=fixed_commands(job,h['binding']['fixture'],data,last_alignment='matched')
    rt=list(map(json.loads,(s.run/'runtime.jsonl').read_text().splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished']
    old=json.loads(get('stages.json'))[-1]
    cur=next((v for v in s.stages if v['label']=='alignment' and 'retiming' in v),None)
    paired=None
    held={}
    if cur:
        assert old['initial_time']==cur['initial_time'] and cur['retiming']['source']=='matched'
        paired=compare_through(s,get,old,cur,cur['initial_time'])
        for name,all_rows in solve(s.run).items():
            g=[v for v in all_rows if v['t']+1e-8>=cur['initial_time']]
            summary=brief(g)
            keep=('peak_rise_mm','peak_xyz_shift_mm','xyz_first','xyz_last','both_sides_off_support_s')
            both=lambda v:v['pad_pairs']==2 and not v['table'] and not v['n_other']
            held[name]={**{k:summary[k] for k in keep},'ticks':len(g),
                'last_1200_both_only':sum(bool(both(v)) for v in g[-1200:]),
                'any_pad':sum(bool(v['pad_pairs']) for v in g),
                'other':sum(bool(v['n_other']) for v in g)}
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),
        source=p.name,model_calls=0,components=len(ev['calls']),matched=paired,waited_ms=timer.elapsed_ms,
        change=change,locked=s.locked,alignment=cur,
        operations=[dict(operation=r['operation_number'],tool=r['tool'],status=r['status'],
                 reason=r.get('reason'),stages=r['stages']) for r in s.ops],
        physical=held,scope='Closed decisions. No new agent, placement or recovery after the changed attempt.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__
    tag={'R08OF343':'338','R08OF344':'336'}[job.name]
    print(json.dumps(run(job,tag),indent=1,allow_nan=False))
