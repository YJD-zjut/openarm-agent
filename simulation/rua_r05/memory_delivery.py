"""Read-only opt-in Memory delivery; selection is not evidence of use or benefit."""
import json
from hashlib import sha256
from pathlib import Path


def audit(root,last):
    root=Path(root)
    hashes={}
    def load(name):
        raw=(root/name).read_bytes()
        hashes[name]=sha256(raw).hexdigest()
        return json.loads(raw)
    results=[]
    for n in range(1,last+1):
        w=load(f'{n}.wire')
        r=load(f'{n}.response')
        offered={t['function']['name'] for t in w.get('tools',[])}
        calls=r['choices'][0]['message'].get('tool_calls') or []
        memory=[c for c in calls if c['function']['name'] in ('query_memory','remember_experience')]
        if not memory:continue
        next_wire=load(f'{n+1}.wire')
        for call in memory:
            cid=call['id']
            hist=[c for m in next_wire['messages'] if m['role']=='assistant'
                  for c in m.get('tool_calls') or [] if c['id']==cid]
            replies=[m for m in next_wire['messages']
                     if m['role']=='tool' and m['tool_call_id']==cid]
            if len(hist)>1 or len(replies)>1:raise ValueError('ambiguous delivery')
            v=json.loads(replies[0]['content']) if replies else None
            if replies and (not hist or hist[0]!=call):
                raise ValueError('receipt without exact model call')
            f=call['function']
            item=dict(turn=n,call=call,offered=f['name'] in offered,
                      delivered=bool(replies),receipt=v,records=[],
                      adoption=None,behavioral_benefit=None)
            if v and v.get('status')=='read' and f['name']=='query_memory':
                args=json.loads(f['arguments'])
                for found in v['memory']['results']:
                    row=found['record']
                    conditions=row['value']['conditions']
                    comparison={k:('unknown' if k not in conditions else
                                   'equal' if conditions[k]==x else 'different')
                                for k,x in args.get('conditions',{}).items()}
                    if found['condition_comparison']!=comparison:
                        raise ValueError('condition mismatch')
                    if found['applicability']!='not established':
                        raise ValueError('unsupported knowledge promotion')
                    item['records'].append(dict(key=row['key'],revision=row['revision'],
                        provenance=row['provenance'],condition_comparison=comparison))
            results.append(item)
    return dict(run=root.name,through=last,selected=len(results),
                delivered=sum(x['delivered'] for x in results),
                cases=results,input_sha256=hashes,
                scope='Native call, exact next-wire feedback and recorded conditions only. No automatic learning label.')


if __name__=='__main__':
    import sys
    print(json.dumps(audit(sys.argv[1],int(sys.argv[2])),indent=2))
