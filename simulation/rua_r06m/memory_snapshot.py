"""Offline check of one query against its known, isolated, pre-call journal.
Do not substitute a mutable end-of-run journal for this snapshot.
"""
from copy import deepcopy
import json


def canonical(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':'))


def reconcile(snapshot, wire, call, following):
    fn=call['function']
    if fn['name']!='query_memory' or sum(t['function']['name']==fn['name'] for t in wire['tools'])!=1:
        raise ValueError('query not uniquely offered')
    ident=call['id']
    if not isinstance(ident,str) or not ident:
        raise ValueError('missing identity')
    args=json.loads(fn['arguments'])
    text=args.get('text','').casefold()
    criteria=args.get('conditions') or {}
    expected=[]
    keys=set()
    for revision,row in enumerate(snapshot,1):
        if (type(row['revision']) is not int or row['revision']!=revision or
                row['key'] in keys or row['authority']!='historical data only'):
            raise ValueError('ambiguous snapshot')
        keys.add(row['key'])
        value=row['value']
        if not isinstance(value['content'],str):
            raise ValueError('out of scope: non-text memory')
        if text not in value['content'].casefold():
            continue
        known=value['conditions']
        comparison={k:('unknown' if k not in known else 'equal'
                       if canonical(v)==canonical(known[k]) else 'different') for k,v in criteria.items()}
        expected.append(dict(record=deepcopy(row),condition_comparison=comparison,
                             applicability='not established',learning_eligibility='not established'))
    messages=following['messages']
    (i,echo),=[(i,c) for i,m in enumerate(messages) if m['role']=='assistant'
               for c in m.get('tool_calls') or [] if c['id']==ident]
    (j,reply),=[(i,m) for i,m in enumerate(messages) if m['role']=='tool' and m['tool_call_id']==ident]
    if i>=j or canonical(echo)!=canonical(call):
        raise ValueError('response order or identity')
    receipt=json.loads(reply['content'])
    if receipt['status']!='read' or canonical(receipt['memory'])!=canonical(
            dict(results=expected,authority='historical experience only')):
        raise ValueError('receipt inconsistent with snapshot')
    return dict(in_next_wire=True,keys=[x['record']['key'] for x in expected],
                inference_received=None,adopted=None,benefit=None)
