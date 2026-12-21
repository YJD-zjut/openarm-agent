"""Independent audit of original refusals, replay identities and terminal evidence."""
import json,sys
from pathlib import Path
from rua_r04a.panda_files import archive
root=Path(sys.argv[1])
p=root/'r03c_data/R04S232'
files,n,wire,data=archive(p)
for row in json.loads((root/'r04b_checks/preview232.json').read_bytes()):
    i=row['turn']
    calls=json.loads((p/f'{i}.response').read_bytes())['choices'][0]['message']['tool_calls']
    ids=[x['id'] for x in calls]
    tools=[x for x in wire(i+1)['messages'] if x.get('tool_call_id') in ids]
    assert [t['tool_call_id'] for t in tools]==ids
    for t in tools:
        r=json.loads(t['content'])
        assert r['status']=='not_started' and not r['components'] and r['output']['error']=='unsafe concurrent actions'
    print(i,[x['function'] for x in calls],ids)
    if i==29:
        assert row['refresh_mixed_rejected']
    else:
        assert row['calls']==ids
        assert [s is not None for s in row['screen']]==[c['function']['name']=='preview_move' for c in calls]
        print('reported screens',[(s['checked_samples'],s['expected_samples'],s['endpoint']) for s in row['screen'] if s is not None])
a=data('a11.jsonl')
def state(r):
    return sorted({int(g>=16) for g,b,ok in r['fingers'] if b==19 and ok and 14<=g<=17}),r['objects']['19']['links']
for r in a:
    step=round(r['time']*20)
    if r['terminal'] and step in (71,83,105,114,121,145):
        print(step, state(r), r['objects']['19']['xyz'])
h=[r for r in a if r['time']>=6.05-1e-7]
print('from 121',len(h),'bilateral unlinked',sum(state(r)==([0,1],[]) for r in h))
