"""Independent offline transport lineage. Preserve missing semantic links and unknowns."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json,os

out=Path(os.environ['R04_OUTPUT'])
src=out.parents[1]/'R05M-sources'
def digest(raw):return sha256(raw).hexdigest()
def unique(xs,key):
    result={x[key]:x for x in xs}
    assert len(result)==len(xs)
    return result

def audit(n,pack=None):
    tag=f'R06S{n:03d}'
    idx=json.loads((src/tag/'exchanges.json').read_bytes())
    root=out.parent/(pack or 'I01-R06PACK'+('12','34','56')[(n-1)//2])/tag/idx['run']
    ledger,=root.glob('?'*32+'.jsonl')
    log=[json.loads(x) for x in ledger.read_bytes().splitlines()]
    assert log[-1]==idx['terminal'] and log[-1]['kind']=='end'
    events=unique(log,'id')
    def select(kind):return [e for e in log if e['kind']==kind]
    dispatch=unique(select('dispatch'),'execution')
    delivery=unique(select('delivery'),'wire')
    pre=unique(select('preflight'),'turn')
    assert len(pre)==len(delivery)
    rows=unique(idx['exchanges'],'call_id')
    seen=set()
    active=None
    at={}
    for e in log:
        if e['kind'] in ('current_user_task','research_followup'):active=e['id']
        at[e['id']]=active
    missing=[]
    receipts=[]
    actual=[]
    goals=[]
    hashes={ledger.name:digest(ledger.read_bytes())}
    pending={}
    for turn in range(1,len(pre)+1):
        for ext in ('wire','response'):
            name=f'{turn}.{ext}'
            raw=(root/name).read_bytes()
            hashes[name]=digest(raw)
            if ext=='wire':wire=json.loads(raw)
            else:reply=json.loads(raw)
        assert pre[turn]['wire']==hashes[f'{turn}.wire']
        rec=delivery[pre[turn]['wire']]
        assert rec['accepted_response'] is True
        assert wire['model']==reply['model']
        for cid,(c,offered) in pending.items():
            row=rows[cid]
            assert row['turn']==turn-1 and row['tool']==c['function']['name']
            assert row['supervision'] is None and row['applicability'] is None
            names=[ledger.name]+[f'{j}.{ext}' for j in (turn-1,turn) for ext in ('wire','response')]
            source=row['source']
            assert source['source_hashes']=={k:hashes[k] for k in names}
            assert (source['run'],source['turn'],source['call_id'])==(root.name,turn-1,cid)
            echo=[x for m in wire['messages'] if m['role']=='assistant' for x in m.get('tool_calls') or [] if x['id']==cid]
            assert echo==[c]
            tool,=[x for x in wire['messages'] if x.get('tool_call_id')==cid and x['role']=='tool']
            value=dict(request=dict(tool=row['tool'],arguments=json.loads(c['function']['arguments'])),
                       feedback=json.loads(tool['content']),tool_was_offered=offered,
                       scope='Original model-visible request and feedback only. Not independent physical truth, correct decision, reusable skill or learning label.')
            assert digest(json.dumps(value,sort_keys=True,allow_nan=False).encode())==row['exchange_sha256']
            if cid not in rec['receipt_ids']:receipts.append(cid)
            if row['decision'] is not None:
                e=events[row['decision']]
                assert e['kind']=='decision' and e['intent']['call_id']==cid and row['goal']==at[e['id']]
            else:
                assert not any(e.get('intent',{}).get('call_id')==cid for e in select('decision'))
                missing.append(dict(turn=turn-1,tool=row['tool'],call_id=cid,active_at_request=at[pre[turn-1]['id']],
                                    original_goal=row['goal'],decision=None))
            if row['goal']!=at[pre[turn-1]['id']]:goals.append(cid)
            assert row['execution_refs']==[e['result']['execution'] for e in select('receipt') if e['call_id']==cid and e['result'].get('execution')]
            assert row['dispatches']==[dispatch[k] for k in row['execution_refs'] if k in dispatch]
            for d in row['dispatches']:
                actual.append(d['execution'])
                assert events[d['execution']]['decision']==row['decision']
        pending={}
        for c in reply['choices'][0]['message'].get('tool_calls') or []:
            cid=c['id']
            assert cid not in seen
            seen.add(cid)
            pending[cid]=c,any(x['function']['name']==c['function']['name'] for x in wire['tools'])
    assert not pending and seen==set(rows) and not idx['unresolved_delivery']
    assert Counter(actual)==Counter(dispatch.keys())
    report=dict(run=root.name,items=len(seen),dispatches=len(actual),unknown=log[-1]['unknown'],
                missing_decision=missing,not_listed_in_receipt_ids=receipts,goal_diff=goals)
    print(tag,len(seen),len(actual),len(missing),len(receipts),len(goals),flush=True)
    return report
if __name__=='__main__':
    data=[audit(i) for i in range(1,7)]
    (out/'index.json').write_text(json.dumps(data,indent=2))
