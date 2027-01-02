"""Rebuild public after-return comparisons and verify what each later wire carried."""
import json
from rua_r08m.effects import read
from rua_r08m.foundation.balance import one
from rua_r08m.foundation.controls import check_sensor
from .cell_view import exact
from .surface_span import ends,measure


def verify(path,job,trace,checks):
    events=read(path/'events.json')
    ops=read(path/'operations.json')
    receipts={}
    logs={x['cid']:x for x in trace if x['event']=='surface_span'}
    assert len(logs)==sum(x['event']=='surface_span' for x in trace)
    for call in events['calls']:
        for c in call['result'].get('components',[]):
            key=c['id']
            result=c['result']
            assert key not in receipts
            receipts[key]=result
            if c['tool']!='place_on_support' or result.get('status')!='completed':
                continue
            v=one([w for w in checks if w['cid']==key])
            log=logs.pop(key)
            assert log['attempt']==result['attempt_id'] and v['turn']==call['i']
            span=result.get('surface_span')
            assert log['attached']==(span is not None)
            bound=ends(receipts,key)
            if bound is None:
                assert log['error']=='no_complete_pair'
            else:
                for cid,r in bound:
                    k=r['operation_number']
                    assert ops[k-1]['attempt_id']==r['attempt_id']
                    assert abs(r['feedback_end']['sim_s']-ops[k-1]['actual_after']['sim_time'])<1.e-6
                    exposure=one([x for x in trace if x['event']=='end_exposure' and x['call_id']==cid])
                    assert exact(exposure['public'],r['feedback_end'])
                if not log['error']:
                    assert exact(span,measure(path,bound,grid=True))
            delivered=[]
            if span is not None:
                assert not log['error']
                check_sensor(span)
                for row in trace:
                    if row['event']!='stream_send' or row['turn']<=v['turn']:continue
                    t=row['turn']
                    msg=read(job/'requests'/f'{t}.wire')['messages']
                    obj=one([json.loads(m['content']) for m in msg if m.get('tool_call_id')==call['id']])
                    shown=([a['result'] for a in obj['components'] if a['id']==key]
                           if 'components' in obj else obj['calls'])
                    assert any(a.get('attempt_id')==result['attempt_id'] and
                               exact(a.get('surface_span'),span) for a in shown)
                    delivered.append(t)
            v.update(surface_span=span,span_error=log['error'],span_ms=log['elapsed_ns']*1.e-6,
                     span_on_wire=delivered)
    assert not logs
