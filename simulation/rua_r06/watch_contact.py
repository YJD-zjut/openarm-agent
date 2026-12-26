"""Independently bind the advisory observation and the actual close to a single call."""
from pathlib import Path
import json,sys
from rua_r06.reconcile import check,lines


def audit(root):
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    first,=[e for e in ev if e['kind']=='watch_start']
    if first['mode']=='early-pull':
        reference,=[e for e in ev if e['kind']=='watch_reference']
        answer=dict(json.loads((root/'r06-opinion/background.json').read_bytes()),wall_ns=reference['wall_ns'])
    else:
        answer,=[e for e in ev if e['kind']=='watch_result']
    calls=[e for e in ev if e['kind']=='receipt' and e['call_id']==first['call_id']]
    receipt,=calls
    key=receipt['result']['execution']
    operation,=[e for e in ev if e['kind']=='dispatch' and e['execution']==key]
    check(operation['cmd']['grip']==1 and first['call_id']==answer['call_id'],'close identity')
    rows=[r for r in lines(root/'evaluation/a11.jsonl') if r['key'][0]==key]
    check(rows[-1]['terminal'] and len(rows)>1,'not terminal')
    capture,=[e for e in lines(root/'clock.jsonl') if e['kind']=='publish' and e['step']==answer['step']]
    check(rows[0]['time']<=capture['sim']<=rows[-1]['time'],'capture outside operation')
    hand=receipt['result']['body']['contact_checks']
    nxt=next(e for e in ev if e['kind']=='preflight' and e['wall_ns']>answer['wall_ns'])
    w=json.loads((root/f"{nxt['turn']}.wire").read_bytes())
    feedback=[json.loads(m['content']) for m in w['messages'] if m.get('tool_call_id')==first['call_id']]
    check(len(feedback)==1 and feedback[0]['body']['contact_checks']==hand,'contact changed')
    return dict(run=root.name,execution=key,task=first['task'],samples=len(rows),
                finger_samples=sum(bool(r['fingers']) for r in rows),
                observed_s=capture['sim'],interval=[rows[0]['time'],rows[-1]['time']],
                box_clearance_range_m=[f(r['objects']['19']['clearance'] for r in rows) for f in (min,max)],
                receipt=hand,next_turn=nxt['turn'],opinion=answer['text'],
                opinion_in_next=any(answer['evidence'] in str(m.get('content')) and
                m['role']=='user' for m in w['messages']),
                causal_use=None,supervision=None)


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2))
