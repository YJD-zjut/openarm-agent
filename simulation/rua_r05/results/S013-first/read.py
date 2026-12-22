"""Read only closed first task, no later state in scoring."""
import json,sys
from pathlib import Path
from hashlib import sha256
from r04b_tasks_score import motion
from rua_r05.task_evidence import window

root=Path(sys.argv[1])
ledger,=root.glob('?'*32+'.jsonl')
digests={}
def prefix(file,stop):
    h=sha256()
    rows=[]
    with file.open('rb') as stream:
        for line in stream:
            h.update(line)
            rows.append(json.loads(line))
            if stop(rows[-1]):
                digests[str(file.relative_to(root))]=h.hexdigest()
                return rows
    raise ValueError('boundary missing')
es=prefix(ledger,lambda e:e['kind']=='research_followup')
answer,=[e for e in es if e['kind']=='answer']
assert answer['turn']==es[-1]['after_turn']
receipts=[e['result'] for e in es if e['kind']=='receipt' and e['result'].get('status')=='motion_completed']
last=receipts[-1]['body']
assert last['id']==es[-1]['state_id']
rows=prefix(root/'evaluation/a11.jsonl',lambda r:r['terminal'] and r['time']==last['time'])
first=next(r for r in rows if r['terminal'])
rows=window(rows,first['time'],last['time'])
moves=[]
for e in es:
    if e['kind']!='authorized' or 'frame' not in e['target']:continue
    before=e['before'];t=e['target']
    execution,=[x['id'] for x in es if x['kind']=='execution' and x['decision']==e['decision']]
    cmd,=[x['cmd'] for x in es if x['kind']=='dispatch' and x['execution']==execution]
    assert cmd['xyz']==t['xyz']
    if t['frame']=='world_delta':
        assert before['eef']==t['origin_world_m']
        assert [x+d for x,d in zip(before['eef'],t['delta_world_m'])]==cmd['xyz']
    after,=[r['body'] for r in receipts if r['execution']==execution]
    moves.append(dict(execution=execution,target=t,start_tcp=before['eef'],actual_tcp=after['eef'],
                      actual_tcp_delta_m=[x-y for x,y in zip(after['eef'],before['eef'])]))
total=0
for n in range(1,answer['turn']+1):
    wire=root/f'{n}.wire'
    resp=root/f'{n}.response'
    for path in wire,resp:digests[path.name]=sha256(path.read_bytes()).hexdigest()
    pre,=[e for e in es if e['kind']=='preflight' and e['turn']==n]
    assert pre['wire']==digests[wire.name]
    total+=json.loads(resp.read_bytes())['usage']['total_tokens']
assert json.loads(resp.read_bytes())['choices'][0]['message']['content']==answer['text']
print(json.dumps(dict(run=root.name,root_tokens=total,boundary=es[-1],answer=answer,
    first=motion(rows),moves=moves,refused=[e for e in es if e['kind']=='refused'],
    sha256=digests,scope='First task only. Hash ledger and evaluation through first task boundary inclusive. No later hold, session or learning claim.'),indent=2))
