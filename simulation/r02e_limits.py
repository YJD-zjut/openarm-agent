"""H10-LT/CR-A: exact first aborted calls and the actual unsent draft. Offline."""
from pathlib import Path
import json,copy
from r01_a11 import validate_batch
from r02e_audit import rows
root=Path('r02_evidence/E')
for group in ('hand4102','hand3302'):
    p=root/group
    c=json.loads((p/'1.response').read_bytes())['choices'][0]
    events=list(rows(next(p.glob('?'*32+'.jsonl'))))
    snapshot=next(x for x in events if x['kind']=='sample')
    def test(x,on):
        try:validate_batch(x,snapshot,spatial=on)
        except ValueError as e:return str(e)
        return 'accepted'
    assert test(c,False)=='unsafe concurrent actions' and test(c,True)=='accepted'
    dup=copy.deepcopy(c)
    calls=dup['message']['tool_calls']
    calls[1]['id']=calls[0]['id']
    assert test(dup,True)=='invalid call identity'
    for name in ['move','gripper','maintain_pose','observe','detail']:
        changed=copy.deepcopy(c)
        f=changed['message']['tool_calls'][0]['function']
        f['name']=name
        if name=='detail':f['arguments']=json.dumps(dict(json.loads(f['arguments']),snapshot_id='stale'))
        assert test(changed,True)=='unsafe concurrent actions'
    print(group,snapshot['id'],'validate_batch legacy refused; spatial reads accepted; stale/mixed blocked; no retroactive execution')
p=root/'E14102'
x=[e for e in rows(next(p.glob('?'*32+'.jsonl'))) if e['kind']=='preflight'][-1]
assert x['turn']==13 and not (p/'13.response').exists()
print('E14102', x['id'],[(k,v) for k,v in x.items() if isinstance(v,int)])
assert x['expected']+4096<=32768 and x['spent']+x['expected']+4096>160000
print('per-turn fits; cumulative reservation fails; no counterfactual outcome claimed')
from tempfile import TemporaryDirectory
import time
start=time.monotonic()
def trace(p):
    events=list(rows(next(p.glob('?'*32+'.jsonl'))))
    records=list(rows(p/'control/audit.jsonl'))
    def lookup(kind,k,v):
        return next((e for e in events if e['kind']==kind and e.get(k)==v),{})
    with TemporaryDirectory() as t:
        from r02_pack import restore
        restore(p,Path(t))
        for f in sorted(p.glob('*.response'),key=lambda a:int(a.stem)):
            turn=int(f.stem)
            nxt=p/f'{turn+1}.response'
            msgs=json.loads((Path(t)/f'{turn+1}.wire').read_bytes())['messages'] if nxt.exists() else []
            for c in json.loads(f.read_bytes())['choices'][0]['message'].get('tool_calls',[]):
                cid=c['id']
                d=next((e for e in events if e['kind']=='decision' and e['intent'].get('call_id')==cid),{})
                ex=lookup('execution','decision',d.get('id')) if d else {}
                eid=ex.get('id')
                dispatch=lookup('dispatch','execution',eid) if eid else {}
                receipt=lookup('receipt','call_id',cid)
                result=receipt.get('result',{})
                seen=next((json.loads(m['content']) for m in msgs if m.get('tool_call_id')==cid),None)
                a=next((a for a in records if a['receipt']['execution']==eid),{})
                ack=a.get('receipt',{})
                assert not dispatch or a
                if d:assert d['intent']['args']==json.loads(c['function']['arguments'])
                yield dict(group=p.name,turn=turn,call=cid,raw=c['function'],obs=d.get('observation'),decision=d.get('id'),execution=eid,dispatch_ns=dispatch.get('wall_ns'),cmd=dispatch.get('cmd'),receipt=receipt.get('id'),status=result.get('status'),reason=result.get('reason'),physical_steps=ack.get('steps'),first=ack.get('first'),delivered=seen is not None,visible_reason=(seen or {}).get('reason'),successor_response=nxt.exists())
cases=[row for p in sorted(root.iterdir()) if p.is_dir() for row in trace(p)]
assert any(c['first'] and c['first']['part']=='palm' and not c['delivered'] for c in cases)
assert any(c['status']=='not_started' and c['delivered'] for c in cases)
assert any(c['status']=='unknown' and not c['delivered'] for c in cases)
assert any(c['raw']['name']=='detail' and c['delivered'] for c in cases)
print('offline joins seconds',time.monotonic()-start)
for c in cases:print(json.dumps(c))
