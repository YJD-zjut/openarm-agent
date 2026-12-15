"""Posthoc compare *observed* masks to E1. No access from policy."""
from pathlib import Path
import json,hashlib
def read(p):
    return json.loads(p.read_bytes())
rows=[]
for mode in ('FF','EH','EJ'):
    root=Path('.' if mode=='FF' else '../v19e')/'simulation/runs'
    p=root/read(root/(mode+'18f')/'P8/run.json')['run']
    idx=9 if mode=='FF' else 10
    r=read(p/'events.json')['calls'][idx]['result']
    view=read(p/(r['id']+'.json'))['source']['revision']
    def image(key):return hashlib.sha256((p/(key+'.png')).read_bytes()).hexdigest()
    rows.append(dict(mode=mode,scene=image(view),mask=image(r['id']),xy=r['center_xy_m'],
        pixels=r['pixels'],contacts=[a['contact_m'] for a in r['preview']['options']]))
assert len({r['scene'] for r in rows})==1 and rows[0]['mask']==rows[1]['mask']!=rows[2]['mask']
print(json.dumps(rows,indent=2))
