"""Compare archived decision inputs with the actual preceding body receipt.
Only public responses are extracted. The evaluator is never part of the input.
"""
from .contrast14 import load, OUT
import json
from hashlib import sha256


def inspect(n):
    trial=load('R06S0'+str(n))
    log=trial['log']
    receipts={e['call_id']:e for e in log if e['kind']=='receipt'}
    assert len(receipts)==sum(e['kind']=='receipt' for e in log)
    pre=[e for e in log if e['kind']=='preflight']
    turns=[]
    for i,event in enumerate(pre,1):
        stem=trial['run']+'/'+str(i)
        raw=trial['content'][stem+'.wire']
        assert sha256(raw).hexdigest()==event['wire'] and event['turn']==i
        delivery,=[r for r in log if r['kind']=='delivery' and r['wire']==event['wire']]
        assert delivery['accepted_response'] and event['wall_ns']<=delivery['wall_ns']
        wire=json.loads(raw)
        evidence=[]
        snapshots=[]
        for m in wire['messages']:
            if m['role']=='tool':
                result=json.loads(m['content'])
                if not isinstance(result,dict) or not result.get('execution'):continue
                r=receipts[m['tool_call_id']]
                assert r['wall_ns']<=event['wall_ns']
                original=r['result']
                assert original['execution']==result['execution']
                diff={k:('added' if k not in original else 'absent' if k not in result else 'changed')
                      for k in set(original)|set(result) if k not in original or k not in result or original[k]!=result[k]}
                body=result.get('body') or {}
                feedback=result.get('physical_feedback') or {}
                evidence.append(dict(delta=diff,call=r['call_id'],execution=result['execution'],
                     state=body.get('id'),status=result.get('status'),time=body.get('time'),
                     contact=body.get('contact_checks'),load=feedback.get('load_transfer'),
                     gap=body.get('gap_m'),listed=r['call_id'] in delivery['receipt_ids']))
            if m['role']=='user' and isinstance(m['content'],list):
                parts=m['content']
                for p in parts:
                    if p['type']!='text':continue
                    try:v=json.loads(p['text'])
                    except ValueError:continue
                    if not isinstance(v,dict) or not v.get('snapshot') or not v.get('body'):continue
                    body=v['body']
                    snapshots.append(dict(state=body['id'],time=body['time'],
                        contact=body.get('contact_checks'),snapshot=v['snapshot']['snapshot_id'],
                        image_refs=[sha256(q['image_url']['url'].encode()).hexdigest()
                                    for q in parts if q['type']=='image_url']))
        reply=json.loads(trial['content'][stem+'.response'])['choices'][0]['message']
        turns.append(dict(turn=i,wire=event['wire'],receipts=evidence,snapshots=snapshots,
                     tools=[c['function']['name'] for c in reply.get('tool_calls') or []]))
    return turns


if __name__=='__main__':
    result={str(n):inspect(n) for n in (15,16)}
    for n,i in [('15',16),('16',10),('16',15)]:
        row=result[n][i-1]
        print(n,i,row['receipts'][-1],row['snapshots'][-1:] ,flush=True)
    (OUT/'result.json').write_text(json.dumps(result,indent=2))
