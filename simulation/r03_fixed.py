import json,sys
from pathlib import Path
import numpy as np
from r03_plan import predict
from r02e_audit import rows
def inputs():
 for b in (15,16,21,22):
    p=Path(Path('../../R01/b'+str(b)+('-attempt' if b==15 else '/run')).read_text().splitlines()[-1])
    yield 'B'+str(b),p
 for k,x in json.loads(Path('r02_evidence/E/ledger.json').read_text()).items():
    if 'source' not in x and not k.startswith(('D','hand')):yield k,Path('runs')/x['id']
def freeze():
 for name,p in inputs():
    trace=list(rows(p/'evaluation/trace.jsonl'))
    frames={}
    for f in p.glob('*.npz'):
        with np.load(f) as data:
            if 'agentview_z' in data:frames[int(data['steps'])]=f
    for r in rows(p/'control/audit.jsonl'):
        u=r['start']
        if 'xyz' not in (r['cmd'] or {}) or 'hold_steps' in r['cmd']:continue
        result=dict(group=name,run=p.name,start=u,cmd=r['cmd'])
        if u in frames:
            with np.load(frames[u]) as f:
                packet=dict(f)
            result.update(frame=frames[u].name,pred=predict(p/'actual.xml',packet,trace[u-1]['state'][1:8],r['cmd']))
        print(json.dumps(result),flush=True)
if __name__=='__main__':freeze()
