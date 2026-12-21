"""Offline only. Join actual child dispatch, next delivered wire and original physics."""
import json
import sys
from pathlib import Path
from r03f_evidence import events, root
from r03g_ledger import audit
from r03d_program_audit import audit as chain
from r04_hold_score import score
from r04a_pair import PAIRS, Direct


def review(tag):
    p=root/tag
    meta=audit(tag,False)
    log=events(tag)
    seq=chain(tag)
    manifest=json.loads((p/'files.json').read_bytes())
    first=json.loads((p/'1.wire.refs').read_bytes())
    images=[x['image_url']['url'].split(',')[1] for x in first['messages'][2]['content'] if x['type']=='image_url']
    assert len(images)==2
    commands={r['receipt']['execution'] for r in json.loads(p.with_suffix('.json').read_bytes())['commands'][1:]}
    deliveries={e['wire']:e for e in log if e['kind']=='delivery' and e['accepted_response']}
    receipts={e['call_id']:e['result'] for e in log if e['kind']=='receipt'}
    turns=[]
    for n in range(1,meta['wires']+1):
        wire=json.loads((p/f'{n}.wire.refs').read_bytes())
        if tag in PAIRS and PAIRS[tag][2] is Direct:
            assert all(t['function']['name']!='workspace' for t in wire.get('tools',[]))
        if not (p/f'{n}.response').exists():continue
        response=json.loads((p/f'{n}.response').read_bytes())
        calls=response.get('choices',[{}])[0].get('message',{}).get('tool_calls',[])
        for call in calls:
            cid=call['id']
            r=receipts.get(cid,{})
            next_delivery=deliveries.get(manifest.get(f'{n+1}.wire'),{})
            sent=cid in next_delivery.get('receipt_ids',[])
            parts=r.get('components',[])
            ids=[c['execution'] for c in parts if c.get('execution')]
            assert set(ids)<=commands
            row=dict(turn=n,name=call['function']['name'],status=r.get('status'),
                     reason=r.get('reason'),error=(r.get('output') or {}).get('error') if isinstance(r.get('output'),dict) else None,
                     child_executions=ids,next_input_ack=sent)
            if sent:
                following=json.loads((p/f'{n+1}.wire.refs').read_bytes())
                tools=[m for m in following['messages'] if m.get('tool_call_id')==cid]
                if not tools:raise ValueError('ack without tool',cid)
                row['visible_child_ids']=[i for i in ids if i in str(tools)]
            turns.append(row)
    assert log[-1]['kind']=='end'
    return dict(tag=tag,images=images,task=first['messages'][1]['content'],resources=meta,
                decisions=turns,programs=seq['programs'],moves=seq['moves'],
                answer=[e['text'] for e in log if e['kind']=='answer'],end=log[-1],
                outcome=score(tag) if meta['steps']>10 and not log[-1]['unknown'] else None)


if __name__=='__main__':
    if not __debug__:raise RuntimeError('checks required')
    data={tag:review(tag) for tag in sys.argv[1:]}
    for a,b in [('R04S101','R04S102'),('R04S103','R04S104')]:
        if a in data and b in data:
            for key in ('images','task'):
                if data[a][key]!=data[b][key]:raise ValueError('unmatched',a,b,key)
    print(json.dumps(data,indent=2,ensure_ascii=False))
