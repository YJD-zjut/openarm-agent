"""Measure actual post-motion requests; repeated input does not prove wasted inference."""
import json,sys
from r03f_evidence import events,root
from r03g_ledger import audit


def trace(tag):
    meta=audit(tag,False)
    d=root/tag
    log=events(tag)
    manifest=json.loads((d/'files.json').read_bytes())
    pre={e['turn']:e for e in log if e['kind']=='preflight'}
    last=max(e['wall_ns'] for e in log if e['kind']=='dispatch')
    prior=max(n for n,e in pre.items() if e['wall_ns']<last)
    receipts={e['call_id']:e['result'] for e in log if e['kind']=='receipt'}
    rows=[]
    for n in range(prior+1,meta['requests']+1):
        assert pre[n]['wire']==manifest[f'{n}.wire']
        msgs=json.loads((d/f'{n}.wire.refs').read_bytes())['messages']
        response=json.loads((d/f'{n}.response').read_bytes())
        views=[]
        for m in msgs:
            if not isinstance(m.get('content'),list):continue
            for part in m['content']:
                if part['type']=='image_url':views.append(part['image_url']['url'].split(',')[1])
        note=msgs[2]['content']
        boundary=None
        if isinstance(note,str) and note.startswith('Historical references '):
            refs=json.JSONDecoder().raw_decode(note.partition('record. ')[2])[0]
            boundary=[r['historical_boundary_only'].get('step') for r in refs if 'historical_boundary_only' in r]
        calls=[]
        for c in response['choices'][0]['message'].get('tool_calls') or []:
            a=receipts.get(c['id'],{})
            calls.append(dict(name=c['function']['name'],status=a.get('status'),reason=a.get('reason')))
        rows.append(dict(turn=n,views=views,historical_motion_steps=boundary,usage=response['usage'],calls=calls))
    seen=set()
    for row in rows:
        row['new_content_since_last_dispatch']=len(set(row['views'])-seen)
        seen.update(row['views'])
    return dict(tag=tag,last_dispatch_turn=prior,tail_requests=len(rows),
                tail_tokens=sum(r['usage']['total_tokens'] for r in rows),tail=rows)


if __name__=='__main__':
    if not __debug__:raise RuntimeError()
    print(json.dumps([trace(tag) for tag in sys.argv[1:]],indent=2))
