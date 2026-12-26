"""Post-exit timing cross-check. First eligible worker segment need not be a monitored move."""
from pathlib import Path
import json
import sys
from rua_r06.reconcile import check, lines


def opportunities(ops, events):
    prior = {}
    for e in events:
        if e['kind'] != 'receipt':
            continue
        r = e['result']
        body = r.get('body') or {}
        if r.get('execution') and body.get('status') == 'confirmed':
            prior[r['execution']] = body
    for previous, op in zip(ops, ops[1:]):
        key = previous['receipt']['execution']
        b = prior.get(key, {})
        if (op['action'] == 'carry' and set(op['cmd']) in
                ({'xyz','quat'}, {'xyz','quat','watch_pixel'})
                and b.get('steps') == previous['end'] == op['start']
                and b.get('contact_checks') == dict(empty=False,supported=False,opposed_recent=True)):
            yield dict(prior=key, execution=op['receipt']['execution'], start=op['start'],
                       end=op['end'], monitored='watch_pixel' in op['cmd'])


def review(root):
    events=lines(next(root.glob('?'*32+'.jsonl')))
    check(events[-1]['kind']=='end','still running')
    clock=lines(root/'clock.jsonl')
    ops=lines(root/'control/audit.jsonl')
    windows=list(opportunities(ops,events))
    changes=[c for c in clock if c['kind']=='renderer_change_after_sample']
    check(len(changes)<=1,'multiple changes')
    if not windows or windows[0]['start']==windows[0]['end']:
        check(not changes,'no onset in confirmed receipt history, inspect omitted or component receipts')
        return dict(opportunities=windows,change=None)
    first=windows[0]
    change,=changes
    check(first['start']+1==change['step'],'onset mismatch')
    pace,=[x for x in clock if x['kind']=='pacing_boundary' and x['execution']==first['execution']]
    check(pace['step']==first['start'] and pace['ns']<=change['ns'],'clock mismatch')
    samples=[x for x in clock if x['kind']=='watch_sample' and x['execution']==first['execution']]
    return dict(opportunities=windows,change=change,watch_samples=samples,
                later_controls_in_segment=first['end']-change['step'],
                monitor_requests=[x['call_id'] for x in events if x['kind']=='monitor_request'],
                scope='Receipt timing only. No inference of pixel visibility, adoption or benefit.')


if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
