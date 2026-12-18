"""Inspect actual tool messages in restored wire records, including non-exposure."""
import json,sys
from r03f_evidence import root,events

def delivered(tag):
    log=events(tag)
    wires={int(p.name.split('.')[0]):json.loads(p.read_bytes())['messages']
           for p in (root/tag).glob('*.wire.refs')}
    decisions={x['intent']['call_id']:x['intent'] for x in log if x['kind']=='decision'}
    rows=[]
    for e in log:
        if e['kind']!='receipt' or e['result'].get('reason')!='outside_body_or_support_clearance':continue
        cid=e['call_id']
        c=decisions[cid]
        hits=[(i,json.loads(m['content'])) for i,w in sorted(wires.items()) for m in w if m.get('tool_call_id')==cid and m['role']=='tool']
        detail=e['result'].get('clearance_check')
        if detail:
            assert detail['state_id']==c['state_id'] and c['args']['frame']=='world'
            assert detail['requested_world_z_m']==c['args']['xyz_m'][2]
        if hits:assert hits[0][1].get('clearance_check')==detail and hits[0][1]['reason']==e['result']['reason']
        rows.append((c['name'],c['args'].get('xyz_m'),bool(detail),hits[0][0] if hits else None))
    start=next(i for i,x in enumerate(log) if x['kind']=='matched_prefix')
    calls=[x['intent']['name'] for x in log[start:] if x['kind']=='decision'][1:]
    return calls,rows

if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    a,b=map(delivered,sys.argv[1:])
    print('common initial tool names',next((j for j,p in enumerate(zip(a[0],b[0])) if p[0]!=p[1]),min(len(a[0]),len(b[0]))))
    for names,rows in (a,b):print('n',len(names),'name xyz explained first_direct_wire',rows)
