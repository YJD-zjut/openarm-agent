"""Read-only audit of legal surface measurements in successive actual inputs."""
from pathlib import Path
import json
from collections import Counter
from hashlib import sha256


def observations(wire):
    ids=set()
    for m in wire['messages']:
        c=m['content']
        if m['role']=='user' and isinstance(c,list) and c and c[0].get('type')=='text':
            try:
                s=json.loads(c[0]['text'])['snapshot']
            except (ValueError,KeyError,TypeError):
                continue
            ids.add((s['snapshot_id'],s['state_id']))
    return ids


def measure(root,first,last):
    root=Path(root)
    previous={}
    rows=[]
    hashes=sha256()
    def load(name):
        raw=(root/name).read_bytes()
        hashes.update(sha256(raw).digest())
        return json.loads(raw)
    for n in range(first,last+1):
        w=load(f'{n}.wire')
        m=load(f'{n}.response')
        snapshots=observations(w)
        present={a['tool_call_id'] for a in w['messages'] if a['role']=='tool'}
        same={k:v for k,v in previous.items() if v[:2] in snapshots}
        visible=set(same)&present
        calls=m['choices'][0]['message'].get('tool_calls') or []
        funcs={c['id']:c['function'] for c in calls}
        if len(funcs)!=len(calls):raise ValueError('call identity')
        replies=load(f'{n+1}.wire')['messages']
        new=repeat=0
        statuses=Counter()
        for a in replies:
            if a['role']!='tool' or a['tool_call_id'] not in funcs:continue
            k=a['tool_call_id']
            if funcs[k]['name']!='surface_point':continue
            v=json.loads(a['content'])
            statuses[v['status']]+=1
            if v['status']!='read':continue
            q=v['query']
            if q!=json.loads(funcs[k]['arguments']) or k in previous:
                raise ValueError('surface binding')
            key=(q['snapshot_id'],v['state_id'],q['camera'],q['x'],q['y'])
            if key in same.values():repeat+=1
            if (key[:2] in snapshots):
                previous[k]=key
                new+=1
        rows.append(dict(request=n,prior=len(same),visible=len(visible),new=new,
                         repeated_pixel=repeat,statuses=dict(statuses),
                         root_tokens=m['usage']['total_tokens'],
                         tools=[f['name'] for f in funcs.values()]))
    return dict(run=root.name,first=first,last=last,
                scope='Exact call-id receipts for same snapshot/state within window; recall, summaries, reasoning or actual use not measured.',
                ordered_wire_response_nextwire_digest=hashes.hexdigest(),rows=rows)


if __name__=='__main__':
    import sys
    print(json.dumps(measure(sys.argv[1],int(sys.argv[2]),int(sys.argv[3])),indent=2))
