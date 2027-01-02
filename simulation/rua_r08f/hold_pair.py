"""F317. OF316 matched decisions with its two measured loaded idle intervals."""
import json,os
from pathlib import Path
from backend import put,uid
from rua_r08m.effects import solve,brief
from .carry_change import STOP
from .carry_change_pair import compare_through
from .cropped_pair import known_components
from .desktop import local_actor,library,load
from .gap_audit import records
from .independent_check import offline
from .settled_hold import step_idle
from .withdraw_check import rebind,remember


def source(tag='316'):
    h,p,get=records(tag)
    e,ops=[json.loads(get(k+'.json')) for k in ('events','operations')]
    assert not h['controller_isolated'] and not h['exception'] and h['termination']==e['termination']=='stop'
    assert h['binding']['fixture']=='redirect_carry' and h['carry_redirect']['delivered']
    assert all(not r['halted'] and not r.get('execution_unknown') for r in ops)
    assert [r.get('reason') for r in ops]==['visual_target_changed','wrist_visibility',None,
                                       'bounded_transport_search_failed',STOP,None]
    assert [r['status'] for r in ops]==['stopped','stopped','completed','stopped','stopped','completed']
    seq=known_components(get,e,ops)
    assert len(seq)==20 and all(x[1] in ('get_robot_snapshot','feedback_settings',
                   'prepare_grasp_preview','execute_grasp_attempt','place_on_support') for x in seq)
    trace=[json.loads(x) for x in get('runtime.jsonl').splitlines()]
    assert trace[-1]['event']=='scheduler_closed' and not trace[-1]['unfinished']
    motion=[x for x in trace if x['event']=='motion_interval' and x.get('first_ns')]
    assert [r['operation'] for r in motion]==[1,2,3,5,6]
    waits={}
    for current,nxt in zip(motion[2:-1],motion[3:],strict=True):
        assert current['returned_s']==nxt['start_s'] and current['returned_ns']<nxt['first_ns']
        n=current['operation']
        assert ops[n-1]['attempt_id']==current['attempt']
        dt=nxt['first_ns']-current['returned_ns']
        waits[n]=dict(begin_turn=current['turn'],next_turn=nxt['turn'],begin_ns=current['returned_ns'],
                      next_ns=nxt['first_ns'],elapsed_ns=dt,ticks=round(dt/1e6))
    return h,p,get,ops,seq,waits


def inspect_hold(rows,window):
    import numpy as np
    a,b=window['initial_time'],window['finished_time']
    part=[r for r in rows if a-1e-8<=r['t']<b-1e-8]
    assert len(part)==round((b-a)*1000) and all(r['stage']=='idle_hold' for r in part)
    if not part:return dict(samples=0)
    vec=np.subtract([r['xyz'] for r in part],[r['tcp'] for r in part])
    return dict(samples=len(part),both_only=sum(r['pad_pairs']==2 and not r['table']
           and not r['n_other'] for r in part),table=sum(bool(r['table']) for r in part),
           xyz_initial=part[0]['xyz'],xyz_last=part[-1]['xyz'],
           relative_z_change_mm=1000*float(vec[-1,2]-vec[0,2]),
           relative_base_peak_mm=1000*float(np.linalg.norm(vec-vec[0],axis=1).max()),
           measured_slide_delta_mm=1000*(window['final_state']['slide_m']-window['initial_state']['slide_m']))


def run(job):
    h,p,get,ops,seq,waits=source()
    b=h['binding']
    actor=local_actor(b['feedback'],b['history'],b['geometry'],b['fixture'],workspace=b['workspace'])
    cfg,api,_,limit=actor.setup()
    assert limit is None and cfg==json.loads(get('config.json'))
    library()
    load()
    s=actor.sim_class(cfg)
    put(job/'origin.json',dict(job=job.name,run=s.run.name,source=p.name,measured=waits))
    ev=dict(observations=[],requests=[],calls=[],search=[])
    actor.started(s)
    def isolated(*x):return offline(*x)
    isolated.preflight=offline
    cell=actor.open_native(s,isolated,ev)
    seen={}
    last=change=None
    try:
        for i,name,args,was in seq:
            if i!=last:
                hist=[dict(role='system',content=actor.system)]
                cell.prepare(i,dict(tools=api,messages=hist),hist)
                last=i
            params=rebind(args,seen)
            items=[]
            cell.rpc(i,uid(),items,[],name,params)
            item,=items
            v=item['result']
            ev['calls'].append(dict(i=i,id=item['id'],tool=name,args=params,result=v))
            assert not cell.owner.isolated and not actor.unknown(v)
            if v.get('snapshot_id') or v.get('options'):
                remember(was,v,seen)
            fields=('status','reason','error','halted','partial','operation_number','stages')
            if s.locked or any(v.get(k)!=was.get(k) for k in fields):
                change=dict(turn=i,name=name,current={k:v.get(k) for k in fields})
                break
            if was.get('attempt_id'):
                n=v['operation_number']
                assert was['attempt_id']!=v['attempt_id']
                if n in waits:
                    assert not s.snap and not s.plans and i==waits[n]['begin_turn']
                    try:
                        step_idle(cell,waits[n]['ticks'])
                    except ValueError as exc:
                        change=dict(turn=i,name='idle_hold',reason=str(exc),locked=s.locked)
                        break
    finally:
        cell.close()
        put(s.run/'events.json',ev)
        s.close()
    windows=[v for v in s.stages if v['label']=='idle_hold']
    paired=None
    if windows:
        assert windows[0]['initial_time']==ops[2]['actual_after']['sim_time']
        prior=json.loads(get('stages.json'))[6]
        paired=compare_through(s,get,prior,s.stages[6],windows[0]['initial_time'])
    groups=solve(s.run)
    def summary(g):
        r=brief(g)
        return {k:r[k] for k in ('net_xy_mm','peak_rise_mm','xyz_last','table_only_tail_s',
                                  'tail_drift_from_end_mm','tcp_withdraw_mm')}
    return dict(job=job.name,run=s.run.name,code=(job/'code').read_text().strip(),
          source=p.name,model_calls=0,components=len(ev['calls']),matched=paired,measured=waits,
          changed=change,locked=s.locked,waits=[dict(window=w,
              objects={name:inspect_hold(g,w) for name,g in groups.items()}) for w in windows],
          operations=[dict(operation=r['operation_number'],tool=r['tool'],status=r['status'],
                         reason=r.get('reason'),stages=r['stages']) for r in s.ops],
          simulated_s=float(s.d.time),physical={name:summary(g) for name,g in groups.items()},
          scope='Closed OF316 commands with measured waits concentrated before fresh pictures. '
                'Not a real-time actor. No change to the first failed goal or the original score.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF317'
    print(json.dumps(run(job),indent=1,allow_nan=False))
