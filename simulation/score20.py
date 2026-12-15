"""Re-score from independent audit tracks, check that ranks share identical proposals."""
import json,hashlib,sys
from pathlib import Path
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
base=Path(sys.argv[1])
by={}
for t in 'UVW':
    p=base/('phys2' if t=='U' else 'phys3')/'v19e'
    suffix={x['case']:x['suffix'] for x in map(json.loads,(p/('scores.jsonl' if (p/'scores.jsonl').exists() else t+'-scores.jsonl')).read_text().splitlines())}
    for label in 'ABCDEF':
        name=t+label
        a=json.loads((p/(name+'.audit')).read_text().split('MROW ')[1])
        run=p/'simulation/runs'/a['run']
        assert sha(run/'evaluation/trace.jsonl')==a['trace_sha']
        calls=read(run/'events.json')['calls']
        c=next(i for i,x in enumerate(calls) if x.get('args',{}).get('query')=='chocolate pudding')
        obj=calls[c]['result'];options=obj['preview']['options']
        rank='UVW'.index(t)
        assert calls[c+1]['args']['preview_id']==options[rank]['preview_id']
        fp=sha(run/(obj['id']+'.png'))
        opt=[{k:v for k,v in z.items() if k!='preview_id'} for z in options]
        if label not in by: by[label]=fp,opt
        assert by[label]==(fp,opt)
        g=[x for x in a['actions'] if x['tool']=='execute_grasp_attempt'][-1]
        last=a['track'][g['steps']-14:g['steps']-9]
        assert len(last)==5 and last[-1]['step']==g['steps']
        held=[n for n in last[0]['rise'] if all(n+'_main' in r['gripped'] and r['rise'][n]>50 for r in last)]
        print(json.dumps(dict(case=name,run=a['run'],rank=rank+1,steps=a['steps'],status=g['reason'] or 'completed',
            held=held,eligible=bool(g['completed'] and 'chocolate_pudding_1' in held),suffix=suffix.get(name),
            rise_mm=g['lift'],official=a['official'],contact=opt[rank],mask=fp,trace=a['trace_sha'])))
