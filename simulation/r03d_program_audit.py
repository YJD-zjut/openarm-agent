"""Join program components to real execution identities, not generated code text."""
import json,sys
from pathlib import Path

def audit(tag):
    p=Path('r03c_data')/tag
    ledger,=p.glob('?'*32+'.jsonl')
    events=list(map(json.loads,ledger.read_bytes().splitlines()))
    receipts={e['call_id']:e['result'] for e in events if e['kind']=='receipt'}
    parents={e['child']:e['parent'] for e in events if e['kind']=='component'}
    names={e['id']:e['intent']['name'] for e in events if e['kind']=='decision'}
    commands={r['receipt']['execution']:r for r in json.loads(p.with_suffix('.json').read_bytes())['commands']}
    decisions={e['intent']['call_id']:e['id'] for e in events if e['kind']=='decision'}
    def chain(call):
        stack=[]
        while call in parents:
            parent=parents[call]
            stack.append(names[parent])
            call=next(k for k,v in decisions.items() if v==parent)
        return stack
    previews={r['ref']:chain(k) for k,r in receipts.items() if 'ref' in r and 'prediction' in r}
    requests={e['call_id']:e['args']['ref'] for e in events if e['kind']=='workspace_request' and e['tool']=='execute_plan'}
    programs=[]
    moves=[]
    for k,i in decisions.items():
        r=receipts.get(k,{})
        if names[i]=='workspace':
            programs.append(dict(key=i,status=r.get('status'),nonnull=r.get('output',{}).get('result') is not None,
                                 children=[names[decisions[c]] for c,v in parents.items() if v==i]))
        if r.get('execution') in commands:
            moves.append(dict(key=i,requested_ref=requests.get(k),preview_parents=previews.get(requests.get(k)),name=names[i],parents=chain(k),execution=r['execution'],
                              end=commands[r['execution']]['end'],status=r['status']))
    return dict(programs=programs,moves=moves,
                views=[dict(steps=e['state']['steps'],source=e['source_index']) for e in events if e['kind']=='sample'])
if __name__=='__main__':print(json.dumps({tag:audit(tag) for tag in sys.argv[1:]},indent=2))
