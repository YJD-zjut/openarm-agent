"""Pre-transfer archive requests only. Never supply simulation events to the actor."""
from pathlib import Path
import json,sys,collections
def window(p):
    read=lambda f: list(map(json.loads,f.read_bytes().splitlines()))
    events=read(next(p.glob('?'*32+'.jsonl')))
    turn=None
    actions=[]
    for e in events:
        if e['kind']=='preflight':turn=e['turn']
        if e['kind']=='dispatch':actions.append((turn,e['execution']))
    ops=read(p/'control/audit.jsonl')
    changes=[x for x in read(p/'clock.jsonl') if x['kind']=='renderer_change_after_sample']
    if not changes:return dict(scope='no triggered interval')
    c,=changes
    m,=[i for i,o in enumerate(ops) if o['start']<c['step']<=o['end']]
    assert m>1
    t0,t1=[dict((b,a) for a,b in actions)[op['receipt']['execution']] for op in ops[m-1:m+1]]
    turns=range(t0+1,t1)
    types=collections.Counter()
    cost=0
    rows=[]
    for t in turns:
        r=json.load(open(p/f'{t}.response'))
        cost+=r['usage']['total_tokens']
        types.update(x['function']['name'] for x in r['choices'][0]['message'].get('tool_calls',[]))
    for e in events:
        if e['kind']=='preflight':turn=e['turn']
        if turn in turns and e['kind']=='gallery_prepared':
            assert max(e['grid']['steps'])<=ops[m-1]['end']
            rows.append(e['grid']['image_sha256'])
    return dict(after=t0,before=t1,turns=len(turns),physical_step=ops[m-1]['end'],cost=cost,requested=types,
                grids=len(rows),distinct=len(set(rows)),scope='Intervening responses only. Repeated reads can support reanalysis. Cost not equivalent to avoidable cost.')
if __name__=='__main__':print(json.dumps(window(Path(sys.argv[1])),indent=2))
