"""Physical outcome on developer or autonomous original, stop before passive samples."""
from pathlib import Path
import json,os,sys
import numpy as np
from plan import PADS
p=Path(sys.argv[1])
read=lambda f:json.loads((p/f).read_bytes())
with np.load(p/'physics.npz',allow_pickle=False) as data:
    t=data['time']
    addr=read('layout.json')['block0']
    xyz=data['qpos'][:,addr:addr+3]
assert len(t)==len(read('contacts.json')) and len(read('layout.json'))==1
end=read('events.json')['sim_s'] if (p/'events.json').exists() else float(t[-1])
last=int(np.flatnonzero(t<=end+1e-9)[-1])
contacts=[{v for pair in pairs if 'block0' in pair for v in pair} for pairs in read('contacts.json')]
off=[i for i in range(last+1) if PADS<=contacts[i] and 'front_table' not in contacts[i]]
support=[]
for i in range(last,-1,-1):
    if 'front_table' not in contacts[i] or PADS&contacts[i]:break
    support.append(i)
stages=read('stages.json')
actual=[s for s in stages if 'actual_tcp' in s]
release=[s for s in actual if s['label']=='release']
retreat=[s for s in actual if s['label']=='withdraw']
diff=None
if release and retreat and retreat[-1]['initial_time']>=release[-1]['finished_time']-1e-8:
    diff=(np.asarray(retreat[-1]['actual_tcp'])[:3,3]-np.asarray(release[-1]['actual_tcp'])[:3,3]).tolist()
a=dict(run=p.name,agent_end=end,excluded_passive=len(t)-1-last,initial=xyz[40].tolist(),final=xyz[last].tolist(),
       max_rise=float(max(xyz[:last+1,2])-xyz[40,2]),offtable_bilateral_samples=len(off),
       horizontal_change_m=float(np.linalg.norm((xyz[last]-xyz[40])[:2])),
       support_without_fingers_s=float(t[last]-t[support[-1]]) if support else 0.,
       support_span_m=np.ptp(xyz[support],axis=0).tolist() if support else None,
       release_count=len(release),withdraw_fk_delta=diff,
       actual_stages=[s['label'] for s in actual],operations=[(o['tool'],o['status'],o.get('reason')) for o in read('operations.json')])
print(a)
Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(a,indent=2))
