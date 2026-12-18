"""Actual-wire D-S03 diagnostic. Repetition is descriptive, not a failure label."""
from collections import Counter
from pathlib import Path
import json,sys

def audit(root):
    seen={}
    repeated=[]
    retained=[]
    tools=Counter()
    usage=Counter()
    replies={}
    for f in sorted(root.glob('*.wire.refs'),key=lambda p:int(p.name.split('.')[0])):
        n=int(f.name.split('.')[0])
        w=json.loads(f.read_bytes())
        ms=w['messages']
        direct=set()
        stored={}
        for m in ms:
            if m['role']=='tool':
                direct.add(m['tool_call_id'])
                replies[m['tool_call_id']]=json.loads(m['content'])
            content=m.get('content')
            if isinstance(content,str) and content.startswith('Historical references '):
                for row in json.JSONDecoder().raw_decode(content.partition('record. ')[2])[0]:
                    fact=row.get('measured_surface_only_not_center')
                    if fact:
                        key=json.dumps(fact['query'],sort_keys=True)
                        assert key in seen
                        prior=[replies[k] for k in seen[key] if k in replies]
                        assert any(all(r.get(a)==b for a,b in fact.items() if a!='same_capture') for r in prior)
                        stored[key]=fact['same_capture']
        if stored:retained.append([n,len(stored),sum(stored.values())])
        path=root/f'{n}.response'
        if not path.exists():continue
        resp=json.loads(path.read_bytes())
        for k in ['prompt_tokens','completion_tokens','total_tokens']:
            usage[k]+=resp['usage'][k]
        usage['cache_n']+=resp['timings']['cache_n']
        for c in resp['choices'][0]['message'].get('tool_calls') or []:
            t=c['function']
            tools[t['name']]+=1
            if t['name']!='surface_point':continue
            key=json.dumps(json.loads(t['arguments']),sort_keys=True)
            if key in seen:
                repeated.append(dict(turn=n,direct=bool(direct.intersection(seen[key])),indexed=key in stored))
            seen.setdefault(key,[]).append(c['id'])
    return dict(tag=root.name,tools=tools,usage=usage,repeated=repeated,indexed_turn_count_same=retained)

if __name__=='__main__':
    print(json.dumps([audit(Path('r03c_data')/s) for s in sys.argv[1:]],indent=2))
