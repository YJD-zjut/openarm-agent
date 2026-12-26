"""Audit omitted original request identities in a frozen actual model input."""
import hashlib,json
from pathlib import Path
import sys
from rua_r06.reconcile import lines,check


def audit(root,turn):
    raw=(root/f'{turn}.wire').read_bytes();wire=json.loads(raw)
    text=wire['messages'][2]['content']
    label='Historical execution boundaries for this goal only.'
    check(label in text,'no actual task-scoped boundary projection')
    start=text.index('[',text.index(label));refs,_=json.JSONDecoder().raw_decode(text[start:])
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    receipts={e['result']['execution']:e['result'] for e in ev if e['kind']=='receipt'
              and 'physical_feedback' in e['result']}
    rows=[]
    for ref in refs:
        request=receipts[ref['execution']]['physical_feedback']['request']
        if request['name']!='gripper':continue
        args=request['args']
        raw_feedback=[m for m in wire['messages'] if m.get('role')=='tool' and
                      m.get('tool_call_id')==next(e['call_id'] for e in ev if e['kind']=='receipt'
                                                and e['result'].get('execution')==ref['execution'])]
        rows.append(dict(execution=ref['execution'],original_request_arguments=args,
            actual_summary=ref,raw_feedback_present=bool(raw_feedback),
            original_arguments_explicit_in_actual_summary='original_request_arguments' in ref))
    pf,=[e for e in ev if e['kind']=='preflight' and e['turn']==turn]
    check(hashlib.sha256(raw).hexdigest()==pf['wire'],'actual input hash')
    return dict(run=root.name,turn=turn,wire_sha256=pf['wire'],rows=rows,
        scope='Exact frozen model input and original receipts. Omitted request arguments are a representation loss; no proof that it caused the next model choice. Historical recall remained available. No counterfactual model generation or physics.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]),int(sys.argv[2])),indent=2))
