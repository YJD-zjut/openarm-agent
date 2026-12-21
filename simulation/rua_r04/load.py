"""Offline load comparison for runs with distinct object ordering."""
from pathlib import Path
import json,sys,gzip
from rua_g2.load_review import evidence
from rua_e.tasks import task

for p in map(Path,sys.argv[1:]):
    read=lambda name:json.loads((p/(name+'.json')).read_bytes())
    cfg=read('config')
    _,_,index,_=task(*cfg['case'].split('-'))
    rows=[r for r in map(json.loads,gzip.open(p/'solve.jsonl.gz')) if r['target']=='block'+str(index)]
    end=read('layers')['physical']['decision_end_s']
    msgs=[json.loads(f.read_bytes()) for f in p.glob('*.response.json')]
    print(p.name,cfg['case'],index,len(msgs),sum(x['seconds'] for x in msgs),
          [sum(x.get('usage',{}).get(k,0) for x in msgs) for k in ('prompt_tokens','completion_tokens')])
    for label,pick in [('decision',lambda r:r['solve_s']<end),('follow',lambda r:r['solve_s']>=end)]:
        print(label,json.dumps(evidence([r for r in rows if pick(r)])))
