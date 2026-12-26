"""Independent dispatch and raw audit pairing, without policy or experiment side effects."""
from collections import Counter

def independent(log,raw):
    ids=Counter(r.get('id') for r in log)
    problems=set()
    if any(not k or n!=1 for k,n in ids.items()):problems.add('event_identity')
    calls=Counter(e.get('intent',{}).get('call_id') for e in log if e['kind']=='decision')
    if any(not k or n!=1 for k,n in calls.items()):problems.add('decision_call_identity')
    def find(kind,key,value):
        return [(i,r) for i,r in enumerate(log) if r['kind']==kind and r.get(key)==value]
    unknown=set()
    for op in raw[1:]:
        terminal=op['receipt']
        x=terminal['execution']
        if terminal['status']=='unknown':unknown.add(x)
        try:
            (i,execution),=find('execution','id',x)
            (d,decision),=find('decision','id',execution['decision'])
            (j,dispatch),=find('dispatch','execution',x)
            (k,reply),=find('receipt','call_id',decision['intent']['call_id'])
        except (ValueError,KeyError):
            problems.add('chain_cardinality')
            continue
        if not d<i<j<k or reply['wall_ns']<dispatch['wall_ns']:problems.add('order')
        if dispatch['cmd']!=op['cmd']:problems.add('physical_request_mismatch')
        result=reply.get('result')
        if not isinstance(result,dict) or result.get('execution')!=x or not result.get('status'):
            problems.add('invalid_receipt')
        elif (result['status']=='unknown')!=(x in unknown):
            problems.add('unknown_disagreement')
    return dict(problems=sorted(problems),raw_unknown=sorted(unknown))
