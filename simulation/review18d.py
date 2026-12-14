"""Offline decision index; no success supervision from model prose."""
from pathlib import Path
import hashlib,json,sys
root=Path(sys.argv[1])
def read(p):return json.loads(p.read_text())
seen={}
for p in sorted(root.glob('*/*.response.json')):
    case=p.name.split('.')[0]
    src=p.with_name(case+'.request.json')
    d=read(src);out=read(p);r=out['response']
    h=hashlib.sha256(json.dumps(d['messages'],sort_keys=True).encode()).hexdigest()
    assert seen.setdefault(case,h)==h
    tools=hashlib.sha256(json.dumps(d['tools'],sort_keys=True).encode()).hexdigest()
    assert seen.setdefault(case+str(p.parent.name.endswith('2')),tools)==tools
    row=dict(file=str(p.relative_to(root)),context=h,tools=tools,seconds=round(out['elapsed'],3),approved=False)
    if 'choices' in r:
        m=r['choices'][0]['message']
        row.update(model=r['model'],usage=r.get('usage'),actions=[])
        for c in m.get('tool_calls') or []:
            f=c['function'];a=json.loads(f['arguments'])
            row['actions'].append(f['name'])
            if f['name']=='place_on_support':
                last=json.loads(d['messages'][-1]['content'])
                target=last['id'] if case=='basket' else last.get('additional_visible_table_region',{}).get('id')
                snap=next(json.loads(x['content'])['snapshot_id'] for x in reversed(d['messages']) if x['role']=='tool' and 'snapshot_id' in json.loads(x['content']))
                row['matches_replay']=bool(target and a==dict(snapshot_id=snap,target_id=target,after_operation=1))
    print(json.dumps(row))
