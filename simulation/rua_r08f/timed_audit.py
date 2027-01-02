"""Bind idle physics, controller deadlines and actual model intervals after closure."""
from rua_r08m.effects import solve,read
from .hold_pair import inspect_hold


def clock_check(events,trace,*,required):
    seen={}
    elapsed=0
    for r in trace:
        if r['event']=='idle_interval':
            elapsed+=round(1000*(r['finished_time']-r['initial_time']))
        if r['event']=='program_component' and r['tool']=='get_robot_snapshot':
            assert r['cid'] not in seen
            seen[r['cid']]=elapsed
    checked=[]
    for c in events['calls']:
        for v in c['result'].get('components',[]):
            if v['tool']!='get_robot_snapshot' or not v['result'].get('snapshot_id'):continue
            value=v['result']
            clock=value['clock']
            if not required and 'idle_integrated_ms' not in clock:continue
            assert clock['sample_s']==value['body_measurement']['sim_time']
            assert type(clock.get('idle_integrated_ms')) is int and clock['idle_integrated_ms']==seen[v['id']]
            checked.append(dict(cid=v['id'],time_s=clock['sample_s'],idle_ms=seen[v['id']]))
    return checked


def audit(path,trace):
    stages=[s for s in read(path/'stages.json') if s['label']=='idle_hold']
    intervals=[{k:v for k,v in x.items() if k not in ('host_ns','run','event')}
               for x in trace if x['event']=='idle_interval']
    assert intervals==stages
    submits={r['turn']:r['host_ns'] for r in trace if r['event']=='actor_submit'}
    generation=[(submits[r['turn']],r['host_ns']) for r in trace if r['event']=='actor_reply']
    rows=[]
    pending=None
    batches=[]
    committed={}
    for r in trace:
        event=r['event']
        if event=='program_component':
            assert not pending and r['cid'] not in committed
            committed[r['cid']]=r['host_ns']
        if event=='idle_started':
            assert pending is None and committed[r['cid']]<=r['start_ns']
            pending=r
        if event=='idle_interval':
            assert (pending and r['begin_ns']>=pending['start_ns'] and r['command_unchanged']
                    and r['end_ns']>=r['begin_ns'])
            previous=batches[-1] if batches else None
            if previous:
                assert (previous['finished_time']==r['initial_time'] and previous['end_ns']<=r['begin_ns']
                        and previous['ctrl']==r['ctrl'] and previous['after_operation']==r['after_operation'])
            else:
                assert r['initial_time']==pending['start_s']
            batches.append(r)
        if event in ('idle_finished','idle_unfinished'):
            assert pending is not None
            assert all(r[k]==pending[k] for k in ('cid','turn','start_ns','start_s'))
            assert r['batches']==len(batches)
            end=r.get('end_ns',r['host_ns'])
            last=batches[-1]['finished_time'] if batches else r['start_s']
            assert abs(last-r['start_s']-r['ticks']/1000)<1e-8
            if event=='idle_finished':
                assert last==r['end_s']
                if not r.get('guard'):
                    assert 0<=r['target_ns']-r['start_ns']-r['ticks']*1_000_000<1_000_000
            overlap=sum(1 for b in batches if any(u<=b['begin_ns']<=b['end_ns']<=v for u,v in generation))
            rows.append(dict(turn=r['turn'],cid=r['cid'],batches=len(batches),during_request=overlap,
                physical_ticks=r['ticks'],max_lag_ms=r['max_lag_ns']/1.e6,
                step_start_s=r['start_s'],step_end_s=last,
                wall_ms=(end-r['start_ns'])/1.e6,unintegrated_ms=(end-r['start_ns'])/1.e6-r['ticks'],
                terminated=r.get('reason') or r.get('guard'),finished=event=='idle_finished'))
            pending=None
            batches=[]
    assert pending is None and not batches
    groups=solve(path)
    for r in rows:
        if not r['batches']:continue
        active=[s for s in stages if r['step_start_s']<=s['initial_time']<r['step_end_s']-1.e-8]
        assert len(active)==r['batches']
        r['objects']={name:inspect_hold(g,dict(active[0],finished_time=r['step_end_s'],
                                      final_state=active[-1]['final_state'])) for name,g in groups.items()}
    return dict(windows=rows,ticks=sum(v['physical_ticks'] for v in rows),
                intervals_during_inference=sum(r['during_request'] for r in rows),
                scope='Only after observed lift or interrupted transport until next call or answer. '
                      'A new snapshot and active tools have their own clocks. No extrapolation.')
