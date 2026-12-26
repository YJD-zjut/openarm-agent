"""Measured first-carry contact transitions, not automatic failure attribution."""
import json,sys
from pathlib import Path
from rua_r06.reconcile import lines,check
from rua_r05.placement_windows import verify_boxes
from r01_a11_score import SIDE


def audit(root):
    verify_boxes(root/'actual.xml','R05W')
    ev=lines(next(root.glob('?'*32+'.jsonl')))
    check(ev[-1]['kind']=='end','unfinished')
    ops=lines(root/'control/audit.jsonl')
    target=next(a for a in ops if a['action']=='carry')
    previous=ops[ops.index(target)-1]
    check(previous['action']=='close','not immediate close to first carry')
    rows=lines(root/'evaluation/a11.jsonl')
    before=next(r for r in reversed(rows) if r['key'][0]==previous['receipt']['execution'])
    current=[r for r in rows if r['key'][0]==target['receipt']['execution']]
    check(current and current[-1]['terminal'],'observed terminal')
    transitions=[];last=None
    for r in current:
        contact=tuple(sorted({SIDE[a] for a,b,ok in r['fingers'] if b==19 and ok}))
        links=tuple(sorted(set(r['objects']['19']['links'])))
        key=(contact,links,r['error'])
        if key!=last or r['terminal']:
            transitions.append(dict(index=r['index'],time=r['time'],after_dispatch_ms=(r['time']-before['time'])*1000,
                finger_sides=contact,support_links=links,error=r['error'],clearance_m=r['objects']['19']['clearance'],
                object_center_m=r['objects']['19']['xyz'],tcp_m=r['tcp']))
        last=key
    return dict(run=root.name,execution=target['receipt']['execution'],command=target['cmd'],
        original_receipt=target['receipt'],dispatch=dict(time=before['time'],facts=before['facts'],tcp_m=before['tcp'],object_center_m=before['objects']['19']['xyz']),
        transitions=transitions,terminal=ev[-1],learning_qualification=None,
        scope='Measured geometry and contact sequence for known R05W yellow object. Contact is not force or stable support proof. No claim on safe recovery, controller blame, model blame or a drop.')


if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
