"""Fixed Scientist trace on raw Panda records and independent in-memory negative controls."""
from hashlib import sha256
from collections import Counter
from copy import deepcopy
import json,runpy
from .contrast14 import load,SRC,OUT

import sys
version=sys.argv[1] if len(sys.argv)>1 else '1ee21c73'
hashes={'6706bd79':'e975032c51481a75a614031e15e7b9f22605bae05c935a3cf7634647d2c71f73','1ee21c73':'cc20723bd587668193dd471f162f343af979330d749a585fd023de1eadb52ed0',
        '43f1fdcc':'60e87f7e30b9102ec12f34c487ea379e05dba9ed999e5a8ae884857cf531ce9c',
        'cd50f5af':'36957df73fdbb17e92b0a33255e57b2d78f76dddfa9fc9be2600fa2c6d6f72b8'}
p=SRC/(version+'_trace.py')
assert sha256(p.read_bytes()).hexdigest()==hashes[version]
trace=runpy.run_path(str(p))['trace']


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


def review(log,ops):
    result=independent(log,ops)
    try:
        output=trace(log)
        result.update(summary=output['counts'],reported_unknown=output['unknown_execution_ids'],
                      orphan_dispatch=output['orphan_dispatch_execution_ids'],
                      orphan_receipt=output['orphan_receipt_execution_ids'])
    except Exception as ex:
        result['trace_error']=type(ex).__name__
    return result


report={}
for n in range(14,21):
    tag=f'R06S{n:03}'
    s=load(tag)
    report[tag]=dict(run=s['run'],integrity=s['integrity'],**review(s['log'],s['ops']))
    records=trace(s['log'])['records']
    actual={o['receipt']['execution'] for o in s['ops'][1:]}
    bound=[r['execution_id'] for r in records if r['provenance']=='bound']
    assert len(actual)==len(bound) and actual==set(bound)
    assert report[tag]['raw_unknown']==sorted(report[tag]['reported_unknown'])
    unbound=Counter((r['decision_name'],r['status']) for r in records if r['provenance']=='unbound')
    report[tag]['unbound_by_name_status']=[[k,v,count] for (k,v),count in unbound.items()]
    report[tag]['physical_ids_matched']=len(bound)
    print(tag,len(bound),sum(unbound.values()),flush=True)

changes={}
for variant in ('duplicate_decision','receipt_before_dispatch','missing_status','wrong_command',
                'duplicate_receipt','conflicting_receipt','wrong_execution','malformed_result'):
    rows=deepcopy(s['log'])
    x=s['ops'][-1]['receipt']['execution']
    execution,=[e for e in rows if e['id']==x]
    decision,=[e for e in rows if e['id']==execution['decision']]
    dispatch,=[e for e in rows if e['kind']=='dispatch' and e['execution']==x]
    receipt,=[e for e in rows if e['kind']=='receipt' and e['call_id']==decision['intent']['call_id']]
    if variant=='duplicate_decision':rows.insert(rows.index(decision),deepcopy(decision))
    if variant=='receipt_before_dispatch':
        rows.remove(receipt)
        rows.insert(rows.index(dispatch),receipt)
    if variant=='missing_status':receipt['result'].pop('status')
    if variant=='wrong_command':dispatch['cmd']['grip']=1
    if variant in ('duplicate_receipt','conflicting_receipt'):
        extra=deepcopy(receipt)
        extra['id']='synthetic-extra'
        if variant=='conflicting_receipt':extra['result']['execution']='foreign-execution'
        rows.insert(rows.index(receipt)+1,extra)
    if variant=='wrong_execution':receipt['result']['execution']='foreign-execution'
    if variant=='malformed_result':receipt['result']='corrupt'
    changes[variant]=review(rows,s['ops'])
    assert changes[variant]['problems']
    print(variant,changes[variant].get('summary'),changes[variant].get('trace_error'))
(OUT/'result.json').write_text(json.dumps(dict(source=version,original=report,mutations=changes),indent=2))

samples=(SRC/'11de9fbb.json').read_bytes()
assert sha256(samples).hexdigest()=='2c0d1e8e6b3ae76a062810cbf1158fe429452f683294fbb59a3a85d56b2d8b07'
cases={r['run']:r for r in json.loads(samples)['runs']}
verified=[]
for tag in ['R06S020','R06D009']:
    case=load(tag)
    item=cases[case['run']]
    result=review(case['log'],case['ops'])
    assert not result['problems']
    assert item['provenance_counts']==result['summary']
    assert item['unknown_execution_ids']==result['raw_unknown']==result['reported_unknown']
    assert item['dispatch_count']==len(case['ops'])-1
    assert item['decision_count']==sum(result['summary'].values())
    assert item['orphan_dispatch_execution_ids']==result['orphan_dispatch']
    verified.append(case['run'])
(OUT/'sample_check.json').write_text(json.dumps(dict(verified=verified,remaining=sorted(set(cases)-set(verified))),indent=2))

if version=='6706bd79':
    current=(SRC/'6706bd79.json').read_bytes()
    assert sha256(current).hexdigest()=='90716c35e1299fa17886c6a3c9e28cddf177c24aeb7f8098a1ecbef4f5e8676c'
    sample={item['run']:item for item in json.loads(current)['runs']}
    checks={}
    for tag in ('R06S020','R06D009'):
        case=load(tag)
        original=case['log']
        traced=trace(original)
        evidence=sample[case['run']]
        counters={}
        for field,category in [('wall_ns','time_order_violations'),('step','step_order_violations')]:
            active=[(idx,e[field]) for idx,e in enumerate(original) if type(e.get(field)) in (int,float)]
            expected=[dict(previous_index=i,index=j) for (i,x),(j,y) in zip(active,active[1:]) if x>y]
            assert traced[category]==expected==evidence[category]
            counters[field]=dict(present=len(active),total=len(original),injected=False)
            if len(active)>=2:
                changed=deepcopy(original)
                i,x=active[0]
                j,y=active[1]
                changed[j][field]=x-1
                assert dict(previous_index=i,index=j) in trace(changed)[category]
                counters[field]['injected']=True
        checks[tag]=counters
    (OUT/'clocks.json').write_text(json.dumps(checks,indent=2))
    print(checks)
