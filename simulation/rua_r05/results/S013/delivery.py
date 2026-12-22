"""Trace completed blue close and lift evidence through actual historical pages."""
import json,sys
from pathlib import Path
from hashlib import sha256
from rua_r05.signal_history import check,one

root=Path(sys.argv[1])
events=list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
check(events[-1]['kind']=='end','ongoing')
pre={r['turn']:r for r in events if r['kind']=='preflight'}
receipts={e['result']['execution']:e['result'] for e in events if e['kind']=='receipt'
          and e['result'].get('status')=='motion_completed'}
pair=[one(k for k,v in receipts.items() if v['body']['steps']==step) for step in (196,208)]
close,lift=[receipts[k] for k in pair]
check(lift['physical_feedback']['start_step']==close['body']['steps'] and
      lift['physical_feedback']['start_s']==close['body']['time'],'boundary')
target=lift['physical_feedback']['accepted']
printable=[]
for n,r in pre.items():
    if n<64:continue
    raw=(root/f'{n}.wire').read_bytes()
    check(sha256(raw).hexdigest()==r['wire'],'original wire')
    messages=json.loads(raw)['messages']
    note=messages[2]['content']
    refs=[]
    if isinstance(note,str) and note.startswith('Historical references '):
        refs=json.JSONDecoder().raw_decode(note.split('record. ',1)[1])[0]
    present=[]
    for k in pair:
        b=receipts[k]['body']
        sources=[]
        for v in refs:
            if v.get('execution')==k and 'historical_boundary_only' in v:
                tag=v['historical_boundary_only']
                check([tag[x] for x in ('step','sim_s','eef_world_m','contact_checks')]==
                      [b[x] for x in ('steps','time','eef','contact_checks')],'boundary fields')
                sources.append('references')
        for m in messages:
            if m['role']!='tool':continue
            v=json.loads(m['content'])
            if isinstance(v,dict) and v.get('execution')==k and v.get('body')==b:
                sources.append('tool')
        present.append(sources)
    response=json.loads((root/f'{n}.response').read_bytes())
    calls=response['choices'][0]['message'].get('tool_calls') or []
    printable.append(dict(turn=n,close=present[0],lift=present[1],
                          directory=isinstance(note,str) and note.startswith('Historical directory only.'),
                          calls=[c['function']['name'] for c in calls],tokens=response['usage']['total_tokens']))
print(json.dumps(dict(executions=pair,frame=target,
    measured_eef_delta_m=[x-y for x,y in zip(lift['body']['eef'],close['body']['eef'])],
    turns=printable,scope='Direct native receipt or indexed historical boundary only. Absence does not exclude inferred information, recalled text, vision or other sources.'),indent=2))
