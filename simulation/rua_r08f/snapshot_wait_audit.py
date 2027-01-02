"""Join the requested identifier to a new optical basis, never to a new goal."""
import re
from rua_r08m.foundation.balance import one,read
from .cell_view import exact
from .landing_depth import prior,read_anchor
from .snapshot_wait import POINT_CALLS,Exposure,recheck
from .height_study import camera


def load(path,sid):
    assert re.fullmatch('[0-9a-f]{32}',sid)
    m=read(path/(sid+'.json'))
    t=m['sim_time']
    f=camera(lambda k:(path/k).read_bytes(),path.name,dict(m,clock=dict(sample_s=t)))
    return Exposure(sid,t,m['operation_number'],f,m['tcp_pose']['T_base_tcp'])


def freeze(path,trace):
    """Only the consecutive spans actually reconciled by timed_audit count."""
    rows=[]
    seen=set()
    for j,x in enumerate(trace):
        if x['event']!='photo_retired':continue
        sid=x['source']
        assert sid not in seen
        seen.add(sid)
        m=load(path,sid)
        assert m.number==x['operation'] and x['at']==m.at
        a=trace[j+1]
        assert a['event']=='idle_started' and a['start_s']==m.at and a['cid']==x['cid']
        b=next(r for r in trace[j+2:] if r['event'] in ('idle_finished','idle_unfinished'))
        assert b['cid']==a['cid'] and a['start_ns']==b['start_ns']
        start=next((r for r in trace[j+2:] if r['event']=='stream_send' and r['turn']==x['turn']),None)
        end=next((r for r in trace[j+2:] if r['event']=='stream_end' and r['turn']==x['turn']),None)
        overlap=None
        if start and end and end.get('last_payload_ns') and b.get('target_ns'):
            overlap=max(0,min(end['last_payload_ns'],b['target_ns'])-max(start['send_ns'],a['start_ns']))/1e6
        rows.append(dict(source=sid,turn=x['turn'],cid=x['cid'],ticks=b['ticks'],stream_ms=overlap,
                         finish=b['event'],guard=b.get('guard')))
    return rows


def verify(path,trace,*,receipts=None):
    def get(k):return (path/k).read_bytes()
    ops=read(path/'operations.json')
    stages=read(path/'stages.json')
    waits=freeze(path,trace)
    if receipts is None:
        receipts={x['id']:x['result'] for c in read(path/'events.json')['calls']
                  for x in c['result'].get('components',[])}
    rows=[]
    for log in trace:
        if log['event']!='photo_rechecked':continue
        cid=log['cid']
        cmd=one([x for x in trace if x['event']=='program_component' and x['cid']==cid])
        assert cmd['tool']==log['tool'] and cmd['tool'] in POINT_CALLS
        basis=log['basis']
        assert exact(basis,receipts[cid]['remeasurement'])
        old,now=[load(path,basis[k]) for k in ('previous','current')]
        assert old.number==now.number==basis['operation']
        assert old.sid!=now.sid and old.at==basis['previous_s']<=basis['current_s']==now.at
        assert cmd['args']['snapshot_id']==old.sid
        retire=one([x for x in trace if x['event']=='photo_retired' and x['source']==old.sid])
        assert retire['host_ns']<=cmd['host_ns']
        assert not any(x['event'] in ('height_read','photo_retired')
                       and retire['host_ns']<x['host_ns']<log['host_ns'] for x in trace)
        assert log['new_exposure']==(not any(r['basis']['current']==now.sid for r in rows))
        assert exact(log['proposed'],dict(cmd['args'],snapshot_id=now.sid))
        commit,ret=[x for x in trace if x['event']=='runtime_call' and x['cid']==cid]
        assert commit['stage']=='committed' and ret['stage']=='returned'
        assert cmd['host_ns']<=commit['host_ns']<=log['host_ns']<=ret['host_ns']
        if cmd['tool']=='place_on_support':
            src=prior(ops[:now.number],stages,now.at)
            region=read_anchor(get,path.name,*src) if src is not None else None
            assert cmd['args']['after_operation']==now.number
            motion=one([r for r in trace if r['event']=='motion_interval' and r['cid']==cid])
            assert motion['start_s']==now.at
            if log['change'] is not None:
                xy=[cmd['args'][k] for k in ('x_m','y_m')]
                metric=recheck(old,now,xy,src,region)
                assert exact(metric,log['change'])
                assert metric['changed']==(log['refusal']=='landing_changed_while_waiting')
            else:assert log['refusal'].startswith('read_unavailable')
            if log['refusal']:
                assert not motion.get('first_ns') and not motion.get('attempt') and not ret.get('execution')
                assert receipts[cid]['dispatched'] is False and receipts[cid]['error']==log['refusal']
            else:
                assert exact(motion['args'],log['proposed']) and exact(motion['requested'],cmd['args'])
                assert exact(motion['remeasurement'],basis)
                if motion.get('attempt'):
                    op=ops[now.number]
                    assert op['attempt_id']==motion['attempt']==ret['execution']
                    assert exact(op['intent'],motion['args']) and op['observation_before']==now.sid
                    assert op['actual_before']['sim_time']==now.at
                    if motion.get('first_ns'):assert log['host_ns']<=motion['first_ns']
        else:
            assert not log['refusal'] and not ret.get('execution') and not log['change']
        rows.append(dict(cid=cid,turn=cmd['turn'],tool=cmd['tool'],basis=basis,refused=log['refusal'],
                         change=log['change'],new=log['new_exposure'],ms=log['elapsed_ns']*1.e-6))
    assert {k for k,r in receipts.items() if 'remeasurement' in r}=={x['cid'] for x in rows}
    return dict(waits=waits,measurements=rows,held_ticks=sum(r['ticks']for r in waits),
                stream_ms=sum(r['stream_ms'] or 0 for r in waits),
                scope='Exposure leases released between programs. Measurement at controller commit, '
                      'not an implicit model image. No claim during in-program processing.')
