"""F383. OF381 prefix and fixed XY intents, measured extra holds and explicit new reads."""
import json,os
from pathlib import Path
from backend import uid
from rua_r08m.effects import solve,brief,read
from rua_r08m.foundation.balance import one
from .landing_pair import records,known_components,compare_through,fixed_commands
from .hold_pair import inspect_hold
from .settled_hold import step_idle
from .height_study import freeze
from .carry_change import AREA_STOP


def source():
    h,p,get=records('381')
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert (not h['controller_isolated'] and not h['exception'] and h['termination']==e['termination']=='stop'
            and h['binding']['fixture']=='span_long' and not any(o.get('execution_unknown') or o['halted'] for o in ops))
    assert [o.get('reason')for o in ops]==['visual_target_changed',None,AREA_STOP,None,None,None]
    seq=known_components(get,e,ops)
    tr=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert tr[-1]['event']=='scheduler_closed' and not tr[-1]['unfinished']
    commands=[r for r in tr if r['event']=='program_component']
    assert [v[1] for v in seq[8:14]]==['get_robot_snapshot','place_on_support','get_robot_snapshot',
                                       'select_contact','execute_robot_action','place_on_support']
    assert seq[12][3]['error']=='reference_only_for_close' and not seq[12][3].get('attempt_id')
    assert all(seq[a][3]['snapshot_id']==seq[b][2]['snapshot_id']for a,b in ((8,9),(10,13)))
    waits={x['cid']:x['ticks']for x in tr if x['event']=='idle_finished'}
    reads={r['cid']:s[3]['clock']['sample_s'] for r,s in zip(commands,seq,strict=True) if s[1]=='get_robot_snapshot'}
    windows={}
    for a,b in ((8,9),(10,13)):
        key=commands[a]['cid']
        w=freeze(tr,key,reads[key],reads)
        assert w['next_cid']==commands[b]['cid']
        windows[seq[a][3]['snapshot_id']]=dict(w,ticks=int(w['ms']))
    # Do not issue either the selection or the invalid contact_ref release.
    keep=[*range(11),13]
    ticks=[waits.get(commands[i]['cid'])for i in keep]
    assert [n for n in ticks if n is not None]==[0,15635]
    return (h,p,get,[seq[i] for i in keep],ticks),windows


def run(job):
    data,windows=source()
    h,p,get,seq,ticks=data
    samples=[]
    def advance(cell,i,was,v,ev,seen):
        old=was['snapshot_id']
        if old not in windows:return
        w=windows[old]
        s=cell.sim
        clock=cell.stream.idle_clock
        before=v['snapshot_id']
        s.current(before)
        assert s.snap==seen[old] and not clock.active and clock.possible and w['ticks']>0
        row=dict(turn=i,before=before,source=old,ticks=w['ticks'],view=v.get('height_readback'))
        samples.append(row)
        try:
            step_idle(cell,w['ticks'])
        except ValueError as exc:
            return dict(turn=i,hold=str(exc),locked=s.locked)
        clock.elapsed_ms+=w['ticks']
        try:s.current(before)
        except ValueError as exc:
            assert str(exc)=='stale_snapshot'
            row['expired']=True
        else:raise AssertionError('advanced clock did not expire a measurement')
        items=[]
        cell.rpc(i,uid(),items,[],'get_robot_snapshot',{})
        item,=items
        fresh=item['result']
        ev['calls'].append(dict(i=i,id=item['id'],tool=item['tool'],args={},result=fresh))
        assert not cell.owner.isolated and not cell.actor.unknown(fresh) and not s.locked
        now=fresh['snapshot_id']
        s.current(now)
        assert now not in seen.values() and now!=before and v['operation_number']==fresh['operation_number']
        assert abs(fresh['clock']['sample_s']-v['clock']['sample_s']-w['ticks']*.001)<1.e-8
        seen[old]=now
        row.update(after=now,updated=fresh.get('height_readback'))
    s,ev,timer,change=fixed_commands(job,'height_long',data,after_read=advance)
    tr=list(map(json.loads,(s.run/'runtime.jsonl').read_text().splitlines()))
    assert tr[-1]['event']=='scheduler_closed' and not tr[-1]['unfinished']
    match=None
    if samples:
        def lift(stages):return next(v for v in stages if v['label']=='lift')
        past,live=lift(json.loads(get('stages.json'))),lift(s.stages)
        assert past['finished_time']==live['finished_time']
        match=compare_through(s,get,past,live,live['finished_time'])
    g=solve(s.run)
    holds=[inspect_hold(g['block0'],w)for w in s.stages if w['label']=='idle_hold']
    effects={}
    for name,group in g.items():
        b=brief(group)
        effects[name]={k:b[k] for k in ('net_xy_mm','peak_rise_mm','xyz_last','table_only_tail_s',
                                         'tail_drift_from_end_mm','tcp_withdraw_mm')}
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),source=p.name,
                match=match,components=len(ev['calls']),model_calls=0,samples=samples,
                windows=windows,holds=holds,effects=effects,waited_ms=timer.elapsed_ms,
                change=change,locked=s.locked,height_events=[e for e in tr if e['event']=='height_read'],
                operations=[dict(tool=r['tool'],status=r['status'],reason=r.get('reason'),
                            goal_xy=[r['intent'].get(k) for k in ('x_m','y_m')],stages=r['stages'])
                            for r in s.ops],
                scope='Developer-directed refreshes, fixed XY only. Hold original commands. '
                      'Select and refused release omitted. Not an autonomous result or a slip detector.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF383'
    print(json.dumps(run(job),indent=1,allow_nan=False))
